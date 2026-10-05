/**
 * nonce الـCSP لستايلات antd (CSS-in-JS بيحط <style> وقت التشغيل).
 * nginx بيحطه في index.html وفي هيدر الـCSP بنفس القيمة لكل طلب — كده
 * `style-src` مابقاش محتاج 'unsafe-inline' (تقرير المراجعة ٥ أكتوبر، WORK_REMAINING §٩).
 * في التطوير (vite) القيمة بتفضل placeholder → مفيش nonce ومفيش CSP أصلاً.
 */
const raw = document.querySelector<HTMLMetaElement>('meta[name="csp-nonce"]')?.content || '';
export const cspNonce = raw && raw !== '__CSP_NONCE__' ? raw : undefined;

// مكتبات صغيرة جوّه antd (أيقونات @ant-design/icons، قياس الـscrollbar في rc-util، rc-motion)
// بتحط <style> من غير ما تقرا الـnonce من ConfigProvider. أي <style> **كودنا** بيضيفه
// عن طريق DOM بياخد الـnonce هنا قبل ما يدخل الصفحة. ده مايفتحش ثغرة: script-src متشدّد
// (أي كود هنا كودنا)، و<style> جاي من HTML محقون (innerHTML/الباك إند) مابيعدّيش من هنا
// فبيفضل ممنوع — وده الهدف من شيل 'unsafe-inline'.
if (cspNonce) {
  const tag = <T extends Node>(n: T): T => {
    if (n instanceof HTMLStyleElement && !n.nonce) n.setAttribute('nonce', cspNonce);
    return n;
  };
  const append = Node.prototype.appendChild;
  const insert = Node.prototype.insertBefore;
  Node.prototype.appendChild = function <T extends Node>(this: Node, n: T): T { return append.call(this, tag(n)) as T; };
  Node.prototype.insertBefore = function <T extends Node>(this: Node, n: T, ref: Node | null): T { return insert.call(this, tag(n), ref) as T; };
}
