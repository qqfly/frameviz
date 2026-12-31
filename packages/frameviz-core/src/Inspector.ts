import { Selection } from './Selection.js';
import { drag } from './drag.js';
import { messages, type Locale } from './ui.js';
import * as THREE from 'three';
import type { FrameVizCoreOptions } from './types.js';
import type { PickInfo } from './PickingManager.js';
import type { SceneManager } from './SceneManager.js';
import { InspectionInput } from './InspectionInput.js';
import { inspectionStyle } from './inspectionStyle.js';

type Options = NonNullable<FrameVizCoreOptions['inspection']> & {locale?: Locale};
type Node3 = THREE.Object3D;
interface Source {
  scene: SceneManager;
  bounds(h:string): {min:number[],max:number[]}|null;
  frames: Map<string, THREE.Group>;
  objects: Map<string, Node3>;
  failed: Map<string, string>;
  view(): string | undefined;
  pending(h: string): boolean;
  dragging(): boolean;
  cameraReason(): string;
  focus(h: string): void;
  hit(e: MouseEvent): PickInfo | null;
}
interface Reading {
  time: string;
  seq: number;
  key: 'instance_index' | 'point_index';
  index: number;
  world: number[];
  local: THREE.Vector3;
}
function element<K extends keyof HTMLElementTagNameMap>(tag: K, parent: HTMLElement, cls = '', id = '') {
  const el = document.createElement(tag);
  el.className = cls;
  if (id) el.dataset.testid = id;
  parent.append(el);
  return el;
}
function button(parent: HTMLElement, title: string, click: () => void, id = '') {
  const el = element('button', parent, '', id);
  el.type = 'button';
  el.textContent = title;
  el.onclick = click;
  return el;
}
function put(el: HTMLElement, text: string) {
  if (el.textContent !== text) el.textContent = text;
}
export function fixed(n: number) {
  const text = n.toFixed(5);
  return text === '-0.00000' ? '0.00000' : text;
}
function parents(frame: Node3) {
  const chain: Node3[] = [];
  for (let p = frame.parent; p?.userData.sceneNodeHandle; p = p.parent) chain.unshift(p);
  return chain;
}
const handle = (f: Node3) => f.userData.sceneNodeHandle as string;
const treeIndent = 7;
const maxIndentLevels = 12;
const treeParent = (f: Node3) => f.parent?.userData.sceneNodeHandle ? f.parent : null;
const handleOrder = new Intl.Collator('en', {numeric: true});
const compareHandles = (a: Node3, b: Node3) => handleOrder.compare(handle(a), handle(b));

/** All temporary graphics live outside Three's scene, including the hit marker. */
export class Inspector {
  private root = document.createElement('div');
  private axis = element('canvas', this.root, 'fv-axis', 'orientation');
  private t = messages();
  private outline = element('canvas',this.root,'fv-outline','inspect-outline');
  private selection: Selection;
  private mark = element('div', this.root, 'fv-mark');
  private bar = element('div', this.root, 'fv-bar');
  private entry = button(this.bar, '', () => this.toggle(), 'inspect-entry');
  private failures = button(this.bar, '', () => this.filterFailures(), 'inspect-failed');
  private finish = button(this.bar, '', () => this.input.finish(), 'inspect-finish');
  private panel = element('section', this.root, 'fv-pane', 'inspect-tree');
  private tools = element('div', this.panel, 'fv-tools');
  private pick = button(this.tools, '', () => this.input.start(), 'inspect-pick');
  private all = button(this.tools, '', () => this.clearFilters());
  private search = element('input', this.panel, '', 'inspect-search');
  private list = element('div', this.panel, 'fv-list');
  private compact = element('div', this.panel, 'fv-tools');
  private current = element('strong', this.compact);
  private card = element('section', this.root, 'fv-pane', 'inspect-details');
  private header = element('div', this.card, 'fv-tools');
  private title = element('strong', this.header);
  private data = element('div', this.card, 'fv-data');
  private stale = element('div', this.card, 'fv-warn', 'inspect-expired');
  private actions = element('div', this.card, 'fv-tools');
  private copy = button(this.actions, '', () => void this.write(false), 'inspect-copy');
  private focus = button(this.actions, '', () => this.fit(), 'inspect-focus');
  private reason = element('small', this.card, '', 'focus-reason');
  private note = element('div', this.card, 'fv-note');
  private fallback = element('textarea', this.card, '', 'inspect-reference');
  private sample = element('small', this.card, '', 'inspect-sample');
  private history = button(this.card, '', () => void this.write(true), 'inspect-history');
  private input: InspectionInput;
  private quick=button(this.bar,'',()=>this.details(),'inspect-quick');
  private properties = button(this.compact,'',()=>this.details(),'inspect-properties');
  private close = button(this.header,'',()=>{this.card.hidden=true;this.clearCopy();this.layout();
    if(this.input.active)this.root.focus({preventScroll:true});},'inspect-close');
  private position?: number[];
  private configBinding?: string;
  private treeMode?: string;
  private stopDrag:()=>void;
  private stopTrail?:()=>void;
  private chainId?:string;
  private preferences=new Map<string,boolean>();
  private groups=new Map<string,HTMLDetailsElement>();
  private trail?:HTMLElement;
  private previousChain='';
  private resetTrail=false;

