export function stockState(p){
  if(p.stock===null || p.stock===undefined)return 'untracked';
  if(Number(p.stock)===0)return 'empty';
  if(Number(p.stock)<=Number(p.low_stock??5))return 'low';
  return 'healthy';
}
export function inventoryMetrics(rows){return rows.reduce((a,p)=>{const s=stockState(p);a.total++;a[s]++;if(s!=='untracked')a.units+=Number(p.stock);return a},{total:0,healthy:0,low:0,empty:0,untracked:0,units:0})}
const normalize=v=>String(v??'').normalize('NFD').replace(/\p{Diacritic}/gu,'').toLowerCase();
export function filterInventory(rows,query='',filter='all',sort='name'){
 return rows.filter(p=>(filter==='all'||stockState(p)===filter)&&normalize([p.name,p.sku,p.family,p.variant].join(' ')).includes(normalize(query.trim()))).sort((a,b)=>sort==='stock'?(a.stock==null?Infinity:Number(a.stock))-(b.stock==null?Infinity:Number(b.stock))||a.name.localeCompare(b.name,'es'):a.name.localeCompare(b.name,'es'));
}
export function nextStock(p,mode,value){if(mode==='unlimited')return null;if(value===''||!Number.isInteger(Number(value)))throw Error('Ingresa una cantidad entera.');if(mode==='adjust'&&p.stock==null)throw Error('Primero establece las existencias iniciales.');const result=mode==='set'?Number(value):Number(p.stock)+Number(value);if(result<0||result>1000000000||Math.abs(Number(value))>1000000)throw Error('Cantidad fuera del rango permitido.');return result;}
