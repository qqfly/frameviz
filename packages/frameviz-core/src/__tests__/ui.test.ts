import { it, expect } from 'vitest';
import { fixed } from '../Inspector.js';
import { messages, preferred } from '../ui.js';

it('respects language order without translating application names',()=>{
  expect(preferred(['es','zh-TW','en'])).toBe('zh');
  expect(preferred(['en-GB','zh'])).toBe('en');
  expect(preferred(['fr'])).toBe('en');
  expect(messages('zh')('036',{name:'Joint {name}'})).toBe('Joint {name} · 属性');
  expect(messages('en')('062')).toBe('World AABB');
});
it('keeps five digits even for small rotations and suppresses rounded negative zero',()=>{
  expect([.001,.01,.05].map(x=>fixed(Math.sin(x*Math.PI/360)))).toEqual(['0.00001','0.00009','0.00044']);
  expect([-2.98e-10,-.055,2.25].map(fixed)).toEqual(['0.00000','-0.05500','2.25000']);
});
