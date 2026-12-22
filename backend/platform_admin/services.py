from django.utils import timezone
from .models import Subscription,PlatformSettings,Revenue

def active_subscription(business,now=None):
    now=now or timezone.now()
    return Subscription.objects.select_related('plan').filter(business=business,active=True,starts_at__lte=now,ends_at__gt=now).order_by('-starts_at','-pk').first()

def commission_rate(business):
    sub=active_subscription(business)
    if sub: return sub.plan.commission_bps
    row=PlatformSettings.objects.filter(pk=1).first()
    return row.default_commission_bps if row else 0

def commission_amount(total,delivery,bps):
    return max(0,total-delivery)*bps//10000

def record_delivered(order):
    # One entry per delivered order, no charge on historical orders until explicitly reconciled.
    rate=commission_rate(order.business)
    return Revenue.objects.get_or_create(order=order,defaults={'business':order.business,'kind':Revenue.Kind.COMMISSION,'amount':commission_amount(order.total,order.delivery_fee,rate),'rate_bps':rate})[0]
