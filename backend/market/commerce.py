"""Rules shared by catalog, checkout and operations; never trust client prices."""
from datetime import datetime
from zoneinfo import ZoneInfo
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from .models import Product, Order, OrderItem, Coupon, StockMovement, DeliveryZone


def now_local():
    return timezone.now().astimezone(ZoneInfo('America/Bogota'))


def is_open(business, now=None):
    if not business.enforce_hours:
        return True
    now=now or now_local()
    rule=business.weekly_hours.get(str(now.weekday()))
    previous=business.weekly_hours.get(str((now.weekday()-1)%7))
    time=now.strftime('%H:%M')
    if previous and previous[0]>previous[1] and time<previous[1]: return True
    if not rule: return False
    return (rule[0]<=time<rule[1]) if rule[0]<rule[1] else time>=rule[0]


def in_period(start,end,now=None):
    now=now or timezone.now()
    return (start is None or start<=now) and (end is None or now<end)


def effective_price(product):
    if product.price is None: return None
    if product.discount_percent and in_period(product.discount_start,product.discount_end):
        return product.price*(100-product.discount_percent)//100
    return product.price


def product_name(p):
    return f'{p.name[:147-len(p.variant)]} · {p.variant}' if p.variant else p.name


def default_fee(b):
    return settings.DELIVERY_FEE_COP if b.delivery_fee is None else b.delivery_fee


def payment_methods(b):
    return [k for k,allowed in [('cash',b.cash_enabled),('transfer',b.transfer_enabled)] if allowed]


def validate_business(b,d):
    if not b.approved or not is_open(b): raise ValidationError('El negocio no está recibiendo pedidos en este momento.')
    if d['payment_method'] not in payment_methods(b): raise ValidationError('Método de pago no habilitado por el negocio.')


def zone_fee(b,zone_id):
    zones=b.delivery_zones.filter(active=True)
    if zone_id:
        zone=zones.filter(pk=zone_id).first()
        if not zone: raise ValidationError('Zona de entrega no disponible para este negocio.')
        return zone.fee,zone.name
    if b.delivery_zones.exists(): raise ValidationError('Selecciona una zona de cobertura habilitada.')
    return default_fee(b),''


def coupon_discount(b,code,subtotal):
    code=code.strip().upper()
    if not code: return 0,''
    c=Coupon.objects.filter(business=b,code=code,active=True).first()
    if not c or not in_period(c.starts_at,c.ends_at) or subtotal<c.minimum:
        raise ValidationError('Cupón inválido, vencido o no alcanza la compra mínima.')
    return subtotal*c.percent//100,code


def check_stock(p,quantity):
    if p.stock is not None and p.stock<quantity:
        raise ValidationError(f'Existencias insuficientes: {product_name(p)}.')


def reserve_item(order,p,quantity,price):
    check_stock(p,quantity)
    tracked=p.stock is not None
    if tracked:
        p.stock-=quantity
        p.save(update_fields=['stock'])
        StockMovement.objects.create(product=p,order=order,delta=-quantity,balance=p.stock,reason='Reserva por pedido')
    return OrderItem.objects.create(order=order,product=p,name=product_name(p),quantity=quantity,unit_price=price,stock_reserved=tracked)


def restore_stock(order):
    for item in order.items.filter(stock_reserved=True).order_by('product_id'):
        p=Product.objects.select_for_update().get(pk=item.product_id)
        if p.stock is not None:
            p.stock+=item.quantity
            p.save(update_fields=['stock'])
            StockMovement.objects.create(product=p,order=order,delta=item.quantity,balance=p.stock,reason='Devolución por rechazo')
        item.stock_reserved=False
        item.save(update_fields=['stock_reserved'])


def delivery_data(order):
    try: d=order.delivery
    except ObjectDoesNotExist: return None
    return {'courier_name':d.courier.user.get_full_name() or d.courier.user.username,
            'latitude':d.latitude if order.status=='on_way' else None,'longitude':d.longitude if order.status=='on_way' else None,
            'location_at':d.location_at if order.status=='on_way' else None,
            'verified':bool(d.verified_at),'failure_reason':d.failure_reason}


def transition_order(order,new,actor=None,request=None):
    allowed={'pending':['accepted','cancelled'],'accepted':['preparing'],'preparing':['on_way'],'on_way':['delivered']}
    if new not in allowed.get(order.status,[]): raise ValidationError('Transición de estado no permitida.')
    if new=='cancelled': restore_stock(order)
    previous=order.status
    order.status=new;order.save(update_fields=['status'])
    from platform_admin.audit import audit_event
    audit_event('order.status.changed',request=request,actor=actor,business=order.business,obj=order,metadata={'status':new,'reason_code':previous})
    if new in ('delivered','cancelled'):
        from .models import Delivery
        Delivery.objects.filter(order=order).update(latitude=None,longitude=None,location_at=None)


def delivery_code(delivery):
    # Stable per assignment, private to the buyer. Never send to the courier.
    from django.utils.crypto import salted_hmac
    digest = salted_hmac('sahago.delivery.code.v1', f'{delivery.pk}:{delivery.order_id}:{delivery.verification_nonce}', algorithm='sha256').hexdigest()
    return f'{int(digest,16)%1000000:06d}'


def eligible_couriers(order):
    return order.business.couriers.filter(status='accepted', user__is_active=True).exclude(user_id=order.customer_id)
