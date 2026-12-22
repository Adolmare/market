from django.conf import settings
from django.db import models
from django.core.validators import MaxValueValidator
from django.utils import timezone
from market.models import Business, Order, Product, Delivery

class Plan(models.Model):
    name=models.CharField(max_length=80,unique=True)
    monthly_price=models.PositiveIntegerField(default=0,verbose_name='Mensualidad COP')
    commission_bps=models.PositiveSmallIntegerField(default=0,validators=[MaxValueValidator(10000)],verbose_name='Comisión (puntos básicos: 100 = 1%)')
    description=models.TextField(blank=True,max_length=1000)
    active=models.BooleanField(default=True)
    def __str__(self): return self.name

class Subscription(models.Model):
    business=models.ForeignKey(Business,on_delete=models.PROTECT,related_name='subscriptions')
    plan=models.ForeignKey(Plan,on_delete=models.PROTECT)
    starts_at=models.DateTimeField(default=timezone.now)
    ends_at=models.DateTimeField()
    active=models.BooleanField(default=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(ends_at__gt=models.F('starts_at')),name='subscription_valid_dates')]
    def __str__(self): return f'{self.business} · {self.plan}'

class Revenue(models.Model):
    class Kind(models.TextChoices):
        COMMISSION='commission','Comisión'; SUBSCRIPTION='subscription','Suscripción'; ADVERTISING='advertising','Publicidad'
    class State(models.TextChoices):
        PENDING='pending','Pendiente'; PAID='paid','Cobrado'; VOID='void','Anulado'
    business=models.ForeignKey(Business,on_delete=models.PROTECT)
    order=models.OneToOneField(Order,on_delete=models.PROTECT,null=True,blank=True)
    kind=models.CharField(max_length=16,choices=Kind.choices)
    amount=models.PositiveBigIntegerField(verbose_name='Importe COP')
    rate_bps=models.PositiveSmallIntegerField(default=0,validators=[MaxValueValidator(10000)])
    state=models.CharField(max_length=10,choices=State.choices,default=State.PENDING)
    reference=models.CharField(max_length=120,blank=True)
    billing_period=models.DateField(null=True,blank=True,editable=False)
    created_at=models.DateTimeField(auto_now_add=True)
    paid_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['business','billing_period'],condition=models.Q(kind='subscription',billing_period__isnull=False),name='unique_monthly_subscription_revenue')]
    def __str__(self): return f'{self.kind} #{self.pk} · {self.amount} COP'

class Campaign(models.Model):
    business=models.ForeignKey(Business,on_delete=models.PROTECT,related_name='campaigns')
    product=models.ForeignKey(Product,on_delete=models.PROTECT,null=True,blank=True,related_name='campaigns')
    title=models.CharField(max_length=100)
    starts_at=models.DateTimeField(default=timezone.now)
    ends_at=models.DateTimeField()
    active=models.BooleanField(default=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(ends_at__gt=models.F('starts_at')),name='campaign_valid_dates')]
    def __str__(self): return self.title

class SupportTicket(models.Model):
    class State(models.TextChoices):
        OPEN='open','Abierto'; REVIEW='review','En revisión'; CLOSED='closed','Cerrado'
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    business=models.ForeignKey(Business,on_delete=models.PROTECT,null=True,blank=True)
    order=models.ForeignKey(Order,on_delete=models.PROTECT,null=True,blank=True)
    kind=models.CharField(max_length=20,choices=[('support','Soporte'),('claim','Reclamación'),('refund','Devolución'),('retracto','Derecho de retracto'),('warranty','Garantía'),('payment_reversal','Reversión del pago'),('report','Reporte')],default='support')
    subject=models.CharField(max_length=120)
    message=models.TextField(max_length=2000)
    response=models.TextField(blank=True,max_length=2000)
    state=models.CharField(max_length=10,choices=State.choices,default=State.OPEN)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    def __str__(self): return self.subject

class PlatformSettings(models.Model):
    # Single row (pk=1), defaults preserve existing businesses and zero charges.
    default_commission_bps=models.PositiveSmallIntegerField(default=0,validators=[MaxValueValidator(10000)])
    support_text=models.CharField(max_length=250,blank=True)
    def __str__(self): return 'Configuración global'

