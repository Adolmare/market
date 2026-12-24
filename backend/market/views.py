import hashlib
import json
from django.contrib.auth import get_user_model
from django.conf import settings
from django.contrib.auth import authenticate
from django.db import transaction, OperationalError
from django.db.models import Q, Exists, OuterRef
from django.shortcuts import get_object_or_404
from rest_framework import viewsets, status, serializers
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes, authentication_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import ValidationError
from .communication import notify
from .security import AuthThrottle,CheckoutThrottle,token_expired
from .commerce import (validate_business,zone_fee,effective_price,check_stock,reserve_item,transition_order,coupon_discount,product_name,eligible_couriers)
from .models import Category,Business,Product,Inquiry,Order,OrderItem,Delivery,CourierMembership
from platform_admin.audit import audit_event
from platform_admin.models import LegalDocument,LegalConsent
from .serializers import (RegisterSerializer,CategorySerializer,BusinessSerializer,ProductSerializer,InquirySerializer,QuoteSerializer,OrderSerializer,CheckoutSerializer,DirectOrderSerializer,CartOrderSerializer)


def current_legal_document(slug):
    from django.utils import timezone
    return LegalDocument.objects.filter(slug=slug,status='published').filter(Q(effective_at__isnull=True)|Q(effective_at__lte=timezone.now())).order_by('-published_at','-id').first()

def missing_account_consents(user):
    missing=[]
    for slug in ('terms','privacy'):
        doc=current_legal_document(slug)
        if not doc or not LegalConsent.objects.filter(user=user,document=doc,purpose='account',accepted=True).exists():
            missing.append(slug)
    return missing

def require_current_account_consents(user):
    if getattr(settings,'REQUIRE_LEGAL_CONSENT',False):
        missing=missing_account_consents(user)
        if missing:raise ValidationError({'legal_consent':'Debes revisar y aceptar los documentos legales vigentes antes de comprar.','missing_documents':missing})

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([AuthThrottle])
def register(request):
    s=RegisterSerializer(data=request.data); s.is_valid(raise_exception=True)
    required=bool(getattr(settings,'REQUIRE_LEGAL_CONSENT',False))
    accepted_terms=request.data.get('accept_terms') is True
    accepted_privacy=request.data.get('accept_privacy') is True
    docs={}
    if required or accepted_terms or accepted_privacy:
        for slug in ('terms','privacy'):
            doc=current_legal_document(slug)
            if doc:docs[slug]=doc
    if required and (not accepted_terms or not accepted_privacy):
        raise ValidationError({'consent':'Debes aceptar los términos y la política de tratamiento de datos para crear la cuenta.'})
    if required and set(docs)!={'terms','privacy'}:
        return Response({'detail':'SahaGo aún no tiene publicadas las versiones legales obligatorias. Contacta al administrador.'},status=503)
    user=s.save()
    import hashlib,hmac
    ip=request.META.get('REMOTE_ADDR','');ip_hash=hmac.new(settings.SECRET_KEY.encode(),ip.encode(),hashlib.sha256).hexdigest() if ip else ''
    for slug,accepted in (('terms',accepted_terms),('privacy',accepted_privacy)):
        if accepted and slug in docs:
            doc=docs[slug];LegalConsent.objects.create(user=user,document=doc,document_version=doc.version,document_hash=doc.content_hash,purpose='account',accepted=True,ip_hash=ip_hash,user_agent=request.META.get('HTTP_USER_AGENT','')[:240])
    audit_event('auth.register.success',request=request,actor=user)
    return Response({'token':Token.objects.create(user=user).key,'username':user.username,'first_name':user.first_name,'last_name':user.last_name},status=201)
