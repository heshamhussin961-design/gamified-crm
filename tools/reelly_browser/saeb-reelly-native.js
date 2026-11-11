/* Read-only catalogue adapter using the website's existing ordinary API client.
 * No captured Authorization request, cookie/storage read, login, or custom refresh.
 * The site's own client maintains its existing session. Terminal failures stop us.
 */
(() => {
  if (location.origin !== 'https://find.reelly.io') return;
  let client = null, stopped = false, failure = null, build = null;
  const base = 'https://api-reelly.up.railway.app';
  const allowed = /^\/api\/internal\/projects(?:\/markers|\/\d+(?:\/(?:media|points-of-interest|payment_plan|units(?:\/statistics)?|buildings\/statistics|parkings|partnership-terms(?:\/summary)?|sales-contacts|broker-contacts|marketing-block|developer-news|onboarding-video))?)?$/;
  const parameters = new Set(['limit','offset','sorting_seed','is_recommended','bedrooms']);
  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  const reader = {
    ready: () => !!client && !stopped,
    status: () => ({ready:!!client && !stopped, failure, transport:'native_site_client', build}),
    stop: () => { stopped = true; client = null; },
    read: async path => {
      if (!client || stopped) throw Error('Authenticated project page is not ready');
      const url = new URL(path, base);
      if (url.origin !== base || !allowed.test(url.pathname) || url.username || url.password || url.hash)
        throw Error('Outside the visible project catalogue');
      for (const key of url.searchParams.keys()) if (!parameters.has(key)) throw Error('Unknown page parameter');
      let response;
      try {
        // The only capability used is the regular project's GET client.
        // Do not return its request/config objects: they can contain credentials.
        response = await client.get(url.pathname.slice(4) + url.search,
          {timeout:30000, signal:AbortSignal.timeout(30000)});
      } catch (error) {
        const status = Number(error?.response?.status) || 0;
        if ([401,403,429].includes(status)) { stopped = true; throw Error('Source access paused: '+status); }
        if (status === 404) return {status:404, data:null};
        if (status) throw Error('Project source failed: '+status);
        throw Error('Failed to fetch');
      }
      if (stopped) throw Error('Authenticated project page is not ready');
      const status = Number(response?.status);
      if ([401,403,429].includes(status)) { stopped = true; throw Error('Source access paused: '+status); }
      if (status === 404) return {status:404, data:null};
      if (status !== 200) throw Error('Project source failed: '+status);
      const encoded = JSON.stringify(response.data);
      if (!encoded || encoded.length > 20000000) throw Error('Project response exceeded size limit');
      return {status, data:JSON.parse(encoded)};
    }
  };
  Object.defineProperty(window, '__saebCatalogReader', {configurable:true, value:reader});
  async function bind(moduleId, source) {
    const id = 'saeb/read-only-catalogue/native-client';
    await new Promise((resolve,reject) => {
      const timeout = setTimeout(()=>reject(Error('Native client unavailable')),5000);
      globalThis.TURBOPACK.push([id, id, context => {
        try {
          const api = context.i(moduleId).api;
          if (typeof api?.get !== 'function' || api.defaults?.baseURL !== base+'/api')
            throw Error('Unexpected native API client');
          if (!stopped) {client = api; build = source;}
          clearTimeout(timeout); resolve();
        } catch (_) {clearTimeout(timeout); reject(Error('Native client unavailable'));}
      }]);
      globalThis.TURBOPACK.push([id, {otherChunks:[], runtimeModuleIds:[id]}]);
    });
  }
  async function discover() {
    const examined = new Set(), deadline = Date.now()+30000;
    try {
      while (!stopped && Date.now() < deadline) {
        if (globalThis.TURBOPACK && !Array.isArray(globalThis.TURBOPACK)) {
          for (const tag of document.querySelectorAll('script[src]')) {
            const url = new URL(tag.src, location.origin);
            if (url.origin !== location.origin || !/^\/_next\/static\/immutable\/chunks\/[\w-]+\.js$/.test(url.pathname) || url.search || examined.has(url.href)) continue;
            examined.add(url.href);
            // Public static code only, with cookies explicitly omitted. Never
            // inspect runtime state, token helpers, request headers, or storage.
            const response = await fetch(url.href, {credentials:'omit', cache:'force-cache', signal:AbortSignal.timeout(10000)});
            if (!response.ok) throw Error('Public client unavailable');
            const code = await response.text();
            if (code.length > 8000000) throw Error('Public client too large');
            const match = /"fetcher",0,[^\]]{1,2500}\],(\d+)\)/.exec(code);
            if (match && code.slice(Math.max(0,match.index-1500),match.index).includes('"api",0,')) {
              await bind(Number(match[1]),url.pathname); return;
            }
          }
        }
        await pause(200);
      }
      if (!stopped) failure = 'reelly_native_client_unavailable';
    } catch (_) {if (!stopped) failure = 'reelly_native_client_unavailable';}
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', discover, {once:true});
  else discover();
})();
