"""Only invalidation hints cross the WebSocket. Data remains in authenticated REST."""
import asyncio
import logging
from asgiref.sync import async_to_sync
from django.conf import settings
from django.db import transaction
logger=logging.getLogger('sahago.realtime')

def notify_after_commit(user_id):
    if not settings.REALTIME_ENABLED:return
    def send():
        try:
            from channels.layers import get_channel_layer
            layer=get_channel_layer()
            if layer:async_to_sync(layer.group_send)(f'user.{user_id}',{'type':'refresh.event'})
        except Exception:
            # A missed hint must never roll back or falsify an already committed order.
            logger.warning('No se pudo publicar aviso; continúa respaldo HTTP',exc_info=True)
    transaction.on_commit(send)

if settings.REALTIME_ENABLED:
    from channels.generic.websocket import AsyncJsonWebsocketConsumer
    from channels.db import database_sync_to_async
    from rest_framework.authtoken.models import Token
    from .security import token_expired
    @database_sync_to_async
    def valid_user(key):
        if not isinstance(key,str) or len(key)!=40:return None
        token=Token.objects.select_related('user').filter(key=key,user__is_active=True).first()
        return token.user_id if token and not token_expired(token) else None
    class EventConsumer(AsyncJsonWebsocketConsumer):
        async def connect(self):
            self.user_id=None;self.key=None;self.group=None
            await self.accept()
            self.auth_deadline=asyncio.create_task(self.expire_unauthenticated())
        async def expire_unauthenticated(self):
            await asyncio.sleep(5)
            if not self.user_id:await self.close(code=4401)
        async def receive(self,text_data=None,bytes_data=None,**kwargs):
            if not text_data or len(text_data)>512:await self.close(code=4400);return
            try:await super().receive(text_data=text_data,bytes_data=bytes_data,**kwargs)
            except (ValueError,TypeError):await self.close(code=4400)
        async def receive_json(self,content,**kwargs):
            if not isinstance(content,dict):await self.close(code=4400);return
            if not self.user_id:
                if content.get('type')!='auth':await self.close(code=4401);return
                key=content.get('token');uid=await valid_user(key)
                if not uid:await self.close(code=4401);return
                self.key=key;self.user_id=uid;self.group=f'user.{uid}'
                await self.channel_layer.group_add(self.group,self.channel_name)
                self.auth_deadline.cancel();await self.send_json({'type':'ready'});return
            if content.get('type')!='ping':await self.close(code=4400);return
            if await valid_user(self.key)!=self.user_id:await self.close(code=4401);return
            await self.send_json({'type':'pong'})
        async def refresh_event(self,event):
            if not self.user_id or await valid_user(self.key)!=self.user_id:await self.close(code=4401);return
            await self.send_json({'type':'refresh'})
        async def disconnect(self,code):
            if getattr(self,'auth_deadline',None):self.auth_deadline.cancel()
            if getattr(self,'group',None):await self.channel_layer.group_discard(self.group,self.channel_name)
