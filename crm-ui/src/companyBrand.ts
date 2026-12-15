declare const __CONTRACTOR_BUILD__: boolean;
export const contractorBuild = typeof __CONTRACTOR_BUILD__ !== 'undefined' && __CONTRACTOR_BUILD__;
/** Public identity is loaded before importing screens or rendering company content. */
const english = (() => { try { return localStorage.getItem('barq-lang') === 'en'; } catch { return false; } })();
export const companyBrand = { construction: contractorBuild, company_name: 'CRM', coordinator_name: english ? 'Team coordinator' : 'منسق الفريق', logo_url: '' };

export async function loadCompanyBrand() {
  try {
    const response = await fetch('/api/config', { credentials: 'same-origin', signal: AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error('Company identity unavailable');
    const value = (await response.json()).branding;
    if (value && typeof value.company_name === 'string' && value.company_name.trim()) {
      const name = english && value.company_name_en ? value.company_name_en : value.company_name;
      const coordinator = english && value.coordinator_name_en ? value.coordinator_name_en : value.coordinator_name;
      companyBrand.construction = contractorBuild || value.industry === "Construction";
      companyBrand.company_name = String(name).slice(0, 160);
      companyBrand.coordinator_name = typeof coordinator === 'string' ? coordinator.slice(0, 80) : (english ? 'Team coordinator' : 'منسق الفريق');
      companyBrand.logo_url = value.logo_url === '/api/company/brand-logo' ? value.logo_url : '';
    }
  } catch { /* Keep neutral branding; never borrow another company's identity. */ }
  document.title = `${companyBrand.company_name} ${companyBrand.construction?"ERP + CRM":"CRM"}`;
}

/** Applied to application labels only, never to customer records or chat messages. */
export function companyLabel(value: string) {
  // One pass: configured names must never be reprocessed as legacy labels.
  return value.replace(/AL SAEB|AlSaeb|Al Saeb|الصائب|Saeb|صائب/g,
    match => match === 'Saeb' || match === 'صائب' ? companyBrand.coordinator_name : companyBrand.company_name);
}
