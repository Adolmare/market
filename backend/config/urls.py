from django.contrib import admin
from django.urls import path, include
from .health import health,runtime
urlpatterns = [path('api/health/',health),path('api/runtime/',runtime),path('admin/',admin.site.urls),path('api/platform/',include('platform_admin.urls')),path('api/',include('market.urls'))]

from django.conf import settings
from django.conf.urls.static import static
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
