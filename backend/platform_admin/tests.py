from datetime import timedelta
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase
from market.models import Business,Category,Product,Order
from .models import Plan,Subscription,Revenue,Campaign
from .services import commission_amount
class PlatformTests(APITestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        U=get_user_model();self.owner=U.objects.create_user('owner9');self.buyer=U.objects.create_user('buyer9');self.other=U.objects.create_user('other9');self.staff=U.objects.create_user('staff9',is_staff=True);self.admin=U.objects.create_superuser('root9',password='test-root-strong')
        cat=Category.objects.create(name='Prueba');self.b=Business.objects.create(owner=self.owner,category=cat,name='Tienda',address='Centro',approved=True);self.p=Product.objects.create(business=self.b,name='Pan',availability='available',price=1000)
        self.order=Order.objects.create(business=self.b,customer=self.buyer,item_description='Pan',quantity=1,unit_price=1000,delivery_fee=400,total=1400,address='Centro',phone='123')
    def test_superadmin_only(self):
        self.client.force_login(self.staff);self.assertEqual(self.client.get('/admin/').status_code,302)
        self.client.force_login(self.admin);self.assertEqual(self.client.get('/admin/').status_code,200)
    def test_plan_scope(self):
        self.client.force_authenticate(self.other);self.assertEqual(self.client.get(f'/api/platform/my-plan/{self.b.pk}/').status_code,404)
        self.client.force_authenticate(self.owner);self.assertEqual(self.client.get(f'/api/platform/my-plan/{self.b.pk}/').status_code,200)
    def test_commission_once_without_delivery_fee(self):
        p=Plan.objects.create(name='Pro',monthly_price=10000,commission_bps=500);Subscription.objects.create(business=self.b,plan=p,ends_at=timezone.now()+timedelta(days=30))
        self.order.status='delivered';self.order.save(update_fields=['status']);self.order.save()
        self.assertEqual(Revenue.objects.filter(order=self.order).count(),1);self.assertEqual(Revenue.objects.get(order=self.order).amount,50)
        self.assertEqual(commission_amount(1400,400,500),50)
    def test_ticket_ownership(self):
        payload={'order':self.order.id,'kind':'claim','subject':'Pedido','message':'Solicitud'}
        self.client.force_authenticate(self.other);self.assertEqual(self.client.post('/api/platform/tickets/',payload,format='json').status_code,400)
        self.client.force_authenticate(self.buyer);r=self.client.post('/api/platform/tickets/',payload,format='json');self.assertEqual(r.status_code,201,r.data)
        self.client.force_authenticate(self.other);self.assertEqual(self.client.get(f'/api/platform/tickets/{r.data["id"]}/').status_code,404)
    def test_moderation_cannot_be_overridden(self):
        self.p.moderation_blocked=True;self.p.save();self.client.force_authenticate(self.owner)
        self.client.patch(f'/api/my-products/{self.p.pk}/',{'active':True,'moderation_blocked':False},format='json');self.p.refresh_from_db();self.assertTrue(self.p.moderation_blocked)
        self.assertEqual(self.client.get(f'/api/businesses/{self.b.pk}/products/').data,[])
    def test_featured_only_active_and_visible(self):
        Campaign.objects.create(business=self.b,title='Destacado',ends_at=timezone.now()+timedelta(days=1))
        self.assertTrue(self.client.get('/api/businesses/').data[0]['featured'])
        self.b.approved=False;self.b.save();self.assertEqual(self.client.get('/api/businesses/').data,[])