# 0.9.6 — legal documents, consent evidence, privacy requests and supplier identity.
class LegalDocument(models.Model):
    class Status(models.TextChoices):
        DRAFT='draft','Borrador'; PUBLISHED='published','Publicado'; ARCHIVED='archived','Archivado'
    class Slug(models.TextChoices):
        TERMS='terms','Términos de uso'; PRIVACY='privacy','Política de tratamiento de datos';
        COOKIES='cookies','Política de cookies'; SELLER='seller_terms','Condiciones para comercios';
        COURIER='courier_terms','Condiciones para domiciliarios'; CONSUMER='consumer_policy','Política de compras, cambios y reclamaciones';
        ALGORITHM='algorithm_notice','Información sobre sistemas automatizados'
    slug=models.CharField(max_length=32,choices=Slug.choices)
    title=models.CharField(max_length=160)
    version=models.CharField(max_length=30)
    content=models.TextField()
    status=models.CharField(max_length=12,choices=Status.choices,default=Status.DRAFT)
    effective_at=models.DateTimeField(null=True,blank=True)
    legal_review_completed=models.BooleanField(default=False,verbose_name='Revisión jurídica documentada')
    legal_review_reference=models.CharField(max_length=180,blank=True,help_text='Concepto, radicado o referencia del abogado revisor.')
    legal_reviewed_at=models.DateTimeField(null=True,blank=True)
    legal_reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='legal_documents_reviewed')
    published_at=models.DateTimeField(null=True,blank=True)
    created_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='legal_documents_created')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['slug','version'],name='unique_legal_document_version')]
        ordering=['slug','-created_at']
    @property
    def content_hash(self):
        import hashlib
        return hashlib.sha256(self.content.encode('utf-8')).hexdigest()
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.status==self.Status.PUBLISHED and (not self.legal_review_completed or not self.legal_review_reference.strip() or not self.legal_reviewed_at or not self.legal_reviewed_by_id):
            raise ValidationError('No publiques un documento sin revisión jurídica documentada, referencia y responsable revisor.')
    def save(self,*args,**kwargs):
        if self.status==self.Status.PUBLISHED and (not self.legal_review_completed or not self.legal_review_reference.strip() or not self.legal_reviewed_at or not self.legal_reviewed_by_id):
            from django.core.exceptions import ValidationError
            raise ValidationError('No publiques un documento sin revisión jurídica documentada, referencia y responsable revisor.')
        if self.pk:
            old=type(self).objects.get(pk=self.pk)
            if old.status==self.Status.PUBLISHED and (old.content!=self.content or old.version!=self.version or old.slug!=self.slug or old.title!=self.title or old.effective_at!=self.effective_at or old.legal_review_completed!=self.legal_review_completed or old.legal_review_reference!=self.legal_review_reference or old.legal_reviewed_at!=self.legal_reviewed_at or old.legal_reviewed_by_id!=self.legal_reviewed_by_id):
                from django.core.exceptions import ValidationError
                raise ValidationError('Un documento publicado es inmutable. Crea una nueva versión.')
        if self.status==self.Status.PUBLISHED and not self.published_at:
            self.published_at=timezone.now()
        super().save(*args,**kwargs)
    def __str__(self): return f'{self.get_slug_display()} · {self.version}'

class LegalConsent(models.Model):
    class Purpose(models.TextChoices):
        ACCOUNT='account','Cuenta'; SELLER='seller','Comerciante'; COURIER='courier','Domiciliario'; OPTIONAL='optional','Finalidad opcional'
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='legal_consents')
    document=models.ForeignKey(LegalDocument,on_delete=models.PROTECT,related_name='consents')
    document_version=models.CharField(max_length=30)
    document_hash=models.CharField(max_length=64)
    purpose=models.CharField(max_length=12,choices=Purpose.choices,default=Purpose.ACCOUNT)
    accepted=models.BooleanField(default=True)
    accepted_at=models.DateTimeField(default=timezone.now)
    ip_hash=models.CharField(max_length=64,blank=True)
    user_agent=models.CharField(max_length=240,blank=True)
    class Meta:
        indexes=[models.Index(fields=['user','purpose','-accepted_at'])]
    def __str__(self): return f'{self.user} · {self.document.slug} v{self.document_version}'

