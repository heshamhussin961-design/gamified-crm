// @vitest-environment jsdom
import { act, cleanup, renderHook, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { onlineManager } from '@tanstack/react-query';
import { MeProvider, useMe } from '../src/me';

const fake = vi.hoisted(() => ({ api: vi.fn(), present: true, reset: vi.fn() }));
vi.mock('../src/native', () => ({ syncNativePush: vi.fn() }));
vi.mock('../src/i18n', () => ({
  lang: 'ar', storedLang: () => null, langUser: () => null, setLangUser: vi.fn(), writeLang: vi.fn(),
}));
vi.mock('../src/api', () => ({
  api: fake.api, adoptLegacySession: async () => {}, hasSession: () => fake.present,
  supabase: async () => ({ auth: {
    getSession: async () => ({ data: { session: fake.present ? {} : null } }),
    onAuthStateChange: () => ({ data: { subscription: { unsubscribe: vi.fn() } } }),
  } }),
}));

const employee = { id: 'first', organization_id: 'A', role: 'owner', language: 'ar' };
beforeEach(() => {
  fake.api.mockReset().mockResolvedValue({ employee });
  fake.reset.mockReset();
  fake.present = true;
  window.addEventListener('barq:profile-reset', fake.reset);
});
afterEach(() => {
  window.removeEventListener('barq:profile-reset', fake.reset);
  cleanup();
});

async function open() {
  const hook = renderHook(useMe, { wrapper: MeProvider });
  await waitFor(() => expect(hook.result.current.me?.id).toBe('first'));
  return hook;
}

it.each([{ id: 'second' }, { organization_id: 'B' }, { role: 'sales_agent' }])(
  'invalidates pending work on profile transition %j but not ordinary refresh', async (change) => {
    const view = await open();
    await act(async () => { await view.result.current.reload(); });
    expect(fake.reset).not.toHaveBeenCalled();
    fake.api.mockResolvedValueOnce({ employee: { ...employee, ...change } });
    await act(async () => { window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })); });
    await waitFor(() => expect(view.result.current.me).toMatchObject(change));
    expect(fake.reset).toHaveBeenCalledTimes(1);
    view.unmount();
    await act(async () => { window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })); });
    expect(fake.api).toHaveBeenCalledTimes(3);
  },
);

it('drops the old profile on restored logout, not on a normal pageshow', async () => {
  const view = await open();
  fake.present = false;
  await act(async () => { window.dispatchEvent(new PageTransitionEvent('pageshow')); });
  expect(view.result.current.me?.id).toBe('first');
  await act(async () => { window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })); });
  await waitFor(() => expect(view.result.current.me).toBeNull());
  expect(fake.reset).toHaveBeenCalledTimes(1);
  expect(fake.api).toHaveBeenCalledTimes(1);
});

it('rechecks session after another window signals logout without trusting event data',async()=>{
  const view=await open();
  fake.present=false;
  await act(async()=>void window.dispatchEvent(new StorageEvent('storage',{key:'irrelevant',newValue:'ended'})));
  expect(view.result.current.me?.id).toBe('first');
  await act(async()=>void window.dispatchEvent(new StorageEvent('storage',{key:'barq:estate:session-change',newValue:'ended'})));
  expect(view.result.current.me).toBeNull();
  expect(fake.reset).toHaveBeenCalledTimes(1);
  view.unmount();
});
it('checks the current membership on a late peer notice rather than dropping a newer session',async()=>{
  const view=await open();
  fake.api.mockResolvedValue({ employee:{...employee,organization_id:'B'} });
  await act(async()=>void window.dispatchEvent(new StorageEvent('storage',{key:'barq:estate:session-change',newValue:'ended'})));
  expect(view.result.current.me?.organization_id).toBe('B');
  expect(fake.api).toHaveBeenCalledTimes(2);
  view.unmount();
});

