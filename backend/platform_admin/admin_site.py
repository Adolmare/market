from datetime import date,timedelta,datetime,time
from zoneinfo import ZoneInfo
from django.contrib.admin import AdminSite
from django.db.models import Sum,Count
from django.db.models.functions import TruncDate
from django.contrib.auth import get_user_model
from django.utils import timezone
from market.models import Business,Order,CourierMembership
from .models import Revenue,SupportTicket,Subscription,AuditEvent,DataSubjectRequest,PilotEnrollment,CourierWorkProfile,CourierIncidentReport,ConsumerPQRRecord

class PlatformSite(AdminSite):
    from .forms import SuperuserOTPAuthenticationForm
    login_form=SuperuserOTPAuthenticationForm
    site_header='SahaGo · Superadministración'
    site_title='SahaGo Administración'
    index_title='Centro de control de la plataforma'
    index_template='admin/platform_index.html'
    def has_permission(self,request): return super().has_permission(request) and request.user.is_superuser
    def index(self,request,extra_context=None):
        from django.contrib.admin.models import LogEntry
        tz=ZoneInfo('America/Bogota');today=timezone.now().astimezone(tz).date();start=today-timedelta(days=29);end=today;error=''
        try:
            if request.GET.get('start'):start=date.fromisoformat(request.GET['start'])
            if request.GET.get('end'):end=date.fromisoformat(request.GET['end'])
            if start>end or (end-start).days>365 or end>date(9998,12,31):raise ValueError
        except ValueError:start=today-timedelta(days=29);end=today;error='Rango inválido: máximo 366 días.'
        lo=datetime.combine(start,time.min,tzinfo=tz);hi=datetime.combine(end+timedelta(days=1),time.min,tzinfo=tz)
        orders=Order.objects.filter(created_at__gte=lo,created_at__lt=hi)
        counts=orders.values('status').annotate(count=Count('id')).order_by('status')
        revenue=Revenue.objects.filter(created_at__gte=lo,created_at__lt=hi).values('state').annotate(total=Sum('amount')).order_by('state')
        paid=Revenue.objects.filter(state='paid',paid_at__gte=lo,paid_at__lt=hi).aggregate(n=Sum('amount'))['n'] or 0
        now=timezone.now()
        metrics=[('Usuarios registrados',get_user_model().objects.count()),('Negocios',Business.objects.count()),('Sin aprobación',Business.objects.filter(approved=False).count()),('Domiciliarios vinculados',CourierMembership.objects.filter(status='accepted').values('user_id').distinct().count()),('Pedidos del periodo',orders.count()),('GMV entregado COP',orders.filter(status='delivered').aggregate(n=Sum('total'))['n'] or 0),('Tickets abiertos',SupportTicket.objects.exclude(state='closed').count()),('Suscripciones activas',Subscription.objects.filter(active=True,starts_at__lte=now,ends_at__gt=now).values('business_id').distinct().count()),('Ingresos cobrados en periodo COP',paid),('Solicitudes de privacidad abiertas',DataSubjectRequest.objects.exclude(state__in=['answered','closed']).count()),('Pilotos activos',PilotEnrollment.objects.filter(state='active').count()),('Domiciliarios activos',CourierWorkProfile.objects.filter(active=True).count()),('Incidentes de domiciliarios abiertos',CourierIncidentReport.objects.exclude(state__in=['sent','closed']).count()),('PQR abiertas',ConsumerPQRRecord.objects.exclude(state='answered').count()),('PQR vencidas',ConsumerPQRRecord.objects.filter(response_due_at__lt=timezone.localdate()).exclude(state='answered').count()),('Solicitudes de datos vencidas',DataSubjectRequest.objects.filter(due_at__lt=timezone.localdate()).exclude(state__in=['answered','closed']).count())]
        raw={x['day']:x['n'] for x in orders.annotate(day=TruncDate('created_at',tzinfo=tz)).values('day').annotate(n=Count('id'))};maximum=max([1,*raw.values()]);chart=[{'date':start+timedelta(days=i),'n':raw.get(start+timedelta(days=i),0),'width':round(raw.get(start+timedelta(days=i),0)*100/maximum)} for i in range((end-start).days+1)]
        context={'platform_metrics':metrics,'order_counts':list(counts),'revenue_totals':list(revenue),'audit_rows':LogEntry.objects.select_related('user','content_type').order_by('-action_time')[:15],'security_rows':AuditEvent.objects.select_related('actor','business').order_by('-created_at')[:20],'privacy_open':DataSubjectRequest.objects.exclude(state__in=['answered','closed']).count(),'pilot_active':PilotEnrollment.objects.filter(state='active').count(),'date_start':start.isoformat(),'date_end':end.isoformat(),'range_error':error,'chart':chart}
        return super().index(request,{**context,**(extra_context or {})})