class DataSubjectRequest(models.Model):
    class Kind(models.TextChoices):
        ACCESS='access','Consulta de datos'; CLAIM='claim','Reclamo de habeas data'; RECTIFY='rectify','Actualización o rectificación'; DELETE='delete','Supresión'; REVOKE='revoke','Revocatoria de autorización'
    class State(models.TextChoices):
        OPEN='open','Radicada'; REVIEW='review','En revisión'; ANSWERED='answered','Respondida'; CLOSED='closed','Cerrada'
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='data_subject_requests')
    kind=models.CharField(max_length=12,choices=Kind.choices)
    description=models.TextField(max_length=3000)
    state=models.CharField(max_length=10,choices=State.choices,default=State.OPEN)
    response=models.TextField(blank=True,max_length=3000)
    due_at=models.DateField(null=True,blank=True,help_text='Fecha objetivo asignada manualmente según el tipo de solicitud y prórrogas aplicables.')
    received_at=models.DateTimeField(auto_now_add=True)
    answered_at=models.DateTimeField(null=True,blank=True)
    handled_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='data_subject_requests_handled')
    class Meta:
        ordering=['-received_at']
        indexes=[models.Index(fields=['state','received_at'])]
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.state in (self.State.ANSWERED,self.State.CLOSED) and not self.response.strip():raise ValidationError('Registra una respuesta antes de cerrar la solicitud.')
    def __str__(self): return f'Radicado privacidad #{self.pk} · {self.get_kind_display()}'

class MerchantLegalProfile(models.Model):
    class SupplierType(models.TextChoices):
        NATURAL='natural','Persona natural'; LEGAL='legal','Persona jurídica'
    business=models.OneToOneField(Business,on_delete=models.CASCADE,related_name='legal_profile')
    supplier_type=models.CharField(max_length=10,choices=SupplierType.choices,default=SupplierType.NATURAL)
    legal_name=models.CharField(max_length=180,blank=True)
    tax_id=models.CharField(max_length=30,blank=True,verbose_name='NIT o documento del oferente')
    tax_price_status=models.CharField(max_length=16,choices=[('pending','Pendiente'),('included','Impuestos incluidos en el precio final'),('not_applicable','No aplica / no responsable según su situación tributaria')],default='pending')
    notification_address=models.CharField(max_length=250,blank=True)
    delivery_time_notice=models.CharField(max_length=180,blank=True,help_text='Plazo estimado que se informa antes de confirmar la compra.')
    contact_email=models.EmailField(blank=True)
    contact_phone=models.CharField(max_length=30,blank=True)
    legal_representative=models.CharField(max_length=180,blank=True)
    registry_reference=models.CharField(max_length=100,blank=True)
    verified=models.BooleanField(default=False)
    verified_at=models.DateTimeField(null=True,blank=True)
    verified_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='merchant_profiles_verified')
    updated_at=models.DateTimeField(auto_now=True)
    @property
    def is_complete(self):
        return all([self.legal_name.strip(),self.tax_id.strip(),self.notification_address.strip(),self.delivery_time_notice.strip(),self.contact_email.strip(),self.contact_phone.strip(),self.tax_price_status in ('included','not_applicable')])
    def __str__(self): return f'{self.business.name} · {self.legal_name or "Perfil legal incompleto"}'

