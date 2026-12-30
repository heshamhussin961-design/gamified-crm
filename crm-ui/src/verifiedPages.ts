/** Results are compared within the same resource and filter set. */
export type Cursor = { page: number; size: number; count: number; revision: string };
export function nextPath(base: string, cursor: Cursor) {
  const params = new URLSearchParams({
    page: String(cursor.page), per_page: String(cursor.size), expected_revision: cursor.revision,
  });
  return base + (base.includes('?') ? '&' : '?') + params;
}

export function checkedPage(data: any, kind: 'documents' | 'revenues', expected?: Cursor) {
  const rows: any[] = data?.[kind];
  const fail = () => { throw new Error('Incomplete page'); };
  if (!Array.isArray(rows)) return fail();
  const ids = new Set<string>();
  for (const row of rows) {
    const id = String(row?.id ?? '');
    if (!id || ids.has(id)) return fail();
    ids.add(id);
  }
  const declared = kind === 'documents' ? data.total : data.count;
  // Older single responses may omit paging fields. Never infer missing follow-up pages.
  const legacy = data.page == null && data.per_page == null && data.revision == null;
  if (legacy && !expected && (declared == null || declared === rows.length)) {
    return { rows, cursor: null };
  }
  const { page, per_page: size, revision } = data;
  if (!Number.isSafeInteger(declared) || declared < 0 ||
      !Number.isSafeInteger(size) || size <= 0 || page !== (expected?.page ?? 1) ||
      typeof revision !== 'string' || !revision ||
      (expected && (expected.revision !== revision || expected.count !== declared || expected.size !== size)) ||
      rows.length !== Math.min(size, declared - (page - 1) * size)) return fail();
  return { rows, cursor: { page, size, count: declared, revision } as Cursor };
}

export async function allRevenues(path: string, data: unknown, load: (path: string) => Promise<unknown>, current: () => boolean) {
  const { rows, cursor } = checkedPage(data, 'revenues');
  if (!cursor || rows.length === cursor.count) return rows;
  const results = [...rows];
  const ids = new Set(rows.map(r => String(r.id)));
  for (let page = 2; results.length < cursor.count; page++) {
    if (!current()) return [];
    const next = { ...cursor, page };
    const batch = checkedPage(await load(nextPath(path, next)), 'revenues', next);
    for (const row of batch.rows) {
      const key = String(row.id);
      if (ids.has(key)) throw new Error('Repeated row');
      ids.add(key);
      results.push(row);
    }
  }
  return results;
}