@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([AuthThrottle])
def login(request):
    username=serializers.CharField(max_length=150).run_validation(request.data.get('username'))
    password=serializers.CharField(max_length=128,trim_whitespace=False).run_validation(request.data.get('password'))
    user=authenticate(username=username,password=password)
    if not user:
        audit_event('auth.login.failed',request=request,severity='warning')
        return Response({'detail':'Credenciales incorrectas.'},status=400)
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        token,_=Token.objects.get_or_create(user=user)
        if token_expired(token):
            token.delete();token=Token.objects.create(user=user)
    audit_event('auth.login.success',request=request,actor=user)
    missing=missing_account_consents(user) if getattr(settings,'REQUIRE_LEGAL_CONSENT',False) else []
    return Response({'token':token.key,'username':user.username,'first_name':user.first_name,'last_name':user.last_name,'legal_consent_required':bool(missing),'missing_legal_documents':missing})
@api_view(['POST'])
def logout(request):
    audit_event('auth.logout',request=request,actor=request.user)
    request.auth.delete(); return Response(status=204)

class CategoryView(viewsets.ReadOnlyModelViewSet):
    queryset=Category.objects.all(); serializer_class=CategorySerializer; permission_classes=[AllowAny]
def seller_scope(qs, request):
    # Siempre limita por propietario; el ID solicitado nunca concede permisos.
    qs = qs.filter(business__owner=request.user)
    business = request.query_params.get('business')
    if business is None:
        return qs  # compatibilidad con clientes anteriores
    if not business.isascii() or not business.isdecimal() or len(business)>18 or int(business)<1:
        raise ValidationError({'business':'Identificador de negocio inválido.'})
    return qs.filter(business_id=int(business))

class BusinessView(viewsets.ReadOnlyModelViewSet):
    serializer_class=BusinessSerializer; permission_classes=[AllowAny]
    def get_queryset(self):
        from platform_admin.models import Campaign
        from django.utils import timezone
        now=timezone.now()
        featured=Campaign.objects.filter(business_id=OuterRef('pk'),product__isnull=True,active=True,starts_at__lte=now,ends_at__gt=now)
        qs=Business.objects.filter(approved=True).annotate(featured=Exists(featured)).select_related('legal_profile','category').order_by('-featured','name')
        if getattr(settings,'PRODUCTION',False):qs=qs.filter(legal_profile__verified=True)
        q=self.request.query_params.get('q','').strip()
        category=self.request.query_params.get('category','')
        if q: qs=qs.filter(Q(name__icontains=q)|Q(description__icontains=q)|Q(products__name__icontains=q,products__active=True,products__moderation_blocked=False)|Q(products__family__icontains=q,products__active=True,products__moderation_blocked=False)|Q(products__variant__icontains=q,products__active=True,products__moderation_blocked=False)).distinct()
        if category.isdigit(): qs=qs.filter(category_id=int(category))
        return qs
    @action(detail=True,methods=['get'])
    def products(self,request,pk=None):
        from platform_admin.models import Campaign
        from django.utils import timezone
        now=timezone.now()
        featured=Campaign.objects.filter(product_id=OuterRef('pk'),business_id=OuterRef('business_id'),active=True,starts_at__lte=now,ends_at__gt=now)
        rows=self.get_object().products.select_related('business').filter(active=True,moderation_blocked=False).annotate(featured=Exists(featured)).order_by('-featured','name')
        return Response(ProductSerializer(rows,many=True,context={'public':True}).data)
class MyBusinessView(viewsets.ModelViewSet):
    serializer_class=BusinessSerializer
    http_method_names=['get','post','patch','head','options']
    def get_queryset(self):
        qs=Business.objects.filter(owner=self.request.user).select_related('legal_profile','category').order_by('name')
        return qs.select_for_update(of=('self',)) if self.request.method=='PATCH' else qs
    @transaction.atomic
    def partial_update(self,request,*args,**kwargs): return super().partial_update(request,*args,**kwargs)
    def perform_create(self,serializer): serializer.save(owner=self.request.user,approved=False)
    def perform_update(self,serializer):
        # Cambios de identidad/dirección requieren revisión; fotos y horario no despublican el negocio.
        changed=any(k in serializer.validated_data and serializer.validated_data[k]!=getattr(serializer.instance,k) for k in ('name','category','address'))
        serializer.save(approved=False if changed else serializer.instance.approved)
    @action(detail=True,methods=['get','post'])
    def products(self,request,pk=None):
        business=self.get_object()
        if request.method=='GET': return Response(ProductSerializer(business.products.select_related("business").all(),many=True,context=self.get_serializer_context()).data)
        s=ProductSerializer(data=request.data,context={'business':business}); s.is_valid(raise_exception=True); s.save(business=business)
        return Response(s.data,status=201)
