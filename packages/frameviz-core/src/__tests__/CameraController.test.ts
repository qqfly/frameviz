import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import * as THREE from 'three';
import { CameraController, VIEW_PRESETS } from '../CameraController';
import { firstVisibleHit } from "../intersections";
import { SceneEnvironment } from "../Environment";

// Mock OrbitControls
vi.mock('three/examples/jsm/controls/OrbitControls.js', () => {
  return {
    OrbitControls: vi.fn().mockImplementation((camera, domElement) => ({
      target: new THREE.Vector3(0, 0, 0),
      enableDamping: false,  // P1-1: Changed to false for precise control
      enableZoom: false,     // P1-1: Custom zoom handler
      enableRotate: true,
      enablePan: true,
      update: vi.fn(),
      dispose: vi.fn(),
    })),
  };
});

describe('CameraController', () => {
  let camera: THREE.PerspectiveCamera;
  let domElement: HTMLElement;
  let controller: CameraController;

  beforeEach(() => {
    camera = new THREE.PerspectiveCamera(60, 1, 0.1, 1000);
    camera.position.set(5, 5, 5);
    camera.up.set(0, 0, 1);

    domElement = document.createElement('div');
    domElement.style.width = '800px';
    domElement.style.height = '600px';
    document.body.appendChild(domElement);

    controller = new CameraController({ camera, domElement });
  });

  afterEach(() => {
    controller.dispose();
    document.body.removeChild(domElement);
  });

  it('includes instance transforms and parent transforms in finite bounds', () => {
    const mesh = new THREE.InstancedMesh(new THREE.BoxGeometry(2,2,2),new THREE.MeshBasicMaterial(),2);
    mesh.setMatrixAt(0,new THREE.Matrix4().makeTranslation(1000,0,0));
    mesh.setMatrixAt(1,new THREE.Matrix4().makeTranslation(-1000,0,0));
    const group=new THREE.Group();group.position.set(10,20,30);group.add(mesh);
    const bounds=(controller as any).computeFiniteBounds([group]);
    expect(bounds.min.toArray()).toEqual([-991,19,29]);
    expect(bounds.max.toArray()).toEqual([1011,21,31]);
  });

  describe('fit while animation frames are suspended', () => {
    beforeEach(() => {
      vi.useFakeTimers();
      vi.stubGlobal('requestAnimationFrame', vi.fn(() => 123));
      vi.stubGlobal('cancelAnimationFrame', vi.fn());
    });

    afterEach(() => {
      vi.unstubAllGlobals();
      vi.useRealTimers();
    });

    function fitBox() {
      const box = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2), new THREE.MeshBasicMaterial());
      box.position.set(5, 2, 1);
      controller.fitToObjects([box]);
      box.geometry.dispose();
      box.material.dispose();
    }

    it('finishes a fit even if the next frame never arrives', () => {
      fitBox();
      expect(controller.controls.target.toArray()).toEqual([0, 0, 0]);
      vi.advanceTimersByTime(500);
      expect(controller.controls.target.toArray()).toEqual([5, 2, 1]);
      expect(cancelAnimationFrame).toHaveBeenCalledWith(123);
    });

    it('does not overwrite an explicit pose or resume on disposal', () => {
      fitBox();
      controller.setPose([0, 2, 4], [0, 1, 0]);
      vi.advanceTimersByTime(500);
      expect(controller.controls.target.toArray()).toEqual([0, 1, 0]);
      fitBox();
      controller.dispose();
      vi.advanceTimersByTime(500);
      expect(controller.controls.target.toArray()).toEqual([0, 1, 0]);
    });
  });

  describe('initialization', () => {
    it('should create OrbitControls', () => {
      expect(controller.controls).toBeDefined();
      expect(controller.controls.target).toBeInstanceOf(THREE.Vector3);
    });

    it('should set enableDamping to false for precise control', () => {
      expect(controller.controls.enableDamping).toBe(false);  // P1-1: Changed default
    });
  });

  describe('VIEW_PRESETS', () => {
    it('should have all required view presets', () => {
      expect(VIEW_PRESETS.home).toBeDefined();
      expect(VIEW_PRESETS.front).toBeDefined();
      expect(VIEW_PRESETS.back).toBeDefined();
      expect(VIEW_PRESETS.left).toBeDefined();
      expect(VIEW_PRESETS.right).toBeDefined();
      expect(VIEW_PRESETS.top).toBeDefined();
      expect(VIEW_PRESETS.bottom).toBeDefined();
    });

    it('should have correct home view preset', () => {
      expect(VIEW_PRESETS.home.pos).toEqual([1, 1, 1]);
      expect(VIEW_PRESETS.home.target).toEqual([0, 0, 0]);
    });

    it('should have correct front view preset', () => {
      expect(VIEW_PRESETS.front.pos).toEqual([1, 0, 0]);
    });

    it('should have correct top view preset', () => {
      expect(VIEW_PRESETS.top.pos).toEqual([0, 0, 1]);
    });
  });

  describe('setView', () => {
    it('should set camera to front view', async () => {
      controller.setView('front');

      // Wait for animation to complete
      await new Promise(resolve => setTimeout(resolve, 350));
      // Camera should be on +X axis looking at origin
      expect(camera.position.x).toBeGreaterThan(0);
      expect(camera.position.y).toBeCloseTo(0, 0);
      expect(camera.position.z).toBeCloseTo(0, 0);
    });

    it('should set camera to top view', async () => {
      controller.setView('top');

      await new Promise(resolve => setTimeout(resolve, 350));
      // Camera should be on +Z axis looking at origin
      expect(camera.position.z).toBeGreaterThan(0);
      expect(camera.position.x).toBeCloseTo(0, 0);
      expect(camera.position.y).toBeCloseTo(0, 0);
    });

    it('should handle invalid view name gracefully', () => {
      const originalPos = camera.position.clone();
      controller.setView('invalid' as any);

      // Position should not change for invalid view
      expect(camera.position.equals(originalPos)).toBe(true);
    });

    it('should fit all objects when fitAll is true', async () => {
      const objects = new Map<string, THREE.Object3D>();
      const mesh = new THREE.Mesh(
        new THREE.BoxGeometry(10, 10, 10),
        new THREE.MeshBasicMaterial()
      );
      mesh.position.set(0, 0, 0);
      objects.set('test', mesh);

      controller.setView('front', true, objects);

      await new Promise(resolve => setTimeout(resolve, 350));
      // Camera should be farther away to fit the large box
      const distance = camera.position.length();
      expect(distance).toBeGreaterThan(10);
    });

    it('should ignore NaN positions when fitting', async () => {
      const objects = new Map<string, THREE.Object3D>();
      const geometry = new THREE.BufferGeometry();
      const positions = new Float32Array([Number.NaN, Number.NaN, Number.NaN, 1, 1, 1]);
      geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
      const points = new THREE.Points(geometry, new THREE.PointsMaterial());
      objects.set('points', points);

      controller.setView('home', true, objects);

      await new Promise(resolve => setTimeout(resolve, 350));
      expect(Number.isFinite(camera.position.x)).toBe(true);
      expect(Number.isFinite(camera.position.y)).toBe(true);
      expect(Number.isFinite(camera.position.z)).toBe(true);
    });
  });

  describe('resetView', () => {
    it('should reset to home view', async () => {
      // First move camera somewhere else
      camera.position.set(1, 0, 0);

      controller.resetView();

      await new Promise(resolve => setTimeout(resolve, 350));
      // Should be back to isometric view (equal components)
      expect(camera.position.x).toBeGreaterThan(0);
      expect(camera.position.y).toBeGreaterThan(0);
      expect(camera.position.z).toBeGreaterThan(0);
    });
  });

  describe('zoom behavior', () => {
    it('should be disabled by default for performance', () => {
      expect(controller.isZoomToCursorEnabled()).toBe(false);  // P1-1: Changed default
    });

    it('should allow disabling zoom-to-cursor', () => {
      controller.setZoomToCursor(false);
      expect(controller.isZoomToCursorEnabled()).toBe(false);
    });

    it('should allow enabling zoom-to-cursor', () => {
      controller.setZoomToCursor(false);
      controller.setZoomToCursor(true);
      expect(controller.isZoomToCursorEnabled()).toBe(true);
    });
  });

  describe('handleZoom', () => {
    it('should zoom in on negative deltaY', () => {
      controller.setMousePreset('trackpad');
      const originalDistance = camera.position.length();
      const event = new WheelEvent('wheel', { deltaY: -100 });

      controller.handleZoom(event);

      const newDistance = camera.position.length();
      expect(newDistance).toBeLessThan(originalDistance);
    });

    it('should zoom out on positive deltaY', () => {
      controller.setMousePreset('trackpad');
      const originalDistance = camera.position.length();
      const event = new WheelEvent('wheel', { deltaY: 100 });

      controller.handleZoom(event);

      const newDistance = camera.position.length();
      expect(newDistance).toBeGreaterThan(originalDistance);
    });

    it('should invert wheel zoom in cad preset', () => {
      controller.setMousePreset('cad');
      const originalDistance = camera.position.length();
      const event = new WheelEvent('wheel', { deltaY: -100 });

      controller.handleZoom(event);

      const newDistance = camera.position.length();
      expect(newDistance).toBeGreaterThan(originalDistance);
    });

    it('uses a distance-scaled step when zooming in near the target', () => {
      controller.setMousePreset('trackpad');
      camera.position.set(0.09, 0, 0);
      camera.lookAt(0, 0, 0);
      controller.controls.target.set(0, 0, 0);
      const originalPosition = camera.position.clone();
      const originalTarget = controller.controls.target.clone();

      controller.handleZoom(new WheelEvent('wheel', { deltaY: -100 }));

      expect(camera.position.distanceTo(originalPosition)).toBeLessThan(0.05);
      expect(controller.controls.target.distanceTo(originalTarget)).toBeLessThan(0.05);
    });

    it('uses a distance-scaled step when zooming out near the target', () => {
      controller.setMousePreset('trackpad');
      camera.position.set(0.09, 0, 0);
      camera.lookAt(0, 0, 0);
      controller.controls.target.set(0, 0, 0);
      const originalPosition = camera.position.clone();

      controller.handleZoom(new WheelEvent('wheel', { deltaY: 100 }));

      expect(camera.position.distanceTo(originalPosition)).toBeLessThan(0.05);
    });
  });

  describe('zoom-to-cursor point cloud clipping', () => {
    function zoom(points: number[]): number {
      camera.position.set(0, 0, 0);
      camera.up.set(0, 1, 0);
      camera.lookAt(0, 0, -10);
      camera.fov = 90;
      camera.near = 1;
      camera.far = 20;
      camera.updateProjectionMatrix();
      camera.updateMatrixWorld(true);
      controller.controls.target.set(0, 0, -10);
      controller.setMousePreset('trackpad');
      controller.setZoomToCursor(true);
      vi.spyOn(domElement, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 0, 640, 640));

      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute('position', new THREE.Float32BufferAttribute(points, 3));
      const material = new THREE.PointsMaterial();
      const cloud = new THREE.Points(geometry, material);
      const frame = new THREE.Group();
      frame.position.z = -1;
      frame.add(cloud);
      frame.updateMatrixWorld(true);
      const objects = new Map<string, THREE.Object3D>();
      if (points.length) objects.set('chunked-cloud', frame);

      controller.handleZoom(new WheelEvent('wheel', { clientX: 480, clientY: 320, deltaY: 100 }), objects);
      geometry.dispose();
      material.dispose();
      return camera.position.z;
    }

    // At this cursor, Three.js can report a point on the ray on the opposite
    // side of a clip plane from the actual vertex. Coordinates are frame-local.
    it.each([
      { plane: 'near', vertex: [0.508, 0, 0.001] },
      { plane: 'far', vertex: [9.99, 0, -19.001] },
    ])('ignores a vertex outside the $plane plane', ({ vertex }) => {
      const emptyScene = zoom([]);
      expect(emptyScene).toBeCloseTo(1, 6);
      expect(zoom(vertex)).toBeCloseTo(emptyScene, 6);
    });

    it.each([
      { plane: 'near', vertex: [0.492, 0, -0.001], movement: 0.09976 },
      { plane: 'far', vertex: [10.01, 0, -18.999], movement: 2.00032 },
    ])('uses a visible vertex just inside the $plane plane', ({ vertex, movement }) => {
      expect(zoom(vertex)).toBeCloseTo(movement, 5);
    });

    it('can still anchor on a farther visible vertex in the same cloud', () => {
      const visible = [1, 0, -1];
      expect(zoom([0.508, 0, 0.001, ...visible])).toBeCloseTo(zoom(visible), 6);
    });
  });

  describe('fitToObjects', () => {
    it('should fit camera to single object', async () => {
      const mesh = new THREE.Mesh(
        new THREE.BoxGeometry(10, 10, 10),
        new THREE.MeshBasicMaterial()
      );
      mesh.position.set(0, 0, 0);

      controller.fitToObjects([mesh]);

      await new Promise(resolve => setTimeout(resolve, 350));
      // Camera should be positioned to see the box
      const distance = camera.position.length();
      expect(distance).toBeGreaterThan(10);

      // Target should be at box center
      expect(controller.controls.target.x).toBeCloseTo(0, 0);
      expect(controller.controls.target.y).toBeCloseTo(0, 0);
      expect(controller.controls.target.z).toBeCloseTo(0, 0);
    });

    it('should fit camera to multiple objects', async () => {
      const mesh1 = new THREE.Mesh(
        new THREE.BoxGeometry(1, 1, 1),
        new THREE.MeshBasicMaterial()
      );
      mesh1.position.set(-5, 0, 0);

      const mesh2 = new THREE.Mesh(
        new THREE.BoxGeometry(1, 1, 1),
        new THREE.MeshBasicMaterial()
      );
      mesh2.position.set(5, 0, 0);

      controller.fitToObjects([mesh1, mesh2]);

      await new Promise(resolve => setTimeout(resolve, 350));
      // Camera should be positioned to see both boxes
      const distance = camera.position.length();
      expect(distance).toBeGreaterThan(10);
    });

    it('should handle empty object list', () => {
      const originalPos = camera.position.clone();
      controller.fitToObjects([]);

      // Position should not change
      expect(camera.position.equals(originalPos)).toBe(true);
    });
  });

  describe('update', () => {
    it('should call controls.update', () => {
      const updateSpy = vi.spyOn(controller.controls, 'update');
      controller.update();
      expect(updateSpy).toHaveBeenCalled();
    });
  });

  describe('disposal', () => {
    it('should dispose controls', () => {
      const disposeSpy = vi.spyOn(controller.controls, 'dispose');
      controller.dispose();
      expect(disposeSpy).toHaveBeenCalled();
    });

    it('should remove wheel event listener', () => {
      const removeListenerSpy = vi.spyOn(domElement, 'removeEventListener');
      controller.dispose();
      expect(removeListenerSpy).toHaveBeenCalledWith('wheel', expect.any(Function));
    });
  });
});


