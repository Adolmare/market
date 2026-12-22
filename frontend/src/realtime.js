import {useEffect} from 'react';
export const REALTIME_EVENT='sahago:refresh';
let connected=false;
export function startPolling(fn,interval){let last=Date.now();return setInterval(()=>{if(!connected||Date.now()-last>=15000){last=Date.now();fn()}},interval)}
export function useRealtime(token){
 useEffect(()=>{if(!token)return;let active=true,socket,timer,ping,retries=0;const controller=new AbortController();
 const cleanup=()=>{connected=false;clearInterval(ping);clearTimeout(timer);if(socket){socket.onclose=null;socket.close();socket=null}};
 function connect(){if(!active)return;const protocol=location.protocol==='https:'?'wss:':'ws:';socket=new WebSocket(`${protocol}//${location.host}/ws/events/`);socket.onopen=()=>{if(!active)return;socket.send(JSON.stringify({type:'auth',token}));ping=setInterval(()=>{if(socket?.readyState===WebSocket.OPEN)socket.send(JSON.stringify({type:'ping'}))},25000)};socket.onmessage=e=>{try{const data=JSON.parse(e.data);if(data.type==='ready'||data.type==='refresh'){if(data.type==='ready')connected=true;retries=0;window.dispatchEvent(new Event(REALTIME_EVENT))}}catch{}};socket.onerror=()=>socket?.close();socket.onclose=e=>{connected=false;clearInterval(ping);if(active&&e.code!==4401)timer=setTimeout(connect,Math.min(30000,1000*2**Math.min(retries++,5)))};}
 fetch('/api/runtime/',{signal:controller.signal}).then(r=>r.ok?r.json():null).then(data=>{if(active&&data?.realtime)connect()}).catch(()=>{});
 return()=>{active=false;controller.abort();cleanup()};},[token]);
}
