from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.core.cache import cache
from django.views.decorators.http import require_GET
@require_GET
def health(request):
    try:
        with connection.cursor() as cursor:cursor.execute('SELECT 1');cursor.fetchone()
        if settings.REDIS_URL:cache.set('healthcheck',1,timeout=5);assert cache.get('healthcheck')==1
    except Exception:return JsonResponse({'status':'unavailable'},status=503)
    return JsonResponse({'status':'ok'})
@require_GET
def runtime(request):return JsonResponse({'realtime':settings.REALTIME_ENABLED})