# 0.9.6 — courier work relationship evidence. A pending mode is deliberate: the app
# must not label a worker independent without reviewing the real relationship.
class CourierWorkProfile(models.Model):
    class Mode(models.TextChoices):
        PENDING='pending','Pendiente de definición'; DEPENDENT='dependent','Dependiente'; INDEPENDENT='independent','Independiente/autónomo'
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='courier_work_profile')
    relationship_mode=models.CharField(max_length=12,choices=Mode.choices,default=Mode.PENDING)
    identity_verified_at=models.DateTimeField(null=True,blank=True)
    identity_verification_method=models.CharField(max_length=60,blank=True)
    identity_reference_masked=models.CharField(max_length=40,blank=True)
    arl_status=models.CharField(max_length=12,choices=[('pending','Pendiente'),('active','Activa'),('suspended','Suspendida'),('inactive','Inactiva')],default='pending')
    arl_provider=models.CharField(max_length=120,blank=True)
    arl_policy_reference=models.CharField(max_length=120,blank=True)
    arl_coverage_start=models.DateField(null=True,blank=True)
    arl_coverage_end=models.DateField(null=True,blank=True)
    arl_verified_at=models.DateTimeField(null=True,blank=True)
    agreement_document=models.ForeignKey(LegalDocument,on_delete=models.PROTECT,null=True,blank=True)
    agreement_accepted_at=models.DateTimeField(null=True,blank=True)
    algorithm_notice_document=models.ForeignKey(LegalDocument,on_delete=models.PROTECT,null=True,blank=True,related_name='courier_algorithm_profiles')
    algorithm_notice_ack_at=models.DateTimeField(null=True,blank=True)
    human_review_requested_at=models.DateTimeField(null=True,blank=True)
    human_review_reason=models.CharField(max_length=1000,blank=True)
    human_review_state=models.CharField(max_length=12,choices=[('none','Sin solicitud'),('pending','Pendiente'),('reviewed','Revisada')],default='none')
    human_reviewed_at=models.DateTimeField(null=True,blank=True)
    human_reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='courier_reviews_handled')
    active=models.BooleanField(default=False)
    activated_at=models.DateTimeField(null=True,blank=True)
    deactivated_at=models.DateTimeField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    def save(self,*args,**kwargs):
        if self.active and not self.activated_at:self.activated_at=timezone.now()
        if self.active:self.deactivated_at=None
        elif self.activated_at and not self.deactivated_at:self.deactivated_at=timezone.now()
        super().save(*args,**kwargs)
    def clean(self):
        from django.core.exceptions import ValidationError
        masked=(self.identity_reference_masked or '').replace(' ','')
        if masked.isdigit() and len(masked)>4:raise ValidationError('No almacenes el documento completo; registra una referencia enmascarada o solo sus últimos cuatro dígitos.')
        if self.active and self.relationship_mode==self.Mode.PENDING:raise ValidationError('Define la modalidad real antes de activar al domiciliario.')
        if self.active and (not self.identity_verified_at or not self.identity_verification_method.strip() or not self.identity_reference_masked.strip()):raise ValidationError('Verifica la identidad y registra el método y la referencia enmascarada antes de activar al domiciliario.')
        if self.active and (not self.agreement_document_id or self.agreement_document.slug!='courier_terms' or self.agreement_document.status!='published' or not self.agreement_accepted_at or not self.algorithm_notice_document_id or self.algorithm_notice_document.slug!='algorithm_notice' or self.algorithm_notice_document.status!='published' or not self.algorithm_notice_ack_at):raise ValidationError('Faltan condiciones o información de sistemas automatizados aceptadas.')
        if self.active and (not LegalConsent.objects.filter(user=self.user,document=self.agreement_document,purpose='courier',accepted=True).exists() or not LegalConsent.objects.filter(user=self.user,document=self.algorithm_notice_document,purpose='courier',accepted=True).exists()):raise ValidationError('Falta evidencia de aceptación de los documentos del domiciliario.')
        if self.active and getattr(settings,'REQUIRE_COURIER_COMPLIANCE',False) and (self.arl_status!='active' or not self.arl_provider.strip() or not self.arl_policy_reference.strip() or not self.arl_verified_at or not self.arl_coverage_start or self.arl_coverage_start>timezone.localdate() or (self.arl_coverage_end and self.arl_coverage_end<timezone.localdate())):raise ValidationError('Antes de activar en producción, verifica la afiliación y vigencia de cobertura de riesgos laborales.')
    @property
    def ready_for_dispatch(self):
        today=timezone.localdate()
        arl_ready=(not getattr(settings,'REQUIRE_COURIER_COMPLIANCE',False)) or (self.arl_status=='active' and bool(self.arl_provider.strip()) and bool(self.arl_policy_reference.strip()) and bool(self.arl_verified_at) and bool(self.arl_coverage_start) and self.arl_coverage_start<=today and (not self.arl_coverage_end or self.arl_coverage_end>=today))
        return bool(arl_ready and self.active and self.relationship_mode!=self.Mode.PENDING and self.identity_verified_at and bool(self.identity_verification_method.strip()) and bool(self.identity_reference_masked.strip()) and self.agreement_document_id and self.agreement_document.slug=='courier_terms' and self.agreement_document.status=='published' and self.agreement_accepted_at and self.algorithm_notice_document_id and self.algorithm_notice_document.slug=='algorithm_notice' and self.algorithm_notice_document.status=='published' and self.algorithm_notice_ack_at and LegalConsent.objects.filter(user=self.user,document=self.agreement_document,purpose='courier',accepted=True).exists() and LegalConsent.objects.filter(user=self.user,document=self.algorithm_notice_document,purpose='courier',accepted=True).exists())
    def __str__(self): return f'{self.user} · {self.get_relationship_mode_display()}'

