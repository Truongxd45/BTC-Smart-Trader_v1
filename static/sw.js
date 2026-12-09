self.addEventListener('push',event=>{
 let d={};try{d=event.data?event.data.json():{}}catch(e){}
 event.waitUntil(self.registration.showNotification(d.title||'BTC Smart Trader',{
  body:d.body||'Có cập nhật Bitcoin mới.',icon:'/static/icon-192.png',
  badge:'/static/icon-192.png',data:{url:d.url||'/'},vibrate:[150,80,150]
 }));
});
self.addEventListener('notificationclick',event=>{
 event.notification.close();
 const target=new URL(event.notification.data?.url||'/',self.location.origin).href;
 event.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(list=>{
  for(const c of list)if(c.url.startsWith(self.location.origin)&&'focus'in c)return c.focus();
  return clients.openWindow(target);
 }));
});
