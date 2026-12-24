import csv
from django.core.exceptions import ValidationError as DjangoValidationError
from calendar import monthrange
from datetime import date,datetime,time,timedelta
from io import StringIO
from zoneinfo import ZoneInfo
from django.contrib.auth import get_user_model
from django.db import transaction,IntegrityError
from django.conf import settings
from django.db.models import Q
from django.db.models import Sum,Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers,viewsets,status
from rest_framework.decorators import api_view,permission_classes,action
from rest_framework.permissions import AllowAny,IsAuthenticated,IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView
from market.models import Business,Order,CourierMembership,Delivery
from .models import (SupportTicket,Revenue,LegalDocument,LegalConsent,DataSubjectRequest,
    MerchantLegalProfile,CourierWorkProfile,CourierWorkSession,CourierContributionRecord,
    OrderPayment,OrderPaymentEvent,PilotEnrollment,AuditEvent,CourierIncomeEntry,CourierIncomePayment,
    CourierIncidentReport,CourierSafetyTrainingRecord,CourierPPERecord,CourierWorkStatusEvent,ConsumerPQRRecord)
from .services import active_subscription,commission_rate
from .audit import audit_event

class TicketSerializer(serializers.ModelSerializer):
    class Meta:
        model=SupportTicket
        fields=['id','business','order','kind','subject','message','state','response','created_at','updated_at','pqr_state','pqr_due_at','can_business_reply']
        read_only_fields=['state','response','created_at','updated_at','pqr_state','pqr_due_at','can_business_reply']
    pqr_state=serializers.SerializerMethodField()
    pqr_due_at=serializers.SerializerMethodField()
    can_business_reply=serializers.SerializerMethodField()
    def get_pqr_state(self,obj):
        try:return obj.pqr_record.state
        except ConsumerPQRRecord.DoesNotExist:return None
    def get_pqr_due_at(self,obj):
        try:return obj.pqr_record.response_due_at
        except ConsumerPQRRecord.DoesNotExist:return None
    def get_can_business_reply(self,obj):
        user=self.context['request'].user
        try:has_pqr=bool(obj.pqr_record and obj.pqr_record.state!='answered')
        except ConsumerPQRRecord.DoesNotExist:has_pqr=False
        return bool(has_pqr and obj.state!='closed' and obj.business_id and obj.business.owner_id==user.id and obj.user_id!=user.id)
    def validate(self,data):
        user=self.context['request'].user
        order=data.get('order');business=data.get('business')
        if order and not (order.customer_id==user.pk or order.business.owner_id==user.pk): raise serializers.ValidationError('Pedido no disponible.')
        if order and business and order.business_id!=business.pk: raise serializers.ValidationError('El pedido pertenece a otro negocio.')
        if order: data['business']=order.business
        elif business and business.owner_id!=user.pk and not business.approved: raise serializers.ValidationError('Negocio no disponible.')
        return data

class TicketView(viewsets.ModelViewSet):
    serializer_class=TicketSerializer
    http_method_names=['get','post','head','options']
    def get_queryset(self): return SupportTicket.objects.filter(Q(user=self.request.user)|Q(business__owner=self.request.user)).distinct().order_by('-id')
    @transaction.atomic
    def perform_create(self,serializer):
        obj=serializer.save(user=self.request.user)
        is_consumer_pqr=(not obj.business_id or obj.business.owner_id!=obj.user_id)
        if obj.kind in ('claim','refund','retracto','warranty','payment_reversal') and is_consumer_pqr:
            ConsumerPQRRecord.objects.get_or_create(ticket=obj)
        audit_event('support.ticket.created',request=self.request,obj=obj,business=obj.business,metadata={'kind':obj.kind})
    @action(detail=True,methods=['post'],url_path='reply')
    @transaction.atomic
    def reply(self,request,pk=None):
        ticket=get_object_or_404(SupportTicket.objects.select_for_update(),pk=pk,business__owner=request.user)
        if ticket.user_id==request.user.id or ticket.kind not in ('claim','refund','retracto','warranty','payment_reversal'):
            return Response({'detail':'No tienes permiso para responder este PQR.'},status=403)
        pqr=ConsumerPQRRecord.objects.select_for_update().filter(ticket=ticket).first()
        if not pqr or pqr.state==ConsumerPQRRecord.State.ANSWERED or ticket.state=='closed':return Response({'detail':'Este PQR ya fue respondido o no está disponible.'},status=409)
        response=str(request.data.get('response','')).strip()
        if not response or len(response)>3000:return Response({'response':'La respuesta es obligatoria y no puede superar 3000 caracteres.'},status=400)
        ticket.response=response;ticket.state='closed';ticket.save(update_fields=['response','state','updated_at'])
        pqr.state=ConsumerPQRRecord.State.ANSWERED;pqr.responded_at=timezone.now();pqr.resolution_note=response[:1000];pqr.assigned_to=request.user;pqr.save()
        audit_event('consumer.pqr.answered',request=request,business=ticket.business,obj=pqr,metadata={'kind':ticket.kind,'status':'answered'})
        return Response(TicketSerializer(ticket,context={'request':request}).data)

