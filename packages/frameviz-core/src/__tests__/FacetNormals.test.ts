import {describe,expect,it} from 'vitest';
import * as T from 'three';
import {facetNormals} from '../FacetNormals.js';

describe('STL corners',()=>{
  for (const slope of [0.25,2]) {
    it('respects the crease and ignores point-only contact at slope '+slope,()=>{
      const p=[0,0,0, 1,0,0, 0,1,0, 1,0,0, 0,0,0, 0,-1,slope, 0,0,0, 2,0,0, 0,0,1];
      const g=new T.BufferGeometry().setAttribute('position',new T.Float32BufferAttribute(p,3));
      const n=facetNormals(g)!;
      expect(n.getY(6)).toBeCloseTo(-1);
      expect(n.getY(0)>0).toBe(slope<1);
      expect(Array.from(g.getAttribute('position').array)).toEqual(p);
      expect(g.index).toBeNull();
    });
  }
});
