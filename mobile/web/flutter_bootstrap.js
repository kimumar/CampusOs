{{flutter_js}}
{{flutter_build_config}}
// No generated general-purpose service worker. Private web requests must be
// network-only; existing encrypted on-device vaults are not CacheStorage.
(async () => {
  if ('serviceWorker' in navigator) {
    const worker = new URL('flutter_service_worker.js', document.baseURI);
    const scope = new URL('.', document.baseURI).href;
    const legacy = item => {
      if(!item)return false;
      const url = new URL(item.scriptURL);return url.origin === worker.origin && url.pathname === worker.pathname;
    };
    try {
      for (const registration of await navigator.serviceWorker.getRegistrations()) {
        if (registration.scope !== scope) continue;
        const versions = [registration.active, registration.waiting, registration.installing].filter(Boolean);
        if (versions.length && versions.every(legacy)) {
          await registration.unregister();
        }
      }
      // Scrub only private request entries in known legacy Flutter caches. Do
      // not clear localStorage, IndexedDB, unrelated caches or public assets.
      if('caches' in window) {
        const names=await caches.keys();
        for(const name of ['flutter-app-cache','flutter-temp-cache','flutter-app-manifest']) {
          if(!names.includes(name))continue;
          const cache=await caches.open(name);
          for(const request of await cache.keys()) {
            const url=new URL(request.url);
            if(url.origin===worker.origin && /^\/(?:app|api|cv|billing|join|welcome|ambassadors|control|partners|policies|commercial|admin)(?:\/|$)/.test(url.pathname))await cache.delete(request);
          }
        }
      }
    } catch (_) {
      document.body.textContent='Campus Walk could not verify web cache safety. Close all Campus Walk tabs and reopen online.';return;
    }
    // unregister() does not detach an already controlling worker. Do not boot
    // an authenticated Flutter client under that worker in this document.
    if(legacy(navigator.serviceWorker.controller)) {
      document.body.textContent='Campus Walk has updated its web cache policy. Close all Campus Walk tabs and reopen online.';return;
    }
  }
  _flutter.loader.load();
})();