class MyProductView(viewsets.ModelViewSet):
    serializer_class=ProductSerializer
    http_method_names=['get','patch','head','options']
    def get_queryset(self):
        qs=Product.objects.filter(business__owner=self.request.user)
        return qs.select_for_update() if self.request.method=='PATCH' else qs
    @transaction.atomic
    def partial_update(self,request,*args,**kwargs): return super().partial_update(request,*args,**kwargs)
class InquiryView(viewsets.ModelViewSet):
    serializer_class=InquirySerializer
    http_method_names=['get','post','head','options']
    def get_queryset(self):
        u=self.request.user
        qs=Inquiry.objects.select_related('business','product').order_by('-created_at')
        if self.request.query_params.get('role')=='seller': return seller_scope(qs,self.request)
        return qs.filter(customer=u)
    def perform_create(self,serializer):
        with transaction.atomic():
            obj=serializer.save(customer=self.request.user)
            notify(obj.business.owner,obj.business,"seller","inquiry","Nueva consulta de disponibilidad")
    @action(detail=True,methods=['post'])
    @transaction.atomic
    def quote(self,request,pk=None):
        obj=get_object_or_404(Inquiry.objects.select_for_update(),pk=pk,business__owner=request.user)
        if obj.status!=Inquiry.Status.PENDING or not obj.business.approved: raise ValidationError('Consulta no disponible para responder.')
        s=QuoteSerializer(data=request.data); s.is_valid(raise_exception=True); d=s.validated_data
        obj.status=Inquiry.Status.QUOTED if d['available'] else Inquiry.Status.DECLINED
        obj.reply=d['reply']; obj.unit_price=d['unit_price'] if d['available'] else None; obj.delivery_fee=d['delivery_fee'] if d['available'] else None; obj.save()
        notify(obj.customer,obj.business,"customer","inquiry",f"{obj.business.name} respondió tu consulta")
        return Response(InquirySerializer(obj).data)
    @action(detail=True,methods=['post'],throttle_classes=[CheckoutThrottle])
    @transaction.atomic
    def checkout(self,request,pk=None):
        require_current_account_consents(request.user)
        obj=get_object_or_404(Inquiry.objects.select_for_update(),pk=pk,customer=request.user)
        if obj.status!=Inquiry.Status.QUOTED or not obj.business.approved or hasattr(obj,'order'): raise ValidationError('Cotización no disponible o ya utilizada.')
        if obj.unit_price is None or obj.delivery_fee is None: raise ValidationError('Cotización incompleta.')
        s=CheckoutSerializer(data=request.data); s.is_valid(raise_exception=True)
        validate_business(obj.business,s.validated_data)
        product=Product.objects.select_for_update().get(pk=obj.product_id) if obj.product_id else None
        if product:
            if product.requires_contact or not product.active or product.moderation_blocked: raise ValidationError('Producto no disponible.')
            check_stock(product,obj.quantity)
        order=Order.objects.create(inquiry=obj,customer=request.user,business=obj.business,item_description=product_name(product) if product else obj.message,quantity=obj.quantity,unit_price=obj.unit_price,delivery_fee=obj.delivery_fee,total=obj.quantity*obj.unit_price+obj.delivery_fee,**s.validated_data)
        if product: reserve_item(order,product,obj.quantity,obj.unit_price)
        notify(order.business.owner,order.business,"seller","order",f"Nuevo pedido #{order.id}")
        return Response(OrderSerializer(order,context={'request':request}).data,status=201)
