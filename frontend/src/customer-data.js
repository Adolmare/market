import {localDay,shiftDay} from './dashboard-data.js';
export function periodRows(orders,period,selected){
  const day=selected.length===7?selected+'-01':selected;
  if(!/^\d{4}-\d{2}-\d{2}$/.test(day)||!Number.isFinite(Date.parse(day)))return [];
  const month=day.slice(0,7),year=day.slice(0,4);
  const weekStart=shiftDay(day,-((new Date(day+'T12:00:00Z').getUTCDay()+6)%7));
  const days=new Date(Date.UTC(Number(year),Number(day.slice(5,7)),0)).getUTCDate();
  const keys=period==='day'?Array.from({length:24},(_,i)=>String(i).padStart(2,'0')):period==='week'?Array.from({length:7},(_,i)=>shiftDay(weekStart,i)):period==='month'?Array.from({length:days},(_,i)=>month+'-'+String(i+1).padStart(2,'0')):Array.from({length:12},(_,i)=>year+'-'+String(i+1).padStart(2,'0'));
  const rows=keys.map(key=>({key,label:period==='day'?key+':00':period==='year'?key.slice(5):key.slice(8)+'/'+key.slice(5,7),count:0,total:0}));
  const lookup=new Map(rows.map(r=>[r.key,r]));
  for(const o of orders){const d=localDay(o.created_at);if(!d)continue;let key=d;if(period==='day'){if(d!==day)continue;key=new Intl.DateTimeFormat('en-GB',{timeZone:'America/Bogota',hour:'2-digit',hourCycle:'h23'}).format(new Date(o.created_at));}else if(period==='year')key=d.slice(0,7);const r=lookup.get(key);if(r){r.count++;if(o.status!=='cancelled')r.total+=Number(o.total)||0;}}
  return rows;
}
