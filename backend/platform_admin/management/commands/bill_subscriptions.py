"""Explicit monthly billing ledger; does not charge cards or accounts."""
from datetime import datetime,date
from zoneinfo import ZoneInfo
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from platform_admin.models import Subscription,Revenue
class Command(BaseCommand):
    help='Previsualiza o registra mensualidades de negocios con suscripción al inicio del mes (sin cobro automático).'
    def add_arguments(self,parser):
        parser.add_argument('--month',required=True,help='YYYY-MM')
        parser.add_argument('--apply',action='store_true',help='Registra ingresos pendientes; sin esto solo previsualiza')
    @transaction.atomic
    def handle(self,*args,**options):
        try:
            period=date.fromisoformat(options['month']+'-01');start=datetime(period.year,period.month,1,tzinfo=ZoneInfo('America/Bogota'))
        except ValueError: raise CommandError('Usa YYYY-MM')
        subs=Subscription.objects.filter(active=True,starts_at__lte=start,ends_at__gt=start).select_related('business','plan').order_by('business_id','-starts_at','-id')
        seen=set();created=0
        for s in subs:
            if s.business_id in seen:continue
            seen.add(s.business_id)
            amount=s.plan.monthly_price
            if not amount:continue
            if options['apply']:
                _,new=Revenue.objects.get_or_create(business=s.business,kind='subscription',billing_period=period,defaults={'amount':amount,'reference':f'Mensualidad {period:%Y-%m} · {s.plan.name}'})
                created+=int(new)
            self.stdout.write(f'{s.business_id} · COP {amount} · {period:%Y-%m}')
        self.stdout.write(self.style.SUCCESS(f'{created} movimientos nuevos' if options['apply'] else 'Previsualización, sin cambios.'))
