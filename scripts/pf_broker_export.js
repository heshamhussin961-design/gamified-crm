/**
 * يسحب كل إعلانات وسيط من Property Finder (بيع + إيجار + تجاري) ويحفظها JSON.
 *
 * ⚠️ بيتشغّل من جهاز على خط إنترنت عادي مش من السيرفر: Property Finder
 * بيرد 403 على عناوين الداتا سنتر (اتجرّب ١٧ سبتمبر ٢٠٢٦). صفحة الوسيط
 * بترجع أول ٢٠ إعلان إيجار بس، والباقي بيتجاب من
 * `/api/pwa/property/search?filters.broker_id=…` — فبنفتح الصفحة في متصفح
 * حقيقي وبننده نفس الـAPI من جوّاها.
 *
 *   node scripts/pf_broker_export.js sky-keys-properties-llc-5365 5239 out.json
 */
const { chromium } = require('playwright-core');
const fs = require('fs');

(async () => {
  const [slug, brokerId, out] = process.argv.slice(2);
  const b = await chromium.launch({ channel: process.env.E2E_CHANNEL || 'msedge', headless: true });
  const p = await (await b.newContext({ locale: 'en-US' })).newPage();
  await p.goto(`https://www.propertyfinder.ae/en/broker/${slug}`, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await p.waitForTimeout(4000);
  const result = await p.evaluate(async (bid) => {
    const kinds = { 1: 'sale', 2: 'rent', 3: 'sale', 4: 'rent' };
    const seen = new Set(); const listings = []; const log = [];
    for (const cat of [1, 2, 3, 4]) {
      for (let page = 1; page < 30; page++) {
        const u = `/api/pwa/property/search?sorting.sort=featured&filters.category_id=${cat}&filters.furnished=all`
          + `&pagination.limit=20&pagination.page=${page}&filters.price_type=price_type_any`
          + `&filters.utilities_price_type=notSelected&filters.broker_id=${bid}&locale=en`;
        const r = await fetch(u, { headers: { accept: 'application/json' } });
        if (!r.ok) { log.push(`cat ${cat} p${page} HTTP ${r.status}`); break; }
        const j = await r.json();
        const items = (j.listings || []).map(x => x.property).filter(Boolean);
        let fresh = 0;
        for (const it of items) {
          if (seen.has(it.id)) continue;
          seen.add(it.id); fresh++;
          it._listing_type = kinds[cat]; it._category_id = cat;
          listings.push(it);
        }
        const meta = j.meta || {};
        log.push(`cat ${cat} p${page}: ${items.length} (+${fresh}) of ${meta.total_count}`);
        if (!items.length || page >= (meta.page_count || 1)) break;
        await new Promise(res => setTimeout(res, 900));
      }
    }
    // ⚠️ النسخة العربية من Property Finder نفسه (`locale=ar`): العنوان
    // والموقع والوصف مترجمين رسميًا عندهم. بنجيبها بنفس الطلبات وبنربطها
    // برقم الإعلان — من غيرها الشاشة كانت بتعرض عناوين إنجليزي لفريق
    // شغّال عربي. لو طلب فشل، الإعلان بيفضل بالإنجليزي، مش بيتشال.
    const ar = new Map();
    for (const cat of [1, 2, 3, 4]) {
      for (let page = 1; page < 30; page++) {
        const u = `/api/pwa/property/search?sorting.sort=featured&filters.category_id=${cat}&filters.furnished=all`
          + `&pagination.limit=20&pagination.page=${page}&filters.price_type=price_type_any`
          + `&filters.utilities_price_type=notSelected&filters.broker_id=${bid}&locale=ar`;
        const r = await fetch(u, { headers: { accept: 'application/json' } });
        if (!r.ok) { log.push(`ar cat ${cat} p${page} HTTP ${r.status}`); break; }
        const j = await r.json();
        const items = (j.listings || []).map(x => x.property).filter(Boolean);
        for (const it of items) {
          ar.set(String(it.id), { title: it.title || '', location: (it.location || {}).full_name || '',
                                  description: it.description || '' });
        }
        const meta = j.meta || {};
        if (!items.length || page >= (meta.page_count || 1)) break;
        await new Promise(res => setTimeout(res, 900));
      }
    }
    let withAr = 0;
    for (const it of listings) { const a = ar.get(String(it.id)); if (a) { it._ar = a; withAr++; } }
    log.push(`عربي: ${withAr} من ${listings.length}`);
    return { listings, log };
  }, brokerId);
  result.log.forEach(l => console.log(l));
  fs.writeFileSync(out, JSON.stringify({ broker_id: brokerId, slug, exported_at: new Date().toISOString(),
    listings: result.listings }));
  console.log(`✓ ${result.listings.length} إعلان → ${out}`);
  await b.close();
})();
