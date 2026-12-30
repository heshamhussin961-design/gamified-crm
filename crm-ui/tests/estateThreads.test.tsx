import { expect, it, vi } from 'vitest';
import { api } from '../src/api';
import { dataProvider } from '../src/providers';

vi.mock('../src/api', () => ({ api: vi.fn() }));
vi.mock('../src/i18n', () => ({ t: (text: string) => text }));

it('loads estate coworkers from the authenticated conversations endpoint with their employee IDs', async () => {
  const conversations = [{id: 'staff-a'}, {id: 'staff-b'}];
  vi.mocked(api).mockResolvedValueOnce({ conversations });
  const result = await dataProvider.getList({ resource: 'team-chat' });
  expect(api).toHaveBeenCalledWith('/api/chat/conversations');
  expect(result).toEqual({data: conversations, total: 2});
});

it('never falls back to unrelated company threads if conversations are denied', async () => {
  vi.mocked(api).mockClear().mockRejectedValueOnce(new Error('Forbidden'));
  await expect(dataProvider.getList({ resource: 'team-chat' })).rejects.toThrow('Forbidden');
  expect(api).toHaveBeenCalledTimes(1);
});
