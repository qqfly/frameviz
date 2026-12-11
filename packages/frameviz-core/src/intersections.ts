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
