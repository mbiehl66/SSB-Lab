/* Added by the Rust program before the page's own scripts. The settings that the
   page keeps in this browser are also kept on the radio computer, so that every
   laptop starts with those used last. What belongs to one computer or browser
   stays here. */
(()=>{
const known={/*known*/};
const here=['ssbRemoteMicId','ssbLastInputDevice','ssbLastInputDeviceName','ssbLastDpdfFailure','ssbDpdfTimingTraceV2','ssbAudioRouteV1'];
const shared=key=>key.startsWith('ssb')&&!here.includes(key);
let store;try{store=window.localStorage;}catch(e){return;}
const set=Storage.prototype.setItem,remove=Storage.prototype.removeItem,page=Array.from(crypto.getRandomValues(new Uint8Array(9)),b=>b.toString(16).padStart(2,'0')).join('');
let changes={},timer=null;
function apply(values){
 for(const [key,value] of Object.entries(values)){
  if(!shared(key)||key in changes)continue;
  try{value===null?remove.call(store,key):set.call(store,key,value);}catch(e){}
 }
}
function flush(leaving){
 clearTimeout(timer);timer=null;const body=JSON.stringify(changes);if(body==='{}')return;const sent=changes;changes={};
 const target='/native/settings?page='+page;
 if(leaving){navigator.sendBeacon(target,new Blob([body],{type:'application/json'}));return;}
 fetch(target,{method:'POST',headers:{'Content-Type':'application/json'},body}).then(r=>{if(!r.ok&&r.status!==400)throw Error();}).catch(()=>{changes={...sent,...changes};if(!timer)timer=setTimeout(flush,5000);});
}
function changed(key,value){if(!shared(key))return;changes[key]=value;if(!timer)timer=setTimeout(flush,400);}
apply(known);
// Settings from before the program kept them.
for(let i=0;i<store.length;i++){const key=store.key(i);if(shared(key)&&!(key in known))changed(key,store.getItem(key));}
Storage.prototype.setItem=function(key,value){
 const same=this===store&&this.getItem(key)===String(value);
 set.call(this,key,value);if(this===store&&!same)changed(String(key),String(value));
};
Storage.prototype.removeItem=function(key){
 const had=this===store&&this.getItem(key)!==null;
 remove.call(this,key);if(had)changed(String(key),null);
};
addEventListener('pagehide',()=>flush(true));
window.ssbShared={page,apply};
})();