class CourierWorkStatusEvent(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='courier_work_status_events')
    relationship_mode=models.CharField(max_length=12,choices=CourierWorkProfile.Mode.choices)
    active=models.BooleanField(default=False)
    effective_at=models.DateTimeField(default=timezone.now)
    recorded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='courier_status_events_recorded')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering=['-effective_at','-id']
        indexes=[models.Index(fields=['user','-effective_at'])]
    def __str__(self):return f'{self.user} · {self.relationship_mode} · {self.effective_at:%Y-%m-%d}'

class CourierWorkSession(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='courier_work_sessions')
    started_at=models.DateTimeField(default=timezone.now)
    ended_at=models.DateTimeField(null=True,blank=True)
    source=models.CharField(max_length=20,default='manual')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[
            models.CheckConstraint(condition=models.Q(ended_at__isnull=True)|models.Q(ended_at__gt=models.F('started_at')),name='courier_session_valid_range'),
            models.UniqueConstraint(fields=['user'],condition=models.Q(ended_at__isnull=True),name='unique_open_courier_session')
        ]
        indexes=[models.Index(fields=['user','started_at'])]
    @property
    def duration_seconds(self):
        end=self.ended_at or timezone.now()
        return max(0,int((end-self.started_at).total_seconds()))
    def __str__(self): return f'{self.user} · {self.started_at:%Y-%m-%d %H:%M}'