@api_view(['GET'])
def my_plan(request,pk):
    b=get_object_or_404(Business,pk=pk,owner=request.user)
    s=active_subscription(b)
    rows=Revenue.objects.filter(business=b).order_by('-id')[:100]
    return Response({'plan':s.plan.name if s else 'Sin suscripción','monthly_price':s.plan.monthly_price if s else 0,'commission_bps':commission_rate(b),'ends_at':s.ends_at if s else None,'revenue':list(rows.values('id','kind','amount','state','created_at','reference'))})

@api_view(['GET'])
@permission_classes([AllowAny])
def legal_documents(request):
    now=timezone.now()
    rows=LegalDocument.objects.filter(status=LegalDocument.Status.PUBLISHED)
    rows=rows.filter(Q(effective_at__isnull=True)|Q(effective_at__lte=now))
    current={}
    for doc in rows.order_by('slug','-published_at','-id'):
        current.setdefault(doc.slug,doc)
    return Response([{'slug':d.slug,'title':d.title,'version':d.version,'content':d.content,'effective_at':d.effective_at,'published_at':d.published_at,'content_hash':d.content_hash} for d in current.values()])

class ConsentSerializer(serializers.Serializer):
    slug=serializers.ChoiceField(choices=LegalDocument.Slug.choices)
    purpose=serializers.ChoiceField(choices=LegalConsent.Purpose.choices,default=LegalConsent.Purpose.ACCOUNT)
    accepted=serializers.BooleanField()

class LegalConsentView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request):
        rows=LegalConsent.objects.filter(user=request.user).select_related('document').order_by('-accepted_at')[:100]
        return Response([{'id':x.id,'slug':x.document.slug,'title':x.document.title,'version':x.document_version,'purpose':x.purpose,'accepted':x.accepted,'accepted_at':x.accepted_at,'document_hash':x.document_hash} for x in rows])
    def post(self,request):
        s=ConsentSerializer(data=request.data);s.is_valid(raise_exception=True);d=s.validated_data
        if not d['accepted']: return Response({'detail':'La revocatoria debe tramitarse como solicitud de privacidad.'},status=400)
        now=timezone.now()
        doc=LegalDocument.objects.filter(slug=d['slug'],status='published').filter(Q(effective_at__isnull=True)|Q(effective_at__lte=now)).order_by('-published_at','-id').first()
        if not doc:return Response({'detail':'No hay una versión vigente y publicada de este documento.'},status=409)
        allowed={LegalConsent.Purpose.ACCOUNT:{'terms','privacy'},LegalConsent.Purpose.SELLER:{'seller_terms'},LegalConsent.Purpose.COURIER:{'courier_terms','algorithm_notice'},LegalConsent.Purpose.OPTIONAL:{'cookies','consumer_policy'}}
        if doc.slug not in allowed[d['purpose']]:return Response({'detail':'El documento no corresponde a la finalidad de aceptación indicada.'},status=400)
        import hashlib,hmac
        ip=request.META.get('REMOTE_ADDR','')
        ip_hash=hmac.new(settings.SECRET_KEY.encode(),ip.encode(),hashlib.sha256).hexdigest() if ip else ''
        row=LegalConsent.objects.create(user=request.user,document=doc,document_version=doc.version,document_hash=doc.content_hash,purpose=d['purpose'],accepted=True,ip_hash=ip_hash,user_agent=request.META.get('HTTP_USER_AGENT','')[:240])
        if d['purpose']==LegalConsent.Purpose.COURIER:
            profile,_=CourierWorkProfile.objects.get_or_create(user=request.user)
            if doc.slug=='courier_terms':
                profile.agreement_document=doc;profile.agreement_accepted_at=row.accepted_at
                profile.save(update_fields=['agreement_document','agreement_accepted_at','updated_at'])
            if doc.slug=='algorithm_notice':
                profile.algorithm_notice_document=doc;profile.algorithm_notice_ack_at=row.accepted_at
                profile.save(update_fields=['algorithm_notice_document','algorithm_notice_ack_at','updated_at'])
        audit_event('privacy.consent.accepted',request=request,obj=row,metadata={'document_slug':doc.slug,'document_version':doc.version})
        return Response({'id':row.id,'slug':doc.slug,'version':doc.version,'accepted_at':row.accepted_at},status=201)

class DataSubjectRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model=DataSubjectRequest
        fields=['id','kind','description','state','response','due_at','received_at','answered_at']
        read_only_fields=['id','state','response','due_at','received_at','answered_at']
    def create(self,validated_data):
        obj=DataSubjectRequest.objects.create(user=self.context['request'].user,**validated_data)
        audit_event('privacy.request.created',request=self.context['request'],obj=obj,metadata={'kind':obj.kind})
        return obj

class DataSubjectRequestView(viewsets.ModelViewSet):
    serializer_class=DataSubjectRequestSerializer
    http_method_names=['get','post','head','options']
    def get_queryset(self):return DataSubjectRequest.objects.filter(user=self.request.user).order_by('-received_at')

class MerchantLegalProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model=MerchantLegalProfile
        fields=['supplier_type','legal_name','tax_id','tax_price_status','notification_address','delivery_time_notice','contact_email','contact_phone','legal_representative','registry_reference','verified','verified_at','updated_at']
        read_only_fields=['verified','verified_at','updated_at']
    def validate(self,data):
        if data.get('tax_id') and len(data['tax_id'].strip())<5:raise serializers.ValidationError({'tax_id':'Verifica el NIT o documento del proveedor.'})
        return data

@api_view(['GET','PATCH','PUT'])
@transaction.atomic
def merchant_legal_profile(request,pk):
    business=get_object_or_404(Business,pk=pk,owner=request.user)
    profile,_=MerchantLegalProfile.objects.get_or_create(business=business)
    if request.method=='GET':return Response(MerchantLegalProfileSerializer(profile).data)
    s=MerchantLegalProfileSerializer(profile,data=request.data,partial=request.method=='PATCH');s.is_valid(raise_exception=True)
    obj=s.save(verified=False,verified_at=None,verified_by=None)
    audit_event('compliance.merchant_profile.updated',request=request,business=business,obj=obj)
    return Response(MerchantLegalProfileSerializer(obj).data)

def _finance_range(request):
    tz=ZoneInfo('America/Bogota');today=timezone.now().astimezone(tz).date()
    try:
        start=date.fromisoformat(request.query_params.get('start',today.replace(day=1).isoformat()))
        end=date.fromisoformat(request.query_params.get('end',today.isoformat()))
        if start>end or (end-start).days>366:raise ValueError
    except ValueError:raise ValueError('Rango inválido. Máximo 367 días.')
    lo=datetime.combine(start,time.min,tzinfo=tz);hi=datetime.combine(end+timedelta(days=1),time.min,tzinfo=tz)
    return start,end,lo,hi

