importScripts('/pwa.js');
self.addEventListener('install', e => e.waitUntil(self.skipWaiting()));
self.addEventListener('activate', e => e.waitUntil(clients.claim()));
self.addEventListener('fetch', e => {
  if (e.request.mode !== 'navigate' || new URL(e.request.url).origin !== location.origin) return;
  e.respondWith(fetch(e.request).catch(() => {
    const w = mobileWords(navigator.language);
    return new Response(`<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
      <meta charset="utf-8"><title>MrTor</title><body style="background:#10141d;color:white;font:18px system-ui;text-align:center;padding:15vh 1em">
      <h1>MrTor</h1><p>${w[15]}</p><a style="color:#6ef2cd" href="/">${w[16]}</a>`,
      {headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}});
  }));
});
self.addEventListener('push', event => {
  const data = event.data?.json() || {};
  const index = {complete:3,error:4,security:5}[data.kind];
  const body = data.kind === 'test' ? (pushTest[data.lang] || pushTest.en).split('|')[0] : mobileWords(data.lang)[index] || 'MrTor';
  event.waitUntil(self.registration.showNotification('MrTor', {
    body, icon:'/icon-192.png', tag:'mrtor-' + data.kind, renotify:true
  }));
});
self.addEventListener('notificationclick', event => {
  event.notification.close();
  event.waitUntil((async () => {
    const windows = await clients.matchAll({type:'window', includeUncontrolled:true});
    const page = windows.find(client => new URL(client.url).pathname === '/');
    if (page) return page.focus();
    return clients.openWindow('/');
  })());
});
