import type { SceneEnvironment } from './Environment.js';
import type { PointerProjection, RenderCamera } from './CameraProjection.js';
import * as THREE from 'three';
import { firstVisibleHit } from './intersections.js';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';

export interface ViewPreset {
  pos: [number, number, number];
  target: [number, number, number];
}

export type ViewPresetName = 'home' | 'front' | 'back' | 'left' | 'right' | 'top' | 'bottom';

/**
 * View presets for camera positions.
 * All presets use normalized directions that are scaled by distance.
 */
export const VIEW_PRESETS: Record<ViewPresetName, ViewPreset> = {
  home: { pos: [1, 1, 1], target: [0, 0, 0] },       // Isometric (+X+Y+Z)
  front: { pos: [1, 0, 0], target: [0, 0, 0] },      // Front (+X looking at origin)
  back: { pos: [-1, 0, 0], target: [0, 0, 0] },      // Back (-X looking at origin)
  left: { pos: [0, 1, 0], target: [0, 0, 0] },       // Left (+Y looking at origin)
  right: { pos: [0, -1, 0], target: [0, 0, 0] },     // Right (-Y looking at origin)
  top: { pos: [0, 0, 1], target: [0, 0, 0] },        // Top (+Z looking at origin)
  bottom: { pos: [0, 0, -1], target: [0, 0, 0] },    // Bottom (-Z looking at origin)
};

export interface CameraControllerOptions {
  camera: RenderCamera;
  pointer?: PointerProjection;
  surfaceDepth?: SceneEnvironment['surfaceDepth'];
  domElement: HTMLElement;
  initialDistance?: number;
}

/**
 * Manages camera controls, view presets, and zoom behavior.
 * Provides smooth camera animations and zoom-to-cursor functionality.
 */
export class CameraController {
  private orbit: OrbitControls;
  private readonly orbitUp: THREE.Vector3;
  private animationFrame: number | undefined;
  private animationDeadline: number | undefined;

  get controls(): OrbitControls { return this.orbit; }
  private camera: RenderCamera;
  private pointer?: PointerProjection;
  private readonly surfaceDepth?: SceneEnvironment['surfaceDepth'];
  private locked = false;
  private domElement: HTMLElement;
  private initialDistance: number;

  private raycasterZoom: THREE.Raycaster;
  private mouseZoom: THREE.Vector2;
  private tempVec = new THREE.Vector3();
  private tempBox = new THREE.Box3();
  private zoomToCursorEnabled: boolean = false;  // Default off for performance with large point clouds
  private zoomEnabled: boolean = true;
  private zoomSensitivity: number = 1.0;
  private invertWheelZoom: boolean = false;
  private wheelHandler: (event: WheelEvent) => void;
  private objectsProvider?: () => Map<string, THREE.Object3D>;
  private mousePreset: 'cad' | 'trackpad' | 'custom' = 'cad';
  private mouseButtons: {
    left: 'rotate' | 'pan' | 'zoom' | 'none';
    middle: 'rotate' | 'pan' | 'zoom' | 'none';
    right: 'rotate' | 'pan' | 'zoom' | 'none';
  } = { left: 'rotate', middle: 'pan', right: 'none' };

  constructor(options: CameraControllerOptions) {
    this.camera = options.camera;
    this.pointer = options.pointer;
    this.surfaceDepth = options.surfaceDepth;
    this.domElement = options.domElement;
    this.initialDistance = options.initialDistance ?? 1.5;

    // Keep inspection's capture handlers first. In the bubble phase, handle
    // wheel once before OrbitControls, whose zoom switch also gates DOLLY.
    this.wheelHandler = event => {
      event.stopImmediatePropagation();
      this.handleZoom(event);
    };
    this.domElement.addEventListener('wheel', this.wheelHandler, { passive: false });

    // Initialize OrbitControls
    // NOTE(#45): OrbitControls has an inherent polar angle limitation (gimbal lock)
    // that restricts rotation near the poles (directly above/below). This is a
    // design trade-off in Three.js to keep the up-vector stable. Alternatives
    // (TrackballControls, ArcballControls) remove this restriction but lose the
    // fixed up-direction, which is undesirable for Z-up robotics/industrial scenes.
    // Decision: keep current behavior. See docs/INTERACTION.md
    this.orbitUp = this.camera.up.clone().normalize();
    this.orbit = new OrbitControls(this.camera, this.domElement);
    this.controls.enableDamping = false;  // P1-1: Default off for precise control
    this.controls.enableZoom = this.zoomEnabled;
    this.controls.enableRotate = true;
    this.controls.enablePan = true;
    this.controls.rotateSpeed = 0.5;

    // P1-2: Default mouse preset based on platform
    // Mac users typically use trackpad, Windows/Linux use mouse
    const isMac = typeof navigator !== 'undefined' && /Mac/.test(navigator.platform);
    this.setMousePreset(isMac ? 'trackpad' : 'cad');

    // Initialize raycaster for zoom-to-cursor
    this.raycasterZoom = new THREE.Raycaster();
    this.mouseZoom = new THREE.Vector2();
  }

