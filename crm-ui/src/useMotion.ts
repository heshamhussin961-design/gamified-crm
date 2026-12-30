import { useSyncExternalStore } from 'react';

const key = 'barq-pause-motion';
const media = typeof window !== 'undefined' ? window.matchMedia?.('(prefers-reduced-motion: reduce)') : undefined;
const listeners = new Set<()=>void>();
let paused = false;
try { paused = localStorage.getItem(key)==='yes'; } catch { /* session only */ }

function apply() {
  if (typeof document!=='undefined') {
    document.documentElement.dataset.motion = paused || media?.matches ? 'paused' : 'on';
    document.documentElement.toggleAttribute('data-background',document.hidden);
  }
  listeners.forEach(fn=>fn());
}
apply();
media?.addEventListener?.('change', apply);
if(typeof document!=='undefined')document.addEventListener('visibilitychange',apply);
function subscribe(fn:()=>void) {
  listeners.add(fn);
  return ()=>{listeners.delete(fn);};
}
function toggle() {
  paused=!paused;
  try { localStorage.setItem(key,paused?'yes':'no'); } catch { /* session only */ }
  apply();
}
export function useMotion() {
  const state=useSyncExternalStore(subscribe,()=>media?.matches?'reduced':paused?'paused':'on',()=> 'reduced');
  return {enabled:state==='on',reduced:state==='reduced',toggle};
}
