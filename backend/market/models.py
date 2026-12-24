import uuid
from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator

class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    class Meta:
        verbose_name_plural = 'Categorías'
        ordering = ['name']
    def __str__(self): return self.name

class Business(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='businesses')
    category = models.ForeignKey(Category,on_delete=models.PROTECT)
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True,max_length=2000)
    address = models.CharField(max_length=250)
    phone = models.CharField(max_length=30,blank=True)
    logo = models.ImageField(upload_to='businesses/logos/', blank=True)
    cover = models.ImageField(upload_to='businesses/covers/', blank=True)
    hours = models.CharField(max_length=250, blank=True)
    delivery_fee = models.PositiveIntegerField(null=True, blank=True)
    cash_enabled = models.BooleanField(default=True)
    transfer_enabled = models.BooleanField(default=True)
    weekly_hours = models.JSONField(default=dict, blank=True)
    enforce_hours = models.BooleanField(default=False)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.name

class Product(models.Model):
    class Availability(models.TextChoices):
        ASK='ask','Consultar'; AVAILABLE='available','Disponible'; UNAVAILABLE='unavailable','Agotado'
    business = models.ForeignKey(Business,on_delete=models.PROTECT,related_name='products')
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True,max_length=1000)
    price = models.PositiveIntegerField(null=True,blank=True)
    availability = models.CharField(max_length=15,choices=Availability.choices,default=Availability.ASK)
    image = models.ImageField(upload_to="products/", blank=True)
    active = models.BooleanField(default=True)
    moderation_blocked = models.BooleanField(default=False)
    catalog = models.JSONField(default=dict, blank=True)

    @property
    def requires_contact(self):
        from .catalog import requires_contact
        return requires_contact(self.catalog)

    sku = models.CharField(max_length=80, blank=True)
    family = models.CharField(max_length=150, blank=True)
    variant = models.CharField(max_length=100, blank=True)
    stock = models.PositiveIntegerField(null=True, blank=True)
    low_stock = models.PositiveIntegerField(default=5)
    discount_percent = models.PositiveSmallIntegerField(default=0)
    discount_start = models.DateTimeField(null=True, blank=True)
    discount_end = models.DateTimeField(null=True, blank=True)
    def __str__(self): return self.name

class Inquiry(models.Model):
    class Status(models.TextChoices):
        PENDING='pending','Pendiente'; QUOTED='quoted','Cotizado'; DECLINED='declined','No disponible'
    customer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='inquiries')
    business = models.ForeignKey(Business,on_delete=models.PROTECT,related_name='inquiries')
    product = models.ForeignKey(Product,on_delete=models.PROTECT,null=True,blank=True)
    message = models.CharField(max_length=1000)
    quantity = models.PositiveIntegerField(default=1,validators=[MinValueValidator(1)])
    status = models.CharField(max_length=15,choices=Status.choices,default=Status.PENDING)
    reply = models.CharField(max_length=1000,blank=True)
    unit_price = models.PositiveIntegerField(null=True,blank=True)
    delivery_fee = models.PositiveIntegerField(null=True,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Order(models.Model):
    class PaymentMethod(models.TextChoices):
        CASH="cash", "Efectivo contra entrega"
        TRANSFER="transfer", "Transferencia"
    class Status(models.TextChoices):
        PENDING='pending','Por confirmar'; ACCEPTED='accepted','Aceptado'; PREPARING='preparing','Preparando'; ON_WAY='on_way','En camino'; DELIVERED='delivered','Entregado'; CANCELLED='cancelled','Cancelado'
    inquiry = models.OneToOneField(Inquiry,on_delete=models.PROTECT,related_name='order',null=True,blank=True)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='orders')
    business = models.ForeignKey(Business,on_delete=models.PROTECT,related_name='orders')
    item_description = models.CharField(max_length=1000)
    quantity = models.PositiveIntegerField()
    unit_price = models.PositiveIntegerField()
    delivery_fee = models.PositiveIntegerField()
    total = models.PositiveBigIntegerField()
    address = models.CharField(max_length=250)
    phone = models.CharField(max_length=30)
    payment_method = models.CharField(max_length=15, choices=PaymentMethod.choices, default=PaymentMethod.CASH)
    status = models.CharField(max_length=15,choices=Status.choices,default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    coupon_code = models.CharField(max_length=40, blank=True)
    discount_amount = models.PositiveBigIntegerField(default=0)
    zone_name = models.CharField(max_length=100, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    checkout_key = models.UUIDField(null=True, blank=True, editable=False)
    checkout_fingerprint = models.CharField(max_length=64, blank=True, editable=False)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['customer','checkout_key'], name='unique_customer_checkout')]

