import * as THREE from "three";
import { ColladaLoader } from "three/examples/jsm/loaders/ColladaLoader.js";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";

export interface MeshLoadOptions {
  managed?: Record<string, string>;
  color?: [number, number, number];
}

export class MeshLoader {
  // Invalid URLs must reject through the same path as asynchronous load errors.
  async load(url: string, options: MeshLoadOptions = {}): Promise<THREE.Object3D> {
    const ext = new URL(url, document.baseURI).pathname.split(".").pop()?.toLowerCase();
    if (ext !== "dae" && ext !== "stl") {
      return Promise.reject(new Error(`Unsupported mesh format: ${ext}`));
    }
    const manager = new THREE.LoadingManager();
    // Resolve inside this immutable object only. Never fall back to a network path.
    const blobs = new Map<string, string>();
    const files = options.managed;
    if (files) manager.setURLModifier(path => {
      const key = path.replace(/^\.\//, "");
      if (!Object.prototype.hasOwnProperty.call(files, key)) throw new Error("Unknown model dependency");
      if (!blobs.has(key)) {
        const bytes = Uint8Array.from(atob(files[key]), c => c.charCodeAt(0));
        const type = /\.jpe?g$/.test(key) ? "image/jpeg" : key.endsWith(".png") ? "image/png"
          : key.endsWith(".webp") ? "image/webp" : "application/octet-stream";
        blobs.set(key, URL.createObjectURL(new Blob([bytes], { type })));
      }
      return blobs.get(key)!;
    });
    const resources = new Promise<void>((resolve, reject) => {
      manager.onLoad = resolve;
      manager.onError = () => reject(new Error("A model resource failed to load"));
    });
    // FileLoader shares in-flight downloads by URL. Only the first caller's
    // manager sees that download. Count each handle's own parse so even a
    // coalesced request completes, after any textures registered during parsing.
    const parse = "frameviz:parse";
    manager.itemStart(parse);
    const model = ext === "dae" ? this.loadCollada(url, options, manager)
                               : this.loadStl(url, options, manager);
    try {
      const [object] = await Promise.all([model.finally(() => manager.itemEnd(parse)), resources]);
      return object;
    } finally {
      blobs.forEach(value => URL.revokeObjectURL(value));
    }
  }

  private loadCollada(url: string, options: MeshLoadOptions,
                      manager: THREE.LoadingManager): Promise<THREE.Object3D> {
    return new Promise((resolve, reject) => {
      new ColladaLoader(manager).load(
        url,
        (collada) => {
          const model = collada.scene;
          const override = options.color;
          model.traverse((child) => {
            const mesh = child as THREE.Mesh;
            if (!mesh.isMesh || !mesh.material) {
              return;
            }
            const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
            const converted = materials.map((mat) => {
              if (
                (mat as THREE.Material & { isMeshBasicMaterial?: boolean }).isMeshBasicMaterial ||
                (mat as THREE.Material & { isMeshPhongMaterial?: boolean }).isMeshPhongMaterial ||
                (mat as THREE.Material & { isMeshLambertMaterial?: boolean }).isMeshLambertMaterial
              ) {
                return new THREE.MeshStandardMaterial({
                  color: (mat as THREE.MeshStandardMaterial).color ?? new THREE.Color(0.7, 0.7, 0.7),
                  map: (mat as THREE.MeshStandardMaterial).map ?? null,
                  side: (mat as THREE.MeshStandardMaterial).side ?? THREE.FrontSide,
                  transparent: (mat as THREE.MeshStandardMaterial).transparent ?? false,
                  opacity: (mat as THREE.MeshStandardMaterial).opacity ?? 1.0,
                  roughness: 0.7,
                  metalness: 0.2,
                });
              }
              return mat;
            });
            if (override) {
              const color = new THREE.Color(override[0], override[1], override[2]);
              converted.forEach((mat) => {
                if ((mat as THREE.MeshStandardMaterial).color) {
                  (mat as THREE.MeshStandardMaterial).color = color;
                }
              });
            }
            mesh.material = Array.isArray(mesh.material) ? converted : converted[0];
          });
          // The synthetic COLLADA scene root carries the file's unit and,
          // for Z_UP, Three.js's conversion to Y-up. Keep FrameViz's existing
          // file axes and all authored node transforms. The outer group owns
          // the public pose and geometry scale, separate from asset units.
          model.quaternion.identity();
          const drawable = new THREE.Group();
          drawable.add(model);
          resolve(drawable);
        },
        undefined,
        (err) => reject(err ?? new Error(`Failed to load DAE: ${url}`))
      );
    });
  }

  private loadStl(url: string, options: MeshLoadOptions,
                  manager: THREE.LoadingManager): Promise<THREE.Object3D> {
    return new Promise((resolve, reject) => {
      new STLLoader(manager).load(
        url,
        (geometry) => {
          const c = options.color ?? [0.7, 0.7, 0.7];
          const material = new THREE.MeshStandardMaterial({
            color: new THREE.Color(c[0], c[1], c[2]),
            flatShading: true,
          });
          const obj = new THREE.Mesh(geometry, material);
          obj.userData.facetSurface = true;
          resolve(obj);
        },
        undefined,
        (err) => reject(err ?? new Error(`Failed to load STL: ${url}`))
      );
    });
  }
}