class OrderView(viewsets.ReadOnlyModelViewSet):
    serializer_class=OrderSerializer
    @action(detail=False,methods=['post'],url_path='direct',throttle_classes=[CheckoutThrottle])
    @transaction.atomic
    def direct(self,request):
        require_current_account_consents(request.user)
        s=DirectOrderSerializer(data=request.data); s.is_valid(raise_exception=True); d=s.validated_data
        product=get_object_or_404(Product.objects.select_for_update().select_related('business'),pk=d['product'],active=True,moderation_blocked=False,business__approved=True)
        if product.business.owner_id==request.user.id:
            raise ValidationError('No puedes comprar en tu propio negocio.')
        if product.requires_contact or product.availability!=Product.Availability.AVAILABLE or product.price is None:
            raise ValidationError('Consulta la disponibilidad antes de comprar.')
        validate_business(product.business,d)
        check_stock(product,d['quantity'])
        fee,zone=zone_fee(product.business,d['zone'])
        price=effective_price(product)
        if price!=d['expected_unit_price'] or fee!=d['expected_delivery_fee']:
            return Response({'detail':'El precio o domicilio cambió. Actualiza el catálogo y revisa el total.'},status=409)
        # Conservar la relación existente Inquiry -> Order sin cambiar el esquema.
        inquiry=Inquiry.objects.create(customer=request.user,business=product.business,product=product,message=product.name,quantity=d['quantity'],status=Inquiry.Status.QUOTED,reply='Compra directa desde el catálogo.',unit_price=price,delivery_fee=fee)
        order=Order.objects.create(inquiry=inquiry,customer=request.user,business=product.business,item_description=product_name(product),quantity=d['quantity'],unit_price=price,delivery_fee=fee,total=d['quantity']*price+fee,address=d['address'],phone=d['phone'],payment_method=d['payment_method'],zone_name=zone,latitude=d['latitude'],longitude=d['longitude'])
        reserve_item(order,product,d['quantity'],price)
        notify(order.business.owner,order.business,"seller","order",f"Nuevo pedido #{order.id}")
        return Response(OrderSerializer(order,context={'request':request}).data,status=201)

    @action(detail=False,methods=['post'],url_path='cart',throttle_classes=[CheckoutThrottle])
    @transaction.atomic
    def cart(self,request):
        require_current_account_consents(request.user)
        s=CartOrderSerializer(data=request.data); s.is_valid(raise_exception=True)
        d=s.validated_data; items=sorted(d['items'],key=lambda i:i['product'])
        fingerprint=hashlib.sha256(json.dumps({**d,'items':items},default=str,sort_keys=True).encode()).hexdigest()
        # Serializa reintentos del mismo cliente en PostgreSQL. La restricción única protege también SQLite.
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        existing=Order.objects.filter(customer=request.user,checkout_key=d['checkout_key']).first()
        if existing:
            if existing.checkout_fingerprint!=fingerprint:
                return Response({'detail':'Esta clave ya corresponde a otro pedido. Consulta al negocio antes de volver a comprar.'},status=409)
            return Response(OrderSerializer(existing,context={'request':request}).data,status=200)
        products={p.pk:p for p in Product.objects.select_for_update().select_related('business').filter(pk__in=[i['product'] for i in items]).order_by('pk')}
        if len(products)!=len(items): raise ValidationError('Algún producto ya no existe.')
        business=next(iter(products.values())).business
        if business.owner_id==request.user.id: raise ValidationError('No puedes comprar en tu propio negocio.')
        if not business.approved: raise ValidationError('Negocio no disponible.')
        validate_business(business,d)
        fee,zone=zone_fee(business,d['zone'])
        if fee!=d['expected_delivery_fee']: return Response({'detail':'Cambió el domicilio. Actualiza el catálogo.'},status=409)
        subtotal=0
        prices={}
        for item in items:
            product=products[item['product']]
            if product.business_id!=business.id: raise ValidationError('El carrito debe pertenecer a un solo negocio.')
            if product.requires_contact or not product.active or product.moderation_blocked or product.availability!=Product.Availability.AVAILABLE or product.price is None: raise ValidationError('Un producto ya no está disponible.')
            check_stock(product,item['quantity'])
            prices[product.pk]=effective_price(product)
            if prices[product.pk]!=item['expected_unit_price']: return Response({'detail':'Cambió un precio. Actualiza el catálogo.'},status=409)
            subtotal+=prices[product.pk]*item['quantity']
        discount,code=coupon_discount(business,d['coupon'],subtotal)
        if discount!=d['expected_discount']: return Response({'detail':'Cambió el descuento. Vuelve a aplicar el cupón.'},status=409)
        order=Order.objects.create(customer=request.user,business=business,item_description=product_name(products[items[0]['product']]) if len(items)==1 else f'Compra de {len(items)} productos',quantity=sum(i['quantity'] for i in items),unit_price=prices[items[0]['product']] if len(items)==1 else 0,delivery_fee=fee,total=subtotal+fee-discount,discount_amount=discount,coupon_code=code,zone_name=zone,latitude=d['latitude'],longitude=d['longitude'],address=d['address'],phone=d['phone'],payment_method=d['payment_method'],checkout_key=d['checkout_key'],checkout_fingerprint=fingerprint)
        for i in items:
            p=products[i['product']];reserve_item(order,p,i['quantity'],prices[p.pk])
        notify(order.business.owner,order.business,"seller","order",f"Nuevo pedido #{order.id}")
        return Response(OrderSerializer(order,context={'request':request}).data,status=201)

    @action(detail=False,methods=['post'],url_path='coupon-preview')
    def coupon_preview(self,request):
        from rest_framework import serializers
        from .serializers import CartItemSerializer
        items=CartItemSerializer(data=request.data.get('items'),many=True,allow_empty=False,max_length=50)
        items.is_valid(raise_exception=True)
        rows=items.validated_data
        if len({i['product'] for i in rows})!=len(rows): raise ValidationError('No repitas artículos.')
        products={p.id:p for p in Product.objects.select_related('business').filter(pk__in=[i['product'] for i in rows],active=True,moderation_blocked=False,business__approved=True)}
        if len(products)!=len(rows): raise ValidationError('Producto no disponible.')
        business=next(iter(products.values())).business
        subtotal=0
        for i in rows:
            p=products[i['product']]
            if p.requires_contact or p.business_id!=business.id or p.availability!='available' or effective_price(p) is None: raise ValidationError('Producto no disponible.')
            check_stock(p,i['quantity'])
            if effective_price(p)!=i['expected_unit_price']: raise ValidationError('Actualiza los precios del carrito.')
            subtotal+=effective_price(p)*i['quantity']
        code=serializers.CharField(max_length=40,allow_blank=True).run_validation(request.data.get('coupon',''))
        discount,code=coupon_discount(business,code,subtotal)
        return Response({'discount':discount,'coupon':code,'subtotal':subtotal})

    def get_queryset(self):
        qs=Order.objects.select_related('business','customer','delivery__courier__user').prefetch_related('items').order_by('-created_at')
        if self.request.query_params.get('role')=='seller': return seller_scope(qs,self.request)
        return qs.filter(customer=self.request.user)
    @action(detail=True,methods=['post'])
    @transaction.atomic
    def transition(self,request,pk=None):
        obj=get_object_or_404(Order.objects.select_for_update(),pk=pk,business__owner=request.user)
        new=request.data.get('status')
        if new in ('on_way','delivered') and Delivery.objects.filter(order=obj).exists():
            raise ValidationError('El domiciliario asignado debe gestionar el envío y verificar la entrega.')
        if new=='on_way' and eligible_couriers(obj).exists():
            raise ValidationError('Espera a que un domiciliario vinculado acepte el pedido.')
        transition_order(obj,new,actor=request.user,request=request)
        if new=='accepted':
            from .operations import notify_available
            notify_available(obj)
        notify(obj.customer,obj.business,'customer','order',f'Pedido #{obj.id}: {obj.get_status_display()}')
        return Response(OrderSerializer(obj,context={'request':request}).data)
