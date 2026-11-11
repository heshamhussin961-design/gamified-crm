(() => {
  if (location.origin !== 'https://find.reelly.io') return;
  const base = 'https://api-reelly.up.railway.app';
  const nativeFetch = window.fetch.bind(window);
  let browserRequest = null;
  let stopped = false;
  let pendingPageReads = 0;
  let lastPageActivity = performance.now();
  const allowed = /^\/api\/internal\/projects(?:\/markers|\/\d+(?:\/(?:media|points-of-interest|payment_plan|units(?:\/statistics)?|buildings\/statistics|parkings|partnership-terms(?:\/summary)?|sales-contacts|broker-contacts|marketing-block|developer-news|onboarding-video))?)?$/;
  const wrapper = async function(input, init) {
    let candidate = null;
    let cataloguePageRead = false;
    try {
      const url = new URL(typeof input === 'string' ? input : input.url);
      cataloguePageRead = (init?.method || input?.method || 'GET') === 'GET' && url.origin === base && allowed.test(url.pathname);
      if ((init?.method || input?.method || 'GET') === 'GET' && url.origin === base && /^\/api\/internal\/projects\/\d+$/.test(url.pathname)) candidate = new Request(input, init);
    } catch (_) { /* The original website still handles its own request. */ }
    if (cataloguePageRead) { pendingPageReads++; lastPageActivity = performance.now(); }
    try {
      const response = await nativeFetch(input, init);
      // Let the website finish its own normal startup/session restoration.
      // Never start from an early successful response followed by access errors.
      if (cataloguePageRead && [401,403,429].includes(response.status)) browserRequest = null;
      if(candidate && response.status === 200)browserRequest = candidate;
      return response;
    } finally {
      if (cataloguePageRead) { pendingPageReads--; lastPageActivity = performance.now(); }
    }
  };
  window.fetch = wrapper;
  Object.defineProperty(window, '__saebCatalogReader', {configurable:true,value:{
    ready: () => !!browserRequest && !stopped && pendingPageReads === 0 && performance.now() - lastPageActivity >= 3000,
    stop: () => { stopped = true; browserRequest = null; if(window.fetch === wrapper)window.fetch = nativeFetch; },
    read: async (path) => {
      if (!browserRequest || stopped) throw Error('Authenticated project page is not ready');
      const url = new URL(path,base);
      if (url.origin !== base || !allowed.test(url.pathname)) throw Error('Outside the visible project catalogue');
      for (const key of url.searchParams.keys()) if(!['limit','offset','sorting_seed','is_recommended','bedrooms'].includes(key))throw Error('Unknown page parameter');
      const response = await nativeFetch(new Request(url.href, browserRequest), {signal:AbortSignal.timeout(30000)});
      if ([401,403,429].includes(response.status)) {stopped=true;throw Error('Source access paused: '+response.status);}
      if (response.status === 404)return {status:404,data:null};
      if (!response.ok)throw Error('Project source failed: '+response.status);
      const text = await response.text();
      if (text.length > 20000000)throw Error('Project response exceeded size limit');
      return {status:response.status,data:JSON.parse(text)};
    }
  }});
})();