  language(locale?: Locale) {
    this.t=messages(locale);
    for(const [node,id] of [[this.entry,'001'],[this.finish,'002'],[this.pick,'003'],[this.all,'005'],
      [this.quick,'012'],[this.properties,'012'],[this.close,'013'],[this.history,'007'],[this.copy,'006'],[this.stale,'026']] as const)put(node,this.t(id));
    this.search.setAttribute('aria-label',this.t('008'));
    this.axis.setAttribute('aria-label',this.t('009'));
    this.search.placeholder=this.t(this.guest&&!this.trusted?'011':'010');
    this.invalidate();
  }
  configure(config: Record<string,unknown>, snapshot:boolean) {
    if(typeof config.show_orientation_axis==='boolean')this.axisOn=!!this.options.axis&&config.show_orientation_axis;
    const mode=config.scene_tree;
    if(snapshot&&this.configBinding!==this.binding){
      this.configBinding=this.binding;this.treeMode=undefined;
    }
    if(this.options.tree && typeof mode==='string' && (!snapshot || mode!==this.treeMode)){
      this.treeMode=mode;
      this.bar.hidden=mode==='hidden';
      if(this.bar.hidden){this.reset();this.list.replaceChildren()}
      this.panel.hidden=mode!=='expanded';
      if(mode==='collapsed')this.card.hidden=true;
      this.invalidate();
    }
    this.layout();
  }

  private fields = new Map<string, HTMLElement>();
  private rows = new Map<string, HTMLElement>();
  private ordinals = new Map<string, string>();
  private folded = new Set<string>();
  private guest = false;
  private trusted = false;
  private dirty = true;
  private failedOnly = false;
  private axisOn = false;
  private active?: Node3;
  private reading?: Reading;
  private epoch = 0;
  private binding?: string;

  bindSnapshot(value?: string) {
    this.binding = typeof value === 'string' && value && !/[\s=]/.test(value) ? value : undefined;
  }
  private invalidItem = false;
  private lastWrite = -Infinity;
  private managedUntil = 0;
  private nextLayout = 0;
  private nextUpdate = 0;
  private anchor?: THREE.Vector3;

  private lastRotation = new THREE.Quaternion(0,0,0,0);
  private timer?: number;

  constructor(private container: HTMLElement, private options: Options, private src: Source) {
    this.root.className = 'fvi';
    this.note.setAttribute('role','status');
    this.root.tabIndex = -1;
    element('style', this.root).textContent = inspectionStyle;
    this.container.append(this.root);
    this.axis.width = this.axis.height = 180;
    this.axisOn = !!options.axis;
    this.selection=new Selection(this.outline,src.scene);
    this.selection.clear();
    this.panel.classList.add('fv-tree');
    this.card.classList.add('fv-card');
    this.header.classList.add('fv-head');
    this.header.ondblclick=()=>{this.position=undefined;this.layout()};
    this.stopDrag=drag(this.header,()=>{
      const x=this.card.offsetLeft,y=this.card.offsetTop;
      return (dx,dy)=>{this.position=[x+dx,y+dy];this.layout()};
    });
    this.pick.hidden = !options.pick;
    this.pick.className = this.finish.className = 'fv-accent';
    this.failures.className = 'fv-warn';
    this.bar.hidden = !options.tree;
    this.panel.hidden = this.card.hidden = this.mark.hidden = this.finish.hidden = this.failures.hidden = true;
    this.search.oninput=()=>{this.failedOnly=false;this.invalidate()};
    this.card.insertBefore(this.stale,this.data);
    this.language(options.locale);
    this.fallback.readOnly = true;
    this.input = new InspectionInput(this.root, src.dragging, src.hit, info => {
      const frame = src.frames.get(info.handle!);
      if (frame && this.allowed(frame)) { this.select(frame, info); }
    }, () => {
      this.finish.hidden = !this.input.active;
      this.invalidate();
      this.pick.disabled = this.input.active;
      if (this.input.active) this.panel.hidden = true;
      this.layout();
    });
    if (options.tree && options.pick) this.input.bind(src.scene.renderer.domElement);
    this.select();
    this.layout();
  }

