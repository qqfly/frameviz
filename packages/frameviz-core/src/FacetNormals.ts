import * as T from 'three';

// Keep positions, index order and raycast triangles unchanged. Only join corners
// across a unique reversed edge, never across a point or a non-manifold seam.
export function facetNormals(g: T.BufferGeometry): T.BufferAttribute | undefined {
  const p = g.getAttribute('position'), count = p.count;
  if (g.index || count % 3 || count > 1500000 || g.groups.length > 1) return;
  const parent = new Int32Array(count), ids = new Int32Array(count);
  const table = new Map<number, number>(), edges = new Map<number,number>();
  const bits = new Uint32Array(3), f = new Float32Array(bits.buffer);
  const next = (i:number) => i%3===2 ? i-2 : i+1;
  function root(i:number) {
    while (parent[i] !== i) { parent[i] = parent[parent[i]]; i=parent[i]; }
    return i;
  }
  const n = new Float32Array(count);
  const a=new T.Vector3(), b=new T.Vector3(), c=new T.Vector3();
  for(let i=0;i<count;i++) {
    parent[i]=i;
    f[0]=p.getX(i)||0; f[1]=p.getY(i)||0; f[2]=p.getZ(i)||0;
    let key=Math.imul(bits[0],73856093)^Math.imul(bits[1],19349663)^Math.imul(bits[2],83492791);
    for(;;key=(key+1)|0) {
      const j=table.get(key);
      if(j===undefined){table.set(key,i);ids[i]=i;break;}
      if(p.getX(j)===f[0] && p.getY(j)===f[1] && p.getZ(j)===f[2]){ids[i]=j;break;}
    }
    if(i%3===0) {
      a.fromBufferAttribute(p,i);
      b.fromBufferAttribute(p,i+1).sub(a);
      c.fromBufferAttribute(p,i+2).sub(a);
      b.cross(c).normalize().toArray(n,i);
    }
  }
  for(let i=0;i<count;i++){
    const x=ids[i], y=ids[next(i)];
    const key=Math.min(x,y)*count+Math.max(x,y);
    const j=edges.get(key);
    edges.set(key,j===undefined ? i : j>=0 && ids[j]===y && ids[next(j)]===x ? -j-2 : -1);
  }
  const threshold=Math.cos(Math.PI/5);
  for(let i=0;i<count;i++){
    const x=ids[i], y=ids[next(i)];
    const j=-edges.get(Math.min(x,y)*count+Math.max(x,y))!-2;
    if(j<0 || j===i) continue;
    if(a.fromArray(n,i-i%3).dot(b.fromArray(n,j-j%3))<threshold)continue;
    parent[root(i)]=root(next(j));
    parent[root(next(i))]=root(j);
  }
  const sum=new Float32Array(count*3);
  for(let i=0;i<count;i++){
    const k=3*root(i);
    a.fromArray(sum,k).add(b.fromArray(n,i-i%3)).toArray(sum,k);
  }
  for(let i=0;i<count;i++) a.fromArray(sum,3*root(i)).normalize().toArray(sum,3*i);
  return new T.BufferAttribute(sum,3);
}