def _finance_payload(business,start,end,lo,hi):
    orders=list(Order.objects.filter(business=business,created_at__gte=lo,created_at__lt=hi).order_by('-created_at').select_related('customer','delivery__courier__user','delivery__courier_income'))
    rows=[];received=0;pending=0;partial=0;disputed=0
    for order in orders:
        payment=getattr(order,'payment_record',None)
        state=payment.state if payment else 'pending'
        amount=payment.amount_received if payment else 0
        received+=amount
        if order.status!='cancelled' and state=='pending':pending+=order.total
        elif order.status!='cancelled' and state=='partial':partial+=max(0,order.total-amount)
        elif order.status!='cancelled' and state=='disputed':disputed+=max(0,order.total-amount)
        delivery=getattr(order,'delivery',None)
        income=getattr(delivery,'courier_income',None) if delivery else None
        courier_received=income.amount_received if income else 0
        rows.append({'order_id':order.id,'created_at':order.created_at,'status':order.status,'customer_name':order.customer.get_full_name() or order.customer.username,'method':order.payment_method,'order_total':order.total,'merchandise_total':max(0,order.total-order.delivery_fee),'delivery_fee':order.delivery_fee,'payment_state':state,'amount_received':amount,'reference':payment.reference if payment else '', 'courier_name':(delivery.courier.user.get_full_name() or delivery.courier.user.username) if delivery else '', 'courier_income_id':income.id if income else None, 'courier_gross':income.gross_amount if income else 0, 'courier_received':courier_received, 'courier_pending':income.pending_amount if income else 0, 'courier_income_state':income.state if income else 'not_registered', 'courier_payer_type':income.payer_type if income else ''})
    delivered=[o for o in orders if o.status=='delivered']
    revenues=Revenue.objects.filter(business=business,created_at__gte=lo,created_at__lt=hi)
    rev_pending=revenues.filter(state='pending').aggregate(n=Sum('amount'))['n'] or 0
    rev_paid=revenues.filter(state='paid').aggregate(n=Sum('amount'))['n'] or 0
    received_in_period=OrderPayment.objects.filter(order__business=business,confirmed_at__gte=lo,confirmed_at__lt=hi).aggregate(n=Sum('amount_received'))['n'] or 0
    courier_entries_period=CourierIncomeEntry.objects.filter(delivery__order__business=business,delivery__verified_at__gte=lo,delivery__verified_at__lt=hi)
    courier_gross_period=courier_entries_period.aggregate(n=Sum('gross_amount'))['n'] or 0
    courier_pending_period=sum(x.pending_amount for x in courier_entries_period)
    courier_received_period=CourierIncomePayment.objects.filter(entry__delivery__order__business=business,paid_at__gte=lo,paid_at__lt=hi).aggregate(n=Sum('amount'))['n'] or 0
    return {'business':business.name,'range':{'start':start,'end':end},'summary':{
        'orders':len(orders),'delivered_orders':len(delivered),'cancelled_orders':sum(o.status=='cancelled' for o in orders),
        'gross_delivered':sum(o.total for o in delivered),'sales_without_delivery':sum(max(0,o.total-o.delivery_fee) for o in delivered),
        'delivery_fees':sum(o.delivery_fee for o in delivered),'reported_received':received_in_period,'pending_amount':pending,'partial_balance':partial,'disputed_balance':disputed,
        'platform_charges_pending':rev_pending,'platform_charges_paid':rev_paid,
        'courier_gross_recorded':courier_gross_period,'courier_received_recorded':courier_received_period,'courier_pending_recorded':courier_pending_period,
    },'orders':rows,'notice':'Los pagos son declaraciones del negocio. SahaGo no recibe, custodia ni certifica fondos de las ventas.'}

@api_view(['GET'])
def business_finance(request,pk):
    business=get_object_or_404(Business,pk=pk,owner=request.user)
    try:start,end,lo,hi=_finance_range(request)
    except ValueError as exc:return Response({'detail':str(exc)},status=400)
    return Response(_finance_payload(business,start,end,lo,hi))

@api_view(['POST'])
@transaction.atomic
def update_order_payment(request,pk,order_id):
    business=get_object_or_404(Business,pk=pk,owner=request.user)
    order=get_object_or_404(Order.objects.select_for_update(),pk=order_id,business=business)
    state=serializers.ChoiceField(choices=OrderPayment.State.choices).run_validation(request.data.get('state'))
    amount=serializers.IntegerField(min_value=0,max_value=9000000000000000,required=False).run_validation(request.data.get('amount_received',order.total if state=='paid' else 0))
    reference=serializers.CharField(max_length=120,allow_blank=True,required=False).run_validation(request.data.get('reference',''))
    note=serializers.CharField(max_length=500,allow_blank=True,required=False).run_validation(request.data.get('note',''))
    payment=OrderPayment.objects.select_for_update().filter(order=order).first()
    previous=payment.state if payment else ''
    if not payment:payment=OrderPayment(order=order,business=business,method=order.payment_method,amount_due=order.total)
    payment.state=state;payment.amount_received=amount;payment.reference=reference;payment.note=note;payment.recorded_by=request.user
    payment.confirmed_at=timezone.now() if state in ('partial','paid') else None
    try:
        payment.full_clean()
    except DjangoValidationError as exc:
        detail = getattr(exc, 'message_dict', {'detail': exc.messages})
        raise serializers.ValidationError(detail)
    payment.save()
    OrderPaymentEvent.objects.create(payment=payment,actor=request.user,previous_state=previous,new_state=state,amount_received=amount,note=note)
    audit_event('finance.order_payment.updated',request=request,business=business,obj=payment,metadata={'order_id':order.id,'state':state,'amount':amount})
    return Response({'order_id':order.id,'state':payment.state,'amount_due':payment.amount_due,'amount_received':payment.amount_received,'reference':payment.reference,'confirmed_at':payment.confirmed_at})