  access(guest: boolean, connected: boolean, trusted = false) {
    this.trusted = trusted;
    this.bindSnapshot();
    this.treeMode=undefined;
    this.reset();
    this.guest = guest;
    this.root.hidden = !connected;
    this.search.placeholder=this.t(guest&&!trusted?'011':'010');
  }

  cameraWrite() {
    const now = performance.now();
    if (now - this.lastWrite < 600) this.managedUntil = now + 1000;
    this.lastWrite = now;
  }

  invalidate(removed?: string) {
    if (removed) {
      this.folded.delete(removed);
      if (this.active && handle(this.active) === removed) this.select();
    }
    this.dirty = true;
    this.nextUpdate = 0;
  }

  reset() {
    this.input.cancel();
    this.managedUntil = 0;
    this.lastWrite = -Infinity;
    this.clearContent();
  }

  clearContent() {
    this.input.discardPress();
    this.keepFocus(this.panel);
    if(this.input.active)this.panel.hidden=true;
    this.select();
    this.list.replaceChildren();
    this.rows.clear();
    this.ordinals.clear();
    this.folded.clear();
    this.failures.hidden = true;
    this.clearFilters();
  }

  dispose() {
    this.reset();
    this.input.dispose();
    this.stopDrag();this.stopTrail?.();this.root.remove();
  }

  private allowed(f: Node3) {
    return this.trusted || !this.guest || (f.visible && parents(f).every(p => p.visible));
  }

  private name(f: Node3): string {
    return ((this.trusted || !this.guest) && f.userData.label) || f.userData.kind+' · '+handle(f);
  }

  // Use the complete accessible sibling set, before folding or filtering.
  // These numbers are display hints only. Selection and references use handles.
  private numberSiblings(siblings: Node3[]) {
    if (siblings.length < 2 || (this.guest && !this.trusted)) return;
    const groups = new Map<string, Node3[]>();
    for (const f of siblings) {
      const name = this.name(f);
      if (!groups.has(name)) groups.set(name, []);
      groups.get(name)!.push(f);
    }
    for (const group of groups.values()) {
      if (group.length < 2) continue;
      group.forEach((f, i) => this.ordinals.set(handle(f), `${i+1}/${group.length}`));
    }
  }

  private toggle() {
    this.panel.hidden=!this.panel.hidden;
    if(!this.panel.hidden && this.container.clientWidth<690)this.card.hidden=true;
    if(this.panel.hidden && !this.input.active && this.card.hidden)this.select();
    this.invalidate();
    this.layout();
    if(this.input.active && this.panel.hidden)this.root.focus({preventScroll:true});
  }

  private clearFilters() {
    this.failedOnly = false;
    this.search.value = '';
    this.invalidate();
  }

  private filterFailures() {
    this.clearFilters();
    this.failedOnly = true;
    this.panel.hidden = false;
    this.rebuild();
    if (this.rows.size === 1) {
      this.select(this.src.frames.get([...this.rows.keys()][0]));
    }
    this.layout();
  }

  private load(f: Node3) {
    if (f.userData.kind !== 'loaded_mesh') return '';
    const h = handle(f);
    return this.t(this.src.failed.has(h)?'016':this.src.pending(h)?'017':this.src.objects.has(h)?'018':'019');
  }

