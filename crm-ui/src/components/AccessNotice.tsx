import { systemText, t } from '../i18n';
import { useEffect, useState } from 'react';
import { Alert } from 'antd';
import { api } from '../api';

export function AccessNotice() {
  const [access, setAccess] = useState<{ read_only?: boolean; reason?: string } | null>(null);
  useEffect(() => {
    let alive = true;
    const refresh = () => api<any>('/api/access').then(value => { if (alive) setAccess(value); }).catch(() => undefined);
    void refresh();
    const timer = window.setInterval(refresh, 60000);
    return () => { alive = false; window.clearInterval(timer); };
  }, []);
  return access?.read_only ? <Alert type="warning" showIcon style={{ marginBottom: 12 }} message={systemText(access.reason) || t("النظام متاح للعرض فقط")} description={t("تقدر تعرض بياناتك وتنزّل ملفاتك. التعديل وتنفيذ المساعدين يرجعوا بعد تفعيل الاشتراك من مسؤول النظام.")} /> : null;
}
