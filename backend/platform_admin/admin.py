from django.contrib import admin
from django.core.exceptions import ValidationError
from django import forms
from django.db import transaction
from django.utils import timezone
from .models import Plan,Subscription,Revenue,Campaign,SupportTicket,PlatformSettings

class NoDelete(admin.ModelAdmin):
    def has_delete_permission(self,request,obj=None): return False

@admin.register(Plan)
class PlanAdmin(NoDelete):
    list_display=('name','monthly_price','commission_bps','active')

class SubscriptionForm(forms.ModelForm):
    def clean(self):
        d=super().clean();b=d.get('business');a=d.get('starts_at');z=d.get('ends_at')
        if b and a and z and d.get('active') and Subscription.objects.filter(business=b,active=True,starts_at__lt=z,ends_at__gt=a).exclude(pk=self.instance.pk).exists(): raise forms.ValidationError('El negocio ya tiene una suscripción vigente en ese intervalo.')
        return d

@admin.register(Subscription)
class SubscriptionAdmin(NoDelete):
    form=SubscriptionForm
    list_display=('business','plan','starts_at','ends_at','active')
    list_filter=('active','plan')
    autocomplete_fields=('business',)

class RevenueForm(forms.ModelForm):
    def clean(self):
        d=super().clean()
        if not self.instance.pk and d.get('kind')=='commission': raise forms.ValidationError('Las comisiones se generan al entregar pedidos.')
        return d

@admin.register(Revenue)
class RevenueAdmin(NoDelete):
    form=RevenueForm
    list_display=('business','kind','amount','state','created_at','paid_at')
    list_filter=('kind','state','created_at')
    search_fields=('business__name','reference')
    readonly_fields=('order','rate_bps','paid_at','created_at','billing_period')
    def get_readonly_fields(self,request,obj=None):
        return (*self.readonly_fields,'business','kind','amount') if obj else self.readonly_fields
    def save_model(self,request,obj,form,change):
        obj.paid_at=(obj.paid_at or timezone.now()) if obj.state=='paid' else None
        super().save_model(request,obj,form,change)

class CampaignForm(forms.ModelForm):
    def clean(self):
        d=super().clean();p=d.get('product');b=d.get('business')
        if p and b and p.business_id!=b.pk: raise forms.ValidationError('El producto debe pertenecer al negocio.')
        return d
@admin.register(Campaign)
class CampaignAdmin(NoDelete):
    form=CampaignForm
    list_display=('title','business','product','starts_at','ends_at','active')
    list_filter=('active',)

@admin.register(SupportTicket)
class TicketAdmin(NoDelete):
    list_display=('id','kind','subject','state','created_at','pqr_due')
    list_filter=('kind','state')
    readonly_fields=('user','business','order','kind','subject','message','created_at','updated_at')
    def pqr_due(self,obj):
        record=ConsumerPQRRecord.objects.filter(ticket=obj).first()
        return record.response_due_at if record else '—'
    def has_add_permission(self,request): return False
    def save_model(self,request,obj,form,change):
        pqr=ConsumerPQRRecord.objects.filter(ticket=obj).first()
        if pqr and obj.state=='closed' and not obj.response.strip():
            from django.core.exceptions import ValidationError
            raise ValidationError('No cierres un PQR sin registrar la respuesta enviada al consumidor.')
        super().save_model(request,obj,form,change)
        if pqr and obj.response.strip():
            from django.utils import timezone
            if obj.state!='closed':obj.state='closed';obj.save(update_fields=['state','updated_at'])
            pqr.state=ConsumerPQRRecord.State.ANSWERED;pqr.responded_at=timezone.now();pqr.resolution_note=obj.response[:1000];pqr.assigned_to=request.user;pqr.save()
            from .audit import audit_event
            audit_event('consumer.pqr.answered',request=request,business=obj.business,obj=pqr,metadata={'kind':obj.kind,'status':'answered'})

@admin.register(PlatformSettings)
class SettingsAdmin(NoDelete):
    def has_add_permission(self,request): return not PlatformSettings.objects.exists() and super().has_add_permission(request)
    def save_model(self,request,obj,form,change): obj.pk=1;super().save_model(request,obj,form,change)