  private rebuild() {
    this.dirty = false;
    const { frames, failed } = this.src;
    let count = 0;
    failed.forEach((_, h) => { const f = frames.get(h); if (f && this.allowed(f)) count++; });
    this.failures.hidden = this.bar.hidden || !count || this.input.active;
    put(this.failures, this.t('020',{n:count}));
    this.ordinals.clear();
    if (this.panel.hidden) {
      this.list.replaceChildren();
      this.rows.clear();
      // Picking in the viewport can open Properties without opening the tree.
      if (!this.active || (this.guest && !this.trusted)) return;
      const parent = treeParent(this.active), name = this.name(this.active);
      const matches: Node3[] = [];
      for (const f of frames.values()) {
        if (treeParent(f) === parent && this.name(f) === name) matches.push(f);
      }
      this.numberSiblings(matches.sort(compareHandles));
      return;
    }
    const q = this.search.value.trim().toLowerCase();
    const filtered = this.failedOnly || !!q;
    const focused = document.activeElement;
    const row = focused?.closest<HTMLElement>('.fv-row');
    const restore = row && this.list.contains(row) ? row.dataset.handle : undefined;
    this.all.disabled = !filtered;
    this.rows.clear();
    const children = new Map<Node3 | null, Node3[]>();
    frames.forEach(f => {
      if (!this.allowed(f)) return;
      const key = treeParent(f);
      if (!children.has(key)) children.set(key, []);
      children.get(key)!.push(f);
    });
    for (const siblings of children.values()) {
      this.numberSiblings(siblings.sort(compareHandles));
    }
    const fragment = document.createDocumentFragment();
    const visit = (parent: Node3 | null, depth: number, hidden: boolean) => {
      const start = this.rows.size;
      let lastChild = start;
      for (const f of children.get(parent) ?? []) {
        const h = handle(f);
        const text = this.name(f);
        const ordinal = this.ordinals.get(h);
        const label = ordinal ? `${text} ${ordinal}` : text;
        const branch = children.has(f);
        const folded = this.folded.has(h);
        const matches = !q || [text,h,f.userData.kind].join(' ').toLowerCase().includes(q)
          || (ordinal && label.toLowerCase().includes(q));
        if ((!this.failedOnly || failed.has(h)) && matches) {
          lastChild = this.rows.size;
          const row = document.createElement('div');
          fragment.append(row);
          this.rows.set(h, row);
          row.dataset.testid = 'inspect-row';
          row.dataset.handle = h;
          row.className = 'fv-row';
          const indent = filtered ? 0 : Math.min(depth, maxIndentLevels) * treeIndent;
          const inset = filtered || branch ? 0 : depth ? 10 : 20;
          row.style.paddingLeft = indent + inset + 'px';
          if (!filtered && depth > 0 && depth <= maxIndentLevels) {
            row.style.setProperty('--fv-parent-x', indent - treeIndent + 10 + 'px');
            row.classList.add(branch ? 'fv-branch' : 'fv-leaf');
          }
          row.setAttribute('aria-current', String(f === this.active));
          if (branch && !filtered) {
            const exp = button(row, folded ? '▸' : '▾', () => {
              if (folded) this.folded.delete(h); else this.folded.add(h);
              this.invalidate();
            });
            exp.setAttribute('aria-label', this.t(folded?'021':'022'));
          }
          const main = button(row, '', () => this.select(f));
          element('span', main).textContent = text;
          if (ordinal) element('span', main, 'fv-ordinal').textContent = ordinal;
          main.className = 'fv-name';
          main.title=label;
          main.onkeydown=e=>{if(e.key==='ContextMenu'||(e.shiftKey&&e.key==='F10')){e.preventDefault();this.select(f);this.details()}};
          const icon=(id:string,svg:string)=>{
            const badge=element('span',main,'fv-icon','status-'+id);
            badge.title=this.t(id);
            badge.setAttribute('role','img');badge.setAttribute('aria-label',badge.title);
            badge.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="'+svg+'"/></svg>';
          };
          if(hidden||!f.visible)icon(hidden?'023':'024','M2 2L22 22M8 5Q17 2 22 12L19 16M5 8L2 12Q7 21 16 19M9 9A4 4 0 0 0 15 15');
          if(failed.has(h))icon('016','M12 2L23 21H1ZM12 8V14M12 16V18');
          else if(this.src.pending(h))icon('017','M12 2A10 10 0 1 1 2 12M12 6V12L16 14');
          row.oncontextmenu = e => { e.preventDefault(); this.select(f); this.details(); };
        }
        if (branch && (filtered || !folded)) visit(f, depth+1, hidden || !f.visible);
      }
      // A single stem ends at the last direct child, above its descendants.
      if (parent && !filtered && depth <= maxIndentLevels) {
        const row = this.rows.get(handle(parent))!;
        row.style.setProperty('--fv-stem-x', (depth - 1) * treeIndent + 10 + 'px');
        row.style.setProperty('--fv-stem', (lastChild - start + 0.5) * 100 + '%');
      }
    };
    visit(null,0,false);
    const scroll = this.list.scrollTop;
    this.list.replaceChildren(fragment);
    if (restore) {
      const selector = focused?.matches('.fv-name') ? '.fv-name' : 'button[aria-label]';
      const replacement = this.rows.get(restore)?.querySelector<HTMLButtonElement>(selector);
      (replacement ?? this.root).focus({ preventScroll: true });
    }
    this.list.scrollTop = scroll;
    if (!this.rows.size) element('small',this.list,'','inspect-no-results').textContent = this.t('025');
  }

  private keepFocus(...regions: HTMLElement[]) {
    if (this.input.active && regions.some(el => el.contains(document.activeElement))) {
      this.root.focus({ preventScroll: true });
    }
  }