@api_view(['GET'])
def business_finance_csv(request,pk):
    business=get_object_or_404(Business,pk=pk,owner=request.user)
    try:start,end,lo,hi=_finance_range(request)
    except ValueError as exc:return Response({'detail':str(exc)},status=400)
    data=_finance_payload(business,start,end,lo,hi)
    output=StringIO();writer=csv.writer(output)
    writer.writerow(['Pedido','Fecha','Cliente','Estado pedido','Medio de pago','Total COP','Mercancía COP','Domicilio COP','Estado pago declarado','Recibido declarado COP','Referencia','Domiciliario','Ingreso domiciliario COP','Recibido domiciliario COP','Pendiente domiciliario COP','Quién paga'])
    for row in data['orders']:
        writer.writerow([row['order_id'],row['created_at'],row['customer_name'],row['status'],row['method'],row['order_total'],row['merchandise_total'],row['delivery_fee'],row['payment_state'],row['amount_received'],row['reference'],row['courier_name'],row['courier_gross'],row['courier_received'],row['courier_pending'],row['courier_payer_type']])
    response=HttpResponse('\ufeff'+output.getvalue(),content_type='text/csv; charset=utf-8')
    response['Content-Disposition']=f'attachment; filename="sahago-finanzas-negocio-{pk}.csv"'
    return response

@api_view(['POST'])
@transaction.atomic
def create_courier_income(request,pk,order_id):
    business=get_object_or_404(Business,pk=pk,owner=request.user)
    order=get_object_or_404(Order.objects.select_related('delivery__courier__user'),pk=order_id,business=business,status='delivered')
    delivery=getattr(order,'delivery',None)
    if not delivery:return Response({'detail':'Este pedido no tiene un domiciliario asignado.'},status=409)
    if CourierIncomeEntry.objects.filter(delivery=delivery).exists():return Response({'detail':'Ya existe un registro de ingreso para este domicilio.'},status=409)
    payer=serializers.ChoiceField(choices=[('business','Negocio'),('customer','Cliente'),('other','Otro')]).run_validation(request.data.get('payer_type'))
    gross=serializers.IntegerField(min_value=1,max_value=9000000000000000).run_validation(request.data.get('gross_amount'))
    note=serializers.CharField(max_length=500,allow_blank=True,required=False).run_validation(request.data.get('note',''))
    entry=CourierIncomeEntry.objects.create(delivery=delivery,gross_amount=gross,payer_type=payer,note=note,recorded_by=request.user)
    audit_event('courier.income.created',request=request,business=business,obj=entry,metadata={'amount':gross,'state':'pending'})
    return Response({'id':entry.id,'gross_amount':entry.gross_amount,'amount_received':0,'pending_amount':entry.gross_amount,'state':'pending','payer_type':entry.payer_type},status=201)

@api_view(['POST'])
@transaction.atomic
def add_courier_income_payment(request,pk,order_id):
    business=get_object_or_404(Business,pk=pk,owner=request.user)
    order=get_object_or_404(Order,pk=order_id,business=business,status='delivered')
    delivery=get_object_or_404(Delivery,order=order)
    entry=get_object_or_404(CourierIncomeEntry.objects.select_for_update(),delivery=delivery)
    if entry.payer_type=='platform':return Response({'detail':'Los pagos a cargo de SahaGo solo los registra el superadministrador.'},status=403)
    amount=serializers.IntegerField(min_value=1,max_value=9000000000000000).run_validation(request.data.get('amount'))
    reference=serializers.CharField(max_length=120,allow_blank=True,required=False).run_validation(request.data.get('reference',''))
    note=serializers.CharField(max_length=300,allow_blank=True,required=False).run_validation(request.data.get('note',''))
    payment=CourierIncomePayment(entry=entry,amount=amount,reference=reference,note=note,recorded_by=request.user)
    payment.full_clean();payment.save()
    audit_event('courier.income.payment_recorded',request=request,business=business,obj=payment,metadata={'amount':amount,'state':entry.state})
    return Response({'id':payment.id,'entry_id':entry.id,'amount_received':entry.amount_received,'pending_amount':entry.pending_amount,'state':entry.state},status=201)

@api_view(['GET'])
def courier_profile(request):
    profile=CourierWorkProfile.objects.filter(user=request.user).first()
    if not profile:return Response({'configured':False,'relationship_mode':'pending','ready_for_dispatch':False})
    trainings=CourierSafetyTrainingRecord.objects.filter(user=request.user).values('title','version','completed_at','trainer')[:20]
    ppe=CourierPPERecord.objects.filter(user=request.user).values('id','item','delivered_at','acknowledged_at','condition')[:20]
    return Response({'configured':True,'relationship_mode':profile.relationship_mode,'relationship_mode_label':profile.get_relationship_mode_display(),'identity_verified':bool(profile.identity_verified_at),'identity_verification_method':profile.identity_verification_method,'identity_reference_masked':profile.identity_reference_masked,'arl_status':profile.arl_status,'arl_current':bool(profile.arl_status=='active' and profile.arl_verified_at and profile.arl_coverage_start and profile.arl_coverage_start<=timezone.localdate() and (not profile.arl_coverage_end or profile.arl_coverage_end>=timezone.localdate())),'arl_provider':profile.arl_provider,'arl_policy_reference':profile.arl_policy_reference,'arl_coverage_start':profile.arl_coverage_start,'arl_coverage_end':profile.arl_coverage_end,'agreement_version':profile.agreement_document.version if profile.agreement_document_id else None,'agreement_accepted_at':profile.agreement_accepted_at,'algorithm_notice_acknowledged':bool(profile.algorithm_notice_ack_at),'algorithm_notice_version':profile.algorithm_notice_document.version if profile.algorithm_notice_document_id else None,'active':profile.active,'ready_for_dispatch':profile.ready_for_dispatch,'human_review_state':profile.human_review_state,'human_review_requested_at':profile.human_review_requested_at,'safety_trainings':list(trainings),'ppe_records':list(ppe)})

