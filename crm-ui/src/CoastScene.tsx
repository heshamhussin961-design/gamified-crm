import { useEffect } from 'react';
import { useMotion } from './useMotion';
import './coast-motion.css';

/** Preserve the actual Outlet and form state on history/filter changes. */
export function useWorkspaceEntrance(pathname: string) {
  const { enabled } = useMotion();
  useEffect(() => {
    if (!enabled || document.hidden) return;
    const node = document.getElementById('workspace-main');
    if (!node?.animate) return;
    const transition = node.animate(
      [{ opacity: .78, transform: 'translateY(5px)' }, { opacity: 1, transform: 'none' }],
      { duration: 220, easing: 'cubic-bezier(.16,.8,.26,1)' },
    );
    return () => transition.cancel();
  }, [pathname, enabled]);
}

export function CoastScene() {
  return <div aria-hidden="true" className="coast-scene" dir="ltr">
    <i className="coast-light"/>
    <i className="coast-haze"/>
    <i className="coast-city"/>
    <i className="coast-water"/>
    <svg className="coast-sail" viewBox="0 0 94 61" focusable="false">
      <path d="M12 46L86 43L71 52H26Z" fill="#164b47"/>
      <path d="M50 45L51 4L62 45Z" fill="#d66439"/>
      <path d="M47 41H20L48 7Z" fill="#fff8e2"/>
      <path stroke="#30756f" strokeWidth="1.5" d="M50 45V2"/>
      <path stroke="#faf8de" d="M6 54H81M6 56H35M42 56H64"/>
    </svg>
    <svg className="coast-gulls" viewBox="0 0 118 64" focusable="false" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <path d="M6 29Q16 25 23 32Q25 24 35 21M65 12Q72 10 77 16Q81 10 88 11M57 49Q64 46 70 51Q73 45 81 44"/>
    </svg>
  </div>;
}