// A window must be able to recover even if the browser suppressed storage notices.
it('retires an old profile on focus when no session marker survives', async () => {
  const view = await open();
  fake.present = false;
  await act(async () => { window.dispatchEvent(new Event('focus')); });
  expect(view.result.current.me).toBeNull();
  expect(fake.reset).toHaveBeenCalledTimes(1);
  expect(fake.api).toHaveBeenCalledTimes(1);
});

it('ignores a stale answer when focus verifies a different role and organization', async () => {
  const view = await open();
  let complete!: (answer: unknown) => void;
  fake.api.mockImplementationOnce(() => new Promise(resolve => { complete = resolve; }));
  let first!: Promise<void>;
  await act(async () => { first = view.result.current.reload(); });
  const next = { ...employee, role: 'manager', organization_id: 'B' };
  fake.api.mockResolvedValueOnce({ employee: next });
  await act(async () => { window.dispatchEvent(new Event('focus')); });
  await act(async () => { complete({ employee }); await first; });
  expect(view.result.current.me).toMatchObject(next);
  expect(view.result.current.revision).toBe(1);
  expect(fake.reset).toHaveBeenCalledTimes(1);
});

it('rechecks a temporary profile failure when the browser reconnects without losing the session', async () => {
  const view = await open();
  fake.api.mockRejectedValueOnce(Object.assign(new Error('unavailable'), { status: 503 }));
  await act(async () => { await view.result.current.reload(); });
  expect(view.result.current.me).toBeNull();
  expect(fake.present).toBe(true);
  await act(async () => { window.dispatchEvent(new Event('online')); });
  expect(view.result.current.me).toMatchObject(employee);
  expect(fake.api).toHaveBeenCalledTimes(3);
});

it('revalidates on return to visibility without leaking listeners after unmount', async () => {
  const view = await open();
  const next = { ...employee, id: 'different-user' };
  fake.api.mockResolvedValueOnce({ employee: next });
  await act(async () => { document.dispatchEvent(new Event('visibilitychange')); });
  expect(view.result.current.me).toMatchObject(next);
  view.unmount();
  await act(async () => {
    window.dispatchEvent(new Event('focus'));
    document.dispatchEvent(new Event('visibilitychange'));
    window.dispatchEvent(new Event('online'));
  });
  expect(fake.api).toHaveBeenCalledTimes(2);
});

it('retires cached workspace results when effective marketing access changes on the same role', async () => {
  const view = await open();
  fake.api.mockResolvedValueOnce({ employee, perms: { marketing: true, accounts: true } });
  await act(async () => { await view.result.current.reload(); });
  fake.reset.mockClear();
  const before = view.result.current.revision;
  fake.api.mockResolvedValueOnce({ employee, perms: { accounts: true, marketing: true } });
  await act(async () => { await view.result.current.reload(); });
  expect(fake.reset).not.toHaveBeenCalled();
  fake.api.mockResolvedValueOnce({ employee, perms: { accounts: true, marketing: false } });
  await act(async () => { await view.result.current.reload(); });
  expect(view.result.current.me?.perms.marketing).toBe(false);
  expect(view.result.current.revision).toBe(before + 1);
  expect(fake.reset).toHaveBeenCalledTimes(1);
});

it('resumes paused workspace queries only after membership is confirmed on return', async () => {
  const view = await open();
  const initial = onlineManager.isOnline();
  try {
    onlineManager.setOnline(false);
    fake.api.mockRejectedValueOnce(new Error('profile unavailable'));
    await act(async () => { await view.result.current.reload(); });
    expect(onlineManager.isOnline()).toBe(false);
    fake.api.mockResolvedValueOnce({ employee: { ...employee, organization_id: 'B' } });
    await act(async () => { document.dispatchEvent(new Event('visibilitychange')); });
    expect(view.result.current.me?.organization_id).toBe('B');
    expect(onlineManager.isOnline()).toBe(true);
  } finally {
    onlineManager.setOnline(initial);
  }
});
