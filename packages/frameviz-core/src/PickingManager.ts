import type { SceneEnvironment } from './Environment.js';
import type { PointerProjection, RenderCamera } from './CameraProjection.js';
import * as THREE from "three";
import { firstVisibleHit, intersectionWorldPosition } from "./intersections.js";

export type PickMode = "object" | "point";

export interface PickConfig {
  enabled?: boolean;
  mode?: PickMode;
  button?: number;
  ctrl_modifier?: boolean;
  highlight_color?: [number, number, number];
  marker_size?: number;
  point_threshold?: number;
  line_threshold?: number;
}

export interface PickInfo {
  hit_type: "none" | "object" | "point" | "line";
  handle: string | null;
  point_world: number[] | null;
  normal_world: number[] | null;
  point_index: number | null;
  instance_index: number | null;
  data_seq: number | null;
  modifiers?: Record<string, boolean>;
}

type Drawable = THREE.Mesh | THREE.Points | THREE.Line;
type Highlight = { object: Drawable; original: THREE.Material | THREE.Material[] };

export interface PickingManagerOptions {
  scene: THREE.Scene;
  camera: RenderCamera;
  pointer?: PointerProjection;
  surfaceDepth?: SceneEnvironment['surfaceDepth'];
  domElement: HTMLElement;
  objects: Map<string, THREE.Object3D>;
  viewId?: string;
  onEvent?: (name: string, data: Record<string, unknown>) => void;
}

export const DEFAULT_PICK_CONFIG: Required<PickConfig> = {
  enabled: false,
  mode: "object",
  button: 2,
  ctrl_modifier: false,
  highlight_color: [1, 1, 0],
  marker_size: 0.1,
  point_threshold: 0.01,
  line_threshold: 0.01,
};

/**
 * Handles picking (raycasting) and visual feedback.
 * Emits events via the optional onEvent callback.
 */
export class PickingManager {
  private scene: THREE.Scene;
  camera: RenderCamera;
  private pointer?: PointerProjection;
  private readonly surfaceDepth?: SceneEnvironment['surfaceDepth'];
  private domElement: HTMLElement;
  private objects: Map<string, THREE.Object3D>;
  private onEvent?: (name: string, data: Record<string, unknown>) => void;
  private viewId?: string;

  private raycaster = new THREE.Raycaster();
  private mouse = new THREE.Vector2();
  private config: Required<PickConfig> = { ...DEFAULT_PICK_CONFIG };

  private selectedHandle: string | null = null;
  private highlights: Highlight[] = [];
  private pickPointMarker: THREE.Object3D | null = null;

  private lastPickInfo: PickInfo = {
    hit_type: "none",
    handle: null,
    point_world: null,
    normal_world: null,
    point_index: null,
    instance_index: null, data_seq: null,
  };

  private readonly onMouseDown: (event: MouseEvent) => void;
  private readonly onContextMenu: (event: MouseEvent) => void;

  constructor(options: PickingManagerOptions) {
    this.scene = options.scene;
    this.camera = options.camera;
    this.pointer = options.pointer;
    this.surfaceDepth = options.surfaceDepth;
    this.domElement = options.domElement;
    this.objects = options.objects;
    this.onEvent = options.onEvent;
    this.viewId = options.viewId;

    this.onMouseDown = (event: MouseEvent) => this.handleMouseDown(event);
    this.onContextMenu = (event: MouseEvent) => event.preventDefault();

    this.domElement.addEventListener("mousedown", this.onMouseDown);
    this.domElement.addEventListener("contextmenu", this.onContextMenu);
  }

  setViewId(viewId: string | undefined): void {
    this.viewId = viewId;
  }

  setConfig(config: PickConfig): void {
    const wasEnabled = this.config.enabled;
    if (config.enabled !== undefined) this.config.enabled = config.enabled;
    if (config.mode !== undefined) this.config.mode = config.mode;
    if (config.button !== undefined) this.config.button = config.button;
    if (config.ctrl_modifier !== undefined) this.config.ctrl_modifier = config.ctrl_modifier;
    if (config.highlight_color !== undefined) this.config.highlight_color = config.highlight_color;
    if (config.marker_size !== undefined) this.config.marker_size = config.marker_size;
    if (config.point_threshold !== undefined) this.config.point_threshold = config.point_threshold;
    if (config.line_threshold !== undefined) this.config.line_threshold = config.line_threshold;

    if ((wasEnabled && !this.config.enabled) || config.mode !== undefined) {
      this.clearHighlight();
    }
  }

