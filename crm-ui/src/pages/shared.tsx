import { useEffect, useState } from 'react';
import { api } from '../api';

let _emps: Promise<any[]> | null = null;

/** أسماء الموظفين (متخزنة مرة واحدة في الجلسة). */
export function useEmployees() {
  const [list, setList] = useState<any[]>([]);
  useEffect(() => {
    // الفشل مايتخزنش — المرة الجاية تحاول تاني بدل ما الأسماء تفضل «—» طول الجلسة
    _emps ??= api<any>('/api/employees/names').then((d) => d.employees || []).catch(() => { _emps = null; return []; });
    _emps.then(setList);
  }, []);
  return list;
}

export function empName(list: any[], id?: string | null) {
  return list.find((e) => e.id === id)?.full_name || '—';
}