  private select(frame?: Node3, hit?: PickInfo) {
    this.keepFocus(this.card, this.compact);
    this.clearCopy();
    if (this.active) this.rows.get(handle(this.active))?.setAttribute('aria-current','false');
    this.selection.clear();this.stopTrail?.();this.anchor=undefined;
    this.active = frame;
    this.invalidItem = false;
    this.stale.hidden = true;
    this.reading = undefined;
    this.mark.hidden = true;
    this.sample.textContent = this.title.textContent = this.current.textContent = '';
    this.compact.hidden = !frame;
    this.current.title='';
    this.title.title='';
    this.quick.hidden=true;this.nextLayout=0;
    if (!frame) {
      this.stopDrag();this.card.hidden=true;
      for(const [key,value] of this.groups)this.preferences.set(key,value.open);
      this.fields.clear();this.groups.clear();this.data.replaceChildren();
      this.trail=undefined;this.chainId=undefined;this.sample.hidden=this.history.hidden=true;
      return;
    }
    const h = handle(frame);
    this.rows.get(h)?.setAttribute('aria-current','true');
    if (this.panel.hidden) this.invalidate();
    const obj = this.src.objects.get(h);
    if (obj && hit?.point_world) this.anchor = obj.worldToLocal(new THREE.Vector3().fromArray(hit.point_world));
    const key = frame.userData.kind === 'instances' ? 'instance_index' : 'point_index';
    const index = hit?.[key];
    if (obj && hit?.point_world && hit.data_seq != null && index != null &&
        ['instances','points'].includes(frame.userData.kind)) {
      this.reading = { key, index, seq: hit.data_seq, time: new Date().toISOString(),
        world: [...hit.point_world], local: this.anchor! };
    }
    this.nextUpdate = 0;
    this.refresh();
  }

  private details() {
    if (!this.active) return;
    if(!this.position && this.panel.hidden)this.position=[10,0];
    this.card.hidden = false;
    if (this.input.active) this.root.focus({preventScroll:true});

    this.refresh();
    this.layout();
  }

  private expired() {
    if (!this.active) return true;
    const h = handle(this.active);
    // Never revive an index after a gap, even if a replacement reuses a sequence.
    if (this.reading && (this.src.pending(h) || this.src.objects.get(h)?.userData.dataSeq !== this.reading.seq)) {
      this.invalidItem = true;
    }
    return this.invalidItem;
  }

  private blocked(f: Node3) {
    if (this.expired()) return this.t('014');
    if (!this.options.focus) return this.t('027');
    const camera = this.src.cameraReason();
    if (camera) return this.t(camera);
    if (performance.now() < this.managedUntil) return this.t('030');
    if (!f.visible) return this.t('148');
    if (parents(f).some(p => !p.visible)) return this.t('148');
    let pending = false, bounds = false;
    f.traverseVisible(node => {
      const h = handle(node);
      if (!h) return;
      if (this.src.pending(h)) pending = true;
      const obj = this.src.objects.get(h);
      if (obj && !bounds) obj.traverseVisible(child => {
        if ((child as THREE.Mesh).geometry?.getAttribute('position')?.count) bounds = true;
      });
    });
    return pending ? this.t('031') : !bounds ? this.t('032') : '';
  }

  private fit() {
    const f = this.active;
    if (f && this.allowed(f) && !this.blocked(f)) this.src.focus(handle(f));
  }

  private clearCopy() {
    this.epoch++;
    window.clearTimeout(this.timer);
    put(this.note,'');
    this.fallback.value = '';
    this.fallback.hidden = true;
  }

  private async write(history: boolean) {
    this.clearCopy();
    const ticket = this.epoch;
    const f = this.active, r = this.reading, view = this.src.view();
    if (!f || this.guest || !view || !f.userData.scene_id || !this.allowed(f)) return;
    if (history ? !r : (!this.binding || this.expired())) return;
    const text = history && r ? JSON.stringify({ kind:'historical_reading', page_hit_utc:r.time,
      data_seq:r.seq, [r.key]:r.index, point_world:r.world, unit:'m' }) :
      'view='+view+' scene='+f.userData.scene_id+' binding='+this.binding+' handle='+handle(f)+' type='+f.userData.kind+
      (r ? ' '+r.key+'='+r.index+' data_seq='+r.seq : '');
    let success = false;
    try { await navigator.clipboard.writeText(text); success = true; } catch { /* Manual copy below. */ }
    if (ticket !== this.epoch || (!history && this.expired())) return;
    if (success) {
      put(this.note, history ? this.t('033') : this.t('034'));
      this.timer = window.setTimeout(() => put(this.note,''), 2000);
    } else {
      put(this.note, this.t('035'));
      this.fallback.value = text;
      this.fallback.hidden = false;
      this.fallback.select();
    }
  }

