// Loaded with ensureLib only when the editor opens. The list and send dialog stay on the main page.
async function startOfferEditor(){
  _of.turn = (_of.turn || 0) + 1;
  _of.picked.clear();
  _of.versions = new Map();
  ['of-title','of-cname','of-cphone','of-cemail','of-note','of-disc','of-discnote','of-valid','of-search'].forEach(id=>{ const el=$('#'+id); if(el) el.value=''; });
  $('#of-plan-rows').innerHTML = '';
  document.getElementById('offer-modal')?.classList.remove('hidden');
  $('#of-lead').options.length = 1;
  window._ofLeads = [];
  renderOfferPicker();
  try {
    const turn = _of.turn;
    const d = await api('/api/leads?per_page=200');
    if (turn !== _of.turn) return;
    window._ofLeads = d.leads || [];
    window._ofLeads.forEach(l => $('#of-lead').add(new Option([l.name, l.phone].filter(Boolean).join(' · '), l.id)));
  } catch(e){ toast(e.message, 'error'); }
}
function hideOfferModal(){ ++_of.turn; clearTimeout(_of.timer); document.getElementById('offer-modal')?.classList.add('hidden'); }
function offerLeadPicked(){
  const id = $('#of-lead').value;
  const l = (window._ofLeads||[]).find(x=>x.id===id);
  if (l) { $('#of-cname').value = l.name||''; $('#of-cphone').value = l.phone||''; $('#of-cemail').value = l.email||''; }
}
function renderOfferPicker(){
  const query = ($('#of-search').value || '').trim();
  const search = query ? '&search=' + encodeURIComponent(query) : '';
  const turn = _of.turn;
  const version = _of.version = (_of.version || 0) + 1;
  clearTimeout(_of.timer);
  $('#of-picker').textContent = '…';
  $('#of-count').textContent = String(_of.picked.size);
  _of.timer = setTimeout(async () => {
    const results = await Promise.allSettled([
      api('/api/listings?offerable=1&per_page=200' + search),
      api('/api/offplan?offerable=1' + search),
    ]);
    if (turn !== _of.turn || version !== _of.version) return;
    const [units, projects] = results.map(r => r.status === 'fulfilled' ? r.value : {});
    _of.listings = [
      ...(units.listings || []).slice(0,80).map(l => ({...l, key:'u:' + l.id})),
      ...(projects.projects || []).slice(0,80).map(p => ({...p, key:'p:' + p.id, title:p.name, price:p.price_from})),
    ];
    _of.failed = results.some(r => r.status === 'rejected');
    drawOfferPicker();
  }, query ? 300 : 0);
}
function drawOfferPicker(){
  $('#of-count').textContent = String(_of.picked.size);
  const warn = _of.failed ? '<div role="alert">تعذر التحقق من بيانات العرض</div>' : '';
  $('#of-picker').innerHTML = warn + (_of.listings.map(l => {
    const selected = _of.picked.has(l.key);
    const details = [l.reference_number, l.location, l.price_source, l.price_as_of && fmtDate(l.price_as_of)].filter(Boolean);
    return `<button type="button" aria-pressed="${selected}" class="of-pick ${selected?'sel':''}" ${__on('click', () => toggleOfferPick(l.key))}>
      <span>${esc(l.title||'عقار')}<br><small>${esc(details.join(' · '))}</small></span>
      <span>${l.key.startsWith('p:')?'سعر يبدأ من ':''}${Number(l.price).toLocaleString()} ${esc(l.currency||'AED')}</span>
      <span>${selected?'✅':'⬜'}</span></button>`;
  }).join('') || (warn ? '' : '<div>لا توجد عقارات</div>'));
}
function toggleOfferPick(key){
  if (_of.picked.has(key)) {
    _of.picked.delete(key);
    _of.versions.delete(key);
  } else {
    const item = _of.listings.find(l => l.key === key);
    if (!item) return;
    _of.picked.add(key);
    _of.versions.set(key, item.updated_at ?? null);
  }
  drawOfferPicker();
}
function addPlanRow(){
  const wrap = $('#of-plan-rows');
  const div = document.createElement('div');
  div.className = 'grid grid-cols-4 gap-2';
  div.innerHTML = `<input class="input pl-label" placeholder="الدفعة (مقدم)" />
    <input class="input pl-pct" type="number" min="0" max="100" placeholder="%" />
    <input class="input pl-amt" type="number" min="0" placeholder="المبلغ" />
    <div style="display:flex;gap:4px;"><input class="input pl-due" placeholder="الموعد" style="flex:1;" />
    <button type="button" ${__on('click', function (event) { this.closest('.grid').remove() })} class="btn btn-ghost btn-sm" style="color:var(--color-danger);">✕</button></div>`;
  wrap.appendChild(div);
}
async function submitOffer(ev){
  ev.preventDefault();
  if (_of.saving) return;
  if (!_of.picked.size) { toast('اختر عقار واحد على الأقل', 'error'); return; }
  const plan = Array.from(document.querySelectorAll('#of-plan-rows > .grid')).map(r => ({
    label: r.querySelector('.pl-label').value || '',
    pct: parseFloat(r.querySelector('.pl-pct').value) || null,
    amount: parseFloat(r.querySelector('.pl-amt').value) || null,
    due: r.querySelector('.pl-due').value || '',
  })).filter(p => p.label || p.pct || p.amount);
  const body = {
    title: $('#of-title').value || 'عرض عقاري',
    lead_id: $('#of-lead').value || null,
    client_name: $('#of-cname').value || null,
    client_phone: $('#of-cphone').value || null,
    client_email: $('#of-cemail').value || null,
    note: $('#of-note').value || null,
    discount_pct: parseFloat($('#of-disc').value) || 0,
    discount_note: $('#of-discnote').value || null,
    valid_until: $('#of-valid').value || null,
    payment_plan: plan,
    expected_versions: Object.fromEntries([..._of.versions].map(([key, version]) => [key.slice(2), version])),
    listing_ids: [..._of.picked].filter(k=>k.startsWith('u:')).map(k=>k.slice(2)),
    offplan_ids: [..._of.picked].filter(k=>k.startsWith('p:')).map(k=>k.slice(2)),
  };
  _of.saving = true;
  const turn = _of.turn;
  try {
    const r = await api('/api/offers', { method:'POST', body });
    toast('✅ اتعمل العرض');
    loadOffers();
    if (turn !== _of.turn) return;
    hideOfferModal();
    const o = r.offer || {};
    if (o.id) openOfferSend(o.id, o.public_url || '');
  } catch(e){ toast(e.message, 'error'); }
  finally { _of.saving = false; }
}
