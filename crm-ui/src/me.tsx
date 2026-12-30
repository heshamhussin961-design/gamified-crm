import { onlineManager } from '@tanstack/react-query';
import { syncNativePush } from './native';
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { adoptLegacySession, api, hasSession } from './api';

/**
 * المستخدم الحالي + قواعد الشاشات — نفس `roleAllows` في الواجهة القديمة.
 *
 * ⚠️ ده إخفاء بس. المنع الحقيقي على السيرفر (check_role / require_*):
 * الشاشة اللي بتتخبّى هنا بيرفضها السيرفر برضه لو حد فتحها بالرابط.
 */
export type Me = {
  organization_id?: string | null;
  id: string; full_name: string; email: string; role: string; avatar_url?: string; avatar_color?: string;
  level?: number; total_xp?: number; title?: string;
  perms: { marketing?: boolean; accounts?: boolean; downloads?: boolean };
};

export { roleAllows } from './pageAccess';

export const isAdmin = (me: Me | null) => !!me && ['admin', 'owner'].includes(me.role);
export const isManager = (me: Me | null) => !!me && ['admin', 'owner', 'manager'].includes(me.role);

const Ctx = createContext<{ me: Me | null; reload: () => Promise<void>; loading: boolean; revision: number }>({
  me: null, reload: async () => {}, loading: true, revision: 0,
});

export function MeProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  // A delayed profile must not put the previous membership back on screen.
  const latest = useRef(0);
  const [revision, bump] = useState(0);
  const profile = useRef<string | null>(null);
  const apply = useCallback((next: Me | null) => {
    // A user's grants can change independently of the membership or role.
    // Fixed ordering avoids invalidating a workspace just for JSON key order.
    const identity = next ? JSON.stringify([
      next.id, next.organization_id, next.role,
      next.perms?.marketing, next.perms?.accounts, next.perms?.downloads,
    ]) : null;
    if (profile.current !== null && profile.current !== identity) {
      // Discard the previous workspace's query cache on membership changes.
      bump(n => n + 1);
      window.dispatchEvent(new Event('barq:profile-reset'));
    }
    profile.current = identity;
    setMe(next);
  }, []);
  const reload = useCallback(async () => {
    const attempt = ++latest.current;
    try {
      await adoptLegacySession();
      if (attempt !== latest.current) return;
      if (!hasSession()) { apply(null); return; }
      const r = await api<any>('/api/me', { dedupe:false });
      if (attempt !== latest.current) return;
      // A suspended browser may miss the online event. A confirmed profile
      // response must resume auth queries before a new workspace mounts.
      if (navigator.onLine && !onlineManager.isOnline()) onlineManager.setOnline(true);
      apply({ ...(r.employee || {}), perms: r.perms || {} });
      syncNativePush();
    } catch {
      if (attempt === latest.current) apply(null);
    } finally {
      if (attempt === latest.current) setLoading(false);
    }
  }, [apply]);
  useEffect(() => {
    // A suspended tab can miss a session change entirely (e.g. storage
    // unavailable). Recheck through the existing session provider. The
    // latest-attempt guard also invalidates requests from before suspension.
    const resume = () => {
      if (document.visibilityState !== 'hidden') void reload();
    };
    const restore = (event: PageTransitionEvent) => { if (event.persisted) void reload(); };
    window.addEventListener('pageshow', restore);
    window.addEventListener('focus', resume);
    window.addEventListener('online', resume);
    document.addEventListener('visibilitychange', resume);
    return () => {
      window.removeEventListener('pageshow', restore);
      window.removeEventListener('focus', resume);
      window.removeEventListener('online', resume);
      document.removeEventListener('visibilitychange', resume);
    };
  }, [reload]);
  useEffect(() => {
    reload();
    // A peer can only request a recheck. Never accept identity data from storage.
    const onPeerLogout = (event: StorageEvent) => {
      if (event.key !== 'barq:estate:session-change' || event.newValue !== 'ended') return;
      if (!hasSession()) {
        latest.current++;
        apply(null);
        setLoading(false);
        return;
      }
      void reload();
    };
    window.addEventListener('storage', onPeerLogout);
    return () => {
      latest.current++;
      window.removeEventListener('storage', onPeerLogout);
    };
  }, [apply, reload]);
  return <Ctx.Provider value={{ me, reload, loading, revision }}>{children}</Ctx.Provider>;
}

export const useMe = () => useContext(Ctx);
