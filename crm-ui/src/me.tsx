import { syncNativePush } from './native';
import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { adoptLegacySession, api, hasSession } from './api';

/**
 * المستخدم الحالي + قواعد الشاشات — نفس `roleAllows` في الواجهة القديمة.
 *
 * ⚠️ ده إخفاء بس. المنع الحقيقي على السيرفر (check_role / require_*):
 * الشاشة اللي بتتخبّى هنا بيرفضها السيرفر برضه لو حد فتحها بالرابط.
 */
export type Me = {
  id: string; full_name: string; email: string; role: string; avatar_url?: string; avatar_color?: string;
  level?: number; total_xp?: number; title?: string;
  perms: { marketing?: boolean; accounts?: boolean; downloads?: boolean };
};

export { roleAllows } from './pageAccess';

export const isAdmin = (me: Me | null) => !!me && ['admin', 'owner'].includes(me.role);
export const isManager = (me: Me | null) => !!me && ['admin', 'owner', 'manager'].includes(me.role);

const Ctx = createContext<{ me: Me | null; reload: () => Promise<void>; loading: boolean }>({
  me: null, reload: async () => {}, loading: true,
});

export function MeProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const reload = useCallback(async () => {
    try {
      await adoptLegacySession();
      if (!hasSession()) { setMe(null); return; }
      const r = await api<any>('/api/me');
      setMe({ ...(r.employee || {}), perms: r.perms || {} });
      syncNativePush();
    } catch {
      setMe(null);
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    reload();
    // الدخول بيعمل تحميل كامل للصفحة، والخروج بيروح لصفحة الدخول — مفيش حدث محتاج نسمعه
    return undefined;
  }, [reload]);
  return <Ctx.Provider value={{ me, reload, loading }}>{children}</Ctx.Provider>;
}

export const useMe = () => useContext(Ctx);
