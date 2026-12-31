import * as T from 'three';
import type { SceneManager } from './SceneManager.js';

type Part = T.Mesh | T.Line | T.Points;
// Screen-space graphics never enter the scene, picking, capture or SDK counts.
export class Selection {
  private edges = new WeakMap<T.BufferGeometry,T.BufferAttribute>();
  private previous = '';
  constructor(private layer: HTMLCanvasElement, private scene: SceneManager) {}
  clear() { this.previous = ''; this.layer.hidden = true; }
  draw(obj: T.Object3D, group: boolean, index?: number, point?: T.Vector3) {
    const { camera, projection } = this.scene;
    const v = projection.viewport;
    const layer = this.layer, g = layer.getContext('2d')!;
    const parts: Part[] = [];
    obj.updateWorldMatrix(true,true);
    obj.traverseVisible(p=>{
      if ((p as T.Mesh).geometry?.attributes.position && !p.userData.isWireframe) parts.push(p as Part);
    });
    const key = [obj.uuid,obj.userData.dataSeq,index,point?.toArray(),v.x,v.y,v.width,v.height,
      camera.matrixWorldInverse.elements,camera.projectionMatrix.elements,
      ...parts.map(p=>[p.geometry.uuid,p.matrixWorld.elements])].join('|');
    if (key===this.previous) return;
    this.previous = key;
    const dpi = Math.min(window.devicePixelRatio || 1,2);
    if (layer.width!==Math.round(v.width*dpi)) layer.width=Math.round(v.width*dpi);
    if (layer.height!==Math.round(v.height*dpi)) layer.height=Math.round(v.height*dpi);
    Object.assign(layer.style,{width:v.width+'px',height:v.height+'px',left:v.x+'px',top:v.y+'px'});
    g.setTransform(dpi,0,0,dpi,0,0);
    g.clearRect(0,0,v.width,v.height);
    const project = (p:T.Vector3) => {
      p.applyMatrix4(camera.matrixWorldInverse);
      const warped=projection.warpedLabel(p.clone());
      p.applyMatrix4(camera.projectionMatrix);
      if (!(Math.abs(p.z)<=1)) return;
      return warped ?? [(p.x+1)*v.width/2,(1-p.y)*v.height/2];
    };
    g.beginPath();
    let visible=false;
    const edge=(p:T.Vector3,q:T.Vector3)=>{
      const a=project(p), b=project(q);
      if(a&&b){ g.moveTo(a[0],a[1]);g.lineTo(b[0],b[1]);visible=true; }
    };
    const box=(b:T.Box3,m=new T.Matrix4())=>{
      if(b.isEmpty())return;
      const pts=Array.from({length:8},(_,i)=>new T.Vector3(i&1?b.max.x:b.min.x,i&2?b.max.y:b.min.y,i&4?b.max.z:b.min.z).applyMatrix4(m));
      pts.forEach((p,i)=>{for(const d of [1,2,4])if(!(i&d))edge(p.clone(),pts[i+d].clone())});
    };
    if(point){
      const a=project(point);
      if(a){g.arc(a[0],a[1],10,0,2*Math.PI);visible=true;}
    } else if(group || parts.length>128 && index===undefined){
      const b=new T.Box3();
      for(const p of parts){
        const source=p instanceof T.InstancedMesh?p:p.geometry;
        if(!source.boundingBox)source.computeBoundingBox();
        if(source.boundingBox)b.union(source.boundingBox.clone().applyMatrix4(p.matrixWorld));
      }
      box(b);
    } else for(const p of parts){
      const geo=p.geometry, mat=p.matrixWorld.clone();
      if(p instanceof T.InstancedMesh){
        if(index===undefined){if(!p.boundingBox)p.computeBoundingBox(); if(p.boundingBox)box(p.boundingBox,mat);continue;}
        if(index>=p.count)continue;
        const local=new T.Matrix4();p.getMatrixAt(index,local);mat.multiply(local);
      }
      const line=p instanceof T.Line;
      let pos=geo.attributes.position;
      if(!line && !(p instanceof T.Points) && (geo.index?.count??pos.count)<18000){
        if(!this.edges.has(geo))this.edges.set(geo,new T.EdgesGeometry(geo,28).getAttribute('position') as T.BufferAttribute);
        pos=this.edges.get(geo)!;
      }
      if(p instanceof T.Points || pos.count>3600 || (!line && (pos===geo.attributes.position || !pos.count))){
        if(!geo.boundingBox)geo.computeBoundingBox();
        if(geo.boundingBox)box(geo.boundingBox,mat);
        continue;
      }
      const vertex=(i:number)=>new T.Vector3().fromBufferAttribute(pos,line&&geo.index?geo.index.getX(i):i).applyMatrix4(mat);
      const count=line && geo.index?geo.index.count:pos.count;
      for(let i=1;i<count;i+=line&&!(p instanceof T.LineSegments)?1:2)edge(vertex(i-1),vertex(i));
    }
    g.lineJoin='round';g.strokeStyle='#003d42';g.lineWidth=4;g.stroke();
    g.strokeStyle='#45ffe0';g.lineWidth=2;g.stroke();
    layer.hidden=!visible;
  }
}
