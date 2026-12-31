/** One pointer owner, with deterministic cleanup on lost capture or focus. */
export function drag(el: HTMLElement, start: () => ((dx: number,dy:number)=>void)|undefined) {
  let active: number|undefined;
  const stop = () => {
    if(active!==undefined && el.hasPointerCapture(active))el.releasePointerCapture(active);
    active=undefined;
    window.removeEventListener('blur',stop);
    el.onpointermove=null;
    el.classList.remove('moving');
  };
  el.onlostpointercapture=el.onpointercancel=el.onpointerup=stop;
  el.onpointerdown=e=>{
    if(e.button!==0 || !e.isPrimary || (e.target as Element).closest('button'))return;
    const move=start();
    if(!move)return;
    el.setPointerCapture(active=e.pointerId);
    window.addEventListener('blur',stop);
    el.classList.add('moving');
    el.onpointermove=p=>{if(p.pointerId===active)move(p.clientX-e.clientX,p.clientY-e.clientY)};
  };
  return stop;
}