from .models import (LegalDocument,LegalConsent,DataSubjectRequest,MerchantLegalProfile,
    CourierWorkProfile,CourierWorkStatusEvent,CourierWorkSession,CourierContributionRecord,OrderPayment,
    OrderPaymentEvent,AuditEvent,PilotEnrollment,AdminTOTPDevice,CourierIncomeEntry,
    CourierIncomePayment,CourierIncidentReport,CourierSafetyTrainingRecord,CourierPPERecord,ConsumerPQRRecord)

@admin.register(LegalDocument)
class LegalDocumentAdmin(NoDelete):
    list_display=('slug','version','status','legal_review_completed','effective_at','published_at','created_at')
    list_filter=('slug','status')
    search_fields=('title','content','version')
    readonly_fields=('published_at','created_at','legal_reviewed_at','legal_reviewed_by')
    fieldsets=((None,{'fields':('slug','title','version','content','status','effective_at')}),('Revisión jurídica obligatoria',{'fields':('legal_review_completed','legal_review_reference','legal_reviewed_at','legal_reviewed_by')}),('Trazabilidad',{'fields':('created_by','published_at','created_at')}))
    def save_model(self,request,obj,form,change):
        if not obj.created_by_id:obj.created_by=request.user
        if obj.legal_review_completed and not obj.legal_reviewed_at:obj.legal_reviewed_at=timezone.now();obj.legal_reviewed_by=request.user
        if not obj.legal_review_completed:obj.legal_reviewed_at=None;obj.legal_reviewed_by=None
        obj.full_clean()
        super().save_model(request,obj,form,change)
        from .audit import audit_event
        audit_event('compliance.legal_document.saved',request=request,obj=obj,metadata={'document_slug':obj.slug,'document_version':obj.version,'status':obj.status})

@admin.register(LegalConsent)
class LegalConsentAdmin(NoDelete):
    list_display=('user','document','purpose','accepted','accepted_at')
    list_filter=('purpose','accepted','document__slug')
    search_fields=('user__username','document__title','document_version')
    readonly_fields=tuple(f.name for f in LegalConsent._meta.fields)
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False

@admin.register(DataSubjectRequest)
class DataSubjectRequestAdmin(NoDelete):
    list_display=('id','user','kind','state','due_at','received_at','answered_at')
    list_filter=('kind','state','due_at')
    search_fields=('user__username','description')
    readonly_fields=('user','kind','description','received_at')
    def save_model(self,request,obj,form,change):
        from django.utils import timezone
        obj.handled_by=request.user
        if obj.state in ('answered','closed') and not obj.answered_at:obj.answered_at=timezone.now()
        super().save_model(request,obj,form,change)
        from .audit import audit_event
        audit_event('privacy.request.reviewed',request=request,obj=obj,metadata={'status':obj.state,'kind':obj.kind})

@admin.register(MerchantLegalProfile)
class MerchantLegalProfileAdmin(NoDelete):
    list_display=('business','legal_name','tax_id','verified','updated_at')
    list_filter=('supplier_type','verified')
    search_fields=('business__name','legal_name','tax_id')
    readonly_fields=('updated_at','verified_at','verified_by')
    def save_model(self,request,obj,form,change):
        from django.utils import timezone
        if obj.verified and not obj.is_complete:raise ValidationError('No puedes verificar un perfil legal incompleto.')
        if obj.verified and not obj.verified_at:obj.verified_at=timezone.now();obj.verified_by=request.user
        if not obj.verified:obj.verified_at=None;obj.verified_by=None
        super().save_model(request,obj,form,change)
        from .audit import audit_event
        audit_event('compliance.merchant_profile.reviewed',request=request,business=obj.business,obj=obj,metadata={'status':'verified' if obj.verified else 'pending'})

