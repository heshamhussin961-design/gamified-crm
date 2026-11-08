/** Public identity is loaded before importing screens or rendering company content. */
export const companyBrand = { company_name: 'CRM', coordinator_name: 'منسق الفريق', logo_url: '' };

export async function loadCompanyBrand() {
  try {
    const response = await fetch('/api/config', { credentials: 'same-origin', signal: AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error('Company identity unavailable');
    const value = (await response.json()).branding;
    if (value && typeof value.company_name === 'string' && value.company_name.trim()) {
      companyBrand.company_name = value.company_name.slice(0, 160);
      companyBrand.coordinator_name = typeof value.coordinator_name === 'string' ? value.coordinator_name.slice(0, 80) : 'منسق الفريق';
      companyBrand.logo_url = value.logo_url === '/api/company/brand-logo' ? value.logo_url : '';
    }
  } catch { /* Keep neutral branding; never borrow another company's identity. */ }
  document.title = `${companyBrand.company_name} CRM`;
}

/** Applied to application labels only, never to customer records or chat messages. */
export function companyLabel(value: string) {
  // One pass: configured names must never be reprocessed as legacy labels.
  return value.replace(/AL SAEB|AlSaeb|Al Saeb|الصائب|Saeb|صائب/g,
    match => match === 'Saeb' || match === 'صائب' ? companyBrand.coordinator_name : companyBrand.company_name);
}