  setCamera(camera: RenderCamera): void {
    this.camera = camera;
    this.controls.object = camera;
  }

  setLocked(locked: boolean): void {
    if (this.locked === locked) return;
    this.cancelAnimation();
    this.locked = locked;
    this.controls.enabled = !locked;
  }

  get isLocked(): boolean {
    return this.locked;
  }

  private rebuildOrbit(): void {
    const previous = this.controls;
    previous.dispose();
    this.orbit = new OrbitControls(this.camera, this.domElement);
    const { enabled, enableDamping, dampingFactor, enableRotate, enablePan, enableZoom,
      rotateSpeed, panSpeed, zoomSpeed, mouseButtons, touches } = previous;
    Object.assign(this.orbit, { enabled, enableDamping, dampingFactor, enableRotate, enablePan,
      enableZoom, rotateSpeed, panSpeed, zoomSpeed, mouseButtons, touches });
  }

  /** @internal Renderer replacement keeps the live input policy, including wheel direction. */
  rebindCanvas(canvas: HTMLElement): void {
    this.cancelAnimation();
    this.domElement.removeEventListener('wheel', this.wheelHandler);
    this.domElement = canvas;
    this.domElement.addEventListener('wheel', this.wheelHandler, { passive: false });
    this.rebuildOrbit();
  }

  setPose(eye: number[], target: number[], up?: number[]): boolean {
    this.cancelAnimation();
    const previous = this.controls;
    const axis = (up ? new THREE.Vector3().fromArray(up) : this.camera.up.clone()).normalize();
    const rebind = !axis.equals(this.orbitUp);

    if (rebind) {
      // OrbitControls captures camera.up at construction.
      this.camera.up.copy(axis);
      this.orbitUp.copy(axis);
      this.rebuildOrbit();
    } else if (previous.enableDamping) {
      // Consume pending input before replacing position and target.
      previous.enableDamping = false;
      previous.update();
      previous.enableDamping = true;
    }

    this.camera.up.copy(axis);
    this.camera.position.fromArray(eye);
    this.controls.target.fromArray(target);
    this.controls.update();
    return rebind;
  }

  private cancelAnimation(): void {
    if (this.animationFrame !== undefined) cancelAnimationFrame(this.animationFrame);
    if (this.animationDeadline !== undefined) window.clearTimeout(this.animationDeadline);
    this.animationFrame = undefined;
    this.animationDeadline = undefined;
  }

  /**
   * Set camera to a predefined view.
   * @param viewName - Name of the view preset
   * @param fitAll - If true, adjusts distance to fit all objects in view
   * @param objects - Optional map of objects to fit in view
   */
  setView(
    viewName: ViewPresetName,
    fitAll: boolean = false,
    objects?: Map<string, THREE.Object3D>
  ): void {
    if (this.locked) return;
    const preset = VIEW_PRESETS[viewName];
    if (!preset) return;

    let distance = this.initialDistance;
    let target: [number, number, number] = [...preset.target];

    if (fitAll && objects && objects.size > 0) {
      const box = this.computeFiniteBounds(objects.values());
      if (box && !box.isEmpty()) {
        const center = new THREE.Vector3();
        box.getCenter(center);
        target = [center.x, center.y, center.z];

        const size = new THREE.Vector3();
        box.getSize(size);
        const maxDim = Math.max(size.x, size.y, size.z);
        if (Number.isFinite(maxDim) && maxDim > 0) {
          distance = maxDim * 2.5;
          this.fitOrthographic(size.length());
        }
      }
    }

    // Normalize direction and apply distance
    const dir = new THREE.Vector3(...preset.pos).normalize();
    const newPos = dir.multiplyScalar(distance);

    // Animate camera movement
    const startPos = this.camera.position.clone();
    const startTarget = this.controls.target.clone();
    const endPos = new THREE.Vector3(
      target[0] + newPos.x,
      target[1] + newPos.y,
      target[2] + newPos.z
    );
    const endTarget = new THREE.Vector3(...target);

    this.animateCamera(startPos, endPos, startTarget, endTarget);
  }