  private refresh() {
    const f = this.active;
    if (!f) return;
    const h = handle(f), obj = this.src.objects.get(h);
    const chain = parents(f), hidden = chain.filter(p => !p.visible);
    const r = this.reading;
    const stale = this.expired();
    const t=this.t;
    const ordinal = this.ordinals.get(h);
    const name = ordinal ? `${ordinal} · ${this.name(f)}` : this.name(f);
    put(this.title,t('036',{name}));this.title.title=this.title.textContent!;
    put(this.current,name);
    this.current.title = name;
    const group=(id:string,show:boolean)=>{
      let section=this.groups.get(id);
      if(!section){
        section=element('details',this.data,'','group-'+id);
        section.open=this.preferences.get(id)??(id!=='166');
        element('summary',section);
        this.groups.set(id,section);
      }
      section.hidden=!show;
      put(section.firstElementChild as HTMLElement,t(id));
      return section;
    };
    const field=(target:HTMLElement,id:string,key:string,value?:string|number)=>{
      let cell=this.fields.get(id);
      if(value===undefined){
        cell?.parentElement?.remove();
        this.fields.delete(id);
        return;
      }
      if(!cell){
        const line=element('div',target,'fv-field');
        if(target===this.data)target.insertBefore(line,target.querySelector('details'));
        element('span',line);
        cell=element('span',line,'',id);this.fields.set(id,cell);
      }

      put(cell.previousElementSibling as HTMLElement,t(key));
      if(id!=='path')put(cell,String(value??''));
      return cell;
    };
    const loaded=this.load(f), allowed=this.trusted||!this.guest;
    field(this.data,'visibility','043',t(f.visible&&!hidden.length?'041':'042'));
    field(this.data,'self','040',hidden.length&&f.visible?t('041'):undefined);
    const reasons=allowed?hidden.map(p=>t('146',{name:this.name(p)})):[];
    if(!f.visible)reasons.push(t('159'));
    field(this.data,'ancestor','044',reasons.length?reasons.join(' · '):undefined);
    const status=field(this.data,'load','048',loaded||undefined);
    const error=this.src.failed.get(h);
    if(status)status.className=error?'fv-warn':'';
    if(status)status.title=error?t(error==='Unsupported mesh format'?'140':error==='Model resource unavailable'?'141':'142'):'';
    const canRead=!this.guest;
    const pose={position:f.getWorldPosition(new THREE.Vector3()).toArray(),quaternion:f.getWorldQuaternion(new THREE.Quaternion()).toArray()};
    const local={position:f.position.toArray(),quaternion:f.quaternion.toArray()};
    const scale=obj?.scale.toArray()??f.userData.geometryScale;
    let bounds=null;
    if(canRead && obj && !this.src.pending(h) && !error){
      if(loaded)bounds=this.src.bounds(h);
      else{
        const box=new THREE.Box3().setFromObject(obj);
        if(!box.isEmpty())bounds={min:box.min.toArray(),max:box.max.toArray()};
      }
    }
    if(bounds && ![...bounds.min,...bounds.max].every(Number.isFinite))bounds=null;
    const table=(section:HTMLElement,axes:string,rows:[string,string,number[]][])=>{
      let table=section.querySelector('table');
      if(!table){
        const scroll=element('div',section,'fv-numbers');
        scroll.tabIndex=0;
        scroll.setAttribute('role','group');
        scroll.setAttribute('aria-label', section.querySelector('summary')!.textContent || axes);
        table=element('table',scroll);
        const head=table.insertRow();head.insertCell();
        for(const axis of axes)head.insertCell().textContent=axis;
      }
      for(const [i,[id,label,values]] of rows.entries()){
        let row=table.rows[i+1];
        if(!row){
          row=table.insertRow();row.dataset.testid=id;
          for(let j=0;j<=axes.length;j++)row.insertCell();
        }
        put(row.cells[0],t(label));
        for(let j=0;j<axes.length;j++)put(row.cells[j+1],Number.isFinite(values[j])?fixed(values[j]):'');
      }
    };
    const world=group('151',canRead),parent=group('152',canRead);
    if(canRead){
      table(world,'XYZW',[['world-m','057',pose.position],['world-q','058',pose.quaternion]]);
      table(parent,'XYZW',[['local-m','059',local.position],['local-q','060',local.quaternion]]);
    }
    const extent=group('062',!!bounds);
    if(bounds)table(extent,'XYZ',[['min','153',bounds.min],['max','154',bounds.max],['size','065',bounds.max.map((n,i)=>n-bounds!.min[i])]]);
    else extent.querySelector('.fv-numbers')?.remove();
    const tech=group('165',true);
    field(tech,'handle','037',h);
    const path=field(tech,'path','039','')!;
    const chainId=JSON.stringify(chain.map(p=>[handle(p),this.name(p)]));
    if(!this.trail){
      this.trail=path;path.className='fv-trail';
      const max=()=>path.scrollWidth-path.clientWidth;
      path.onscroll=()=>{
        path.parentElement!.classList.toggle('before',path.scrollLeft>1);
        path.parentElement!.classList.toggle('after',path.scrollLeft<max()-1);
      };
      path.onkeydown=e=>{
        const to:Record<string,number>={Home:0,End:max(),ArrowLeft:path.scrollLeft-84,ArrowRight:path.scrollLeft+84};
        if(e.key in to){e.preventDefault();path.scrollLeft=to[e.key]}
      };
      this.stopTrail=drag(path,()=>{
        const x=path.scrollLeft;
        return max()>1?dx=>{path.scrollLeft=x-dx}:undefined;
      });
    }
    path.setAttribute('aria-label',t('039'));
    if(chainId!==this.chainId||this.previousChain!==h){
      this.chainId=chainId;this.previousChain=h;this.resetTrail=true;
    }
    put(path,chain.map(p=>this.name(p)).join(' / ')||t('015'));
    if(path.clientWidth){
      path.parentElement!.style.setProperty('--trail-start',path.offsetLeft+'px');
      if(this.resetTrail){path.scrollLeft=path.scrollWidth;this.resetTrail=false}
      path.tabIndex=path.scrollWidth>path.clientWidth?0:-1;
      path.onscroll?.(new Event('scroll'));
    }
    const kind=field(tech,'kind','038',f.userData.kind);
    const types:Record<string,string>={node:'143a',primitive:'143b',points:'144a',lines:'144b',mesh:'144c',instances:'145a',loaded_mesh:'145b',text3d:'145c'};
    if(kind)kind.title=types[f.userData.kind]?t(types[f.userData.kind]):'';
    field(tech,'inspect-ancestor','045',allowed&&hidden.length?hidden.map(handle).join(' / '):undefined);
    field(tech,'scale','061',canRead&&scale?scale.join(' × '):undefined);
    field(tech,'geometry','164',canRead&&!bounds?t(f.userData.emptyNode?'063':'064'):undefined);
    for(const key of ['instance_index','point_index'])field(tech,key,'049',r?.key===key?r.index:undefined);
    field(tech,'data_seq','050',r?.seq);
    field(tech,'picked','051',r&&!stale?t('052',{n:r.index+1}):undefined);
    field(tech,'batch','053',['instances','points'].includes(f.userData.kind)?obj?.userData.dataSeq??t('019'):undefined);
    const current=canRead&&r&&!stale&&obj?obj.localToWorld(r.local.clone()).toArray():undefined;
    field(tech,'current-hit','055',current?.map(fixed).join(', ')??(canRead&&r?t('056'):undefined));
    put(this.sample,canRead&&r?t('054',{...r,xyz:r.world.map(fixed).join(', ')}):'');
    const raw=group('166',canRead);
    if(canRead)put(raw.querySelector('pre')??element('pre',raw,'','raw'),
      JSON.stringify({world:pose,local,scale,world_bounds:bounds,point_world:current},null,2));
    const reason = this.blocked(f);
    this.focus.disabled = !!reason;
    put(this.focus,this.t(this.guest?'066':'067'));
    put(this.reason,reason||this.t(this.guest?'068':'069'));
    this.history.hidden=this.sample.hidden=this.guest||!r;
    this.copy.hidden=this.guest;
    this.copy.title=this.binding?'':this.t('070');
    this.copy.disabled = !this.binding || stale || !this.src.view() || !f.userData.scene_id;
    if (stale && this.stale.hidden) this.clearCopy();
    this.stale.hidden = !stale;
  }

