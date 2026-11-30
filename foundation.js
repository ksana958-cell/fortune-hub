/* Foundation client helpers. No external dependencies. */
window.FHFoundation=(()=>{
 'use strict';
 const REF=/^\/media\/[a-f0-9]{64}$/;
 const INLINE=/^data:image\/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$/;
 const validPoster=s=>typeof s==='string'&&(REF.test(s)||INLINE.test(s));
 let dbPromise,serial=Promise.resolve();const generation=new Map();
 function db(){if(!dbPromise)dbPromise=new Promise((resolve,reject)=>{if(!window.indexedDB)return reject(Error('IndexedDB недоступна'));const r=indexedDB.open('fortune-foundation-cache',1);r.onupgradeneeded=()=>r.result.createObjectStore('copies');r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);r.onblocked=()=>reject(Error('Кэш заблокирован другим окном'))});return dbPromise}
 async function idbWrite(key,value){const d=await db();await new Promise((resolve,reject)=>{const tx=d.transaction('copies','readwrite');tx.objectStore('copies').put(value,key);tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error||Error('Не удалось сохранить кэш'))})}
 async function idbRead(key){const d=await db();return new Promise((resolve,reject)=>{const r=d.transaction('copies','readonly').objectStore('copies').get(key);r.onsuccess=()=>resolve(r.result||null);r.onerror=()=>reject(r.error)})}
 function write(key,raw){const gen=(generation.get(key)||0)+1;generation.set(key,gen);try{localStorage.setItem(key,raw);localStorage.removeItem(key+'-idb42');return Promise.resolve(true)}catch{};
  const task=serial.catch(()=>{}).then(async()=>{if(generation.get(key)!==gen)return true;await idbWrite(key,raw);if(generation.get(key)===gen){localStorage.setItem(key+'-idb42','1');localStorage.removeItem(key)}return true});serial=task.catch(()=>{});return task;
 }
 async function read(key){if(localStorage.getItem(key+'-idb42')==='1'){const raw=await idbRead(key);if(!raw)throw Error('Большая локальная копия недоступна');return raw}return localStorage.getItem(key)}
 async function portable(state){const copy=JSON.parse(JSON.stringify(state)),cache=new Map();for(const r of copy.ratings||[]){if(!REF.test(r.poster||''))continue;if(!cache.has(r.poster)){const resp=await fetch(r.poster,{cache:'no-store',signal:typeof AbortSignal.timeout==='function'?AbortSignal.timeout(20000):undefined});if(!resp.ok)throw Error('Не удалось скачать постер: '+r.name);const blob=await resp.blob();if(!/^image\/(jpeg|png|webp)$/.test(blob.type))throw Error('Некорректный формат постера');const data=await new Promise((resolve,reject)=>{const f=new FileReader();f.onload=()=>resolve(f.result);f.onerror=()=>reject(f.error);f.readAsDataURL(blob)});cache.set(r.poster,data)}r.poster=cache.get(r.poster)}return copy}
 async function storePosters(state,upload){const copy=JSON.parse(JSON.stringify(state)),cache=new Map();for(const r of copy.ratings||[]){if(!INLINE.test(r.poster||''))continue;if(!cache.has(r.poster))cache.set(r.poster,await upload(r.poster));r.poster=cache.get(r.poster)}return copy}
 return {REF,INLINE,validPoster,write,read,portable,storePosters};
})();
