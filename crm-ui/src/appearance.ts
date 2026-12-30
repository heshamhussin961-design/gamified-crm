/** Shared appearance is applied before loading the application or the login bundle. */
export type Mode = 'light' | 'dark';
const preference='barq-workspace-theme';
export function initialMode(): Mode {
  try {
    const saved=localStorage.getItem(preference);
    if (saved==='light' || saved==='dark') return saved;
  } catch { /* Private browsing can disable storage. */ }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}
export const firstMode=initialMode();
document.documentElement.dataset.theme=firstMode;
export function applyMode(mode: Mode) {
  document.documentElement.dataset.theme=mode;
  try { localStorage.setItem(preference,mode); } catch { /* Current document still updates. */ }
}