  getConfig(): Required<PickConfig> {
    return { ...this.config };
  }

  getLastPickInfo(): PickInfo {
    return { ...this.lastPickInfo };
  }

  suspendObjectHighlight(handle = this.selectedHandle): (() => void) | undefined {
    if (handle === null || this.selectedHandle !== handle) return;
    // Appearance commands must update the base material that deselection restores.
    this.clearHighlight();
    return () => this.highlightObject(handle);
  }

  forgetPick(handle?: string): void {
    if (handle !== undefined && this.lastPickInfo.handle !== handle) return;
    this.clearHighlight();
    this.lastPickInfo = { hit_type: "none", handle: null, point_world: null,
      normal_world: null, point_index: null, instance_index: null, data_seq: null };
  }

  clearHighlight(): void {
    for (const { object, original } of this.highlights) {
      this.disposeMaterial(object.material);
      object.material = original;
    }
    this.highlights = [];
    this.selectedHandle = null;

    this.disposePickPointMarker();
  }

  dispose(): void {
    this.clearHighlight();
    this.domElement.removeEventListener("mousedown", this.onMouseDown);
    this.domElement.removeEventListener("contextmenu", this.onContextMenu);
  }

  private handleMouseDown(event: MouseEvent): void {
    if (!this.config.enabled) return;
    if (event.button !== this.config.button) return;
    if (this.config.ctrl_modifier && !event.ctrlKey) return;

    if (event.button === 2) {
      event.preventDefault();
    }

    const hit = this.hitAt(event);
    const modifiers = { ctrl: event.ctrlKey, shift: event.shiftKey, alt: event.altKey };
    if (!hit) {
      this.clearHighlight();
      this.lastPickInfo = {
        hit_type: "none",
        handle: null,
        point_world: null,
        normal_world: null,
        point_index: null,
        instance_index: null, data_seq: null,
      };
      this.emitEvent("picked", { view_id: this.viewId, hit_type: "none", modifiers });
      return;
    }

    this.lastPickInfo = hit;
    if (this.config.mode === "point") {
      this.showPickPointMarker(hit.point_world!, hit.normal_world!, hit.hit_type !== "object");
    } else if (hit.handle) {
      this.highlightObject(hit.handle);
    }
    this.emitEvent("picked", { view_id: this.viewId, ...hit });
  }

  /** Read the rendered hit without changing business selection or emitting an event. */
  hitAt(event: MouseEvent): PickInfo | null {
    const rect = this.domElement.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    const inImage = this.pointer ? this.pointer(x, y, this.mouse) : true;
    if (!this.pointer) this.mouse.set(x/rect.width*2-1, 1-y/rect.height*2);
    this.camera.updateMatrixWorld();
    this.raycaster.setFromCamera(this.mouse, this.camera);

    const visible = (object: THREE.Object3D): boolean => {
      for (let current: THREE.Object3D | null = object; current; current = current.parent) {
        if (!current.visible) return false;
      }
      return true;
    };
    this.scene.updateMatrixWorld(true);
    this.raycaster.params.Points.threshold = this.config.point_threshold;
    this.raycaster.params.Line.threshold = this.config.line_threshold;
    const drawables = [...this.objects.values()].filter(visible);
    const point = new THREE.Vector3();
    if (!inImage) return null;
    const hit = firstVisibleHit(this.raycaster.intersectObjects(drawables, true), this.camera, this.surfaceDepth);
    if (!hit) return null;

    const modifiers = {
      ctrl: event.ctrlKey,
      shift: event.shiftKey,
      alt: event.altKey,
    };

    let obj = hit.object;

    if (obj.userData?.isWireframe && obj.parent) {
      obj = obj.parent;
    }

    while (obj && !obj.userData?.handle && obj.parent && obj.parent !== this.scene) {
      obj = obj.parent;
    }

    const handle = obj.userData?.handle ?? null;
    const isPointCloud = hit.object instanceof THREE.Points;
    const isLine = obj instanceof THREE.Line;

    let hitType: PickInfo["hit_type"] = "object";
    if (isPointCloud) hitType = "point";
    else if (isLine) hitType = "line";

    const pointWorld = intersectionWorldPosition(hit, point).toArray();
    let normalWorld: number[] = [0, 0, 1];
    let pointIndex: number | null = null;

    if (isPointCloud && hit.index !== undefined) {
      pointIndex = hit.index + (hit.object.userData.pointOffset ?? 0);
    } else if (isLine && hit.index !== undefined) {
      pointIndex = hit.index;
    } else if (hit.face) {
      // face.normal is local to the geometry, including for instanced meshes.
      let world = hit.object.matrixWorld;
      if (hit.object instanceof THREE.InstancedMesh && hit.instanceId !== undefined) {
        const instance = new THREE.Matrix4();
        hit.object.getMatrixAt(hit.instanceId, instance);
        world = instance.premultiply(world);
      }
      normalWorld = hit.face.normal
        .clone()
        .applyMatrix3(new THREE.Matrix3().getNormalMatrix(world))
        .normalize()
        .toArray();
    }

    return {
      modifiers,
      hit_type: hitType,
      handle,
      point_world: pointWorld,
      normal_world: normalWorld,
      point_index: pointIndex,
      instance_index: hit.instanceId ?? null,
      data_seq: obj.userData.dataSeq ?? 1,
    };

  }

