// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { App } from 'antd';
import { api } from '../src/api';
import { CommissionReceipt } from '../src/pages/CommissionReceipt';
import { t } from '../src/i18n';

vi.mock('../src/api', () => ({ api: vi.fn() }));
vi.mock('../src/hooks', () => ({ money: (v: number) => String(v) }));
const request = vi.mocked(api);
const onReview = vi.fn();
const onDone = vi.fn();
const receipt = { reference: 'EXT/A-77', duplicate: false, revenue_synced: true };
const deal = { id: 'qa-1', collected_amount: '0.10', commission_amount: '0.30', payment_status: 'partial' };

function show(txn: Record<string, unknown> = {}) {
  render(<App><CommissionReceipt txn={{ ...deal, ...txn }} onDone={onDone} onReview={onReview}
    busy={false} onPending={vi.fn()} /></App>);
  const reference = screen.getByRole('textbox', { name: t('مرجع الإيصال الخارجي') }) as HTMLInputElement;
  fireEvent.change(reference, { target: { value: '  ext/A-77  ' } });
  return {
    reference,
    input: screen.getByRole('textbox', { name: t('المبلغ اللي اتدفع') }) as HTMLInputElement,
    save: screen.getByRole('button', { name: t('سجّل') }) as HTMLButtonElement,
  };
}

afterEach(() => { cleanup(); vi.resetAllMocks(); });

it('rejects invalid precision or excess even on Enter', () => {
  const { input, save } = show();
  for (const value of ['', '0', '0.201', '0.21', '1e-1', '-.10', '12x', 'NaN']) {
    fireEvent.change(input, { target: { value } });
    fireEvent.keyDown(input, { key: 'Enter', keyCode: 13 });
    expect(save.disabled).toBe(true);
  }
  expect(request).not.toHaveBeenCalled();
});

it.each([
  { collected_amount: '0.30' },
  { collected_amount: '-5' },
  { commission_amount: null },
  { payment_status: 'cancelled' },
  { commission_amount: '10000000000000.00' },
])('blocks a closed or unavailable balance %j', fields => {
  const { input, save } = show(fields);
  expect(input.disabled).toBe(true);
  expect(save.disabled).toBe(true);
  expect(request).not.toHaveBeenCalled();
});

it.each([
  ['٠٫٢٠', '0.10', '0.10', '0.20', '0.30'],
  ['.25', null, '0.00', '0.25', '0.25'],
  ['0,15', '0.10', '0.10', '0.15', '0.25'],
])('submits exactly once and compares the displayed prior balance for %s', async (value, previous, expected, amount, result) => {
  const { input, save } = show({ collected_amount: previous });
  request.mockResolvedValueOnce({ receipt, transaction: { id: deal.id, collected_amount: result } });
  fireEvent.change(input, { target: { value } });
  await act(async () => { fireEvent.click(save); fireEvent.click(save); });
  expect(request).toHaveBeenCalledTimes(1);
  expect(request).toHaveBeenCalledWith('/api/transactions/qa-1/collect', {
    method: 'POST', body: { amount, receipt_reference: receipt.reference, expected_collected_amount: expected, add_to_previous: true },
  });
  expect(onDone).toHaveBeenCalledTimes(1);
  expect(onReview).not.toHaveBeenCalled();
});

it.each(['conflict', 'lost', 'wrong transaction', 'wrong total'])('requires review after %s', async scenario => {
  const { input, save } = show();
  if (scenario === 'conflict') request.mockRejectedValueOnce({ status: 409 });
  else if (scenario === 'lost') request.mockRejectedValueOnce(new Error('Offline'));
  else request.mockResolvedValueOnce({ receipt, transaction: {
    id: scenario === 'wrong transaction' ? 'other' : deal.id,
    collected_amount: scenario === 'wrong total' ? '0.10' : '0.30',
  } });
  fireEvent.change(input, { target: { value: '.20' } });
  await act(async () => { fireEvent.click(save); });
  expect(onDone).not.toHaveBeenCalled();
  expect(onReview).toHaveBeenCalledWith(scenario === 'conflict' ? 'conflict' : 'unconfirmed');
  expect(request).toHaveBeenCalledTimes(1);
});

