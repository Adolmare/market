import hashlib
import hmac
from django.conf import settings
from .models import AuditEvent

_ALLOWED_METADATA={'status','kind','business_id','order_id','document_slug','document_version','reason_code','amount','state','request_method','path_group'}

def _ip_hash(request):
    if not request: return ''
    value=request.META.get('REMOTE_ADDR','')
    if not value: return ''
    return hmac.new(settings.SECRET_KEY.encode(),value.encode(),hashlib.sha256).hexdigest()

def audit_event(action,*,request=None,actor=None,business=None,obj=None,severity='info',metadata=None):
    safe={k:v for k,v in (metadata or {}).items() if k in _ALLOWED_METADATA and isinstance(v,(str,int,float,bool,type(None)))}
    request_id=getattr(request,'sahago_request_id','') if request else ''
    return AuditEvent.objects.create(
        actor=actor or (getattr(request,'user',None) if request and getattr(request,'user',None) and request.user.is_authenticated else None),
        business=business,action=action,object_type=type(obj).__name__ if obj else '',
        object_id=str(getattr(obj,'pk','')) if obj else '',severity=severity,request_id=request_id,
        ip_hash=_ip_hash(request),metadata=safe)
