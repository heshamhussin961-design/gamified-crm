import { useEffect, useState, useRef, useCallback } from "react";
import { pageResult } from "./workspace";
import { api } from "./context";
import { Row, joinUnique } from "./domain";
export function useRead<T = any>(path: string | null) {
  const [data, setData] = useState<T | null>(null),
    [error, setError] = useState<unknown>(),
    [loading, setLoading] = useState(true),
    [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision((x) => x + 1), []);
  useEffect(() => {
    let alive = true;
    setError(undefined);
    setLoading(true);
    setData(null);
    if (!path) {
      setLoading(false);
      return;
    }
    api<T>(path)
      .then((d) => {
        if (alive) setData(d);
      })
      .catch((e) => {
        if (alive) setError(e);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [path, revision]);
  return { data, error, loading, reload };
}
export function useDebounce<T>(value: T) {
  const [result, setResult] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setResult(value), 300);
    return () => clearTimeout(t);
  }, [value]);
  return result;
}
export function usePaged(path: string, key: string, offset = false) {
  const [rows, setRows] = useState<Row[]>([]),
    [total, setTotal] = useState(0),
    [error, setError] = useState<unknown>(),
    [loading, setLoading] = useState(false),
    [revision, setRevision] = useState(0);
  const generation = useRef(0),
    page = useRef(1),
    busy = useRef(false),
    more = useRef(true);
  const fetchPage = useCallback(
    async (reset = false) => {
      if (busy.current && !reset) return;
      if (!more.current && !reset) return;
      const g = reset ? ++generation.current : generation.current;
      if (reset) {
        page.current = 1;
        setRows([]);
        setTotal(0);
        more.current = true;
      }
      busy.current = true;
      setLoading(true);
      setError(undefined);
      try {
        const d = await api(
          path +
            (path.includes("?") ? "&" : "?") +
            (offset
              ? `offset=${(page.current - 1) * 20}&limit=20`
              : `page=${page.current}&per_page=20`),
        );
        if (g !== generation.current) return;
        const incoming = d[key] || [];
        const result = pageResult(d, page.current, offset);
        setRows((old) => result.replace ? incoming : joinUnique(old, incoming));
        setTotal(result.total);
        more.current = result.more;
        page.current = result.next;
      } catch (e) {
        if (g === generation.current) setError(e);
      } finally {
        if (g === generation.current) {
          busy.current = false;
          setLoading(false);
        }
      }
    },
    [path, key, offset],
  );
  useEffect(() => {
    void fetchPage(true);
    return () => {
      generation.current++;
      busy.current = false;
    };
  }, [fetchPage, revision]);
  return {
    rows,
    total,
    error,
    loading,
    loadMore: () => void fetchPage(),
    reload: () => setRevision((x) => x + 1),
    hasMore: more.current,
  };
}
