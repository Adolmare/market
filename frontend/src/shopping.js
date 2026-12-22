import {sectionFor,detailsFor} from './catalog.js'
// Pure helpers shared by catalog and cart.
export function filterCatalog(products,query='',availability='all',sort='name'){
  const normalize=value=>String(value??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
  const text=normalize(query).trim();
  const rows=products.filter(p=>normalize(`${p.name} ${p.description??''} ${p.family??''} ${p.variant??''} ${sectionFor(p)?.label||''} ${detailsFor(p).flat().join(' ')}`).includes(text)&&(availability==='all'||p.availability===availability));
  return rows.sort((a,b)=>{
    if(sort==='name')return Number(Boolean(b.featured))-Number(Boolean(a.featured))||a.name.localeCompare(b.name,'es');
    if(a.price==null&&b.price==null)return a.name.localeCompare(b.name,'es');
    if(a.price==null)return 1;if(b.price==null)return -1;
    return (Number(a.price)-Number(b.price))*(sort==='price-desc'?-1:1)||a.name.localeCompare(b.name,'es');
  });
}
export function cartTotals(items){const subtotal=items.reduce((n,i)=>n+Number(i.product.price)*i.quantity,0);const fee=items.length?Number(items[0].product.delivery_fee??0):0;return {subtotal,fee,total:subtotal+fee,count:items.reduce((n,i)=>n+i.quantity,0)}}
export function cartStorageKey(username){return 'sahago_cart_v047:'+encodeURIComponent(username)}
export function restoreCart(storage,key='sahago_cart_v045'){try{const items=JSON.parse(storage.getItem(key)||'[]');if(!Array.isArray(items)||items.length>50)return [];const seen=new Set();return items.filter(i=>{const p=i?.product;if(!p||!Number.isSafeInteger(p.id)||p.business!==items[0]?.product?.business||p.price==null||!Number.isFinite(Number(p.price))||!Number.isInteger(i.quantity)||i.quantity<1||i.quantity>1000||seen.has(p.id))return false;seen.add(p.id);return true})}catch{return []}}

// The server remains authoritative. This helper only displays the expected amount.
export function checkoutPricing({subtotal,baseFee,config,zone,applied,signature}){
 const discount=applied?.signature===signature?Number(applied.discount||0):0;
 const chosen=config?.zones?.find(z=>String(z.id)===String(zone));
 const needsZone=Boolean(config?.zones_required&&!chosen);
 const fee=config?.zones_required?Number(chosen?.fee??0):Number(config?.fee??baseFee);
 return {discount,fee,total:subtotal+fee-discount,needsZone};
}

// Persist only an opaque key and hash of the payload (never store address/phone here).
export async function checkoutIdentity(storage, username, payload, cryptoProvider=globalThis.crypto){
 const name='sahago_checkout_v083:'+encodeURIComponent(username);
 const ordered={...payload,items:Array.isArray(payload.items)?[...payload.items].sort((a,b)=>(a.product??0)-(b.product??0)):payload.items};
 const canonical=Object.fromEntries(Object.keys(ordered).sort().map(k=>[k,ordered[k]]));
 const bytes=new TextEncoder().encode(JSON.stringify(canonical));
 const digest=await cryptoProvider.subtle.digest('SHA-256',bytes);
 const signature=Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('');
 let prior;try{prior=JSON.parse(storage.getItem(name)||'null')}catch{}
 if(prior?.signature===signature&&/^[0-9a-f-]{36}$/i.test(prior.key))return prior.key;
 const key=cryptoProvider.randomUUID();storage.setItem(name,JSON.stringify({signature,key}));return key;
}
export function clearCheckoutIdentity(storage,username){storage.removeItem('sahago_checkout_v083:'+encodeURIComponent(username))}