  private marker(f: Node3) {
    const obj = this.src.objects.get(handle(f));
    if (!f.visible || parents(f).some(p=>!p.visible) || this.expired() || this.src.pending(handle(f)) || (!obj&&!f.userData.emptyNode)) {
      this.mark.hidden=true;this.selection.clear();return;
    }
    const { camera, projection } = this.src.scene;
    const w=obj&&this.anchor?obj.localToWorld(this.anchor.clone()):undefined;
    const r=this.reading;
    this.selection.draw(obj??f,!obj,r?.key==='instance_index'?r.index:undefined,r?.key==='point_index'?w?.clone():undefined);
    if(!w){this.mark.hidden=true;return;}
    const warped = projection.warpedLabel(w.clone().applyMatrix4(camera.matrixWorldInverse));
    const ndc = w.project(camera), v = projection.viewport;
    const [x,y] = warped ?? [(ndc.x+1)*v.width/2,(1-ndc.y)*v.height/2];
    if (!(Math.abs(ndc.z)<=1 && x>=0 && x<=v.width && y>=0 && y<=v.height)) { this.mark.hidden = true; return; }
    this.mark.style.left = (x+v.x)+'px';
    this.mark.style.top = (y+v.y)+'px';
    this.mark.hidden = false;
  }

  private drawAxis() {
    const rotation = this.src.scene.camera.quaternion;
    if (this.axis.hidden || this.lastRotation.equals(rotation)) return;
    this.lastRotation.copy(rotation);
    const inverse = rotation.clone().invert();
    const g = this.axis.getContext('2d')!;
    g.setTransform(2,0,0,2,90,90);
    g.clearRect(-45,-45,90,90);
    g.font = 'bold 12px system-ui';
    g.lineJoin = 'round';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    const axes = ['X','Y','Z'].map((label,i) => ({
      label, color:['#ff8081','#83e5ab','#83bfff'][i],
      v:new THREE.Vector3().setComponent(i,1).applyQuaternion(inverse)
    })).sort((a,b) => a.v.z-b.v.z);
    const labels: THREE.Vector2[] = [];
    for (const {label,color,v} of axes) {
      const x = v.x, y = -v.y;
      g.lineWidth = 2;
      g.strokeStyle = g.fillStyle = color;
      g.beginPath(); g.moveTo(-9*x,-9*y); g.lineTo(26*x,26*y); g.stroke();
      g.beginPath(); g.arc(26*x,26*y,2.6,0,2*Math.PI); g.fill();
      const aligned = Math.hypot(x,y)<0.32;
      const tx = aligned ? -10 : 35*x, ty = aligned ? 11 : 35*y;
      const labelPos = new THREE.Vector2(tx,ty);
      if (labels.some(p => p.distanceTo(labelPos)<14)) labelPos.add(new THREE.Vector2(14*y,-14*x));
      labels.push(labelPos);
      g.lineWidth = 3;
      g.strokeStyle = '#121922';
      g.strokeText(label,labelPos.x,labelPos.y);
      g.fillText(label,labelPos.x,labelPos.y);
    }
  }

