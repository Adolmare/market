from django.contrib import admin
from .models import Category,Business,Product,Inquiry,Order,OrderItem, DeliveryZone, Coupon, StockMovement, CourierMembership, Delivery
@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display=('name','category','owner','approved')
    list_filter=('approved','category')
    search_fields=('name','owner__username')
    actions=['approve','suspend']
    @admin.action(description='Aprobar negocios seleccionados')
    def approve(self,request,queryset):
        from django.conf import settings
        from django.contrib import messages
        from platform_admin.audit import audit_event
        skipped=0
        for obj in queryset:
            profile=getattr(obj,'legal_profile',None)
            if getattr(settings,'PRODUCTION',False) and (not profile or not profile.is_complete or not profile.verified):
                skipped+=1;continue
            obj.approved=True;obj.save(update_fields=['approved']);self.log_change(request,obj,'Negocio aprobado');audit_event('business.approved',request=request,business=obj,obj=obj)
        if skipped:messages.warning(request,f'{skipped} negocio(s) no se aprobaron porque falta verificar su perfil legal.')
    @admin.action(description='Suspender o retirar aprobación')
    def suspend(self,request,queryset):
        from platform_admin.audit import audit_event
        for obj in queryset: obj.approved=False;obj.save(update_fields=['approved']);self.log_change(request,obj,'Negocio suspendido');audit_event('business.suspended',request=request,business=obj,obj=obj,severity='warning')
    def has_delete_permission(self,request,obj=None): return False
class OrderItemInline(admin.TabularInline):
    model=OrderItem
    extra=0
    readonly_fields=tuple(f.name for f in OrderItem._meta.fields if f.name!='order')
    def has_change_permission(self,request,obj=None): return False
    can_delete=False
    def has_add_permission(self,request,obj=None): return False

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display=('id','business','customer','status','payment_method','total','created_at')
    list_filter=('status','business','payment_method')
    inlines=[OrderItemInline]
    readonly_fields=tuple(f.name for f in Order._meta.fields)
    def has_add_permission(self,request): return False
    def has_delete_permission(self,request,obj=None): return False

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display=('name','business','active','moderation_blocked')
    list_filter=('active','moderation_blocked')
    search_fields=('name','business__name')
    readonly_fields=tuple(f.name for f in Product._meta.fields if f.name!='moderation_blocked')
    def has_add_permission(self,request): return False
    def has_delete_permission(self,request,obj=None): return False
admin.site.register([Category,Inquiry])

# Chat and addresses are private customer data; do not add them to routine admin lists.

admin.site.register([DeliveryZone,Coupon,CourierMembership])