describe.each(['perspective', 'orthographic'])('ground visibility, %s', mode => {
  const camera = mode === 'perspective' ? new THREE.PerspectiveCamera() : new THREE.OrthographicCamera();
  const layer = new SceneEnvironment(new THREE.Scene());
  layer.apply({background:[1,1,1], lighting:'studio', finish:false, smooth:false, projections:[],
    ground:{surface:true, grid:false, size:10, z:0, color:[1,1,1], grid_color:[0,0,0], grid_spacing:1, fade:false}},
    new Map());
  const line = new THREE.Line();
  const hit = (x:number,y:number,z:number) => ({object:line, point:new THREE.Vector3(x,y,z), distance:1});
  beforeEach(() => {
    camera.near=.01; camera.far=10;
    camera.position.set(0,-2,2); camera.lookAt(0,0,0); camera.updateMatrixWorld();
  });
  it('skips the hidden segment and keeps the next visible candidate', () => {
    const first = hit(0,-.007,-.005), next = hit(0,.007,.005);
    expect(firstVisibleHit([first,next],camera,layer.surfaceDepth)).toBe(next);
  });
  it('uses the transformed vertex even if the ray point is above ground', () => {
    const object = new THREE.Points(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0,-.007,0)]));
    object.position.z=-.005; object.updateMatrixWorld();
    const point = {...hit(0,0,.001), object, index:0};
    expect(firstVisibleHit([point],camera,layer.surfaceDepth)).toBeUndefined();
  });
  it('keeps a clipped floor from hiding a visible point', () => {
    camera.near=2.83;
    const point=hit(0,.004,-.004);
    expect(firstVisibleHit([point],camera,layer.surfaceDepth)).toBe(point);
    camera.near=2.84;
    expect(firstVisibleHit([point],camera,layer.surfaceDepth)).toBeUndefined();
  });
  it('respects the finite edge even for grazing views', () => {
    camera.position.set(5,-2,.0001); camera.lookAt(5,0,0); camera.updateMatrixWorld();
    const outer=hit(5.003,.02,-.000001);
    expect(firstVisibleHit([hit(4.997,.02,-.000001),outer],camera,layer.surfaceDepth)).toBe(outer);
  });
});
