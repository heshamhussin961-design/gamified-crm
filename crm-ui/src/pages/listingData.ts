import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api';
import { t } from '../i18n';

type Page = { listings: any[]; total: number; page: number; per_page: number };
type Reader<T> = (path: string, active: () => boolean) => Promise<T>;

export async function readListingPage(path: string): Promise<Page> {
  const result = await api<Page>(path);
  const query = new URLSearchParams(path.split('?')[1]);
  const page = Number(query.get('page') || 1);
  const size = Number(query.get('per_page'));
  const expected = Math.max(0, Math.min(size, result?.total - (page - 1) * size));
  if (!Number.isSafeInteger(result?.total) || result.total < 0 || result.page !== page ||
      result.per_page !== size || !Array.isArray(result.listings) || result.listings.length !== expected) {
    throw new Error(t('تعذر تحميل العقارات'));
  }
  return result;
}

export async function readAllListings(path: string, active: () => boolean) {
  const listings: any[] = [];
  const ids = new Set<string>();
  let total: number | undefined;
  for (let page = 1; ; ++page) {
    if (!active()) throw new Error('Cancelled');
    const batch = await readListingPage(path + '&page=' + page);
    total ??= batch.total;
    // Do not silently publish a partial inventory if records shifted between pages.
    if (batch.total !== total) throw new Error(t('تعذر تحميل العقارات'));
    for (const row of batch.listings) {
      if (row.id == null || ids.has(String(row.id))) throw new Error(t('تعذر تحميل العقارات'));
      ids.add(String(row.id));
      listings.push(row);
    }
    if (listings.length === total) return { listings, total };
  }
}

export async function readProject(path: string) {
  const result = await api<{ project: any }>(path);
  const project = result?.project;
  if (!project || project._list_summary || encodeURIComponent(project.id) !== path.split('/').pop()) {
    throw new Error(t('تعذر تحميل تفاصيل المشروع'));
  }
  return project;
}

// A slower read must never replace the currently selected filters or project.
export function useCatalogRead<T>(path: string | null, read: Reader<T>, poll = 0) {
  const seq = useRef(0);
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string; loading: boolean }>({ path: null, loading: false });
  const reload = useCallback(async () => {
    const id = ++seq.current;
    const active = () => id === seq.current;
    if (!path) {
      setState({ path, loading: false });
      return;
    }
    setState(prev => ({ path, loading: true, data: prev.path === path ? prev.data : undefined }));
    try {
      const data = await read(path, active);
      if (active()) setState({ path, data, loading: false });
    } catch (e) {
      if (active()) setState({ path, error: e instanceof Error ? e.message : t('حصلت مشكلة'), loading: false });
    }
  }, [path, read]);
  useEffect(() => {
    void reload();
    const timer = path && poll ? setInterval(() => { if (!document.hidden) void reload(); }, poll) : undefined;
    return () => { ++seq.current; clearInterval(timer); };
  }, [path, poll, reload]);
  const current = state.path === path ? state : { loading: !!path, data: undefined, error: undefined };
  return { ...current, reload };
}

export function useAllListings(enabled: boolean, mode: 'selector' | 'available' | 'map' = 'selector') {
  const fields = mode === 'map' ? '' : '&fields=selector';
  const status = mode === 'available' ? '&status=available' : '';
  return useCatalogRead(enabled ? '/api/listings?per_page=200' + fields + status : null, readAllListings);
}
