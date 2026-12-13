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

const ROLE_ALLOW: Record<string, Set<string> | null> = {
  admin: null,
  owner: null,
  manager: new Set(['dashboard', 'my-account', 'leads', 'offers', 'lead-pool', 'distribute', 'workflow', 'listings', 'owners', 'offplan',
    'developers', 'external-sales', 'map', 'archive', 'transactions', 'accounts',
    'ads', 'campaigns', 'whatsapp', 'integrations', 'bot-chats', 'team', 'attendance', 'leaderboard', 'partnerships', 'kpi',
    'weekly-report', 'master-report', 'reports-center', 'ai-report', 'emp-report', 'staff-report', 'agent-chat', 'meetings',
    'feed', 'game', 'chat', 'solutions', 'job-apps']),
  sales_agent: new Set(['dashboard', 'my-account', 'leads', 'offers', 'listings', 'owners', 'offplan', 'developers', 'transactions',
    'external-sales', 'map', 'attendance', 'leaderboard',
    'partnerships', 'agent-chat', 'meetings', 'feed', 'game', 'chat']),
  telesales: new Set(['dashboard', 'my-account', 'leads', 'offers', 'listings', 'owners', 'offplan', 'developers', 'transactions',
    'external-sales', 'map', 'attendance', 'leaderboard',
    'partnerships', 'agent-chat', 'meetings', 'feed', 'game', 'chat']),
  accountant: new Set(['dashboard', 'my-account', 'accounts', 'transactions', 'attendance', 'chat', 'feed', 'agent-chat']),
};
for (const role of ['manager', 'sales_agent', 'telesales']) ROLE_ALLOW[role]?.add('market-data');
const OWNER_ONLY = new Set(['activity', 'rental-settings']);
const MARKETING = new Set(['ads', 'campaigns']);

export function roleAllows(me: Me | null, view: string) {
  if (!me) return false;
  if (view==='construction') return ['owner','admin','manager','accountant','sales_agent'].includes(me.role);
  if (OWNER_ONLY.has(view)) return me.role === 'owner';
  if (MARKETING.has(view)) return me.perms?.marketing ?? (me.role === 'admin' || me.role === 'owner');
  // ⚠️ مش `??`: قيمة null للمالك والأدمن معناها «كل الشاشات»، و`??` كان بيحوّلها
  // لقايمة المندوب — فالمالك كان شايف قايمة مندوب.
  const s = me.role in ROLE_ALLOW ? ROLE_ALLOW[me.role] : ROLE_ALLOW.sales_agent;
  return !s || s.has(view);
}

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
