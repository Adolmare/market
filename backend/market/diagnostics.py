"""API error correlation; no personal information returned or logged here."""
import logging
import uuid
from django.http import JsonResponse
from django.db import OperationalError
from django.utils.deprecation import MiddlewareMixin
logger=logging.getLogger('sahago.api')
class ApiDiagnostics(MiddlewareMixin):
    def process_request(self, request):
        request.sahago_request_id=uuid.uuid4().hex
    def process_exception(self, request, exception):
        if not request.path.startswith('/api/'): return None
        ref=request.sahago_request_id
        logger.error('API error ref=%s type=%s',ref,type(exception).__name__,exc_info=(type(exception),exception,exception.__traceback__))
        if isinstance(exception,OperationalError) and 'locked' in str(exception).lower():
            return JsonResponse({'detail':'Base de datos ocupada. Revisa Mis pedidos antes de reintentar.','request_id':ref},status=503)
        return JsonResponse({'detail':'No se pudo completar la operación. Revisa Mis pedidos antes de reintentar y comunica la referencia al soporte.','request_id':ref},status=500)
    def process_response(self,request,response):
        if request.path.startswith('/api/'):
            response['X-Request-ID']=getattr(request,'sahago_request_id','')
            response['Cache-Control']='private, no-store'
        return response