def _require_courier_profile(user):
    if not CourierMembership.objects.filter(user=user,status='accepted').exists():return None,'No tienes un vínculo activo como domiciliario.'
    profile=CourierWorkProfile.objects.filter(user=user).first()
    if not profile or not profile.ready_for_dispatch:return None,'Tu perfil de domiciliario aún requiere verificación y formalización. Contacta soporte.'
    return profile,None

@api_view(['POST'])
@transaction.atomic
def start_courier_session(request):
    profile,error=_require_courier_profile(request.user)
    if error:return Response({'detail':error},status=403)
    if CourierWorkSession.objects.filter(user=request.user,ended_at__isnull=True).exists():return Response({'detail':'Ya tienes una sesión de conexión abierta.'},status=409)
    try:session=CourierWorkSession.objects.create(user=request.user)
    except IntegrityError:return Response({'detail':'Ya tienes una sesión de conexión abierta.'},status=409)
    audit_event('courier.session.started',request=request,obj=session,metadata={'status':'started'})
    return Response({'id':session.id,'started_at':session.started_at},status=201)

@api_view(['POST'])
@transaction.atomic
def end_courier_session(request):
    session=CourierWorkSession.objects.select_for_update().filter(user=request.user,ended_at__isnull=True).first()
    if not session:return Response({'detail':'No tienes una sesión de conexión abierta.'},status=404)
    session.ended_at=timezone.now();session.save(update_fields=['ended_at'])
    audit_event('courier.session.ended',request=request,obj=session,metadata={'status':'ended'})
    return Response({'id':session.id,'started_at':session.started_at,'ended_at':session.ended_at,'duration_seconds':session.duration_seconds})

@api_view(['GET'])
def courier_monthly_hours(request):
    raw=request.query_params.get('month',timezone.now().astimezone(ZoneInfo('America/Bogota')).strftime('%Y-%m'))
    try:
        period=date.fromisoformat(raw+'-01');next_period=date(period.year+int(period.month==12),1 if period.month==12 else period.month+1,1)
    except ValueError:return Response({'detail':'Usa el formato YYYY-MM.'},status=400)
    tz=ZoneInfo('America/Bogota');lo=datetime.combine(period,time.min,tzinfo=tz);hi=datetime.combine(next_period,time.min,tzinfo=tz)
    sessions=CourierWorkSession.objects.filter(user=request.user,started_at__lt=hi).filter(Q(ended_at__isnull=True)|Q(ended_at__gt=lo)).order_by('started_at')
    rows=[];total=0
    for s in sessions:
        start=max(s.started_at,lo);end=min(s.ended_at or timezone.now(),hi)
        seconds=max(0,int((end-start).total_seconds()));total+=seconds
        rows.append({'id':s.id,'started_at':s.started_at,'ended_at':s.ended_at,'seconds_in_period':seconds})
    delivery_rows=Delivery.objects.filter(courier__user=request.user,verified_at__gte=lo,verified_at__lt=hi).select_related('order__business')
    active_delivery_seconds=sum(max(0,int((d.verified_at-d.assigned_at).total_seconds())) for d in delivery_rows)
    income_entries=CourierIncomeEntry.objects.filter(delivery__courier__user=request.user,delivery__verified_at__gte=lo,delivery__verified_at__lt=hi).select_related('delivery__order__business')
    gross=sum(x.gross_amount for x in income_entries)
    income_payments=CourierIncomePayment.objects.filter(entry__delivery__courier__user=request.user,paid_at__gte=lo,paid_at__lt=hi)
    received=income_payments.aggregate(n=Sum('amount'))['n'] or 0
    contributions=CourierContributionRecord.objects.filter(user=request.user,period=period).values('gross_income','contribution_base','health_total','pension_total','arl_total','platform_health_pension_share','worker_health_pension_share','platform_arl_share','state','reference').first()
    income_rows=[{'order_id':x.delivery.order_id,'business':x.delivery.order.business.name,'gross_amount':x.gross_amount,'amount_received':x.amount_received,'pending_amount':x.pending_amount,'state':x.state,'payer_type':x.payer_type} for x in income_entries]
    return Response({'month':period.strftime('%Y-%m'),'total_seconds':total,'total_hours':round(total/3600,2),'sessions':rows,'active_delivery_seconds_estimated':active_delivery_seconds,'active_delivery_hours_estimated':round(active_delivery_seconds/3600,2),'gross_income_recorded':gross,'payments_received_recorded':received,'income_entries':income_rows,'contribution_record':contributions,'notice':'Las horas son sesiones operativas y los ingresos son registros declarados por el negocio/plataforma. No sustituyen la verificación del tiempo efectivo, la afiliación a ARL ni la liquidación y pago por PILA.'})

