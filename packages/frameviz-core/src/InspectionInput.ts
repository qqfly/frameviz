import type { PickInfo } from './PickingManager.js';

/** Decide ownership before OrbitControls, Gizmo and compatibility mouse events. */
export class InspectionInput {
  private lifecycle = new AbortController();
  private listeners = new AbortController();
  private canvas?: HTMLCanvasElement;
  private business = new Set<number>();
  private owned = new Set<number>();
  private press?: { id: number; x: number; y: number };
  private cursor = '';
  private keyboardOwner = false;
  private escaping = false;
  active = false;

  constructor(private root: HTMLElement, private dragging: () => boolean,
              private hit: (event: MouseEvent) => PickInfo | null,
              private select: (hit: PickInfo) => void, private changed: () => void) {
    const signal = this.lifecycle.signal;
    window.addEventListener('blur', this.cancel, { signal });
    // A locked business camera may leave the pointer uncaptured.
    window.addEventListener('pointerup', e => this.business.delete(e.pointerId), { signal });
    window.addEventListener('pointercancel', e => this.business.delete(e.pointerId), { signal });
    document.addEventListener('visibilitychange', () => { if (document.hidden) this.cancel(); }, { signal });
    // A removed or disabled control can leave the next key targeted at body.
    // Only the last focused/pressed inspector may claim that orphaned input.
    const route = (e: Event) => {
      this.keyboardOwner = this.root.contains(e.target as Node) || e.target === this.canvas;
      if (!this.keyboardOwner) this.escaping = false;
    };
    document.addEventListener('focusin', route, { signal, capture: true });
    document.addEventListener('pointerdown', route, { signal, capture: true });
    document.addEventListener('keydown', e => {
      if (!this.keyboardOwner || e.target !== document.body) return;
      if (this.active) this.key(e);
      else if (this.escaping && e.repeat && e.key === 'Escape') e.stopPropagation();
    }, { signal });
    document.addEventListener('keyup', e => {
      if (e.key === 'Escape') this.escaping = false;
    }, { signal, capture: true });
    root.addEventListener('keydown', this.key, { signal });
    root.addEventListener('keyup', e => e.stopPropagation(), { signal });
    for (const type of ['wheel','pointerdown','mousedown','contextmenu','dblclick']) {
      root.addEventListener(type, e => {
        e.stopPropagation();
        if (type === 'contextmenu' && !(e.target instanceof HTMLTextAreaElement)) e.preventDefault();
      }, { signal });
    }
  }

  private key = (e: KeyboardEvent) => {
    // Both the Core shortcuts and Web business listener run on window.
    // Keep native button and text editing defaults, including IME dismissal.
    if (this.active && e.key === 'Escape' && !e.isComposing && e.keyCode !== 229) {
      this.escaping = true;
      e.preventDefault();
      this.finish();
    }
    if (this.active || this.root.contains(e.target as Node) || e.defaultPrevented) e.stopPropagation();
  };

  bind(canvas: HTMLCanvasElement) {
    if (this.canvas === canvas) return;
    this.cancel();
    this.listeners.abort();
    this.canvas = canvas;
    this.listeners = new AbortController();
    const options = { capture: true, signal: this.listeners.signal };
    for (const type of ['pointerdown','pointerup','pointermove','pointercancel'] as const) {
      canvas.addEventListener(type, this.pointer, options);
    }
    for (const type of ['mousedown','mouseup','contextmenu','click','dblclick','wheel']) {
      canvas.addEventListener(type, event => {
        if (this.active) { event.preventDefault(); event.stopImmediatePropagation(); }
      }, options);
    }
    canvas.addEventListener('keydown', this.key, options);
    canvas.addEventListener('keyup', e => { if (this.active) e.stopPropagation(); }, options);
  }

  private pointer = (e: PointerEvent) => {
    const id = e.pointerId;
    if (e.type === 'pointerdown') {
      if (!this.active) {
        this.business.add(id);
        // Keep an existing drag on the canvas even over passive UI.
        if (this.root.contains(document.activeElement)) (document.activeElement as HTMLElement).blur();
        return;
      }
      this.owned.add(id);
      if (this.canvas?.isConnected) this.canvas.setPointerCapture(id);
      this.root.focus({ preventScroll: true });
      this.press = e.isPrimary && e.button === 0 ? { id, x: e.clientX, y: e.clientY } : undefined;
    }
    const end = e.type === 'pointerup' || e.type === 'pointercancel';
    if (this.business.has(id)) {
      if (end) this.business.delete(id);
      return;
    }
    if (!this.active && !this.owned.has(id)) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    const start = this.press;
    if (start && Math.hypot(e.clientX - start.x, e.clientY - start.y) > 5) this.press = undefined;
    if (!end) return;
    this.owned.delete(id);
    if (this.active && this.press?.id === id && e.type === 'pointerup') {
      const info = this.hit(e);
      if (info?.handle) this.select(info);
    }
    this.press = undefined;
  };

  start() {
    if (!this.canvas || this.active || this.business.size || this.dragging()) return;
    this.active = true;
    this.cursor = this.canvas.style.cursor;
    this.canvas.style.cursor = 'crosshair';
    this.root.focus({ preventScroll: true });
    this.changed();
  }

  discardPress() {
    // Keep capture and consume the tail. It must never hit replacement data.
    this.press = undefined;
  }

  finish() {
    this.discardPress();
    if (!this.active) return;
    this.active = false;
    if (this.canvas) this.canvas.style.cursor = this.cursor;
    if (this.root.contains(document.activeElement)) (document.activeElement as HTMLElement).blur();
    this.changed();
  }

  cancel = () => {
    this.escaping = false;
    this.finish();
    for (const pointerId of [...this.business, ...this.owned]) {
      this.canvas?.dispatchEvent(new PointerEvent('pointercancel', { pointerId, bubbles: true }));
      if (this.canvas?.hasPointerCapture(pointerId)) this.canvas.releasePointerCapture(pointerId);
    }
    this.business.clear();
    this.owned.clear();
  };

  dispose() {
    this.cancel();
    this.listeners.abort();
    this.lifecycle.abort();
  }
}
