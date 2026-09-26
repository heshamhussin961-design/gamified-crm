import { Platform } from 'react-native';
import { BASE_URL } from './api';

/* ══════════════════════════════════════════════════════════════════
 *  ⚠️ ليه الملف ده موجود
 * ══════════════════════════════════════════════════════════════════
 *
 *  لما التطبيق كرش عند الفتح، مكانش فيه **أي** طريقة نعرف بيها السبب.
 *  اضطرينا نطلب من حسين يجيب تقرير الكراش من إعدادات الآيفون يدويًا،
 *  والتقرير ده بيقول «استثناء اترمى» من غير ما يقول **أنهي** استثناء
 *  ولا في أنهي سطر — لأن الكود متجرّد من الرموز في البناء النهائي.
 *
 *  دورة كاملة: بناء (٢٠ دقيقة) → تجربة → «لسه بيكرش» → تخمين تاني.
 *  اتكررت ٣ مرات.
 *
 *  الهاندلر ده بيمسك أي خطأ جافاسكريبت قاتل **قبل** ما التطبيق يموت،
 *  ويبعته لنفس المسار اللي بيستقبل أخطاء الويب (`/api/_clientlog`)،
 *  فالسبب بيبقى مكتوب بالنص عندنا على السيرفر بدل التخمين.
 *
 *  ⚠️ بيبعت **بالتزامن مع** السلوك الأصلي — الهاندلر القديم بيتنده
 *  بعدها زي ما هو. ده مبلّغ، مش معالج: مش بيمنع الكراش ولا بيداريه.
 * ══════════════════════════════════════════════════════════════════ */

let installed = false;

export function installCrashReporter() {
  if (installed) return;
  installed = true;

  const g = global;
  if (!g || !g.ErrorUtils || typeof g.ErrorUtils.setGlobalHandler !== 'function') return;

  const previous = g.ErrorUtils.getGlobalHandler && g.ErrorUtils.getGlobalHandler();

  g.ErrorUtils.setGlobalHandler((error, isFatal) => {
    try {
      // ⚠️ من غير `keepalive` الطلب بيتلغي لحظة ما العملية تموت —
      // وده بالظبط اللي بيحصل في كراش قاتل، يعني البلاغ مايوصلش أبدًا.
      fetch(`${BASE_URL}/api/_clientlog`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        keepalive: true,
        body: JSON.stringify({
          kind: 'js-crash',
          fatal: !!isFatal,
          message: String((error && error.message) || error || '').slice(0, 500),
          stack: String((error && error.stack) || '').slice(0, 1500),
          platform: Platform.OS,
          osVersion: Platform.Version,
          at: new Date().toISOString(),
        }),
      }).catch(() => {});
    } catch { /* المبلّغ ما يرميش */ }

    if (previous) previous(error, isFatal);
  });
}
