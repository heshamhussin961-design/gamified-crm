import { t } from './i18n';
import type { AuthProvider, DataProvider } from '@refinedev/core';
import { adoptLegacySession, api, authLogin, authLogout, hasSession } from './api';

export const authProvider: AuthProvider = {
  // الدخول نفسه في صفحة الدخول (authLogin + 2FA) — هنا للتوافق مع refine بس
  login: async ({ email, password }) => {
    try {
      const r = await authLogin(email, password);
      if (r.mfa_required) return { success: false, error: { name: '2FA', message: t('اكتب كود التحقق') } };
      return { success: true, redirectTo: '/' };
    } catch {
      return { success: false, error: { name: t('فشل الدخول'), message: t('الإيميل أو الباسورد غلط') } };
    }
  },
  logout: async () => {
    await authLogout();
    return { success: true, redirectTo: '/login' };
  },
  check: async () => {
    await adoptLegacySession();
    return hasSession() ? { authenticated: true } : { authenticated: false, redirectTo: '/login' };
  },
  getIdentity: async () => {
    try {
      const me = await api<any>('/api/me');
      const e = me.employee || me;
      return { id: e.id, name: e.full_name || e.email, role: e.role };
    } catch {
      return null;
    }
  },
  onError: async (error) => (error?.status === 401 ? { logout: true, redirectTo: '/login' } : {}),
};

// كل resource ليه شكل رد مختلف من Flask — الترجمة هنا في مكان واحد.
export const dataProvider: DataProvider = {
  getApiUrl: () => '/api',

  getList: async ({ resource, pagination, filters }) => {
    if (resource === 'leads') {
      const page = pagination?.currentPage ?? 1;
      const per = pagination?.pageSize ?? 25;
      const qs = new URLSearchParams({ page: String(page), per_page: String(per) });
      for (const f of filters ?? []) {
        if ('field' in f && f.value !== undefined && f.value !== null && f.value !== '') {
          qs.set(f.field === 'q' ? 'search' : f.field, String(f.value));
        }
      }
      const d = await api<any>('/api/leads?' + qs.toString());
      const rows = d.leads || [];
      return { data: rows, total: typeof d.total === 'number' ? d.total : rows.length };
    }
    if (resource === 'team-chat') {
      const d = await api<any>('/api/team-chat');
      const rows = (d.threads || []).map((t: any) => ({ id: t.phone, ...t }));
      return { data: rows, total: rows.length };
    }
    throw new Error(t('resource مش متوصّل: ') + resource);
  },

  getOne: async ({ resource, id }) => {
    if (resource === 'leads') {
      const d = await api<any>('/api/leads/' + id);
      return { data: { ...d.lead, _notes: d.notes || [], _messages: d.messages || [], _actions: d.actions || [] } };
    }
    throw new Error(t('resource مش متوصّل: ') + resource);
  },

  update: async ({ resource, id, variables }) => {
    if (resource === 'leads') {
      await api('/api/leads/' + id, { method: 'PATCH', body: variables });
      return { data: { id, ...(variables as object) } as any };
    }
    throw new Error(t('resource مش متوصّل: ') + resource);
  },

  create: async () => {
    throw new Error(t('مش متوصّل لسه'));
  },
  deleteOne: async () => {
    throw new Error(t('مش متوصّل لسه'));
  },
};