@admin.register(CourierWorkProfile)
class CourierWorkProfileAdmin(NoDelete):
    list_display=('user','relationship_mode','identity_verified_at','arl_status','active','human_review_state','updated_at')
    list_filter=('relationship_mode','active')
    search_fields=('user__username','user__first_name','user__last_name','identity_reference_masked')
    readonly_fields=('user','created_at','updated_at','human_review_requested_at','human_review_reason','human_reviewed_at','human_reviewed_by','activated_at','deactivated_at')
    def has_add_permission(self,request):return False
    def save_model(self,request,obj,form,change):
        from django.utils import timezone
        previous=CourierWorkProfile.objects.filter(pk=obj.pk).first() if obj.pk else None
        changed=not previous or previous.active!=obj.active or previous.relationship_mode!=obj.relationship_mode
        if obj.active and (not previous or not previous.active):obj.activated_at=timezone.now();obj.deactivated_at=None
        if previous and previous.active and not obj.active:obj.deactivated_at=timezone.now()
        if obj.human_review_state=='reviewed' and not obj.human_reviewed_at:obj.human_reviewed_at=timezone.now();obj.human_reviewed_by=request.user
        super().save_model(request,obj,form,change)
        if changed:CourierWorkStatusEvent.objects.create(user=obj.user,relationship_mode=obj.relationship_mode,active=obj.active,recorded_by=request.user)
        from .audit import audit_event
        audit_event('courier.profile.updated',request=request,actor=request.user,obj=obj,metadata={'status':obj.relationship_mode})

@admin.register(CourierWorkStatusEvent)
class CourierWorkStatusEventAdmin(NoDelete):
    list_display=('user','relationship_mode','active','effective_at','recorded_by')
    list_filter=('relationship_mode','active','effective_at')
    search_fields=('user__username',)
    readonly_fields=tuple(f.name for f in CourierWorkStatusEvent._meta.fields)
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False

@admin.register(CourierWorkSession)
class CourierWorkSessionAdmin(NoDelete):
    list_display=('user','started_at','ended_at')
    list_filter=('started_at',)
    search_fields=('user__username',)
    readonly_fields=tuple(f.name for f in CourierWorkSession._meta.fields)
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False

@admin.register(CourierContributionRecord)
class CourierContributionRecordAdmin(NoDelete):
    list_display=('user','period','gross_income','contribution_base','state','reference')
    list_filter=('state','period')
    search_fields=('user__username','reference')
    readonly_fields=('updated_at',)
    def save_model(self,request,obj,form,change):
        super().save_model(request,obj,form,change)
        from .audit import audit_event
        audit_event('courier.contribution.updated',request=request,obj=obj,metadata={'status':obj.state,'amount':obj.gross_income})

@admin.register(OrderPayment)
class OrderPaymentAdmin(NoDelete):
    list_display=('order','business','method','amount_due','amount_received','state','updated_at')
    list_filter=('method','state')
    search_fields=('business__name','order__id','reference')
    readonly_fields=tuple(f.name for f in OrderPayment._meta.fields)
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False

@admin.register(OrderPaymentEvent)
class OrderPaymentEventAdmin(NoDelete):
    list_display=('payment','actor','previous_state','new_state','amount_received','created_at')
    readonly_fields=tuple(f.name for f in OrderPaymentEvent._meta.fields)
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False

@admin.register(AuditEvent)
class AuditEventAdmin(NoDelete):
    list_display=('created_at','severity','action','actor','business','object_type','object_id','request_id')
    list_filter=('severity','action','created_at')
    search_fields=('actor__username','business__name','request_id','object_id')
    readonly_fields=tuple(f.name for f in AuditEvent._meta.fields)
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False

@admin.register(PilotEnrollment)
class PilotEnrollmentAdmin(NoDelete):
    list_display=('business','state','starts_at','ends_at','checklist_complete','legal_profile_complete','ready')
    list_filter=('state',)
    search_fields=('business__name','notes')
    readonly_fields=('created_at','updated_at')
    def save_model(self,request,obj,form,change):
        if not obj.created_by_id:obj.created_by=request.user
        obj.full_clean()
        super().save_model(request,obj,form,change)
        from .audit import audit_event
        audit_event('pilot.enrollment.updated',request=request,business=obj.business,obj=obj,metadata={'status':obj.state})

@admin.register(AdminTOTPDevice)
class AdminTOTPDeviceAdmin(NoDelete):
    list_display=('user','enabled','last_counter','updated_at')
    readonly_fields=('user','enabled','last_counter','created_at','updated_at')
    exclude=('secret_encrypted',)
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False


