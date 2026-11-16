'use strict';
document.getElementById('lang-toggle-btn').addEventListener('click', () => window.toggleLang());
document.title = window.__t(document.title);
const statusBox = document.getElementById('status');
const prepare = document.getElementById('prepare');
const activate = document.getElementById('activate');
const password = document.getElementById('password');
async function call(method, body) {
  const response = await fetch('/api/admin/mobile-review', {method,
    headers: {'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest'},
    ...(body ? {body: JSON.stringify(body)} : {})});
  const result = await response.json();
  if (!response.ok) throw new Error(result.message || 'تعذر تأكيد العملية');
  return result.data;
}
async function refresh() {
  const {account} = await call('GET');
  prepare.disabled = !!account;
  activate.disabled = !account;
  statusBox.textContent = account ? (account.active ? 'الحساب مفعّل. بيانات العملاء الحقيقية معزولة عنه.' : 'الحساب جاهز. حسين يدخل كلمة المرور هنا لتفعيله.') : 'الحساب لم يُجهز بعد.';
}
prepare.onclick = async () => {
  prepare.disabled = true;
  try { await call('POST'); await refresh(); }
  catch (e) {statusBox.textContent = e.message;}
};
document.getElementById('activation').onsubmit = async event => {
  event.preventDefault(); activate.disabled = true;
  try { await call('PATCH', {password: password.value}); password.value = ''; await refresh(); }
  catch (e) {password.value = ''; statusBox.textContent = e.message; activate.disabled = false;}
};
refresh().catch(e => {statusBox.textContent = e.message;});
