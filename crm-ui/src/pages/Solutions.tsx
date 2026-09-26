import { t } from '../i18n';
import { Card, Tabs } from 'antd';
import { PageTitle } from '../hooks';
import { MasterReportPage, StaffReportPage, WeeklyReportPage } from './Reports';
import { AdsPage } from './Marketing';
import { AttendancePage } from './Team';
import { AccountsPage } from './Accounts';
import { ClientVersionsPage, DatabasePage } from './Settings';

/** الأقسام: كل إدارة ولوحتها في مكان واحد (نفس «الحلول» في الواجهة القديمة). */
export function SolutionsPage() {
  return (
    <>
      <PageTitle title={t('الأقسام')} sub={t('لوحة لكل إدارة في الشركة')} />
      <Card>
        <Tabs destroyOnHidden items={[
          { key: 'm', label: t('الإدارة'), children: <MasterReportPage /> },
          { key: 's', label: t('المبيعات'), children: <><WeeklyReportPage /><StaffReportPage /></> },
          { key: 'k', label: t('التسويق'), children: <AdsPage /> },
          { key: 'a', label: t('الإدارة المساندة'), children: <AttendancePage /> },
          { key: 'f', label: t('الحسابات'), children: <AccountsPage /> },
          { key: 'i', label: t('تقنية المعلومات'), children: <><DatabasePage /><ClientVersionsPage /></> },
        ]} />
      </Card>
    </>
  );
}