@api_view(['POST'])
@transaction.atomic
def acknowledge_courier_ppe(request,pk):
    record=get_object_or_404(CourierPPERecord.objects.select_for_update(),pk=pk,user=request.user)
    if record.acknowledged_at:return Response({'id':record.id,'acknowledged_at':record.acknowledged_at,'already_acknowledged':True})
    record.acknowledged_at=timezone.now();record.save(update_fields=['acknowledged_at'])
    audit_event('courier.ppe.acknowledged',request=request,obj=record)
    return Response({'id':record.id,'acknowledged_at':record.acknowledged_at},status=200)

@api_view(['GET'])
def courier_contributions(request):
    rows=CourierContributionRecord.objects.filter(user=request.user).order_by('-period')[:24]
    return Response([{'period':r.period,'gross_income':r.gross_income,'contribution_base':r.contribution_base,'health_total':r.health_total,'pension_total':r.pension_total,'arl_total':r.arl_total,'platform_health_pension_share':r.platform_health_pension_share,'worker_health_pension_share':r.worker_health_pension_share,'platform_arl_share':r.platform_arl_share,'state':r.state,'reference':r.reference} for r in rows])

class CourierIncidentSerializer(serializers.ModelSerializer):
    class Meta:
        model=CourierIncidentReport
        fields=['id','delivery','incident_at','description','location','state','arl_reference','response_note','reported_at','handled_at']
        read_only_fields=['id','state','arl_reference','response_note','reported_at','handled_at']
    def validate_delivery(self,value):
        if value and value.courier.user_id!=self.context['request'].user.id:raise serializers.ValidationError('El domicilio no pertenece a tu cuenta.')
        return value
    def validate_incident_at(self,value):
        if value>timezone.now():raise serializers.ValidationError('La fecha del incidente no puede estar en el futuro.')
        return value
    def validate(self,attrs):
        if not CourierMembership.objects.filter(user=self.context['request'].user,status='accepted').exists():raise serializers.ValidationError('No tienes un vínculo activo como domiciliario.')
        return attrs
    def create(self,validated_data):
        obj=CourierIncidentReport.objects.create(user=self.context['request'].user,**validated_data)
        audit_event('courier.incident.reported',request=self.context['request'],obj=obj,severity='warning')
        return obj

class CourierIncidentView(viewsets.ModelViewSet):
    serializer_class=CourierIncidentSerializer
    http_method_names=['get','post','head','options']
    def get_queryset(self):return CourierIncidentReport.objects.filter(user=self.request.user).order_by('-reported_at')

@api_view(['GET'])
def courier_quarterly_summary(request):
    if not request.user.is_superuser:return Response({'detail':'No autorizado.'},status=403)
    tz = ZoneInfo('America/Bogota')
    today = timezone.localdate(timezone=tz)
    raw = request.query_params.get('as_of', today.isoformat())
    try:
        as_of = date.fromisoformat(raw)
    except ValueError:
        return Response({'detail': 'Fecha inválida.'}, status=400)
    if as_of > today:
        return Response({'detail': 'La fecha del reporte no puede estar en el futuro.'}, status=400)
    boundary = datetime.combine(as_of, time.max, tzinfo=tz)
    total=dependent=independent=pending=0
    for profile in CourierWorkProfile.objects.filter(created_at__lte=boundary).select_related('user'):
        event=CourierWorkStatusEvent.objects.filter(user=profile.user,effective_at__lte=boundary).order_by('-effective_at','-id').first()
        if event:active=event.active;mode=event.relationship_mode
        else:active=bool(profile.activated_at and profile.activated_at<=boundary and (not profile.deactivated_at or profile.deactivated_at>boundary));mode=profile.relationship_mode
        if active:
            total+=1
            if mode=='dependent':dependent+=1
            elif mode=='independent':independent+=1
            else:pending+=1
    return Response({'as_of':as_of,'active_total':total,'dependent':dependent,'independent':independent,'pending_mode':pending,'notice':'Resumen interno para preparar el reporte trimestral. No se transmite automáticamente al Ministerio del Trabajo; verifica el mecanismo oficial y la fecha de exigibilidad.'})

