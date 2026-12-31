import * as THREE from 'three';

export function intersectionWorldPosition(
  hit: THREE.Intersection,
  out: THREE.Vector3,
): THREE.Vector3 {
  // Three.js reports the closest position on the ray for a point-cloud hit.
  // Clipping and picking need the actual vertex, including the chunk's transform.
  if (hit.object instanceof THREE.Points && hit.index !== undefined) {
    const positions = hit.object.geometry.attributes.position;
    return out.fromBufferAttribute(positions, hit.index).applyMatrix4(hit.object.matrixWorld);
  }
  return out.copy(hit.point);
}

/** A threshold hit can be off the cursor ray. Test the sight line through
 * the actual vertex/segment point, without moving the zoom anchor. */
export function firstVisibleHit(
  hits: THREE.Intersection[],
  camera: THREE.PerspectiveCamera | THREE.OrthographicCamera,
  surfaceDepth?: (ray: THREE.Ray, camera: THREE.Camera) => number,
): THREE.Intersection | undefined {
  const point = new THREE.Vector3();
  const sight = new THREE.Ray();
  for (const hit of hits) {
    let node: THREE.Object3D | null = hit.object;
    while (node && node.visible) node = node.parent;
    if (node) continue;

    intersectionWorldPosition(hit, point);
    const depth = -sight.origin.copy(point).applyMatrix4(camera.matrixWorldInverse).z;
    if (!(depth >= camera.near && depth <= camera.far)) continue;
    if (surfaceDepth) {
      if (camera instanceof THREE.OrthographicCamera) {
        sight.direction.setFromMatrixColumn(camera.matrixWorld, 2).normalize().negate();
        sight.origin.copy(point).addScaledVector(sight.direction, -depth);
      } else {
        sight.origin.setFromMatrixPosition(camera.matrixWorld);
        sight.direction.subVectors(point, sight.origin).normalize();
      }
      if (depth > surfaceDepth(sight, camera)) continue;
    }
    return hit;
  }
}
