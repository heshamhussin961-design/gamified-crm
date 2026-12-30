import { useEffect, useRef, useState } from 'react';
import { onlineManager } from '@tanstack/react-query';
import { ApartmentOutlined, SearchOutlined, ReloadOutlined } from '@ant-design/icons';
import { Alert, Button, Empty, Input, Pagination, Skeleton } from 'antd';
import { isEn, t } from '../i18n';
import { api } from '../api';
import { useMe } from '../me';
import { money } from '../hooks';

type Project = {
  id: string; name: string; developer: string; city: string; location?: string;
  total_units?: number; handover_date?: string; price_from?: number; price_to?: number;
};
type Result = { projects: Project[]; total: number; available: boolean; revision?: string };

const PAGE_SIZE = 12;
// Visible browsers without a shared storage channel also need a fresh authorization.
const DIRECTORY_RECHECK_MS = 30_000;
const DIRECTORY_TIMEOUT_MS = 10_000;
export default function SharedProjects() {
  const { me } = useMe();
  if (!me) return null;
  const scope = JSON.stringify([me.id, me.organization_id]);
  return <Directory key={JSON.stringify([scope, me.role])} scope={scope} />;
}

function Directory({scope}: {scope:string}) {
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [state, setState] = useState<{data?: Result; loading: boolean; error?: boolean}>({loading:true});
  const [attempt, setAttempt] = useState(0);
  const previous = useRef<string | undefined>(undefined);
  const reload = () => setAttempt(n => n + 1);
  // Broadcast denials only. No data or access is obtained from another tab.
  const events = useRef<BroadcastChannel | null>(null);
  const generation = useRef(0);
  const inFlight = useRef<AbortController | null>(null);
  const disconnected = useRef(false);
  const suspended = useRef(false);
  const denialKey = 'barq:directory:denied:' + scope;
  useEffect(() => {
    let bus: BroadcastChannel | null = null;
    const drop = () => {
      generation.current++;
      inFlight.current?.abort();
      previous.current = undefined;
      setState({loading:false, error:true});
    };
    if (typeof BroadcastChannel !== 'undefined') {
      try {
        bus = new BroadcastChannel('barq:directory:' + scope);
        bus.onmessage = e => { if (e.data === 'denied') drop(); };
        events.current = bus;
      } catch {
        // Restricted browser contexts still revalidate on return.
        bus?.close();
      }
    }
    const onDenial = (e: StorageEvent) => {
      if (e.key === denialKey && e.newValue === 'denied') drop();
    };
    const offline = () => {
      disconnected.current = true;
      drop();
    };
    // No cross-tab transport is guaranteed. Clear cards before suspension and
    // fence pending responses until a fresh membership check on return.
    const suspend = () => {
      suspended.current = true;
      generation.current++;
      inFlight.current?.abort();
      setState({loading:true});
    };
    const refresh = () => {
      if (document.visibilityState !== 'visible') {
        suspend();
        return;
      }
      // A frozen tab can miss the online event. Connectivity is only a
      // retry hint: no cards are shown before the server grants the read.
      if (suspended.current && navigator.onLine) disconnected.current = false;
      suspended.current = false;
      if (!disconnected.current) {
        generation.current++;
        inFlight.current?.abort();
        setState({loading:true});
        setAttempt(n => n + 1);
      }
    };
    const online = () => {
      disconnected.current = false;
      refresh();
    };
    window.addEventListener('storage', onDenial);
    window.addEventListener('offline', offline);
    window.addEventListener('online', online);
    const restored = (e: PageTransitionEvent) => { if (e.persisted) refresh(); };
    if (document.visibilityState !== 'visible') suspend();
    window.addEventListener('pagehide', suspend);
    document.addEventListener('visibilitychange', refresh);
    window.addEventListener('pageshow', restored);
    return () => {
      window.removeEventListener('storage', onDenial);
      window.removeEventListener('offline', offline);
      window.removeEventListener('online', online);
      bus?.close();
      events.current = null;
      window.removeEventListener('pagehide', suspend);
      document.removeEventListener('visibilitychange', refresh);
      window.removeEventListener('pageshow', restored);
    };
  }, [scope, denialKey]);
  useEffect(() => {
    if (disconnected.current || suspended.current) return;
    const request = ++generation.current;
    let active = true;
    const offset = (page - 1) * PAGE_SIZE;
    const params = new URLSearchParams({q:query, offset:String(offset), limit:String(PAGE_SIZE), with_revision:'1'});
    setState({loading:true});
    let timer: ReturnType<typeof setTimeout>;
    let deadline: ReturnType<typeof setTimeout>;
    const current = () => active && request === generation.current &&
      !disconnected.current && !suspended.current;
    const fetchPage = () => {
      const controller = new AbortController();
      inFlight.current = controller;
      // Clear stale cards even if the transport ignores abort or never settles.
      deadline = setTimeout(() => {
        if (!current() || controller.signal.aborted) return;
        generation.current++;
        controller.abort();
        previous.current = undefined;
        setState({loading:false, error:true});
      }, DIRECTORY_TIMEOUT_MS);
      // An older search or a previous operator must never replace the latest result.
      api<Result>('/api/shared-projects?' + params, {dedupe:false, signal:controller.signal}).then(result => {
        if (!current() || controller.signal.aborted) return;
        clearTimeout(deadline);
        // A successful server read confirms the missed reconnect. Otherwise
        // Refine can leave a new membership's auth check paused on remount.
        if (navigator.onLine && !onlineManager.isOnline()) onlineManager.setOnline(true);
        const changed = previous.current && result.revision && previous.current !== result.revision;
        previous.current = result.revision;
        if (page > 1 && (changed || offset >= result.total)) {
          setPage(1);
          return;
        }
        setState({loading:false, data:result});
        timer = setTimeout(() => {
          if (current() && document.visibilityState === 'visible') fetchPage();
        }, DIRECTORY_RECHECK_MS);
      }).catch((reason: unknown) => {
        if (!current() || controller.signal.aborted) return;
        clearTimeout(deadline);
        setState({loading:false, error:true});
        const status = (reason as {status?:number} | null)?.status;
        if (status === 401 || status === 403) {
          previous.current = undefined;
          if (events.current) {
            events.current.postMessage('denied');
          } else {
            // A transient signal for browsers without BroadcastChannel. Never persist a grant or a project.
            try {
              localStorage.setItem(denialKey, 'denied');
              localStorage.removeItem(denialKey);
            } catch {
              // The tab already hid its contents. Restricted contexts recheck on return.
            }
          }
        }
      });
    };
    fetchPage();
    return () => {
      active = false;
      clearTimeout(timer);
      clearTimeout(deadline);
      inFlight.current?.abort();
    };
  }, [page, query, attempt, denialKey]);
  const { data, loading, error } = state;
  const ready = data?.available && Array.isArray(data.projects);
  const filter = (value: string) => {
    const term = value.trim();
    if (term === query && page === 1) reload();
    else { setQuery(term); setPage(1); }
  };
  const label = t('ابحث بالمشروع أو المطوّر أو المدينة');
  return <section className="bq-library" aria-busy={loading}>
    <header className="bq-mast">
      <div><p dir="ltr">BARQ360 REAL ESTATE</p><h1>{t('المشاريع المشتركة')}</h1>
        <span>{t('دليل المشاريع المتاح لكل الشركات المشتركة. بيانات عملائك وصفقاتك خاصة بشركتك.')}</span></div>
      <ApartmentOutlined className="bq-emblem" aria-hidden="true"/>
    </header>
    <form className="bq-filter" role="search" onSubmit={e=>{e.preventDefault(); filter(search);}}>
      <Input prefix={<SearchOutlined/>} aria-label={label} placeholder={label} value={search} maxLength={96}
        allowClear onChange={e=>{setSearch(e.target.value); if(!e.target.value) filter('');}}/>
      <Button type="primary" htmlType="submit">{t('بحث')}</Button>
      <Button icon={<ReloadOutlined/>} aria-label={t('تحديث الدليل')} onClick={()=>{ if (navigator.onLine) disconnected.current=false; reload(); }} />
    </form>
    {loading ? <Skeleton active paragraph={{rows:5}}/> : error || !data ?
      <Alert type="error" showIcon message={t('تعذر تحميل الدليل. حاول مرة أخرى.')}/> :
      !ready ? <Empty description={t('لم تُعتمد نسخة الدليل بعد')}/> :
      !data.projects.length ? <Empty description={t('لا توجد مشاريع مطابقة')}/> :
      <>
        <p className="bq-count" role="status">{t('عدد المشاريع')} · {data.total.toLocaleString(isEn?'en':'ar')}</p>
        <div className="bq-shelf">{data.projects.map(p=>
          <article className="bq-sheet" key={p.id}>
            <span><bdi>{p.developer}</bdi></span>
            <h2><bdi>{p.name}</bdi></h2>
            <p><bdi>{[p.city,p.location].filter(Boolean).join(' · ')}</bdi></p>
            <dl>
              <div><dt>{t('السعر المبدئي')}</dt><dd>{p.price_from == null ? '—' : money(p.price_from)}</dd></div>
              <div><dt>{t('عدد الوحدات')}</dt><dd>{p.total_units ?? '—'}</dd></div>
              <div><dt>{t('التسليم المتوقع')}</dt><dd dir="ltr">{p.handover_date || '—'}</dd></div>
            </dl>
          </article>)}</div>
        <Pagination current={page} pageSize={PAGE_SIZE} total={data.total} onChange={setPage}
           hideOnSinglePage showSizeChanger={false} simple/>
      </>}
  </section>;
}
