from pathlib import Path
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from .models import Category,Business,Product,Inquiry,Order,OrderItem
from .commerce import effective_price,product_name,default_fee,is_open,payment_methods,delivery_data
User=get_user_model()
class RegisterSerializer(serializers.ModelSerializer):
    first_name=serializers.CharField(max_length=150,allow_blank=False)
    last_name=serializers.CharField(max_length=150,allow_blank=False)
    password=serializers.CharField(write_only=True,trim_whitespace=False,max_length=128)
    class Meta:
        model=User
        fields=['id','username','first_name','last_name','password']
    def validate(self,attrs):
        try: validate_password(attrs['password'], User(username=attrs['username'],first_name=attrs['first_name'],last_name=attrs['last_name']))
        except DjangoValidationError as e: raise serializers.ValidationError({'password':e.messages})
        return attrs
    def create(self,validated_data): return User.objects.create_user(**validated_data)
class CategorySerializer(serializers.ModelSerializer):
    class Meta: model=Category; fields=['id','name']
def validate_photo(value):
    extensions={'JPEG':{'.jpg','.jpeg'},'PNG':{'.png'},'WEBP':{'.webp'}}
    if value and (value.size > 5 * 1024 * 1024 or Path(value.name).suffix.lower() not in extensions.get(value.image.format,set()) or value.image.width * value.image.height > 20000000):
        raise serializers.ValidationError('Usa JPG, PNG o WebP de máximo 5 MB y 20 megapíxeles.')
    return value

class BusinessSerializer(serializers.ModelSerializer):
    featured=serializers.SerializerMethodField()
    supplier_info=serializers.SerializerMethodField()
    def get_featured(self,obj): return bool(getattr(obj,'featured',False))
    def get_supplier_info(self,obj):
        profile=getattr(obj,'legal_profile',None)
        if not profile:return None
        return {'supplier_type':profile.supplier_type,'legal_name':profile.legal_name,'tax_id':profile.tax_id,'tax_price_status':profile.tax_price_status,'notification_address':profile.notification_address,'delivery_time_notice':profile.delivery_time_notice,'contact_email':profile.contact_email,'contact_phone':profile.contact_phone,'legal_representative':profile.legal_representative,'verified':profile.verified}
    logo=serializers.ImageField(required=False,validators=[validate_photo])
    cover=serializers.ImageField(required=False,validators=[validate_photo])
    category_name=serializers.CharField(source='category.name',read_only=True)
    class Meta:
        model=Business
        fields=['id','category','category_name','name','description','address','phone','logo','cover','hours','approved','featured','supplier_info']
        read_only_fields=['approved']
class ProductSerializer(serializers.ModelSerializer):
    catalog = serializers.JSONField(required=False)

    def validate_catalog(self, value):
        from .catalog import PROFILES
        if value == {}:
            return {}
        if not isinstance(value, dict) or set(value) != {'section', 'details'}:
            raise serializers.ValidationError('Ficha de catálogo inválida.')
        if self.instance and value == self.instance.catalog:
            return value
        business = self.instance.business if self.instance else self.context.get('business')
        profile = PROFILES.get(business.category.name, {}) if business else {}
        section = next((s for s in profile.get('sections', []) if s['key'] == value['section']), None)
        if not section:
            raise serializers.ValidationError('La sección no corresponde a este negocio.')
        data = value['details']
        if not isinstance(data, dict) or not set(data).issubset(section['fields']):
            raise serializers.ValidationError('Características no válidas para la sección.')
        if any(not isinstance(v, str) or len(v) > 80 for v in data.values()):
            raise serializers.ValidationError('Cada característica admite hasta 80 caracteres.')
        return {'section': section['key'], 'details': {k:v.strip() for k,v in data.items() if v.strip()}}

    image=serializers.ImageField(required=False,validators=[validate_photo])
    delivery_fee=serializers.SerializerMethodField()
    can_order=serializers.SerializerMethodField()
    discount_percent=serializers.IntegerField(min_value=0,max_value=100,required=False)
    def get_delivery_fee(self,obj): return default_fee(obj.business)
    def validate(self,d):
        from .catalog import requires_contact
        if requires_contact(d.get('catalog', getattr(self.instance, 'catalog', {}))):
            if d.get('availability', getattr(self.instance, 'availability', 'ask')) != 'unavailable':
                d['availability'] = 'ask'
        start=d.get('discount_start',getattr(self.instance,'discount_start',None)); end=d.get('discount_end',getattr(self.instance,'discount_end',None))
        if start and end and start>=end: raise serializers.ValidationError('Fechas de promoción inválidas.')
        return d
    def to_representation(self,obj):
        data=super().to_representation(obj)
        if self.context.get('public'):
            data['featured']=bool(getattr(obj,'featured',False));data['original_price']=obj.price;data['price']=effective_price(obj);data['name']=product_name(obj)
            data.pop('stock',None);data.pop('low_stock',None);data.pop('sku',None)
            if obj.requires_contact:
                if obj.availability != 'unavailable':
                    data['availability'] = 'ask'
            elif obj.stock == 0:
                data['availability'] = 'unavailable'
        return data
    def get_can_order(self,obj):
        return not obj.requires_contact and obj.active and not obj.moderation_blocked and obj.business.approved and obj.availability==Product.Availability.AVAILABLE and obj.price is not None and obj.stock!=0 and is_open(obj.business)
    business_name=serializers.CharField(source='business.name',read_only=True)
    class Meta:
        model=Product
        fields=['id','business','business_name','name','description','price','availability','active','image','delivery_fee','can_order','sku','family','variant','stock','low_stock','discount_percent','discount_start','discount_end','moderation_blocked','catalog']
        read_only_fields=['business','stock','moderation_blocked']