  private layout() {
    this.quick.hidden=!this.active||!this.card.hidden||!this.panel.hidden;
    this.entry.setAttribute('aria-expanded',String(!this.panel.hidden));

    const rect = this.root.getBoundingClientRect();
    const {width:w,height:h} = rect;
    const other = (selector: string) => (selector.startsWith('#') ?
      this.container.parentElement?.querySelector(':scope > '+selector) :
      this.container.querySelector(selector))?.getBoundingClientRect();
    const status = other('#status'), help = other('#shortcuts');
    const widgets = other('.frameviz-widget-panel');
    const top = status?.height ? status.bottom-rect.top+8 : 10;
    const bottom = h-10;
    const right = Math.min(...[widgets,help].map(r => r?.width ? r.left-rect.left-8 : w-10));
    this.bar.style.top = top+'px';
    const start=top+44;
    const width=Math.max(0,Math.min(w-20,240));
    const side=w>=690;
    const size=Math.max(0,Math.min(408,w-20));
    const [px,py]=this.position??[side?width+20:10,start];
    const x=Math.max(0,Math.min(px,w-size-8)),y=Math.max(start,Math.min(py,bottom-115));
    this.panel.style.visibility=!side&&!this.card.hidden?'hidden':'';
    const treeX=side&&!this.card.hidden&&x<width+10?Math.min(w-width-6,x+size+10):10;
    Object.assign(this.panel.style,{left:treeX+'px',top:start+'px',width:width+'px',maxHeight:Math.max(70,bottom-start)+'px'});
    Object.assign(this.card.style,{left:x+'px',top:y+'px',width:size+'px',maxHeight:Math.max(70,bottom-y)+'px'});
    const ax=(w<560?w-6:right)-90;
    this.axis.hidden=!this.axisOn||ax<0||h<110;
    this.axis.style.left=ax+'px';
    this.axis.style.top='6px';
  }

  tick() {
    if (this.root.hidden) return;
    const now = performance.now();
    if (this.options.tree && this.options.pick) this.input.bind(this.src.scene.renderer.domElement);
    if (this.dirty && this.options.tree) {
      if (this.active && !this.allowed(this.active)) this.select();
      this.rebuild();
      this.nextLayout = 0;
    }
    if (now >= this.nextLayout) { this.layout(); this.nextLayout = now+150; }
    this.drawAxis();
    if (this.active) {
      if (now >= this.nextUpdate || (this.stale.hidden && this.expired())) {
        this.refresh();
        this.nextUpdate = now+120;
      }
      this.marker(this.active);
    }
  }
}