  /**
   * Animate camera from start to end position/target.
   */
  private animateCamera(
    startPos: THREE.Vector3,
    endPos: THREE.Vector3,
    startTarget: THREE.Vector3,
    endTarget: THREE.Vector3,
    duration: number = 300
  ): void {
    this.cancelAnimation();
    const startTime = Date.now();

    const animate = (finish = false) => {
      const t = finish ? 1 : Math.min((Date.now() - startTime) / duration, 1);
      if (t < 1) this.animationFrame = requestAnimationFrame(() => animate());
      else this.cancelAnimation();
      const eased = 1 - Math.pow(1 - t, 3); // Ease out cubic

      this.camera.position.lerpVectors(startPos, endPos, eased);
      this.controls.target.lerpVectors(startTarget, endTarget, eased);
      this.controls.update();
    };

    // An occluded View can still answer SDK queries while frames are paused.
    // Finish the existing transition without waiting for a repaint.
    this.animationDeadline = window.setTimeout(() => animate(true), duration);
    animate();
  }

  /**
   * Reset camera to home view and fit all objects.
   */
  resetView(objects?: Map<string, THREE.Object3D>): void {
    this.setView('home', true, objects);
  }

  /**
   * Handle wheel event for zoom-to-cursor.
   * This method is bound to the wheel event and manages zoom behavior.
   */
  handleZoom(event: WheelEvent, objects?: Map<string, THREE.Object3D>): void {
    event.preventDefault();

    if (this.locked || !this.zoomEnabled) {
      return;
    }

    const sensitivity = Math.max(0, this.zoomSensitivity);
    const zoomFactor = Math.pow(1.1, sensitivity);
    const deltaY = this.invertWheelZoom ? -event.deltaY : event.deltaY;
    const delta = deltaY > 0 ? zoomFactor : 1 / zoomFactor;

    const rect = this.domElement.getBoundingClientRect();
    if (this.pointer && !this.pointer(event.clientX - rect.left, event.clientY - rect.top, this.mouseZoom)) return;
    if (this.camera instanceof THREE.OrthographicCamera) {
      const before = this.pointer && this.zoomToCursorEnabled
        ? new THREE.Vector3(this.mouseZoom.x, this.mouseZoom.y, 0).unproject(this.camera)
        : undefined;
      this.camera.zoom = THREE.MathUtils.clamp(this.camera.zoom / delta, 1e-5, 1e5);
      this.camera.updateProjectionMatrix();
      if (before) {
        const offset = before.sub(new THREE.Vector3(this.mouseZoom.x, this.mouseZoom.y, 0).unproject(this.camera));
        this.camera.position.add(offset);
        this.controls.target.add(offset);
      }
      this.controls.update();
      this.controls.dispatchEvent({ type: 'change' });
      return;
    }

    if (!objects && this.objectsProvider) {
      objects = this.objectsProvider();
    }

    if (this.zoomToCursorEnabled && objects) {
      // Get mouse position in normalized device coordinates
      if (!this.pointer) {
        this.mouseZoom.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
        this.mouseZoom.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
      }

      // Raycast to find point under cursor
      this.raycasterZoom.setFromCamera(this.mouseZoom, this.camera);
      this.raycasterZoom.params.Points.threshold = 0.05;
      this.raycasterZoom.params.Line.threshold = 0.05;
      const intersection = firstVisibleHit(
        this.raycasterZoom.intersectObjects(Array.from(objects.values()), true),
        this.camera, this.surfaceDepth,
      );

      let zoomPoint: THREE.Vector3 | null = null;
      if (intersection) {
        // Keep the zoom anchor on the cursor ray.
        zoomPoint = intersection.point;
      } else {
        // Fallback: intersect with plane through target, perpendicular to camera
        const planeNormal = new THREE.Vector3();
        this.camera.getWorldDirection(planeNormal);
        const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(planeNormal, this.controls.target);
        zoomPoint = new THREE.Vector3();
        if (!this.raycasterZoom.ray.intersectPlane(plane, zoomPoint)) {
          zoomPoint = null;
        }
      }

      if (zoomPoint) {
        // Dolly camera along the cursor ray while keeping orientation.
        const cameraToZoomPoint = zoomPoint.clone().sub(this.camera.position);
        const distance = cameraToZoomPoint.length();
        if (distance > 1e-6) {
          const direction = cameraToZoomPoint.multiplyScalar(1 / distance);
          const newDistance = distance * delta;
          const newCameraPos = zoomPoint.clone().sub(direction.multiplyScalar(newDistance));
          const translation = newCameraPos.clone().sub(this.camera.position);
          this.camera.position.copy(newCameraPos);
          this.controls.target.add(translation);
        }
      } else {
        // Fallback: zoom towards target
        this.zoomTowardsTarget(delta);
      }
    } else {
      // Simple zoom towards target
      this.zoomTowardsTarget(delta);
    }

    this.controls.update();
  }