class InquirySerializer(serializers.ModelSerializer):
    business_name=serializers.CharField(source='business.name',read_only=True)
    product_name=serializers.CharField(source='product.name',read_only=True,allow_null=True)
    class Meta:
        model=Inquiry
        fields=['id','business','business_name','product','product_name','message','quantity','status','reply','unit_price','delivery_fee','created_at']
        read_only_fields=['status','reply','unit_price','delivery_fee','created_at']
    def validate(self,attrs):
        business=attrs['business']; product=attrs.get('product')
        if not business.approved: raise serializers.ValidationError('Negocio no disponible.')
        if business.owner_id==self.context['request'].user.id: raise serializers.ValidationError('No puedes consultar tu propio negocio.')
        if product and (product.business_id!=business.id or (not product.active or product.moderation_blocked)): raise serializers.ValidationError('Producto inválido.')
        if product and product.requires_contact:
            raise serializers.ValidationError('Contacta al negocio por mensajes para esta solicitud.')
        if attrs.get('quantity',1)>1000: raise serializers.ValidationError('Máximo 1000 unidades.')
        return attrs
class QuoteSerializer(serializers.Serializer):
    available=serializers.BooleanField()
    reply=serializers.CharField(max_length=1000)
    unit_price=serializers.IntegerField(min_value=0,max_value=100000000,required=False)
    delivery_fee=serializers.IntegerField(min_value=0,max_value=100000000,required=False)
    def validate(self,attrs):
        if attrs['available'] and any(k not in attrs for k in ('unit_price','delivery_fee')): raise serializers.ValidationError('Indica precio y domicilio.')
        return attrs
class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model=OrderItem
        fields=['product','name','quantity','unit_price']

class OrderSerializer(serializers.ModelSerializer):
    delivery=serializers.SerializerMethodField()
    delivery_offered=serializers.SerializerMethodField()
    def get_delivery_offered(self,obj):
        from .commerce import eligible_couriers
        return obj.status in ('accepted','preparing') and not hasattr(obj,'delivery') and eligible_couriers(obj).exists()
    def get_delivery(self,obj):
        data=delivery_data(obj)
        request=self.context.get('request')
        if data and request and request.user.pk==obj.customer_id and obj.status in ('accepted','preparing','on_way'):
            from .commerce import delivery_code
            data['code']=delivery_code(obj.delivery)
        return data
    customer_name=serializers.SerializerMethodField()
    def get_customer_name(self,obj):
        return obj.customer.get_full_name().strip() or obj.customer.get_username()
    items=OrderItemSerializer(many=True,read_only=True)
    business_name=serializers.CharField(source='business.name',read_only=True)
    class Meta:
        model=Order
        fields=['id','inquiry','business','business_name','customer_name','items','item_description','quantity','unit_price','delivery_fee','total','address','phone','payment_method','status','created_at','coupon_code','discount_amount','zone_name','latitude','longitude','delivery','delivery_offered']
        read_only_fields=fields
class CheckoutSerializer(serializers.Serializer):
    latitude=serializers.DecimalField(max_digits=9,decimal_places=6,min_value=Decimal("-90"),max_value=Decimal("90"),required=False,allow_null=True,default=None)
    longitude=serializers.DecimalField(max_digits=9,decimal_places=6,min_value=Decimal("-180"),max_value=Decimal("180"),required=False,allow_null=True,default=None)
    def validate(self,d):
        if (d.get('latitude') is None)!=(d.get('longitude') is None): raise serializers.ValidationError('Indica ambas coordenadas o ninguna.')
        return d
    payment_method=serializers.ChoiceField(choices=Order.PaymentMethod.choices,default=Order.PaymentMethod.CASH)
    address=serializers.CharField(max_length=250)
    phone=serializers.CharField(max_length=30)

class DirectOrderSerializer(CheckoutSerializer):
    zone=serializers.IntegerField(min_value=1,required=False,allow_null=True,default=None)
    product=serializers.IntegerField(min_value=1)
    quantity=serializers.IntegerField(min_value=1,max_value=1000)
    expected_unit_price=serializers.IntegerField(min_value=0,max_value=2147483647)
    expected_delivery_fee=serializers.IntegerField(min_value=0,max_value=100000000)

class CartItemSerializer(serializers.Serializer):
    product=serializers.IntegerField(min_value=1)
    quantity=serializers.IntegerField(min_value=1,max_value=1000)
    expected_unit_price=serializers.IntegerField(min_value=0,max_value=2147483647)

class CartOrderSerializer(CheckoutSerializer):
    zone=serializers.IntegerField(min_value=1,required=False,allow_null=True,default=None)
    coupon=serializers.CharField(max_length=40,required=False,allow_blank=True,default='')
    expected_discount=serializers.IntegerField(min_value=0,required=False,default=0)
    items=CartItemSerializer(many=True,allow_empty=False,max_length=50)
    expected_delivery_fee=serializers.IntegerField(min_value=0,max_value=100000000)
    checkout_key=serializers.UUIDField()
    def validate_items(self,items):
        if len({i['product'] for i in items}) != len(items):
            raise serializers.ValidationError('No repitas productos.')
        return items
