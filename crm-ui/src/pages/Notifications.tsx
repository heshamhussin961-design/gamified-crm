import { Alert, Button, Card, Empty, List, Space, Typography } from 'antd';
import { useNavigate } from 'react-router';
import { roleAllows, useMe } from '../me';
import { ago, useApi } from '../hooks';
import { isEn, t } from '../i18n';

export function NotificationsPage() {
  const { me } = useMe();
  const navigate = useNavigate();
  const notices = useApi<any>('/api/my/notifications?limit=100', [], { poll: 30000 });
  return <Card title={t('كل إشعارات الشغل')} extra={<Button loading={notices.loading} onClick={notices.reload}>{t('تحديث')}</Button>}>
    {notices.error && <Alert type="error" showIcon message={notices.error} />}
    <List dataSource={notices.data?.events || []} locale={{ emptyText: <Empty description={t('لا توجد إشعارات حتى الآن')} /> }}
      renderItem={(event: any) => <List.Item actions={roleAllows(me, 'leads') && event.metadata?.lead_id ? [<Button key="lead" onClick={() => navigate(`/leads/${encodeURIComponent(event.metadata.lead_id)}`)}>{t('فتح العميل')}</Button>] : []}>
        <List.Item.Meta title={isEn ? event.title_en || t('تحديث شغل') : event.title}
          description={<Space direction="vertical"><span>{isEn ? event.message_en || '' : event.message}</span><Typography.Text type="secondary">{ago(event.created_at)}</Typography.Text></Space>} />
      </List.Item>} />
  </Card>;
}