  /**
   * Simple zoom towards control target.
   * When camera gets very close to target, move target forward along view direction
   * to allow zooming "through" the target point.
   */
  private zoomTowardsTarget(delta: number): void {
    const direction = this.camera.position.clone().sub(this.controls.target);
    const currentDistance = direction.length();

    // Minimum distance before we start moving the target
    const minDistance = 0.1;

    if (delta < 1.0 && currentDistance < minDistance) {
      // Zooming in and very close to target - move target forward
      // Get camera's forward direction
      const forward = new THREE.Vector3();
      this.camera.getWorldDirection(forward);

      // Continue the normal multiplicative dolly at very close range, but
      // translate camera+target together so we can move through the focal point
      // without a sudden jump.
      const moveAmount = Math.max(currentDistance, 1e-3) * (1 - delta);
      const movement = forward.multiplyScalar(moveAmount);
      this.camera.position.add(movement);
      this.controls.target.add(movement);
    } else if (delta > 1.0 && currentDistance < minDistance) {
      // Zooming out from very close range - only move camera backward (keep
      // target fixed) so currentDistance grows and eventually exceeds minDistance,
      // returning to normal multiplicative dolly behavior.
      const backward = new THREE.Vector3();
      this.camera.getWorldDirection(backward).negate();
      const stepSize = Math.max(currentDistance, 1e-3) * (delta - 1);
      this.camera.position.add(backward.multiplyScalar(stepSize));
    } else {
      // Normal zoom behavior
      this.camera.position.copy(this.controls.target).add(direction.multiplyScalar(delta));
    }
  }

  /**
   * Enable or disable zoom-to-cursor behavior.
   * Warning: Enabling this with large point clouds may cause performance issues.
   */
  setZoomToCursor(enabled: boolean): void {
    this.zoomToCursorEnabled = enabled;

    // Warn if enabling with point clouds in scene
    if (enabled && this.objectsProvider) {
      const objects = this.objectsProvider();
      let hasPoints = false;
      let totalPoints = 0;
      objects.forEach((obj) => {
        obj.traverse((child) => {
          if ((child as THREE.Points).isPoints) {
            hasPoints = true;
            const geom = (child as THREE.Points).geometry;
            const posAttr = geom.getAttribute('position');
            if (posAttr) totalPoints += posAttr.count;
          }
        });
      });
      if (hasPoints && totalPoints > 100000) {
        console.warn(
          `[FrameViz] zoom_to_cursor enabled with ${(totalPoints / 1e6).toFixed(2)}M points. ` +
          `This may cause zoom lag. Consider disabling for better performance.`
        );
      }
    }
  }

  /**
   * Enable or disable zoom handling.
   */
  setZoomEnabled(enabled: boolean): void {
    this.zoomEnabled = enabled;
    this.controls.enableZoom = enabled;
  }

  /**
   * Configure zoom sensitivity (1.0 = default).
   */
  setZoomSensitivity(value: number): void {
    if (!Number.isFinite(value)) {
      return;
    }
    this.zoomSensitivity = Math.max(0, value);
    this.controls.zoomSpeed = this.zoomSensitivity;
  }

