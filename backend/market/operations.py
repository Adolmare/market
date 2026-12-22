from decimal import Decimal
from django.contrib.auth import get_user_model
from django.conf import settings
from django.db import transaction, IntegrityError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from .models import Business,Product,Order,DeliveryZone,Coupon,StockMovement,CourierMembership,Delivery
from .commerce import (default_fee,is_open,payment_methods,transition_order,delivery_code,eligible_couriers)
from .communication import notify


def owner(request,pk): return get_object_or_404(Business,pk=pk,owner=request.user)

class Coordinates(serializers.Serializer):
    latitude=serializers.DecimalField(max_digits=9,decimal_places=6,min_value=Decimal("-90"),max_value=Decimal("90"),required=False,allow_null=True)
    longitude=serializers.DecimalField(max_digits=9,decimal_places=6,min_value=Decimal("-180"),max_value=Decimal("180"),required=False,allow_null=True)
    def validate(self,d):
        if (d.get('latitude') is None)!=(d.get('longitude') is None): raise ValidationError('Indica ambas coordenadas o ninguna.')
        return d

class BusinessConfig(Coordinates,serializers.ModelSerializer):
    delivery_fee=serializers.IntegerField(min_value=0,max_value=100000000,allow_null=True,required=False)
    class Meta:
        model=Business
        fields=['delivery_fee','cash_enabled','transfer_enabled','weekly_hours','enforce_hours','latitude','longitude']
    def validate(self,d):
        b=self.instance
        super().validate({'latitude':d.get('latitude',b.latitude),'longitude':d.get('longitude',b.longitude)})
        if not (d.get('cash_enabled',b.cash_enabled) or d.get('transfer_enabled',b.transfer_enabled)): raise ValidationError('Habilita al menos un método de pago.')
        rules=d.get('weekly_hours',b.weekly_hours)
        if not isinstance(rules,dict): raise ValidationError('Horario inválido.')
        import re
        for key,value in rules.items():
            if key not in list('0123456') or not isinstance(value,list) or len(value)!=2 or any(not isinstance(t,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',t) for t in value) or value[0]==value[1]: raise ValidationError('Usa una franja con inicio y fin distintos (HH:MM).')
        return d

class ZoneSerializer(serializers.ModelSerializer):
    fee=serializers.IntegerField(min_value=0,max_value=100000000)
    class Meta: model=DeliveryZone;fields=['id','name','fee','active']
    def validate_name(self,v):
        qs=DeliveryZone.objects.filter(business=self.context['business'],name=v)
        if self.instance: qs=qs.exclude(pk=self.instance.pk)
        if qs.exists(): raise ValidationError('Ya existe una zona con ese nombre.')
        return v

class CouponSerializer(serializers.ModelSerializer):
    percent=serializers.IntegerField(min_value=1,max_value=100)
    class Meta: model=Coupon;fields=['id','code','percent','minimum','starts_at','ends_at','active']
    def validate_code(self,v):
        v=v.upper().strip()
        if not v or any(c not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in v): raise ValidationError('Usa letras, números, guion o guion bajo.')
        qs=Coupon.objects.filter(business=self.context['business'],code=v)
        if self.instance: qs=qs.exclude(pk=self.instance.pk)
        if qs.exists(): raise ValidationError('Ese cupón ya existe.')
        return v
    def validate(self,d):
        start=d.get('starts_at',getattr(self.instance,'starts_at',None));end=d.get('ends_at',getattr(self.instance,'ends_at',None))
        if start and end and end<=start: raise ValidationError('La fecha final debe ser posterior al inicio.')
        return d

@api_view(['GET','PATCH'])
@transaction.atomic
def config(request,pk):
    b=owner(request,pk)
    if request.method=='PATCH': b=Business.objects.select_for_update().get(pk=b.pk)
    s=BusinessConfig(b,data=request.data,partial=True) if request.method=='PATCH' else BusinessConfig(b)
    if request.method=='PATCH': s.is_valid(raise_exception=True);s.save()
    return Response(s.data)

@api_view(['GET'])
@permission_classes([AllowAny])
def public_config(request,pk):
    b=get_object_or_404(Business,pk=pk,approved=True)
    return Response({'fee':default_fee(b),'open':is_open(b),'enforce_hours':b.enforce_hours,'weekly_hours':b.weekly_hours,'payments':payment_methods(b),'zones_required':b.delivery_zones.exists(),'zones':ZoneSerializer(b.delivery_zones.filter(active=True),many=True).data,'latitude':b.latitude,'longitude':b.longitude})

@api_view(['GET','POST','PATCH'])
@transaction.atomic
def resources(request,pk,kind):
    b=owner(request,pk)
    if request.method!='GET': b=Business.objects.select_for_update().get(pk=b.pk)
    if kind=='zones': qs=b.delivery_zones.all(); cls=ZoneSerializer
    elif kind=='coupons': qs=b.coupons.all(); cls=CouponSerializer
    else: raise ValidationError('Recurso inválido.')
    if request.method=='GET': return Response(cls(qs.order_by('id'),many=True).data)
    obj=get_object_or_404(qs,pk=serializers.IntegerField(min_value=1).run_validation(request.data.get('id'))) if request.method=='PATCH' else None
    s=cls(obj,data=request.data,partial=bool(obj),context={'business':b});s.is_valid(raise_exception=True);s.save(business=b)
    return Response(s.data,status=200 if obj else 201)

@api_view(['GET','POST'])
@transaction.atomic
def inventory(request,pk):
    b=owner(request,pk)
    if request.method=='GET':
        return Response(list(StockMovement.objects.filter(product__business=b).order_by('-id').values('id','product_id','product__name','delta','balance','reason','created_at')[:100]))
    if request.data.get('mode')=='variant':
        from .serializers import ProductSerializer
        s=ProductSerializer(data={**request.data,'availability':'available'},context={'business':b})
        s.is_valid(raise_exception=True)
        from .catalog import requires_contact
        if requires_contact(s.validated_data.get('catalog')):
            raise ValidationError('Crea servicios y consultas desde el catálogo.')
        stock=serializers.IntegerField(min_value=0,max_value=1000000).run_validation(request.data.get('initial_stock'))
        p=s.save(business=b,stock=stock)
        StockMovement.objects.create(product=p,delta=stock,balance=stock,reason='Existencias iniciales de variante')
        return Response(s.data,status=201)
    p=get_object_or_404(Product.objects.select_for_update(),pk=serializers.IntegerField(min_value=1).run_validation(request.data.get('product')),business=b)
    mode=request.data.get('mode','adjust')
    if mode=='unlimited':
        if p.orderitem_set.filter(stock_reserved=True,order__status__in=['pending','accepted','preparing','on_way']).exists(): raise ValidationError('Hay pedidos con existencias reservadas.')
        p.stock=None;p.save(update_fields=['stock']);return Response({'stock':None})
    value=serializers.IntegerField(min_value=-1000000,max_value=1000000).run_validation(request.data.get('value'))
    if mode=='set': new=value
    elif mode=='adjust' and p.stock is not None: new=p.stock+value
    else: raise ValidationError('Inicializa el inventario con una cantidad.')
    if not 0<=new<=1000000000: raise ValidationError('Saldo de inventario inválido.')
    old=p.stock or 0;p.stock=new;p.save(update_fields=['stock'])
    StockMovement.objects.create(product=p,delta=new-old,balance=new,reason='Ajuste manual' if mode=='adjust' else 'Conteo de existencias')
    return Response({'stock':new})


def membership_data(m):
    return {'id':m.id,'business':m.business_id,'business_name':m.business.name,'username':m.user.username,'name':m.user.get_full_name() or m.user.username,'status':m.status}

@api_view(['GET','POST'])
@transaction.atomic
def couriers(request,pk):
    b=owner(request,pk)
    if request.method=='GET': return Response([membership_data(m) for m in b.couriers.select_related('user','business').order_by('id')])
    username=serializers.CharField(max_length=150).run_validation(request.data.get('username'))
    u=get_object_or_404(get_user_model(),username=username,is_active=True)
    if u==request.user: raise ValidationError('Invita a otra cuenta de SahaGo.')
    m,created=CourierMembership.objects.get_or_create(business=b,user=u)
    resent=m.status=='declined'
    if resent: m.status='pending';m.save(update_fields=['status'])
    if created or resent: notify(u,b,'customer','delivery','Invitación para repartir pedidos de '+b.name)
    return Response(membership_data(m),status=201 if created else 200)

@api_view(['GET'])
def invitations(request): return Response([membership_data(m) for m in CourierMembership.objects.filter(user=request.user).select_related('business','user')])

@api_view(['POST'])
@transaction.atomic
def respond_invitation(request,pk):
    m=get_object_or_404(CourierMembership.objects.select_for_update(),pk=pk,user=request.user,status='pending')
    m.status=serializers.ChoiceField(choices=['accepted','declined']).run_validation(request.data.get('status'));m.save(update_fields=['status'])
    notify(m.business.owner,m.business,'seller','delivery',f'{m.user.username}: invitación {m.get_status_display()}')
    if m.status=='accepted':
        for o in m.business.orders.filter(status__in=['accepted','preparing'],delivery__isnull=True).exclude(customer=m.user):
            notify(m.user,m.business,'customer','delivery',f'Domicilio disponible #{o.id} en {m.business.name}')
    return Response(membership_data(m))

def notify_available(o):
    for m in eligible_couriers(o).select_related('user'):
        notify(m.user,o.business,'customer','delivery',f'Domicilio disponible #{o.id} en {o.business.name}')


@api_view(['GET'])
def courier_offers(request):
    qs=Order.objects.filter(business__couriers__user=request.user,business__couriers__status='accepted',status__in=['accepted','preparing'],delivery__isnull=True).exclude(customer=request.user).select_related('business').order_by('-id')
    # No customer address, phone, coordinates or PIN before claim.
    return Response([{'order':o.pk,'business':o.business.name,'pickup':o.business.address,'delivery_fee':o.delivery_fee,'status':o.status,'zone':o.zone_name} for o in qs])


@api_view(['POST'])
@transaction.atomic
def claim(request,pk):
    if getattr(settings,'REQUIRE_COURIER_COMPLIANCE',False):
        from platform_admin.models import CourierWorkProfile,CourierWorkSession
        profile=CourierWorkProfile.objects.filter(user=request.user).first()
        if not profile or not profile.ready_for_dispatch:
            return Response({'detail':'Tu perfil de domiciliario requiere verificación, modalidad y aceptación de condiciones antes de aceptar pedidos.'},status=403)
        if not CourierWorkSession.objects.filter(user=request.user,ended_at__isnull=True).exists():
            return Response({'detail':'Inicia tu jornada en el panel de domiciliario antes de aceptar una entrega.'},status=403)
    o=get_object_or_404(Order.objects.select_for_update(),pk=pk,business__couriers__user=request.user,business__couriers__status='accepted')
    m=get_object_or_404(CourierMembership,business=o.business,user=request.user,status='accepted')
    if o.customer_id==request.user.pk: raise ValidationError('No puedes repartir tu propio pedido.')
    if o.status not in ('accepted','preparing'): return Response({'detail':'El pedido ya no está disponible.'},status=409)
    existing=Delivery.objects.filter(order=o).first()
    if existing:
        if existing.courier_id==m.id: return Response({'id':existing.id,'order':o.id})
        return Response({'detail':'Otro domiciliario ya aceptó el pedido.'},status=409)
    try:
        with transaction.atomic(): d=Delivery.objects.create(order=o,courier=m)
    except IntegrityError:
        return Response({'detail':'Otro domiciliario ya aceptó el pedido.'},status=409)
    from platform_admin.audit import audit_event
    audit_event('courier.delivery.claimed',request=request,business=o.business,obj=d,metadata={'order_id':o.id})
    notify(o.customer,o.business,'customer','order',f'Pedido #{o.id}: domiciliario asignado, se dirige al negocio.')
    notify(o.business.owner,o.business,'seller','delivery',f'Pedido #{o.id}: {m.user.get_full_name() or m.user.username} aceptó el domicilio.')
    return Response({'id':d.id,'order':o.id},status=201)


@api_view(['GET'])
def courier_orders(request):
    qs=Delivery.objects.filter(courier__user=request.user,courier__status='accepted',order__status__in=['accepted','preparing','on_way']).select_related('order__business','order__customer').prefetch_related('order__items')
    return Response([{'id':d.id,'order':d.order_id,'business':d.order.business.name,'pickup':d.order.business.address,'pickup_latitude':d.order.business.latitude,'pickup_longitude':d.order.business.longitude,'customer':d.order.customer.get_full_name() or d.order.customer.username,'address':d.order.address,'phone':d.order.phone,'latitude':d.order.latitude,'longitude':d.order.longitude,'status':d.order.status,'payment_method':d.order.payment_method,'amount_due':d.order.total if d.order.payment_method=='cash' else None,'items':[{'name':i.name,'quantity':i.quantity} for i in d.order.items.all()] or [{'name':d.order.item_description,'quantity':d.order.quantity}],'retry_after':d.retry_after} for d in qs])


@api_view(['POST'])
@transaction.atomic
def courier_action(request,pk):
    from datetime import timedelta
    from django.utils.crypto import constant_time_compare
    d=get_object_or_404(Delivery,pk=pk,courier__user=request.user,courier__status='accepted')
    o=Order.objects.select_for_update().get(pk=d.order_id)
    d=get_object_or_404(Delivery.objects.select_for_update(),pk=pk,courier__user=request.user,courier__status='accepted')
    action=request.data.get('action')
    if action=='location':
        if o.status!='on_way': raise ValidationError('Comparte ubicación únicamente durante el envío.')
        s=Coordinates(data=request.data);s.is_valid(raise_exception=True)
        if s.validated_data.get('latitude') is None: raise ValidationError('Ubicación requerida.')
        d.latitude=s.validated_data['latitude'];d.longitude=s.validated_data['longitude'];d.location_at=timezone.now();d.save(update_fields=['latitude','longitude','location_at'])
        return Response({'status':o.status})
    if action=='cancel':
        if o.status!='on_way': raise ValidationError('Solo puedes reportar una entrega fallida durante el envío.')
        # The goods have left the store. Never restore stock until the merchant checks the return.
        d.failure_reason='No fue posible verificar el código de entrega';d.latitude=None;d.longitude=None;d.location_at=None
        d.save(update_fields=['failure_reason','latitude','longitude','location_at'])
        o.status='cancelled';o.save(update_fields=['status'])
        from platform_admin.audit import audit_event
        audit_event('courier.delivery.failed',request=request,business=o.business,obj=d,severity='warning',metadata={'order_id':o.id})
    elif action=='verify':
        if o.status!='on_way': raise ValidationError('La entrega no está en camino.')
        now=timezone.now()
        if d.retry_after and d.retry_after>now:
            return Response({'detail':'Demasiados intentos. Espera 30 segundos y vuelve a intentar.'},status=429)
        code=request.data.get('code')
        if not isinstance(code,str) or len(code)!=6 or not code.isascii() or not code.isdecimal(): raise ValidationError('Ingresa los seis dígitos del código.')
        if not constant_time_compare(code,delivery_code(d)):
            d.failed_attempts+=1
            if d.failed_attempts>=5: d.failed_attempts=0;d.retry_after=now+timedelta(seconds=30)
            d.save(update_fields=['failed_attempts','retry_after'])
            from platform_admin.audit import audit_event
            audit_event('courier.delivery.code_failed',request=request,business=o.business,obj=d,severity='warning',metadata={'reason_code':'invalid_code','order_id':o.id})
            # Return rather than raise: commit the attempt counter.
            return Response({'detail':'Código incorrecto. Solicítalo nuevamente al cliente.'},status=400)
        d.verified_at=now;d.failed_attempts=0;d.retry_after=None;d.save(update_fields=['verified_at','failed_attempts','retry_after'])
        transition_order(o,'delivered',actor=request.user,request=request)
    else:
        if request.data.get('status')!='on_way': raise ValidationError('Para entregar el pedido debes verificar el código del cliente.')
        transition_order(o,'on_way',actor=request.user,request=request)
    message=f'Pedido #{o.id}: {o.get_status_display()}'
    if action=='cancel': message+= ' · No fue posible verificar el código. Contacta con el negocio.'
    notify(o.customer,o.business,'customer','order',message)
    notify(o.business.owner,o.business,'seller','delivery',message)
    return Response({'status':o.status})
