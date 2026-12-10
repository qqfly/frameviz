import * as THREE from 'three';

export type RenderCamera = THREE.PerspectiveCamera | THREE.OrthographicCamera;
type Distortion = [number, number, number, number, number];
type Pinhole = {
  type: 'pinhole';
  fx: number;
  fy: number;
  cx: number;
  cy: number;
  image_size: [number, number];
  distortion?: Distortion | null;
};
export type Projection = Pinhole | { type: 'perspective'; fov: number } |
  { type: 'orthographic'; ortho_height: number };

export type PointerProjection = (x: number, y: number, out: THREE.Vector2) => boolean;

function distort(x: number, y: number, [k1, k2, p1, p2, k3]: Distortion): [number, number] {
  const r2 = x*x + y*y;
  const radial = 1 + r2*(k1 + r2*(k2 + r2*k3));
  return [x*radial + 2*p1*x*y + p2*(r2 + 2*x*x), y*radial + p1*(r2 + 2*y*y) + 2*p2*x*y];
}

function idealCoordinate(xd: number, yd: number, coefficients: Distortion): [number, number] {
  let x = xd;
  let y = yd;
  for (let i = 0; i < 40; i++) {
    const [dx, dy] = distort(x, y, coefficients);
    x += xd-dx;
    y += yd-dy;
    if (Math.abs(xd-dx) + Math.abs(yd-dy) < 1e-8) break;
  }
  return [x, y];
}

export class CameraProjection {
  value: Projection = { type: 'perspective', fov: 30 };
  readonly viewport = { x: 0, y: 0, width: 1, height: 1 };
  private range = 0;

  get distortion(): Distortion | undefined {
    const coefficients = this.value.type === 'pinhole' && this.value.distortion;
    return coefficients && coefficients.some(coefficient => coefficient !== 0) ? coefficients : undefined;
  }

  configure(camera: RenderCamera, width: number, height: number): void {
    const v = this.viewport;
    Object.assign(v, { x: 0, y: 0, width, height });
    const p = this.value;
    if (camera instanceof THREE.OrthographicCamera && p.type === 'orthographic') {
      const halfHeight = p.ortho_height / 2;
      const halfWidth = halfHeight * width / height;
      Object.assign(camera, { left: -halfWidth, right: halfWidth, top: halfHeight, bottom: -halfHeight });
      camera.updateProjectionMatrix();
    } else if (camera instanceof THREE.PerspectiveCamera && p.type === 'perspective') {
      camera.aspect = width / height;
      camera.fov = p.fov;
      camera.updateProjectionMatrix();
    } else if (p.type === 'pinhole') {
      const [w, h] = p.image_size;
      const scale = Math.min(width / w, height / h);
      Object.assign(v, { width: w * scale, height: h * scale,
        x: (width - w * scale) / 2, y: (height - h * scale) / 2 });
      const minX = (-0.5 - p.cx) / p.fx;
      const maxX = (w - 0.5 - p.cx) / p.fx;
      const minY = (-0.5 - p.cy) / p.fy;
      const maxY = (h - 0.5 - p.cy) / p.fy;
      const near = camera.near;
      this.range = 1.5 * Math.hypot(Math.max(Math.abs(minX), Math.abs(maxX)), Math.max(Math.abs(minY), Math.abs(maxY)));
      if (this.distortion) {
        const r = this.range * near;
        camera.projectionMatrix.makePerspective(-r, r, r, -r, near, camera.far);
      } else {
        camera.projectionMatrix.makePerspective(minX * near, maxX * near, -minY * near, -maxY * near, near, camera.far);
      }
      camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
    }
  }

  // Coordinates in CSS pixels relative to the canvas, with y increasing down.
  pointer(x: number, y: number, out: THREE.Vector2): boolean {
    const v = this.viewport;
    const u = (x - v.x) / v.width;
    const t = (y - v.y) / v.height;
    if (u < 0 || u >= 1 || t < 0 || t >= 1) return false;
    const p = this.value;
    const distortion = this.distortion;
    if (p.type === 'pinhole' && distortion) {
      const [ix, iy] = idealCoordinate((u*p.image_size[0]-0.5-p.cx)/p.fx,
        (t*p.image_size[1]-0.5-p.cy)/p.fy, distortion);
      out.set(ix/this.range, -iy/this.range);
    } else {
      out.set(u*2-1, 1-t*2);
    }
    return true;
  }