class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    name = models.CharField(max_length=150)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    unit_price = models.PositiveIntegerField()
    stock_reserved = models.BooleanField(default=False)

class SavedAddress(models.Model):
    customer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='saved_addresses')
    label = models.CharField(max_length=60)
    address = models.CharField(max_length=250)
    phone = models.CharField(max_length=30)

class Conversation(models.Model):
    customer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    business = models.ForeignKey(Business,on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['customer','business'],name='unique_chat_customer_business')]

# Chat images must never be served by the public /media/ route.
def private_chat_storage():
    from django.core.files.storage import FileSystemStorage,storages
    return storages['chat'] if 'chat' in settings.STORAGES else FileSystemStorage(location=getattr(settings,'PRIVATE_CHAT_ROOT',settings.BASE_DIR/'private_chat_media'))

class ChatMessage(models.Model):
    conversation = models.ForeignKey(Conversation,on_delete=models.CASCADE,related_name='messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    text = models.CharField(max_length=2000,blank=True)
    image = models.ImageField(upload_to='chat/',storage=private_chat_storage,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Notification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    business = models.ForeignKey(Business,on_delete=models.CASCADE)
    audience = models.CharField(max_length=10,choices=[('customer','Cliente'),('seller','Negocio')])
    kind = models.CharField(max_length=20)
    text = models.CharField(max_length=250)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes = [models.Index(fields=['recipient','audience','read','-id'])]


class DeliveryZone(models.Model):
    business = models.ForeignKey(Business,on_delete=models.CASCADE,related_name='delivery_zones')
    name = models.CharField(max_length=100)
    fee = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['business','name'],name='unique_business_zone')]

class Coupon(models.Model):
    business = models.ForeignKey(Business,on_delete=models.CASCADE,related_name='coupons')
    code = models.CharField(max_length=40)
    percent = models.PositiveSmallIntegerField()
    minimum = models.PositiveIntegerField(default=0)
    starts_at = models.DateTimeField(null=True,blank=True)
    ends_at = models.DateTimeField(null=True,blank=True)
    active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['business','code'],name='unique_business_coupon')]

class StockMovement(models.Model):
    product = models.ForeignKey(Product,on_delete=models.PROTECT,related_name='stock_movements')
    order = models.ForeignKey(Order,on_delete=models.PROTECT,null=True,blank=True)
    delta = models.IntegerField()
    balance = models.PositiveIntegerField()
    reason = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

class CourierMembership(models.Model):
    business = models.ForeignKey(Business,on_delete=models.CASCADE,related_name='couriers')
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='courier_memberships')
    status = models.CharField(max_length=12,choices=[('pending','Invitado'),('accepted','Activo'),('declined','Rechazado')],default='pending')
    class Meta:
        constraints = [models.UniqueConstraint(fields=['business','user'],name='unique_business_courier')]

class Delivery(models.Model):
    order = models.OneToOneField(Order,on_delete=models.CASCADE,related_name='delivery')
    courier = models.ForeignKey(CourierMembership,on_delete=models.PROTECT,related_name='deliveries')
    latitude = models.DecimalField(max_digits=9,decimal_places=6,null=True,blank=True)
    longitude = models.DecimalField(max_digits=9,decimal_places=6,null=True,blank=True)
    location_at = models.DateTimeField(null=True,blank=True)
    assigned_at = models.DateTimeField(auto_now_add=True)
    verification_nonce = models.UUIDField(default=uuid.uuid4, editable=False)
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    retry_after = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    failure_reason = models.CharField(max_length=250, blank=True)