it('requires an ASCII external reference and rejects truncation or unsafe case expansion', () => {
  const { input, reference, save } = show();
  fireEvent.change(input, { target: { value: '0.01' } });
  for (const value of ['', ' a ', '12', '/ABC', 'AB C', 'ßAB', 'A١٢', 'A'.repeat(65)]) {
    fireEvent.change(reference, { target: { value } });
    fireEvent.keyDown(reference, { key: 'Enter', keyCode: 13 });
    expect(save.disabled).toBe(true);
  }
  for (const value of ['a'.repeat(64), '1._/-', 'xyZ']) {
    fireEvent.change(reference, { target: { value } });
    expect(save.disabled).toBe(false);
  }
  expect(request).not.toHaveBeenCalled();
});

it.each([
  [undefined, 'unconfirmed'],
  [{ ...receipt, reference: 'OTHER-7' }, 'unconfirmed'],
  [{ ...receipt, duplicate: 'false' }, 'unconfirmed'],
  [{ ...receipt, revenue_synced: undefined }, 'unconfirmed'],
  [{ ...receipt, duplicate: true }, 'duplicate'],
  [{ ...receipt, revenue_synced: false }, 'pending'],
  [{ ...receipt, duplicate: true, revenue_synced: false }, 'duplicate-pending'],
] as const)('requires an exact ledger acknowledgment or review for %j', async (reply, reason) => {
  const { input, save } = show();
  request.mockResolvedValueOnce({ receipt: reply, transaction: {
    id: deal.id, collected_amount: reply?.duplicate === true ? '0.10' : '0.15',
  } });
  fireEvent.change(input, { target: { value: '.05' } });
  await act(async () => { fireEvent.click(save); });
  expect(onDone).not.toHaveBeenCalled();
  expect(onReview).toHaveBeenCalledWith(reason);
  expect(request).toHaveBeenCalledTimes(1);
});


const reconcileLabel = t('تسوية إيصال مسجّل');

it.each([
  ['0.30', true, 'duplicate'],
  ['0.25', false, 'duplicate-pending'],
  ['0.30', 'missing', 'not-found'],
  ['0.30', 'conflict', 'conflict'],
  ['0.30', 'unexpected', 'unconfirmed'],
])('reconciles only a previous receipt at balance %s and reply %s', async (previous, result, review) => {
  const { reference, input, save } = show({ collected_amount: previous });
  const reconcile = screen.getByRole('button', { name: reconcileLabel }) as HTMLButtonElement;
  expect(reference.disabled).toBe(false);
  expect(input.disabled).toBe(previous === '0.30');
  expect(save.disabled).toBe(true);
  fireEvent.change(reference, { target: { value: 'xx' } });
  expect(reconcile.disabled).toBe(true);
  fireEvent.change(reference, { target: { value: ' ext/A-77 ' } });
  if (result === 'missing' || result === 'conflict') request.mockRejectedValueOnce({ status: result === 'missing' ? 404 : 409 });
  else request.mockResolvedValueOnce({ transaction: { id: deal.id, collected_amount: previous },
    receipt: { ...receipt, duplicate: result !== 'unexpected', revenue_synced: result !== false } });
  fireEvent.click(reconcile);
  fireEvent.click(reconcile);
  await waitFor(() => expect(onReview).toHaveBeenCalledWith(review));
  expect(request).toHaveBeenCalledTimes(1);
  expect(request).toHaveBeenCalledWith('/api/transactions/qa-1/collect', {
    method: 'POST', body: { receipt_reference: 'EXT/A-77', reconcile_only: true },
  });
  expect(onDone).not.toHaveBeenCalled();
});

it('does not reconcile without a prior credit', () => {
  show({ collected_amount: '0' });
  expect(screen.queryByRole('button', { name: reconcileLabel })).toBeNull();
});

it('a legacy collected commission with an empty stored balance cannot be collected again', () => {
  const {input,save}=show({collected_amount:null,payment_status:'collected'});
  expect(input.disabled).toBe(true);
  fireEvent.click(save);
  expect(request).not.toHaveBeenCalled();
});
