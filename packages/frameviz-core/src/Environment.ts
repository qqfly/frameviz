import * as T from 'three';
import { facetNormals } from './FacetNormals.js';

type RGB=[number,number,number];
type Floor={z:number; size:number; color:RGB; surface:boolean; grid:boolean;
  grid_color:RGB; grid_spacing:number; fade:boolean};
export type Environment={background:RGB; lighting:string; smooth:boolean;
  finish:boolean; ground:Floor|null; projections:string[]; overrides?:{ projections?:string[] }};

const normals=new WeakMap<T.BufferGeometry,ReturnType<typeof facetNormals>>();
function appearance(o:T.Object3D, e:Environment) {
  if (!(o instanceof T.Mesh && o.userData.facetSurface)) return;
  const g=o.geometry, m=o.material;
  if (!(m instanceof T.MeshStandardMaterial)) return;
  if(e.smooth && !normals.has(g)) normals.set(g,facetNormals(g));
  const normal=e.smooth && normals.get(g);
  if(normal)g.setAttribute('normal',normal);
  if(m.flatShading===!!normal){m.flatShading=!normal;m.needsUpdate=true;}
  m.roughness=e.finish ? .49 : 1;
  m.metalness=e.finish ? .29 : 0;
}

function plane(g:Floor,bg:RGB){
  const material=new T.ShaderMaterial({
    transparent:!g.surface,depthWrite:g.surface,side:T.FrontSide,
    polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:2,
    extensions:{derivatives:true},
    uniforms:{
      base:{value:new T.Color(...g.color)},line:{value:new T.Color(...g.grid_color)},
      sky:{value:new T.Color(...bg)}, size:{value:g.size},pitch:{value:g.grid_spacing},
      grid:{value:g.grid},solid:{value:g.surface},fade:{value:g.fade},
      pads:{value:Array.from({length:4},()=>new T.Vector4(0,0,0,0))}
    },
    vertexShader:`varying vec2 xy;
    void main(){xy=position.xy;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader:`
      varying vec2 xy;
      uniform vec3 base,line,sky;
      uniform float size,pitch;
      uniform bool grid,solid,fade;
      uniform vec4 pads[4];
      float lattice(vec2 uv) {
        vec2 d=max(fwidth(uv),vec2(.000001));
        vec2 w=abs(fract(uv-.5)-.5)/d;
        vec2 visible=(1.-smoothstep(vec2(.06),vec2(.93),w))*(1.-smoothstep(vec2(.12),vec2(.48),d));
        return max(visible.x,visible.y);
      }
      void main(){
        float a=grid ? max(.48*lattice(xy/pitch),.72*lattice(xy/(5.*pitch))) : 0.;
        float edge=fade ? 1.-smoothstep(.30,.5,max(abs(xy.x),abs(xy.y))/size) : 1.;
        vec3 col=mix(base,line,a);
        for(int i=0;i<4;i++){
          vec4 p=pads[i];
          if(p.w>0.){
            float r=length((xy-p.xy)/vec2(p.z,.57*p.z));
            col=mix(col,vec3(.03,.07,.09),p.w*(1.-smoothstep(0.,1.,r)));
          }
        }
        gl_FragColor=solid ? vec4(mix(sky,col,edge),1.) : vec4(line,a*edge);
        #include <colorspace_fragment>
      }`
  });
  const mesh=new T.Mesh(new T.PlaneGeometry(g.size,g.size),material);
  mesh.position.z=g.z;
  mesh.raycast=()=>{};
  return mesh;
}

// A display layer. Never register its children as scene geometry.
export class SceneEnvironment {
  private lights=new T.Group();
  private floor?:ReturnType<typeof plane>;
  private current?:Environment;
  private bounds=new T.Box3();
  constructor(private scene:T.Scene){}
  apply(e:Environment, objects:Map<string,T.Object3D>){
    this.dispose();
    this.current=e;
    this.scene.background=new T.Color(...e.background);
    const sun=(color:number,k:number,x:number,y:number,z:number)=>{
      const l=new T.DirectionalLight(color,k);
      l.position.set(x,y,z);this.lights.add(l);
    };
    if(e.lighting==='studio'){
      sun(0xfff4e6,2.15,3,-3,5);sun(0xd7f3ff,1.7,-2,2,3);
      this.lights.add(new T.HemisphereLight(0xfaffff,0xb2bfc3,1.7));
    }else{
      this.lights.add(new T.AmbientLight(0xffffff,e.lighting==='minimal'?1.6:.94));
      sun(0xffffff,1.25,7,-2,6);
      if(e.lighting==='technical'){sun(0xffffff,.86,-5,-5,5);sun(0xffffff,.42,0,0,10);}
    }
    this.scene.add(this.lights);
    const g=e.ground;
    if(g && (g.surface||g.grid)){
      this.floor=plane(g,e.background);
      this.scene.add(this.floor);
    }
    objects.forEach(o=>this.loaded(o));
  }
  // The opaque surface is front-sided. Fade mixes RGB with the sky, not alpha.
  // Compare camera-space depths so clipping and orthographic rays also work.
  readonly surfaceDepth = (ray:T.Ray, camera:T.Camera):number => {
    const ground=this.current?.ground;
    if (!ground?.surface || ray.direction.z>=0) return Infinity;
    const t=(ground.z-ray.origin.z)/ray.direction.z;
    if (t<0) return Infinity;
    const hit=ray.at(t,new T.Vector3());
    if (Math.max(Math.abs(hit.x),Math.abs(hit.y))>ground.size/2) return Infinity;
    const depth=-hit.applyMatrix4(camera.matrixWorldInverse).z;
    const {near,far}=camera as T.PerspectiveCamera|T.OrthographicCamera;
    if (depth<near || depth>far) return Infinity;
    // Leave coincident geometry selectable (the surface uses polygon offset).
    return depth+Math.max(1e-9,depth*1e-7);
  };

  forgetProjections(removed?:readonly string[]){
    const e=this.current;
    if (!e?.projections.length) return;
    const kept=removed ? e.projections.filter(h=>!removed.includes(h)) : [];
    if (kept.length===e.projections.length) return;
    this.current={...e,projections:kept,overrides:{...e.overrides,projections:kept}};
    const pads:T.Vector4[]|undefined=this.floor?.material.uniforms.pads.value;
    pads?.forEach(p=>p.w=0);
  }

  loaded(o:T.Object3D){if(this.current)appearance(o,this.current);}
  update(objects:Map<string,T.Object3D>){
    const e=this.current;
    if(!this.floor || !e?.ground?.surface || !e.projections.length)return;
    const pads:T.Vector4[]=this.floor.material.uniforms.pads.value;
    e.projections.forEach((id,i)=>{
      const pad=pads[i];pad.w=0;
      const obj=objects.get(id);
      if(!obj)return;
      for(let p:T.Object3D|null=obj;p;p=p.parent)if(!p.visible)return;
      obj.updateWorldMatrix(true,true);
      const box=this.bounds.makeEmpty();
      let alpha=1;
      obj.traverseVisible(m=>{
        if(!(m instanceof T.Mesh))return;
        for(const mat of [m.material].flat())alpha=Math.min(alpha,mat.visible?mat.opacity:0);
        if(!m.geometry.boundingBox)m.geometry.computeBoundingBox();
        box.union(m.geometry.boundingBox.clone().applyMatrix4(m.matrixWorld));
      });
      if(box.isEmpty() || alpha<=0)return;
      const {min,max}=box;
      const radius=Math.max(.001,.87*Math.max(max.x-min.x,max.y-min.y));
      pad.set((max.x+min.x)/2,(max.y+min.y)/2,radius,
        .55*alpha*Math.max(0,1-Math.abs(min.z-e.ground!.z)/radius));
    });
  }
  dispose(){
    this.current=undefined;
    this.lights.removeFromParent();this.lights.clear();
    if(this.floor){
      this.floor.removeFromParent();this.floor.geometry.dispose();this.floor.material.dispose();
      this.floor=undefined;
    }
  }
}