class CourierContributionRecord(models.Model):
    class State(models.TextChoices):
        DRAFT='draft','Borrador'; REVIEW='review','En revisión'; PAID='paid','Pagado'; VOID='void','Anulado'
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='courier_contributions')
    period=models.DateField(help_text='Primer día del mes')
    gross_income=models.PositiveBigIntegerField(default=0)
    contribution_base=models.PositiveBigIntegerField(default=0,help_text='Base reportada/revisada por el responsable; no es una liquidación automática.')
    health_total=models.PositiveBigIntegerField(default=0)
    pension_total=models.PositiveBigIntegerField(default=0)
    arl_total=models.PositiveBigIntegerField(default=0)
    platform_health_pension_share=models.PositiveBigIntegerField(default=0)
    worker_health_pension_share=models.PositiveBigIntegerField(default=0)
    platform_arl_share=models.PositiveBigIntegerField(default=0)
    state=models.CharField(max_length=10,choices=State.choices,default=State.DRAFT)
    reference=models.CharField(max_length=120,blank=True)
    note=models.CharField(max_length=500,blank=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user','period'],name='unique_courier_contribution_period')]
    def clean(self):
        from django.core.exceptions import ValidationError
        from market.models import CourierMembership
        if self.user_id and not CourierMembership.objects.filter(user=self.user).exists():raise ValidationError('El registro de aportes debe corresponder a un usuario vinculado como domiciliario.')
    def __str__(self): return f'{self.user} · {self.period:%Y-%m}'

# 0.9.7 — merchant-side bookkeeping only; SahaGo never receives or holds sale funds.
class OrderPayment(models.Model):
    class State(models.TextChoices):
        PENDING='pending','Pendiente de confirmación'; PARTIAL='partial','Pago parcial'; PAID='paid','Recibido por el negocio'; DISPUTED='disputed','En revisión'
    order=models.OneToOneField(Order,on_delete=models.PROTECT,related_name='payment_record')
    business=models.ForeignKey(Business,on_delete=models.PROTECT,related_name='order_payment_records')
    method=models.CharField(max_length=15,choices=Order.PaymentMethod.choices)
    amount_due=models.PositiveBigIntegerField()
    amount_received=models.PositiveBigIntegerField(default=0)
    state=models.CharField(max_length=12,choices=State.choices,default=State.PENDING)
    reference=models.CharField(max_length=120,blank=True)
    note=models.CharField(max_length=500,blank=True)
    recorded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True)
    confirmed_at=models.DateTimeField(null=True,blank=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        indexes=[models.Index(fields=['business','state','-updated_at'])]
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.order_id and self.business_id and self.order.business_id!=self.business_id: raise ValidationError('El registro debe pertenecer al negocio del pedido.')
        if self.amount_received>self.amount_due: raise ValidationError('El importe recibido no puede superar el total del pedido.')
        if self.state==self.State.PAID and self.amount_received!=self.amount_due: raise ValidationError('Un pago recibido debe cubrir el total del pedido.')
        if self.state==self.State.PARTIAL and not 0<self.amount_received<self.amount_due: raise ValidationError('Un pago parcial debe ser mayor que cero y menor que el total.')
        if self.state==self.State.PENDING and self.amount_received!=0: raise ValidationError('Un pago pendiente no puede tener importe recibido.')
    def __str__(self): return f'Pedido #{self.order_id} · {self.get_state_display()}'

class OrderPaymentEvent(models.Model):
    payment=models.ForeignKey(OrderPayment,on_delete=models.PROTECT,related_name='events')
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    previous_state=models.CharField(max_length=12,blank=True)
    new_state=models.CharField(max_length=12)
    amount_received=models.PositiveBigIntegerField()
    note=models.CharField(max_length=500,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta: ordering=['-created_at']
    def __str__(self): return f'Pago pedido #{self.payment.order_id} · {self.new_state}'

# 0.9.8 — append-only security/business audit trail; never store secrets or full payloads.
class AuditEvent(models.Model):
    class Severity(models.TextChoices):
        INFO='info','Información'; WARNING='warning','Advertencia'; CRITICAL='critical','Crítico'
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='sahago_audit_events')
    business=models.ForeignKey(Business,on_delete=models.PROTECT,null=True,blank=True,related_name='audit_events')
    action=models.CharField(max_length=80)
    object_type=models.CharField(max_length=80,blank=True)
    object_id=models.CharField(max_length=80,blank=True)
    severity=models.CharField(max_length=10,choices=Severity.choices,default=Severity.INFO)
    request_id=models.CharField(max_length=64,blank=True)
    ip_hash=models.CharField(max_length=64,blank=True)
    metadata=models.JSONField(default=dict,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering=['-created_at']
        indexes=[models.Index(fields=['action','-created_at']),models.Index(fields=['business','-created_at'])]
    def __str__(self): return f'{self.action} · {self.created_at:%Y-%m-%d %H:%M}'

# 0.9.9 — controlled, per-business commercial pilot.
class PilotEnrollment(models.Model):
    class State(models.TextChoices): INVITED='invited','Invitado'; ACTIVE='active','Activo'; PAUSED='paused','Pausado'; COMPLETED='completed','Finalizado'
    business=models.OneToOneField(Business,on_delete=models.PROTECT,related_name='pilot_enrollment')
    state=models.CharField(max_length=12,choices=State.choices,default=State.INVITED)
    starts_at=models.DateTimeField(null=True,blank=True)
    ends_at=models.DateTimeField(null=True,blank=True)
    target_orders=models.PositiveSmallIntegerField(default=20)
    merchant_training=models.BooleanField(default=False)
    courier_training=models.BooleanField(default=False)
    test_order_completed=models.BooleanField(default=False)
    legal_review_completed=models.BooleanField(default=False)
    payment_flow_tested=models.BooleanField(default=False)
    support_contact_confirmed=models.BooleanField(default=False)
    notes=models.TextField(blank=True,max_length=2000)
    created_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    @property
    def checklist_complete(self):
        return all([self.merchant_training,self.courier_training,self.test_order_completed,self.legal_review_completed,self.payment_flow_tested,self.support_contact_confirmed])
    @property
    def legal_documents_ready(self):
        required=['terms','privacy','cookies','seller_terms','courier_terms','consumer_policy','algorithm_notice']
        return set(LegalDocument.objects.filter(slug__in=required,status='published').filter(models.Q(effective_at__isnull=True)|models.Q(effective_at__lte=timezone.now())).values_list('slug',flat=True))==set(required)
    @property
    def legal_profile_complete(self):
        try: return self.business.legal_profile.is_complete and self.business.legal_profile.verified
        except MerchantLegalProfile.DoesNotExist: return False
    @property
    def seller_terms_accepted(self):
        doc=LegalDocument.objects.filter(slug='seller_terms',status='published').filter(models.Q(effective_at__isnull=True)|models.Q(effective_at__lte=timezone.now())).order_by('-published_at','-id').first()
        return bool(doc and LegalConsent.objects.filter(user=self.business.owner,document=doc,purpose='seller',accepted=True).exists())
    @property
    def ready(self): return bool(self.business.approved and self.legal_profile_complete and self.legal_documents_ready and self.seller_terms_accepted and self.checklist_complete)
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.starts_at and self.ends_at and self.ends_at<=self.starts_at: raise ValidationError('El cierre del piloto debe ser posterior al inicio.')
        if self.state==self.State.ACTIVE and not self.starts_at:raise ValidationError('Indica la fecha de inicio del piloto.')
        if self.state==self.State.COMPLETED and not self.ends_at:raise ValidationError('Indica la fecha de finalización del piloto.')
        if self.state==self.State.ACTIVE and not self.ready: raise ValidationError('No se puede activar el piloto: falta aprobación, perfil legal, documentos o lista de preparación.')
    def __str__(self): return f'{self.business.name} · {self.get_state_display()}'

class AdminTOTPDevice(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='sahago_totp_device')
    secret_encrypted=models.TextField()
    enabled=models.BooleanField(default=True)
    last_counter=models.BigIntegerField(default=-1)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    def __str__(self): return f'MFA · {self.user}'


class CourierIncomeEntry(models.Model):
    class Payer(models.TextChoices): BUSINESS='business','Negocio'; CUSTOMER='customer','Cliente'; PLATFORM='platform','SahaGo'; OTHER='other','Otro'
    delivery=models.OneToOneField(Delivery,on_delete=models.PROTECT,related_name='courier_income')
    gross_amount=models.PositiveBigIntegerField(help_text='Ingreso bruto que corresponde al domiciliario por esta entrega.')
    payer_type=models.CharField(max_length=12,choices=Payer.choices)
    note=models.CharField(max_length=500,blank=True)
    recorded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    @property
    def amount_received(self):return self.payments.aggregate(total=models.Sum('amount'))['total'] or 0
    @property
    def state(self):
        received=self.amount_received
        return 'paid' if received>=self.gross_amount else 'partial' if received else 'pending'
    @property
    def pending_amount(self):return max(0,self.gross_amount-self.amount_received)
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.gross_amount<=0:raise ValidationError('El ingreso bruto debe ser mayor que cero.')
        if self.delivery_id and (self.delivery.order.status!='delivered' or not self.delivery.verified_at):raise ValidationError('Solo se registra ingreso por entregas completadas y verificadas.')
        if self.pk:
            received=self.payments.aggregate(total=models.Sum('amount'))['total'] or 0
            if received>self.gross_amount:raise ValidationError('El ingreso bruto no puede quedar por debajo de los abonos registrados.')
    def __str__(self):return f'Domiciliario {self.delivery.courier.user} · Pedido #{self.delivery.order_id}'

class CourierIncomePayment(models.Model):
    entry=models.ForeignKey(CourierIncomeEntry,on_delete=models.PROTECT,related_name='payments')
    amount=models.PositiveBigIntegerField()
    paid_at=models.DateTimeField(default=timezone.now)
    reference=models.CharField(max_length=120,blank=True)
    note=models.CharField(max_length=300,blank=True)
    recorded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:ordering=['-paid_at','-id']
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.amount<=0:raise ValidationError('El abono debe ser mayor que cero.')
        existing=self.entry.payments.exclude(pk=self.pk).aggregate(total=models.Sum('amount'))['total'] or 0
        if existing+self.amount>self.entry.gross_amount:raise ValidationError('Los abonos superarían el ingreso bruto registrado.')
    def __str__(self):return f'Abono {self.amount} · {self.entry}'

class CourierIncidentReport(models.Model):
    class State(models.TextChoices): OPEN='open','Radicado'; REVIEW='review','En revisión'; SENT='sent','Reportado a ARL'; CLOSED='closed','Cerrado'
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='courier_incidents')
    delivery=models.ForeignKey(Delivery,on_delete=models.PROTECT,null=True,blank=True,related_name='incident_reports')
    incident_at=models.DateTimeField()
    description=models.TextField(max_length=2000)
    location=models.CharField(max_length=250,blank=True)
    state=models.CharField(max_length=10,choices=State.choices,default=State.OPEN)
    arl_reference=models.CharField(max_length=120,blank=True)
    response_note=models.CharField(max_length=1000,blank=True)
    reported_at=models.DateTimeField(auto_now_add=True)
    handled_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='courier_incidents_handled')
    handled_at=models.DateTimeField(null=True,blank=True)
    class Meta:ordering=['-reported_at']
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.delivery_id and self.delivery.courier.user_id!=self.user_id:raise ValidationError('El reporte debe pertenecer al domiciliario asignado.')
        if self.state==self.State.SENT and not self.arl_reference.strip():raise ValidationError('Registra la referencia del reporte a la ARL antes de marcarlo como enviado.')
        if self.state==self.State.CLOSED and not self.response_note.strip():raise ValidationError('Registra la gestión realizada antes de cerrar el incidente.')
    def __str__(self):return f'Incidente #{self.pk} · {self.user}'