  /**
   * Enable or disable orbit rotation.
   */
  setOrbitEnabled(enabled: boolean): void {
    this.controls.enableRotate = enabled;
  }

  /**
   * Enable or disable panning.
   */
  setPanEnabled(enabled: boolean): void {
    this.controls.enablePan = enabled;
  }

  /**
   * P1-1: Enable or disable camera damping (inertia).
   * When enabled, camera movement continues briefly after mouse release.
   */
  setDamping(enabled: boolean): void {
    this.controls.enableDamping = enabled;
    this.controls.dampingFactor = 0.05;  // Only effective when enabled
  }

  /**
   * P1-2: Set mouse button actions.
   */
  setMouseButtons(mapping: {
    left?: 'rotate' | 'pan' | 'zoom' | 'none';
    middle?: 'rotate' | 'pan' | 'zoom' | 'none';
    right?: 'rotate' | 'pan' | 'zoom' | 'none';
  }): void {
    const actionMap: Record<string, THREE.MOUSE | undefined> = {
      rotate: THREE.MOUSE.ROTATE,
      pan: THREE.MOUSE.PAN,
      zoom: THREE.MOUSE.DOLLY,
      none: undefined,
    };
    const left = mapping.left ?? 'rotate';
    const middle = mapping.middle ?? 'pan';
    const right = mapping.right ?? 'none';

    this.mouseButtons = { left, middle, right };
    this.mousePreset = 'custom';

    this.controls.mouseButtons = {
      LEFT: actionMap[left] as THREE.MOUSE,
      MIDDLE: actionMap[middle] as THREE.MOUSE,
      RIGHT: actionMap[right] as THREE.MOUSE,
    };

    // Auto-infer wheel direction for known presets.
    if (left === 'rotate' && middle === 'pan' && right === 'none') {
      this.invertWheelZoom = true; // CAD-style
    } else if (left === 'rotate' && middle === 'zoom' && right === 'pan') {
      this.invertWheelZoom = false; // Trackpad-style
    }
  }

  /**
   * P1-2: Set mouse button preset.
   * 'cad' = left:rotate, middle:pan (scroll=zoom), right:none
   * 'trackpad' = left:rotate, middle:zoom, right:pan
   */
  setMousePreset(preset: 'cad' | 'trackpad'): void {
    if (preset === 'cad') {
      this.setMouseButtons({ left: 'rotate', middle: 'pan', right: 'none' });
      this.invertWheelZoom = true;
      this.mousePreset = 'cad';
    } else if (preset === 'trackpad') {
      this.setMouseButtons({ left: 'rotate', middle: 'zoom', right: 'pan' });
      this.invertWheelZoom = false;
      this.mousePreset = 'trackpad';
    }
  }

  /**
   * P1-3: Set camera field of view.
   */
  setFov(fov: number): void {
    if (!Number.isFinite(fov) || fov < 10 || fov > 120) {
      throw new RangeError('Camera fov must be between 10 and 120 degrees');
    }
    if (this.camera instanceof THREE.PerspectiveCamera) {
      this.camera.fov = fov;
      this.camera.updateProjectionMatrix();
    }
  }

  /**
   * Get current FOV.
   */
  getFov(): number {
    return this.camera instanceof THREE.PerspectiveCamera ? this.camera.fov : 30;
  }

  getConfig(): Record<string, unknown> {
    return {
      rotate_sensitivity: this.controls.rotateSpeed,
      pan_sensitivity: this.controls.panSpeed,
      zoom_sensitivity: this.zoomSensitivity,
      zoom_to_cursor: this.zoomToCursorEnabled,
      orbit_enabled: this.controls.enableRotate,
      pan_enabled: this.controls.enablePan,
      zoom_enabled: this.zoomEnabled,
      damping: this.controls.enableDamping,
      mouse_preset: this.mousePreset,
      mouse_buttons: { ...this.mouseButtons },
      fov: this.getFov(),
    };
  }

  /**
   * Provide a live object map for zoom-to-cursor raycasts.
   */
  setObjectsProvider(provider: () => Map<string, THREE.Object3D>): void {
    this.objectsProvider = provider;
  }

