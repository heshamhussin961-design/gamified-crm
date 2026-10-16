import { useEffect } from 'react';
import { api, ApiError } from './api';

/**
 * التحديث شبه اللحظي: سؤال واحد صغير لـ /api/live كل ٥ ثواني (والصفحة ظاهرة بس)،
 * ولما ختم موضوع يتغيّر (leads / notes / feed / workflows) الشاشات المشتركة فيه
 * بتعيد التحميل لوحدها. قبلها كل شاشة كانت بتتحمّل كاملة كل ٤٥ ثانية حتى لو مفيش جديد.
 */
export type Topic = 'leads' | 'notes' | 'feed' | 'workflows';

const subs = new Map<Topic, Set<() => void>>();
let last: Record<string, string | null> | null = null;
let timer: ReturnType<typeof setInterval> | null = null;
// ⚠️ ٧ أكتوبر: الجلسة ماتت والسؤال ده فضل شغّال كل ٥ ثواني، وكل مرة بيجرّب
// /api/auth/refresh — لحد ما السيرفر قفل الدخول نفسه بـ429. على 401 بنوقف خالص؛
// الدخول بيعمل تحميل كامل للصفحة، فبيرجع يشتغل من أول وجديد.
let stopped = false;
const EVERY = 5000;

function stop() {
  stopped = true;
  if (timer) clearInterval(timer);
  timer = null;
}

async function tick() {
  if (stopped || document.hidden) return;
  let now: Record<string, string | null>;
  try { now = (await api('/api/live')) as Record<string, string | null>; } catch (e) {
    if (e instanceof ApiError && e.status === 401) stop();
    return;
  }
  if (last) {
    for (const k of Object.keys(now) as Topic[]) {
      if (now[k] !== last[k]) subs.get(k)?.forEach((fn) => fn());
    }
  }
  last = now;
}

function ensureRunning() {
  if (timer || stopped) return;
  timer = setInterval(tick, EVERY);
  tick();
}
// راجع للتبويب بعد غياب → اسأل على طول بدل ما تستنى ٥ ثواني
document.addEventListener('visibilitychange', () => { if (timer && !document.hidden) tick(); });

export function subscribe(topics: Topic[], fn: () => void) {
  ensureRunning();
  topics.forEach((t) => { if (!subs.has(t)) subs.set(t, new Set()); subs.get(t)!.add(fn); });
  return () => topics.forEach((t) => subs.get(t)?.delete(fn));
}

/** للشاشات اللي مش بتستخدم useApi (زي جدول refine): نادي `fn` لما الموضوع يتغيّر. */
export function useLive(topics: Topic[] | undefined, fn: () => void) {
  const key = (topics || []).join(',');
  useEffect(() => {
    if (!topics?.length) return;
    return subscribe(topics, fn);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, fn]);
}
