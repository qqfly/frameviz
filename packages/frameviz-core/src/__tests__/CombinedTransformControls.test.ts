import { Group, Object3D, PerspectiveCamera, Scene, Vector3 } from 'three';
import { describe, expect, it, vi } from 'vitest';
import { CombinedTransformControls, GIZMO_MASK } from '../controls/CombinedTransformControls.js';

function dragHandle(near: number, far: number, angle: number, x: number) {
  const canvas = document.createElement('canvas');
  vi.spyOn(canvas, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 0, 640, 480));
  const capture = vi.fn();
  canvas.setPointerCapture = capture;
  canvas.releasePointerCapture = vi.fn();

  const camera = new PerspectiveCamera(60, 640 / 480, near, far);
  camera.updateMatrixWorld();
  const scene = new Scene();
  const parent = new Group();
  parent.position.z = -1;
  parent.rotation.y = angle;
  const object = new Object3D();
  parent.add(object);
  scene.add(parent);

  const controls = new CombinedTransformControls(camera, canvas);
  controls.size = 0.18;
  controls.setMask(GIZMO_MASK.TR_X);
  controls.attach(object);
  scene.add(controls);
  scene.updateMatrixWorld(true);

  const ndc = parent.localToWorld(new Vector3(x, 0, 0)).project(camera);
  const clientX = (1 + ndc.x) * 320;
  const clientY = (1 - ndc.y) * 240;
  const pointer = (type: string, x: number, button: number) => {
    const event = new MouseEvent(type, { clientX: x, clientY, button });
    Object.defineProperty(event, 'pointerId', { value: 1 });
    canvas.dispatchEvent(event);
  };
  pointer('pointerdown', clientX, 0);
  pointer('pointermove', clientX + 28, -1);
  pointer('pointerup', clientX + 28, 0);
  controls.dispose();
  return { captured: capture.mock.calls.length === 1, x: object.position.x };
}

describe('Gizmo picking', () => {
  it('uses the rotated handle after the first rendered frame', () => {
    const drag = dragHandle(0.1, 4, -0.17, 0.7 * 0.18);
    expect(drag.captured).toBe(true);
    expect(drag.x).toBeGreaterThan(0.01);
  });

  it('drags a visible shaft even when both proxy surfaces are outside the clipping interval', () => {
    const drag = dragHandle(0.98, 1.02, 0, 0.62 * 0.18);
    expect(drag.captured).toBe(true);
    expect(drag.x).toBeGreaterThan(0.01);
  });

  it('only picks the visible side of a bilateral handle', () => {
    expect(dragHandle(0.997, 4, -0.17, 0.7 * 0.18)).toEqual({ captured: false, x: 0 });
    const drag = dragHandle(0.997, 4, -0.17, -0.62 * 0.18);
    expect(drag.captured).toBe(true);
    expect(drag.x).toBeGreaterThan(0.01);
  });
});