  /**
   * Get current zoom-to-cursor setting.
   */
  isZoomToCursorEnabled(): boolean {
    return this.zoomToCursorEnabled;
  }

  /**
   * Fit camera to show all provided objects.
   */
  fitToObjects(objects: THREE.Object3D[]): void {
    if (this.locked || objects.length === 0) return;

    const box = this.computeFiniteBounds(objects, true);
    if (!box || box.isEmpty()) return;

    const center = new THREE.Vector3();
    box.getCenter(center);

    const size = new THREE.Vector3();
    box.getSize(size);
    const radius = size.length() / 2;
    if (!Number.isFinite(radius)) return;
    let distance = this.camera.position.distanceTo(this.controls.target);
    if (radius > 0 && this.camera instanceof THREE.PerspectiveCamera) {
      // A sphere enclosing the visible bounds must fit both pairs of frustum planes.
      const e = this.camera.projectionMatrix.elements;
      const tangent = Math.min((1 - Math.abs(e[8])) / e[0], (1 - Math.abs(e[9])) / e[5]);
      if (!(tangent > 0)) return;
      distance = Math.max(radius + 0.0011, 1.1 * radius / Math.sin(Math.atan(tangent)));
    } else if (radius > 0) {
      this.fitOrthographic(2 * radius);
      distance = Math.max(distance, radius + 0.0011);
    }

    // Get current view direction
    const currentDir = this.camera.position.clone().sub(this.controls.target).normalize();

    // Position camera at distance in current direction
    const newPos = center.clone().add(currentDir.multiplyScalar(distance));

    this.animateCamera(
      this.camera.position.clone(),
      newPos,
      this.controls.target.clone(),
      center
    );
  }

  private fitOrthographic(diameter: number): void {
    if (!(this.camera instanceof THREE.OrthographicCamera)) return;
    this.camera.zoom = Math.min(this.camera.top-this.camera.bottom, this.camera.right-this.camera.left) / (diameter*1.1);
    this.camera.updateProjectionMatrix();
    this.controls.dispatchEvent({ type: 'change' });
  }

  private computeFiniteBounds(objects: Iterable<THREE.Object3D>, visibleOnly = false): THREE.Box3 | null {
    let hasBounds = false;
    const worldBox = new THREE.Box3();
    const localBox = this.tempBox;
    const point = this.tempVec;

    for (const obj of objects) {
      if (!obj || !obj.isObject3D) continue;
      obj.updateWorldMatrix(true, true);
      const traverse = visibleOnly ? obj.traverseVisible : obj.traverse;
      traverse.call(obj, (child: THREE.Object3D) => {
        const geometry = (child as THREE.Object3D & { geometry?: THREE.BufferGeometry }).geometry;
        const position = geometry?.attributes?.position as THREE.BufferAttribute | undefined;
        if (!position || typeof position.getX !== 'function') return;

        let localHas = false;
        localBox.makeEmpty();
        for (let i = 0; i < position.count; i += 1) {
          const x = position.getX(i);
          const y = position.getY(i);
          const z = position.getZ(i);
          if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) {
            continue;
          }
          if (!localHas) {
            localBox.min.set(x, y, z);
            localBox.max.set(x, y, z);
            localHas = true;
          } else {
            point.set(x, y, z);
            localBox.expandByPoint(point);
          }
        }

        if (!localHas) return;
        if (child instanceof THREE.InstancedMesh) {
          const baseBox = localBox.clone();
          const instanceMatrix = new THREE.Matrix4();
          localBox.makeEmpty();
          for (let i = 0; i < child.count; i++) {
            child.getMatrixAt(i, instanceMatrix);
            localBox.union(baseBox.clone().applyMatrix4(instanceMatrix));
          }
        }
        localBox.applyMatrix4(child.matrixWorld);
        if (!hasBounds) {
          worldBox.copy(localBox);
          hasBounds = true;
        } else {
          worldBox.union(localBox);
        }
      });
    }

    return hasBounds ? worldBox : null;
  }

  /**
   * Update controls (should be called in animation loop).
   */
  update(): void {
    this.controls.update();
  }

  /**
   * Dispose of resources.
   */
  dispose(): void {
    this.cancelAnimation();
    this.domElement.removeEventListener('wheel', this.wheelHandler);
    this.controls.dispose();
  }
}
