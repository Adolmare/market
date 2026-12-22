from django.db.models.signals import post_save
from django.dispatch import receiver
from market.models import Order
from .services import record_delivered
@receiver(post_save,sender=Order,dispatch_uid='platform_commission_delivered')
def order_saved(sender,instance,raw=False,**kwargs):
    if not raw and instance.status=='delivered': record_delivered(instance)
