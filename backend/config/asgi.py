import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
from django.core.asgi import get_asgi_application
http_application=get_asgi_application()
from django.conf import settings
if settings.REALTIME_ENABLED:
    from channels.routing import ProtocolTypeRouter,URLRouter
    from channels.security.websocket import AllowedHostsOriginValidator
    from django.urls import path
    from market.realtime import EventConsumer
    application=ProtocolTypeRouter({'http':http_application,'websocket':AllowedHostsOriginValidator(URLRouter([path('ws/events/',EventConsumer.as_asgi())]))})
else:
    application=http_application