@api_view(['POST'])
@transaction.atomic
def courier_human_review(request):
    profile=CourierWorkProfile.objects.filter(user=request.user).first()
    if not profile:return Response({'detail':'No hay un perfil de domiciliario para revisar.'},status=404)
    reason=serializers.CharField(max_length=1000).run_validation(request.data.get('reason'))
    profile.human_review_requested_at=timezone.now();profile.human_review_reason=reason;profile.human_review_state='pending';profile.human_reviewed_at=None;profile.human_reviewed_by=None
    profile.save(update_fields=['human_review_requested_at','human_review_reason','human_review_state','human_reviewed_at','human_reviewed_by','updated_at'])
    audit_event('courier.human_review.requested',request=request,obj=profile,severity='warning')
    return Response({'state':profile.human_review_state,'requested_at':profile.human_review_requested_at},status=201)

@api_view(['GET'])
def business_pilot(request,pk):
    business=get_object_or_404(Business,pk=pk,owner=request.user)
    pilot=PilotEnrollment.objects.filter(business=business).first()
    orders=Order.objects.filter(business=business)
    profile=MerchantLegalProfile.objects.filter(business=business).first()
    required=['terms','privacy','cookies','seller_terms','courier_terms','consumer_policy','algorithm_notice']
    published=set(LegalDocument.objects.filter(slug__in=required,status='published').filter(Q(effective_at__isnull=True)|Q(effective_at__lte=timezone.now())).values_list('slug',flat=True))
    seller_doc=LegalDocument.objects.filter(slug='seller_terms',status='published').filter(Q(effective_at__isnull=True)|Q(effective_at__lte=timezone.now())).order_by('-published_at','-id').first()
    seller_terms_accepted=bool(seller_doc and LegalConsent.objects.filter(user=business.owner,document=seller_doc,purpose='seller',accepted=True).exists())
    metrics={'orders':orders.count(),'delivered':orders.filter(status='delivered').count(),'cancelled':orders.filter(status='cancelled').count(),'pending':orders.filter(status='pending').count(),'gmv_delivered':orders.filter(status='delivered').aggregate(n=Sum('total'))['n'] or 0,'active_products':business.products.filter(active=True,moderation_blocked=False).count(),'active_couriers':business.couriers.filter(status='accepted',user__courier_work_profile__active=True).count()}
    checklist={'business_approved':business.approved,'merchant_legal_profile':bool(profile and profile.is_complete and profile.verified),'seller_terms_accepted':seller_terms_accepted,'legal_documents_published':len(published)==len(required),'merchant_training':bool(pilot and pilot.merchant_training),'courier_training':bool(pilot and pilot.courier_training),'test_order_completed':bool(pilot and pilot.test_order_completed),'legal_review_completed':bool(pilot and pilot.legal_review_completed),'payment_flow_tested':bool(pilot and pilot.payment_flow_tested),'support_contact_confirmed':bool(pilot and pilot.support_contact_confirmed)}
    return Response({'business':business.name,'enrolled':bool(pilot),'state':pilot.state if pilot else 'not_enrolled','starts_at':pilot.starts_at if pilot else None,'ends_at':pilot.ends_at if pilot else None,'target_orders':pilot.target_orders if pilot else 0,'checklist':checklist,'ready':all(checklist.values()),'metrics':metrics,'notes':pilot.notes if pilot else ''})

@api_view(['GET'])
def business_pilot_csv(request,pk):
    business=get_object_or_404(Business,pk=pk,owner=request.user)
    orders=Order.objects.filter(business=business).order_by('created_at')
    output=StringIO();writer=csv.writer(output);writer.writerow(['Pedido','Fecha','Estado','Total COP','Domicilio COP','Medio de pago'])
    for o in orders:writer.writerow([o.id,o.created_at,o.status,o.total,o.delivery_fee,o.payment_method])
    response=HttpResponse('\ufeff'+output.getvalue(),content_type='text/csv; charset=utf-8')
    response['Content-Disposition']=f'attachment; filename="sahago-piloto-{pk}.csv"'
    return response
