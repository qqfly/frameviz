// @vitest-environment jsdom
import { afterEach, expect, it } from 'vitest';
import { Group, PerspectiveCamera } from 'three';
import { Inspector } from '../Inspector.js';
import type { SceneManager } from '../SceneManager.js';

let inspector: Inspector;
afterEach(() => {
  inspector.dispose();
  document.body.replaceChildren();
});

function fixture() {
  const frames = new Map<string, Group>();
  const failed = new Map<string, string>();
  const add = (id: string, label: string, parent?: Group) => {
    const node = new Group();
    node.userData = { sceneNodeHandle: id, kind: 'loaded_mesh', label };
    parent?.add(node);
    frames.set(id, node);
    return node;
  };
  const arm = add('h_1', 'arm');
  const second = add('h_10', 'cover', arm);
  const first = add('h_2', 'cover', arm);
  add('h_3', 'cover', add('h_11', 'base'));
  inspector = new Inspector(document.body, { tree: true, locale: 'en' }, {
    scene: { camera: new PerspectiveCamera() } as SceneManager,
    frames, failed, objects: new Map(), pending: () => false, bounds: () => null,
    view: () => undefined, dragging: () => false, cameraReason: () => '',
    focus() {}, hit: () => null,
  });
  inspector.configure({scene_tree: 'expanded'}, false);
  inspector.tick();
  const get = (selector: string) => document.querySelector<HTMLElement>(selector)!;
  const rows = () => Array.from(document.querySelectorAll<HTMLElement>('.fv-row'),
    el => [el.dataset.handle, el.querySelector('.fv-ordinal')?.textContent ?? '']);
  const search = (value: string) => {
    const input = get('input') as HTMLInputElement;
    input.value = value;
    input.dispatchEvent(new Event('input'));
    inspector.tick();
  };
  return { get, rows, search, first, second, failed, frames };
}

it('numbers only matching siblings in numeric handle order, even in filtered or folded trees', () => {
  const { get, rows, search, second } = fixture();
  const all = [['h_1',''], ['h_2','1/2'], ['h_10','2/2'], ['h_11',''], ['h_3','']];
  expect(rows()).toEqual(all);
  get('[data-handle=h_1] button').click();
  inspector.tick();
  expect(rows()).toEqual([all[0], ...all.slice(3)]);
  search('COVER 2/2');
  expect(rows()).toEqual([all[2]]);
  get('.fv-name').click();
  expect(get('.fv-row').getAttribute('aria-current')).toBe('true');
  expect(get('.fv-tree strong').textContent).toBe('2/2 · cover');
  expect(second.userData.label).toBe('cover');
  search('h_2');
  expect(rows()).toEqual([all[1]]);
  search('');
  get('[data-handle=h_1] button').click();
  inspector.tick();
  expect(rows()).toEqual(all);
});

it('keeps failure positions and recomputes selected titles after rename and removal', () => {
  const { get, rows, first, failed, frames } = fixture();
  failed.set('h_10', 'Model resource unavailable');
  inspector.invalidate();
  inspector.tick();
  get('[data-testid=inspect-failed]').click();
  expect(rows()).toEqual([['h_10','2/2']]);
  get('[data-testid=inspect-properties]').click();
  expect(get('.fv-head strong').textContent).toContain('2/2 · cover');
  first.userData.label = 'other';
  inspector.invalidate();
  inspector.tick();
  expect(rows()).toEqual([['h_10','']]);
  expect(get('.fv-tree strong').textContent).toBe('cover');
  first.userData.label = 'cover';
  inspector.invalidate();
  inspector.tick();
  expect(rows()).toEqual([['h_10','2/2']]);
  first.removeFromParent();
  frames.delete('h_2');
  inspector.invalidate('h_2');
  inspector.tick();
  expect(get('.fv-head strong').textContent).not.toContain('2/2');
});

it('does not expose private labels or sibling counts to an untrusted guest', () => {
  const { get, rows, first, search } = fixture();
  first.visible = false;
  inspector.access(true, true);
  inspector.configure({scene_tree: 'expanded'}, false);
  inspector.tick();
  expect(rows()).toEqual([['h_1',''], ['h_10',''], ['h_11',''], ['h_3','']]);
  expect(get('.fv-list').textContent).not.toContain('cover');
  search('cover');
  expect(rows()).toEqual([]);
});

it('updates Properties with the tree closed and keeps a unique name unnumbered', () => {
  const { get, first, rows } = fixture();
  get('[data-handle=h_10] .fv-name').click();
  get('[data-testid=inspect-properties]').click();
  get('[data-testid=inspect-entry]').click();
  inspector.tick();
  expect(rows()).toEqual([]);
  expect(get('.fv-head strong').textContent).toContain('2/2 · cover');
  first.userData.label = 'other';
  inspector.invalidate();
  inspector.tick();
  expect(get('.fv-head strong').textContent).toBe('cover · Properties');
});