@admin.register(CourierIncomeEntry)
class CourierIncomeEntryAdmin(NoDelete):
    list_display=('delivery','courier_name','business_name','gross_amount','payer_type','state','created_at')
    list_filter=('payer_type','created_at')
    search_fields=('delivery__order__id','delivery__courier__user__username','delivery__order__business__name')
    readonly_fields=('recorded_by','created_at','updated_at')
    def courier_name(self,obj):return obj.delivery.courier.user.get_full_name() or obj.delivery.courier.user.username
    def business_name(self,obj):return obj.delivery.order.business.name
    def save_model(self,request,obj,form,change):
        if not obj.recorded_by_id:obj.recorded_by=request.user
        obj.full_clean()
        super().save_model(request,obj,form,change)
        from .audit import audit_event
        audit_event('courier.income.created',request=request,business=obj.delivery.order.business,obj=obj,metadata={'amount':obj.gross_amount})

@admin.register(CourierIncomePayment)
class CourierIncomePaymentAdmin(NoDelete):
    list_display=('entry','amount','paid_at','reference','recorded_by')
    list_filter=('paid_at',)
    search_fields=('entry__delivery__order__id','reference','entry__delivery__courier__user__username')
    readonly_fields=('recorded_by','created_at')
    def save_model(self,request,obj,form,change):
        if not obj.recorded_by_id:obj.recorded_by=request.user
        obj.full_clean()
        super().save_model(request,obj,form,change)
        from .audit import audit_event
        audit_event('courier.income.payment_recorded',request=request,business=obj.entry.delivery.order.business,obj=obj,metadata={'amount':obj.amount})
    def has_change_permission(self,request,obj=None):return False

@admin.register(CourierIncidentReport)
class CourierIncidentReportAdmin(NoDelete):
    list_display=('id','user','delivery','incident_at','state','arl_reference','reported_at')
    list_filter=('state','incident_at')
    search_fields=('user__username','arl_reference','description')
    readonly_fields=('user','delivery','incident_at','description','location','reported_at')
    def save_model(self,request,obj,form,change):
        from django.utils import timezone
        obj.handled_by=request.user
        if obj.state in ('sent','closed') and not obj.handled_at:obj.handled_at=timezone.now()
        super().save_model(request,obj,form,change)
        from .audit import audit_event
        audit_event('courier.incident.reviewed',request=request,obj=obj,severity='warning',metadata={'state':obj.state})

@admin.register(CourierSafetyTrainingRecord)
class CourierSafetyTrainingRecordAdmin(NoDelete):
    list_display=('user','title','version','completed_at','trainer')
    list_filter=('completed_at',)
    search_fields=('user__username','title','evidence_reference')
    readonly_fields=('recorded_by',)
    def save_model(self,request,obj,form,change):
        if not obj.recorded_by_id:obj.recorded_by=request.user
        super().save_model(request,obj,form,change)
        from .audit import audit_event
        audit_event('courier.safety_training.recorded',request=request,actor=request.user,obj=obj)

@admin.register(CourierPPERecord)
class CourierPPERecordAdmin(NoDelete):
    list_display=('user','item','delivered_at','acknowledged_at','reference')
    list_filter=('delivered_at',)
    search_fields=('user__username','item','reference')
    readonly_fields=('recorded_by',)
    def save_model(self,request,obj,form,change):
        if not obj.recorded_by_id:obj.recorded_by=request.user
        super().save_model(request,obj,form,change)
        from .audit import audit_event
        audit_event('courier.ppe.recorded',request=request,actor=request.user,obj=obj)


@admin.register(ConsumerPQRRecord)
class ConsumerPQRRecordAdmin(NoDelete):
    list_display=('ticket','response_due_at','state','assigned_to','responded_at')
    list_filter=('state','response_due_at')
    search_fields=('ticket__subject','ticket__user__username','ticket__order__id')
    readonly_fields=('ticket','created_at','updated_at','responded_at')
    def has_add_permission(self,request):return False
    def save_model(self,request,obj,form,change):
        if not obj.assigned_to_id:obj.assigned_to=request.user
        if obj.state==ConsumerPQRRecord.State.ANSWERED and not obj.responded_at:
            from django.utils import timezone
            obj.responded_at=timezone.now()
        obj.full_clean();super().save_model(request,obj,form,change)
        from .audit import audit_event
        audit_event('consumer.pqr.updated',request=request,business=obj.ticket.business,obj=obj,metadata={'status':obj.state,'kind':obj.ticket.kind})
