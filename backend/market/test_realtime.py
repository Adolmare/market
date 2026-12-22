from unittest import skipUnless
from django.conf import settings
from django.test import TransactionTestCase
from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from asgiref.sync import async_to_sync
@skipUnless(settings.REALTIME_ENABLED,'WebSockets no habilitados')
class RealtimeTests(TransactionTestCase):
    def test_authentication_and_private_refresh(self):
        from config.asgi import application
        from channels.testing import WebsocketCommunicator
        from channels.layers import get_channel_layer
        u=get_user_model().objects.create_user('socket-a');v=get_user_model().objects.create_user('socket-b');a_key=Token.objects.create(user=u).key;b_key=Token.objects.create(user=v).key
        async def scenario():
            headers=[(b'origin',b'http://localhost')]
            a=WebsocketCommunicator(application,'/ws/events/',headers=headers);b=WebsocketCommunicator(application,'/ws/events/',headers=headers)
            try:
                self.assertTrue((await a.connect())[0]);self.assertTrue((await b.connect())[0]);await a.send_json_to({'type':'auth','token':a_key});await b.send_json_to({'type':'auth','token':b_key});self.assertEqual(await a.receive_json_from(),{'type':'ready'});self.assertEqual(await b.receive_json_from(),{'type':'ready'});await get_channel_layer().group_send(f'user.{u.pk}',{'type':'refresh.event'});self.assertEqual(await a.receive_json_from(),{'type':'refresh'});self.assertTrue(await b.receive_nothing(timeout=.2))
            finally:await a.disconnect();await b.disconnect()
        async_to_sync(scenario)()