  warpedLabel(canvasPoint: THREE.Vector3): [number, number] | undefined {
    const p = this.value;
    const coefficients = this.distortion;
    if (p.type !== 'pinhole' || !coefficients || canvasPoint.z >= 0) return undefined;
    const depth = -canvasPoint.z;
    const [x, y] = distort(canvasPoint.x/depth, -canvasPoint.y/depth, coefficients);
    return [(x*p.fx+p.cx+0.5)*this.viewport.width/p.image_size[0],
      (y*p.fy+p.cy+0.5)*this.viewport.height/p.image_size[1]];
  }

  renderWarp(renderer: THREE.WebGLRenderer, scene: THREE.Scene, camera: RenderCamera,
             output: LensPass): void {
    const p = this.value as Pinhole;
    output.render(renderer, scene, camera, p, this.distortion!, this.range, this.viewport.height/p.image_size[1]);
  }
}

// The camera renders an enlarged ideal image into an offscreen texture. The
// shader and pointer handling invert the same OpenCV mapping on the same domain.
export class LensPass {
  private target = new THREE.WebGLRenderTarget(1, 1);
  private scene = new THREE.Scene();
  private camera = new THREE.OrthographicCamera(-1,1,1,-1,0,1);
  private quad = new THREE.Mesh(new THREE.PlaneGeometry(2,2), new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false, toneMapped: false,
    uniforms: {
      picture: { value: this.target.texture }, bounds: { value: new THREE.Vector4() },
      coefficients: { value: new THREE.Vector4() }, k3: { value: 0 }, radius: { value: 1 },
    },
    vertexShader: `varying vec2 uvOut;
      void main() { uvOut = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,
    fragmentShader: `
      uniform sampler2D picture;
      uniform vec4 bounds, coefficients;
      uniform float k3, radius;
      varying vec2 uvOut;
      vec2 distort(vec2 p) {
        float r2 = dot(p, p);
        float radial = 1.0 + r2*(coefficients.x + r2*(coefficients.y + r2*k3));
        float xy = p.x*p.y;
        return p*radial + vec2(
          2.0*coefficients.z*xy + coefficients.w*(r2+2.0*p.x*p.x),
          coefficients.z*(r2+2.0*p.y*p.y) + 2.0*coefficients.w*xy);
      }
      void main() {
        vec2 observed = bounds.xy + bounds.zw*vec2(uvOut.x, 1.0-uvOut.y);
        vec2 ideal = observed;
        for (int i = 0; i < 40; ++i) {
          vec2 delta = observed-distort(ideal);
          ideal += delta;
          if (abs(delta.x)+abs(delta.y) < 1e-8) break;
        }
        gl_FragColor = texture2D(picture, vec2(ideal.x, -ideal.y)/(2.0*radius)+0.5);
        #include <colorspace_fragment>
      }`,
  }));

  constructor() {
    this.quad.frustumCulled = false;
    this.scene.add(this.quad);
  }

  render(renderer: THREE.WebGLRenderer, scene: THREE.Scene, camera: RenderCamera,
         p: Pinhole, distortion: Distortion, radius: number, scale: number): void {
    const max = renderer.capabilities.maxTextureSize;
    const dpr = renderer.getPixelRatio();
    const size = (focal: number) => Math.max(1, Math.min(max, Math.ceil(2*radius*focal*scale*dpr)));
    this.target.setSize(size(p.fx), size(p.fy));
    const uniforms = this.quad.material.uniforms;
    uniforms.bounds.value.set((-0.5-p.cx)/p.fx, (-0.5-p.cy)/p.fy, p.image_size[0]/p.fx, p.image_size[1]/p.fy);
    uniforms.coefficients.value.set(...distortion.slice(0,4) as [number,number,number,number]);
    uniforms.k3.value = distortion[4];
    uniforms.radius.value = radius;
    renderer.setRenderTarget(this.target);
    renderer.render(scene, camera);
    renderer.setRenderTarget(null);
    renderer.render(this.scene, this.camera);
  }

  dispose(): void {
    this.target.dispose();
    this.quad.geometry.dispose();
    this.quad.material.dispose();
  }
}