  private highlightObject(handle: string): void {
    this.clearHighlight();
    const root = this.objects.get(handle);
    if (!root) return;
    const color = new THREE.Color(...this.config.highlight_color);
    root.traverse((child) => {
      if (!(child instanceof THREE.Mesh || child instanceof THREE.Points || child instanceof THREE.Line)) return;
      const original = child.material;
      const highlight = (material: THREE.Material): THREE.Material => {
        const copy = material.clone();
        if (copy instanceof THREE.PointsMaterial) {
          copy.size *= 1.5;
          if (!copy.vertexColors) copy.color.copy(color);
        } else if (copy instanceof THREE.LineBasicMaterial) {
          copy.linewidth *= 2;
          copy.color.lerp(color, 0.5);
        } else if (copy instanceof THREE.MeshStandardMaterial || copy instanceof THREE.MeshPhongMaterial) {
          copy.emissive.copy(color).multiplyScalar(0.3);
          copy.emissiveIntensity = 1;
        }
        return copy;
      };
      child.material = Array.isArray(original) ? original.map(highlight) : highlight(original);
      this.highlights.push({ object: child, original });
    });
    if (this.highlights.length) this.selectedHandle = handle;
  }

  private showPickPointMarker(point: number[], normal: number[], isPointCloud: boolean): void {
    this.disposePickPointMarker();

    const size = this.config.marker_size;
    const marker = new THREE.Group();

    if (isPointCloud || !normal || (normal[0] === 0 && normal[1] === 0 && normal[2] === 0)) {
      marker.add(new THREE.AxesHelper(size));
    } else {
      const zAxis = new THREE.Vector3(normal[0], normal[1], normal[2]).normalize();
      const worldX = new THREE.Vector3(1, 0, 0);
      let xAxis: THREE.Vector3;
      if (Math.abs(zAxis.dot(worldX)) > 0.9) {
        xAxis = new THREE.Vector3(0, 1, 0).cross(zAxis).normalize();
      } else {
        xAxis = worldX.clone().sub(zAxis.clone().multiplyScalar(zAxis.dot(worldX))).normalize();
      }
      const yAxis = zAxis.clone().cross(xAxis).normalize();

      marker.add(new THREE.ArrowHelper(xAxis, new THREE.Vector3(), size, 0xff0000, size * 0.2, size * 0.1));
      marker.add(new THREE.ArrowHelper(yAxis, new THREE.Vector3(), size, 0x00ff00, size * 0.2, size * 0.1));
      marker.add(new THREE.ArrowHelper(zAxis, new THREE.Vector3(), size, 0x0000ff, size * 0.2, size * 0.1));
    }

    marker.position.set(point[0], point[1], point[2]);
    this.scene.add(marker);
    this.pickPointMarker = marker;
  }

  private disposePickPointMarker(): void {
    if (!this.pickPointMarker) return;
    const marker = this.pickPointMarker;
    this.scene.remove(marker);
    marker.traverse((child) => {
      const mesh = child as THREE.Mesh;
      if (mesh.geometry) {
        mesh.geometry.dispose();
      }
      if (mesh.material) {
        this.disposeMaterial(mesh.material as THREE.Material | THREE.Material[]);
      }
    });
    this.pickPointMarker = null;
  }

  private disposeMaterial(material: THREE.Material | THREE.Material[] | null): void {
    if (!material) return;
    const materials = Array.isArray(material) ? material : [material];
    materials.forEach((mat) => {
      if (!mat) return;
      if (typeof mat.dispose === "function") {
        mat.dispose();
      }
    });
  }

  private emitEvent(name: string, data: Record<string, unknown>): void {
    if (this.onEvent) {
      this.onEvent(name, data);
    }
  }
}