class CourierSafetyTrainingRecord(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='courier_safety_trainings')
    title=models.CharField(max_length=160)
    version=models.CharField(max_length=30)
    completed_at=models.DateTimeField(default=timezone.now)
    trainer=models.CharField(max_length=120,blank=True)
    evidence_reference=models.CharField(max_length=120,blank=True)
    recorded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='courier_trainings_recorded')
    class Meta:ordering=['-completed_at']
    def clean(self):
        from django.core.exceptions import ValidationError
        from market.models import CourierMembership
        if self.user_id and not CourierMembership.objects.filter(user=self.user).exists():raise ValidationError('La capacitación debe corresponder a un usuario vinculado como domiciliario.')
    def __str__(self):return f'{self.user} · {self.title} v{self.version}'

class CourierPPERecord(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='courier_ppe_records')
    item=models.CharField(max_length=120)
    delivered_at=models.DateTimeField(default=timezone.now)
    acknowledged_at=models.DateTimeField(null=True,blank=True)
    condition=models.CharField(max_length=250,blank=True)
    reference=models.CharField(max_length=120,blank=True)
    recorded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='courier_ppe_recorded')
    class Meta:ordering=['-delivered_at']
    def clean(self):
        from django.core.exceptions import ValidationError
        from market.models import CourierMembership
        if self.user_id and not CourierMembership.objects.filter(user=self.user).exists():raise ValidationError('El elemento de protección debe corresponder a un usuario vinculado como domiciliario.')
    def __str__(self):return f'{self.user} · {self.item}'

class ConsumerPQRRecord(models.Model):
    class State(models.TextChoices): OPEN='open','Abierta'; REVIEW='review','En revisión'; ANSWERED='answered','Respondida'
    ticket=models.OneToOneField(SupportTicket,on_delete=models.PROTECT,related_name='pqr_record')
    response_due_at=models.DateField(null=True,blank=True,help_text='Fecha objetivo de respuesta, calculada/validada por el responsable teniendo en cuenta festivos.')
    state=models.CharField(max_length=10,choices=State.choices,default=State.OPEN)
    assigned_to=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='consumer_pqrs_assigned')
    responded_at=models.DateTimeField(null=True,blank=True)
    resolution_note=models.CharField(max_length=1000,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:ordering=['response_due_at','-created_at']
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.state==self.State.ANSWERED and not self.resolution_note.strip():raise ValidationError('Registra la respuesta o solución antes de marcar el PQR como respondido.')
    def __str__(self):return f'PQR pedido #{self.ticket.order_id or "—"} · {self.ticket.subject}'
