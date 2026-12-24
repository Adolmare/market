from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from .models import Category,Business,Product,Inquiry,Order
class CommerceTests(APITestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        U=get_user_model()
        self.seller=U.objects.create_user('seller',password='long-secret-123')
        self.buyer=U.objects.create_user('buyer',password='long-secret-123')
        self.other=U.objects.create_user('other',password='long-secret-123')
        c=Category.objects.create(name='Ferretería')
        self.business=Business.objects.create(owner=self.seller,category=c,name='Demo',address='Demo',approved=True)
        self.product=Product.objects.create(business=self.business,name='Pintura',price=45000)
    def test_full_flow_and_isolation(self):
        self.client.force_authenticate(self.buyer)
        r=self.client.post('/api/inquiries/',{'business':self.business.id,'product':self.product.id,'message':'Pintura','quantity':2},format='json')
        self.assertEqual(r.status_code,201,r.data); i=r.data['id']
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f'/api/inquiries/{i}/').status_code,404)
        self.assertEqual(self.client.post(f'/api/inquiries/{i}/quote/',{},format='json').status_code,404)
        self.client.force_authenticate(self.seller)
        r=self.client.post(f'/api/inquiries/{i}/quote/',{'available':True,'reply':'Sí','unit_price':45000,'delivery_fee':4000},format='json'); self.assertEqual(r.status_code,200,r.data)
        self.client.force_authenticate(self.buyer)
        r=self.client.post(f'/api/inquiries/{i}/checkout/',{'address':'Calle ejemplo','phone':'3000000000','total':1,'payment_method':'transfer'},format='json'); self.assertEqual(r.status_code,201,r.data); self.assertEqual(r.data['total'],94000); self.assertEqual(r.data['payment_method'],'transfer'); oid=r.data['id']
        self.assertEqual(self.client.post(f'/api/inquiries/{i}/checkout/',{'address':'X','phone':'X'},format='json').status_code,400)
        self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':'delivered'},format='json').status_code,404)
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':'delivered'},format='json').status_code,400)
        for s in ['accepted','preparing','on_way','delivered']:
            self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':s},format='json').status_code,200)
    def test_public_approval_and_owner(self):
        self.business.approved=False; self.business.save()
        self.assertEqual(self.client.get('/api/businesses/').data,[])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f'/api/my-businesses/{self.business.id}/').status_code,404)
        self.assertEqual(self.client.patch(f'/api/my-products/{self.product.id}/',{'price':0},format='json').status_code,404)
        r=self.client.post('/api/my-businesses/',{'category':self.business.category_id,'name':'Otro','address':'X','approved':True},format='json'); self.assertEqual(r.status_code,201,r.data); self.assertFalse(r.data['approved'])

    def test_direct_purchase_and_transitions(self):
        from django.test import override_settings
        self.product.availability=Product.Availability.AVAILABLE
        self.product.save()
        self.client.force_authenticate(self.buyer)
        payload={'product':self.product.id,'quantity':2,'expected_unit_price':45000,'expected_delivery_fee':4000,'address':'Calle 1','phone':'3001234567','total':1}
        with override_settings(DELIVERY_FEE_COP=4000):
            self.assertEqual(self.client.post('/api/orders/direct/',{**payload,'expected_unit_price':1},format='json').status_code,409)
            self.assertEqual(Order.objects.count(),0)
            r=self.client.post('/api/orders/direct/',payload,format='json')
            self.assertEqual(r.status_code,201,r.data)
            self.assertEqual(r.data['total'],94000)
            self.assertEqual(r.data['status'],'pending')
            self.assertEqual(r.data['payment_method'],'cash')
            oid=r.data['id']
            self.assertEqual(Order.objects.get(pk=oid).inquiry.status,'quoted')
            self.assertEqual(self.client.get('/api/orders/?role=customer').data[0]['id'],oid)
            self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':'accepted'},format='json').status_code,404)
            self.client.force_authenticate(self.other)
            self.assertEqual(self.client.get('/api/orders/?role=seller').data,[])
            self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':'accepted'},format='json').status_code,404)
            self.client.force_authenticate(self.seller)
            self.assertEqual(self.client.post('/api/orders/direct/',payload,format='json').status_code,400)
            self.assertEqual(self.client.get('/api/orders/?role=seller').data[0]['id'],oid)
            self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':'preparing'},format='json').status_code,400)
            for state in ['accepted','preparing','on_way','delivered']:
                r=self.client.post(f'/api/orders/{oid}/transition/',{'status':state},format='json')
                self.assertEqual(r.status_code,200,r.data)
            self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':'accepted'},format='json').status_code,400)

    def test_direct_purchase_rejects_unavailable_and_unapproved(self):
        self.client.force_authenticate(self.buyer)
        payload={'product':self.product.id,'quantity':1,'expected_unit_price':45000,'expected_delivery_fee':4000,'address':'Calle 1','phone':'3001234567'}
        self.assertEqual(self.client.post('/api/orders/direct/',payload,format='json').status_code,400)
        self.product.availability=Product.Availability.AVAILABLE
        self.product.save()
        self.business.approved=False
        self.business.save()
        self.assertEqual(self.client.post('/api/orders/direct/',payload,format='json').status_code,404)
        self.assertEqual(Order.objects.count(),0)

    def test_cart_multiple_items_snapshot_and_retry(self):
        import uuid
        from django.test import override_settings
        self.product.availability='available'; self.product.save()
        second=Product.objects.create(business=self.business,name='Brocha',price=5000,availability='available')
        self.client.force_authenticate(self.buyer)
        payload={'items':[{'product':self.product.id,'quantity':2,'expected_unit_price':45000},{'product':second.id,'quantity':3,'expected_unit_price':5000}], 'expected_delivery_fee':4000,'address':'Calle 1','phone':'3001234567','checkout_key':str(uuid.uuid4()),'total':1}
        with override_settings(DELIVERY_FEE_COP=4000):
            r=self.client.post('/api/orders/cart/',payload,format='json'); self.assertEqual(r.status_code,201,r.data)
            oid=r.data['id']; self.assertEqual(r.data['total'],109000); self.assertEqual(len(r.data['items']),2); self.assertIsNone(r.data['inquiry'])
            self.product.price=90000; self.product.save()
            r=self.client.post('/api/orders/cart/',payload,format='json'); self.assertEqual(r.status_code,200,r.data); self.assertEqual(r.data['id'],oid); self.assertEqual(Order.objects.count(),1)
            r=self.client.post('/api/orders/cart/',{**payload,'address':'Otra calle'},format='json'); self.assertEqual(r.status_code,409)
            r=self.client.post('/api/orders/cart/',{**payload,'checkout_key':str(uuid.uuid4())},format='json'); self.assertEqual(r.status_code,409)
            self.client.force_authenticate(self.other)
            self.assertEqual(self.client.get(f'/api/orders/{oid}/').status_code,404)
            self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':'accepted'},format='json').status_code,404)
            self.client.force_authenticate(self.seller)
            for state in ['accepted','preparing','on_way','delivered']:
                r=self.client.post(f'/api/orders/{oid}/transition/',{'status':state},format='json'); self.assertEqual(r.status_code,200,r.data)

    def test_cart_rejects_mixed_store_and_unavailable(self):
        import uuid
        from django.test import override_settings
        self.product.availability='available'; self.product.save()
        other_business=Business.objects.create(owner=self.other,category=self.business.category,name='Otro',address='X',approved=True)
        second=Product.objects.create(business=other_business,name='Brocha',price=5000,availability='available')
        self.client.force_authenticate(self.buyer)
        item={'product':self.product.id,'quantity':1,'expected_unit_price':45000}
        payload={'items':[item,{'product':second.id,'quantity':1,'expected_unit_price':5000}],'expected_delivery_fee':4000,'address':'Calle 1','phone':'3001234567','checkout_key':str(uuid.uuid4())}
        with override_settings(DELIVERY_FEE_COP=4000):
            self.assertEqual(self.client.post('/api/orders/cart/',payload,format='json').status_code,400)
            self.assertEqual(self.client.post('/api/orders/cart/',{**payload,'items':[item,item]},format='json').status_code,400)
            self.product.availability='unavailable'; self.product.save()
            self.assertEqual(self.client.post('/api/orders/cart/',{**payload,'items':[item]},format='json').status_code,400)
            self.assertEqual(Order.objects.count(),0)

    def test_profile_upload_and_permissions(self):
        from io import BytesIO
        from tempfile import TemporaryDirectory
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        buffer=BytesIO(); Image.new('RGB',(10,10),'green').save(buffer,format='PNG')
        def photo(): return SimpleUploadedFile('logo.png',buffer.getvalue(),content_type='image/png')
        url=f'/api/my-businesses/{self.business.id}/'
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            self.client.force_authenticate(self.other)
            self.assertEqual(self.client.patch(url,{'logo':photo()},format='multipart').status_code,404)
            self.client.force_authenticate(self.seller)
            r=self.client.patch(url,{'logo':photo(),'hours':'8 a 18'},format='multipart'); self.assertEqual(r.status_code,200,r.data); self.assertTrue(r.data['approved']); self.assertTrue(r.data['logo'])
            r=self.client.patch(url,{'logo':SimpleUploadedFile('bad.png',b'not an image')},format='multipart'); self.assertEqual(r.status_code,400)
            r=self.client.patch(url,{'name':'Nuevo nombre'},format='json'); self.assertEqual(r.status_code,200,r.data); self.assertFalse(r.data['approved'])

    def test_seller_workspace_scope(self):
        # Mismo propietario y mismo nombre: el aislamiento debe usar IDs.
        second=Business.objects.create(owner=self.seller,category=self.business.category,name=self.business.name,address='Otra sede',approved=True)
        foreign=Business.objects.create(owner=self.other,category=self.business.category,name='Ajeno',address='Otra dirección',approved=True)
        records={}
        for business in (self.business,second,foreign):
            inquiry=Inquiry.objects.create(customer=self.buyer,business=business,message='Consulta')
            order=Order.objects.create(customer=self.buyer,business=business,item_description='Producto',quantity=1,unit_price=10000,delivery_fee=4000,total=14000,address='Calle 1',phone='3000000000')
            records[business.pk]=(order.pk,inquiry.pk)
        self.client.force_authenticate(self.seller)
        for endpoint,index in (('orders',0),('inquiries',1)):
            for business in (self.business,second):
                r=self.client.get(f'/api/{endpoint}/?role=seller&business={business.pk}')
                self.assertEqual(r.status_code,200,r.data)
                self.assertEqual([x['id'] for x in r.data],[records[business.pk][index]])
                self.assertEqual(r.data[0]['business'],business.pk)
            self.assertEqual(self.client.get(f'/api/{endpoint}/?role=seller&business={foreign.pk}').data,[])
            self.assertEqual(self.client.get(f'/api/{endpoint}/?role=seller&business=invalid').status_code,400)
            self.assertEqual(len(self.client.get(f'/api/{endpoint}/?role=seller').data),2)
        self.assertEqual(self.client.post(f'/api/orders/{records[foreign.pk][0]}/transition/',{'status':'accepted'},format='json').status_code,404)
        self.client.force_authenticate(self.buyer)
        self.assertEqual(len(self.client.get('/api/orders/?role=customer').data),3)
        self.assertEqual(len(self.client.get('/api/inquiries/?role=customer').data),3)

    def test_customer_name_on_orders(self):
        self.buyer.first_name='Ana'; self.buyer.last_name='Pérez'; self.buyer.save()
        order=Order.objects.create(customer=self.buyer,business=self.business,item_description='Pintura',quantity=1,unit_price=45000,delivery_fee=4000,total=49000,address='Calle 1',phone='3000000000')
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.client.get(f'/api/orders/?role=seller&business={self.business.id}').data[0]['customer_name'],'Ana Pérez')
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f'/api/orders/{order.id}/').status_code,404)
        self.assertEqual(self.client.get(f'/api/orders/?role=seller&business={self.business.id}').data,[])

    def test_registration_saves_name(self):
        r=self.client.post('/api/auth/register/',{'username':'new_customer_045','password':'Safe-demo-987!','first_name':'María','last_name':'López'},format='json')
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(get_user_model().objects.get(username='new_customer_045').get_full_name(),'María López')

    def test_registration_requires_names(self):
        for names in ({}, {'first_name':'   ','last_name':'Pérez'}, {'first_name':'Ana','last_name':''}):
            r=self.client.post('/api/auth/register/',{'username':'missing_name','password':'Safe-demo-987!',**names},format='json')
            self.assertEqual(r.status_code,400,r.data)
        self.assertFalse(get_user_model().objects.filter(username='missing_name').exists())

    def test_payment_method_and_authentication(self):
        import uuid
        from django.test import override_settings
        self.product.availability='available'; self.product.save()
        payload={'items':[{'product':self.product.id,'quantity':1,'expected_unit_price':45000}], 'expected_delivery_fee':4000,'address':'Calle 1','phone':'3001234567','checkout_key':str(uuid.uuid4()),'payment_method':'transfer'}
        with override_settings(DELIVERY_FEE_COP=4000):
            self.client.force_authenticate(None)
            self.assertIn(self.client.post('/api/orders/cart/',payload,format='json').status_code,[401,403])
            self.client.force_authenticate(self.buyer)
            self.assertEqual(self.client.post('/api/orders/cart/',{**payload,'payment_method':'invalid'},format='json').status_code,400)
            r=self.client.post('/api/orders/cart/',payload,format='json'); self.assertEqual(r.status_code,201,r.data)
            self.assertEqual(r.data['payment_method'],'transfer')
            self.assertEqual(Order.objects.get(pk=r.data['id']).payment_method,'transfer')
            self.assertEqual(self.client.post('/api/orders/cart/',{**payload,'payment_method':'cash'},format='json').status_code,409)
            self.client.force_authenticate(self.seller)
            self.assertEqual(self.client.get(f'/api/orders/?role=seller&business={self.business.id}').data[0]['payment_method'],'transfer')

    def test_saved_addresses_are_private(self):
        self.client.force_authenticate(self.buyer)
        r=self.client.post('/api/addresses/',{'label':'Casa','address':'Calle 1','phone':'3001234567'},format='json')
        self.assertEqual(r.status_code,201,r.data); aid=r.data['id']
        self.assertEqual(len(self.client.get('/api/addresses/').data),1)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get('/api/addresses/').data,[])
        self.assertEqual(self.client.patch(f'/api/addresses/{aid}/',{'label':'Otro'},format='json').status_code,404)
        self.assertEqual(self.client.delete(f'/api/addresses/{aid}/').status_code,404)

    def test_chat_scope_and_notifications(self):
        self.client.force_authenticate(self.buyer)
        r=self.client.post('/api/conversations/start/',{'business':self.business.id},format='json');self.assertEqual(r.status_code,200,r.data);cid=r.data['id']
        r=self.client.post(f'/api/conversations/{cid}/messages/',{'text':'¿Tienen pintura?'},format='json');self.assertEqual(r.status_code,201,r.data)
        self.assertTrue(r.data['mine']); mid=r.data['id']
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f'/api/conversations/{cid}/messages/').status_code,404)
        self.assertEqual(self.client.get(f'/api/chat-images/{mid}/').status_code,404)
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.client.get('/api/conversations/?role=seller').data,[])
        q=f'role=seller&business={self.business.id}'
        r=self.client.get(f'/api/conversations/{cid}/messages/?{q}');self.assertEqual(r.status_code,200,r.data);self.assertFalse(r.data[0]['mine'])
        self.assertEqual(self.client.post(f'/api/conversations/{cid}/messages/?{q}',{'text':'Sí'},format='json').status_code,201)
        notices=self.client.get('/api/notifications/?'+q).data;self.assertEqual(notices['unread'],1)
        self.assertEqual(self.client.post('/api/notifications/read_all/?'+q,{'through':notices['items'][0]['id']},format='json').status_code,204)
        self.assertEqual(self.client.get('/api/notifications/?'+q).data['unread'],0)
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.get('/api/notifications/').data['unread'],1)

    def test_order_history_and_status_notifications(self):
        self.product.availability=Product.Availability.AVAILABLE;self.product.save()
        self.client.force_authenticate(self.buyer)
        from django.conf import settings
        r=self.client.post('/api/orders/direct/',{'product':self.product.id,'quantity':1,'expected_unit_price':45000,'expected_delivery_fee':settings.DELIVERY_FEE_COP,'address':'Calle 1','phone':'3001234567'},format='json');self.assertEqual(r.status_code,201,r.data);oid=r.data['id']
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.client.get(f'/api/notifications/?role=seller&business={self.business.id}').data['unread'],1)
        self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':'accepted'},format='json').status_code,200)
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.get('/api/orders/').data[0]['status'],'accepted')
        self.assertEqual(self.client.get('/api/notifications/').data['unread'],1)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get('/api/orders/').data,[])

    def test_chat_photo_requires_participant(self):
        import tempfile
        from io import BytesIO
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.core.files.storage import FileSystemStorage
        from .models import ChatMessage
        field=ChatMessage._meta.get_field('image')
        old_storage=field.storage
        with tempfile.TemporaryDirectory() as directory:
            field.storage=FileSystemStorage(location=directory)
            try:
                self.client.force_authenticate(self.buyer)
                cid=self.client.post('/api/conversations/start/',{'business':self.business.id},format='json').data['id']
                buf=BytesIO();Image.new('RGB',(3,3),'green').save(buf,format='PNG')
                photo=SimpleUploadedFile('foto.png',buf.getvalue(),content_type='image/png')
                r=self.client.post(f'/api/conversations/{cid}/messages/',{'image':photo},format='multipart');self.assertEqual(r.status_code,201,r.data);self.assertTrue(r.data['has_image']);mid=r.data['id']
                self.client.force_authenticate(self.other)
                self.assertEqual(self.client.get(f'/api/chat-images/{mid}/').status_code,404)
                self.client.force_authenticate(self.seller)
                r = self.client.get(f'/api/chat-images/{mid}/')
                self.assertEqual(r.status_code, 200)
                # El cliente de Django cierra la respuesta al agotar el iterador.
                self.assertEqual(b''.join(r.streaming_content), buf.getvalue())
                self.assertTrue(r.closed)
            finally: field.storage=old_storage

class OperationsTests(APITestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        from .models import DeliveryZone,Coupon
        U=get_user_model()
        self.seller=U.objects.create_user('merchant080')
        self.customer=U.objects.create_user('customer080')
        self.courier=U.objects.create_user('courier080')
        self.other=U.objects.create_user('other080')
        c=Category.objects.create(name='Pruebas 080')
        self.b=Business.objects.create(owner=self.seller,category=c,name='Tienda',address='Centro',approved=True,delivery_fee=4000)
        self.p=Product.objects.create(business=self.b,name='Camisa',variant='M / azul',price=20000,availability='available',stock=3,discount_percent=10)
        self.zone=DeliveryZone.objects.create(business=self.b,name='Centro',fee=3000)
        Coupon.objects.create(business=self.b,code='AHORRO',percent=10,minimum=10000)
    def payload(self,**kwargs):
        import uuid
        return {'items':[{'product':self.p.id,'quantity':2,'expected_unit_price':18000}],'expected_delivery_fee':3000,'expected_discount':3600,'coupon':'AHORRO','zone':self.zone.id,'checkout_key':str(uuid.uuid4()),'address':'Centro','phone':'3000000000','payment_method':'cash',**kwargs}
    def create_order(self):
        self.client.force_authenticate(self.customer)
        r=self.client.post('/api/orders/cart/',self.payload(),format='json');self.assertEqual(r.status_code,201,r.data);return r.data['id']
    def test_inventory_coupon_retry_and_rejection(self):
        from .models import StockMovement
        self.client.force_authenticate(self.customer);payload=self.payload()
        r=self.client.post('/api/orders/cart/',payload,format='json');self.assertEqual(r.status_code,201,r.data);oid=r.data['id'];self.assertEqual(r.data['total'],35400);self.assertEqual(r.data['discount_amount'],3600)
        self.p.refresh_from_db();self.assertEqual(self.p.stock,1)
        self.assertEqual(self.client.post('/api/orders/cart/',payload,format='json').status_code,200)
        self.assertEqual(self.client.post('/api/orders/cart/',self.payload(),format='json').status_code,400)
        self.client.force_authenticate(self.seller);self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':'cancelled'},format='json').status_code,200)
        self.p.refresh_from_db();self.assertEqual(self.p.stock,3);self.assertEqual(StockMovement.objects.filter(order_id=oid).count(),2)
    def test_wrong_zone_discount_and_payment_rejected(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.post('/api/orders/cart/',self.payload(zone=None),format='json').status_code,400)
        self.assertEqual(self.client.post('/api/orders/cart/',self.payload(expected_discount=0),format='json').status_code,409)
        self.b.transfer_enabled=False;self.b.save()
        self.assertEqual(self.client.post('/api/orders/cart/',self.payload(payment_method='transfer'),format='json').status_code,400)
        self.assertFalse(Order.objects.exists())
    def test_public_discount_and_stock_privacy(self):
        r=self.client.get(f'/api/businesses/{self.b.id}/products/');self.assertEqual(r.status_code,200,r.data);self.assertEqual(r.data[0]['price'],18000);self.assertEqual(r.data[0]['original_price'],20000);self.assertNotIn('stock',r.data[0]);self.assertIn('M / azul',r.data[0]['name'])
        self.p.stock=0;self.p.save();r=self.client.get(f'/api/businesses/{self.b.id}/products/');self.assertFalse(r.data[0]['can_order'])
    def test_owned_catalog_exposes_stock_and_untracked_articles(self):
        self.p.stock=0; self.p.save(update_fields=['stock'])
        untracked=Product.objects.create(business=self.b,name='Sin control',price=1000,stock=None)
        self.client.force_authenticate(self.seller)
        response=self.client.get(f'/api/my-businesses/{self.b.id}/products/')
        self.assertEqual(response.status_code,200)
        rows={p['id']:p for p in response.data}
        self.assertEqual(rows[self.p.id]['stock'],0)
        self.assertIsNone(rows[untracked.id]['stock'])
        self.assertIn('low_stock',rows[self.p.id])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f'/api/my-businesses/{self.b.id}/products/').status_code,404)

    def test_inventory_and_configuration_are_owner_scoped(self):
        url=f'/api/my-businesses/{self.b.id}/inventory/'
        self.client.force_authenticate(self.other);self.assertEqual(self.client.post(url,{'product':self.p.id,'mode':'set','value':100},format='json').status_code,404)
        self.client.force_authenticate(self.seller);self.assertEqual(self.client.post(url,{'product':self.p.id,'mode':'adjust','value':2},format='json').status_code,200)
        self.p.refresh_from_db();self.assertEqual(self.p.stock,5)
        self.assertEqual(self.client.post(url,{'product':self.p.id,'mode':'adjust','value':-99},format='json').status_code,400)
        r=self.client.patch(f'/api/my-businesses/{self.b.id}/config/',{'cash_enabled':False,'transfer_enabled':False},format='json');self.assertEqual(r.status_code,400)
    def test_courier_acceptance_scope_and_location_lifecycle(self):
        from .models import CourierMembership, Notification, Delivery
        m=CourierMembership.objects.create(business=self.b,user=self.courier,status='accepted')
        second=CourierMembership.objects.create(business=self.b,user=self.other,status='accepted')
        oid=self.create_order(); transition=f'/api/orders/{oid}/transition/'
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.client.post(transition,{'status':'accepted'},format='json').status_code,200)
        for user in (self.courier,self.other):
            self.assertTrue(Notification.objects.filter(recipient=user,kind='delivery',text__contains=f'#{oid}').exists())
        self.client.force_authenticate(self.courier)
        offers=self.client.get('/api/courier/offers/').data
        self.assertEqual(len(offers),1);self.assertNotIn('address',offers[0]);self.assertNotIn('phone',offers[0]);self.assertNotIn('code',offers[0])
        claim=f'/api/courier/offers/{oid}/claim/'
        r=self.client.post(claim,{},format='json');self.assertEqual(r.status_code,201,r.data);did=r.data['id']
        self.assertEqual(self.client.post(claim,{},format='json').status_code,200)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get('/api/courier/offers/').data,[])
        self.assertEqual(self.client.post(claim,{},format='json').status_code,409)
        self.assertEqual(Delivery.objects.filter(order_id=oid).count(),1)
        url=f'/api/courier/orders/{did}/'
        self.assertEqual(self.client.post(url,{'status':'on_way'},format='json').status_code,404)
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.client.post(transition,{'status':'preparing'},format='json').status_code,200)
        self.assertEqual(self.client.post(transition,{'status':'on_way'},format='json').status_code,400)
        self.assertNotIn('code',self.client.get(f'/api/orders/{oid}/?role=seller&business={self.b.id}').data['delivery'])
        self.client.force_authenticate(self.customer)
        code=self.client.get(f'/api/orders/{oid}/').data['delivery']['code'];self.assertRegex(code,r'^[0-9]{6}$')
        self.client.force_authenticate(self.courier)
        r=self.client.get('/api/courier/orders/');self.assertEqual(len(r.data),1);self.assertNotIn('code',r.data[0]);self.assertEqual(len(r.data[0]['items']),1)
        self.assertEqual(self.client.post(url,{'status':'on_way'},format='json').status_code,200)
        self.assertEqual(self.client.post(url,{'action':'location','latitude':'8.940000','longitude':'-75.440000'},format='json').status_code,200)
        self.assertEqual(self.client.post(url,{'status':'delivered'},format='json').status_code,400)
        wrong='000000' if code!='000000' else '111111'
        self.assertEqual(self.client.post(url,{'action':'verify','code':wrong},format='json').status_code,400)
        self.client.force_authenticate(self.customer);self.assertIsNotNone(self.client.get(f'/api/orders/{oid}/').data['delivery']['latitude'])
        self.client.force_authenticate(self.courier);self.assertEqual(self.client.post(url,{'action':'verify','code':code},format='json').status_code,200)
        self.assertEqual(self.client.get('/api/courier/orders/').data,[])
        self.client.force_authenticate(self.customer);d=self.client.get(f'/api/orders/{oid}/').data['delivery'];self.assertIsNone(d['latitude']);self.assertTrue(d['verified']);self.assertNotIn('code',d)

    def test_unverified_delivery_cancellation_and_retry_limit(self):
        from .models import CourierMembership, Delivery, Notification
        CourierMembership.objects.create(business=self.b,user=self.courier,status='accepted')
        oid=self.create_order();self.client.force_authenticate(self.seller)
        for status in ('accepted','preparing'):
            self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':status},format='json').status_code,200)
        self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':'on_way'},format='json').status_code,400)
        self.client.force_authenticate(self.courier)
        d=self.client.post(f'/api/courier/offers/{oid}/claim/',{},format='json').data
        url=f'/api/courier/orders/{d["id"]}/';self.assertEqual(self.client.post(url,{'status':'on_way'},format='json').status_code,200)
        from .commerce import delivery_code
        code=delivery_code(Delivery.objects.get(pk=d['id']));wrong='000000' if code!='000000' else '111111'
        for i in range(5): self.assertEqual(self.client.post(url,{'action':'verify','code':wrong},format='json').status_code,400)
        self.assertEqual(self.client.post(url,{'action':'verify','code':code},format='json').status_code,429)
        self.assertEqual(self.client.post(url,{'action':'cancel'},format='json').status_code,200)
        self.assertEqual(self.client.post(url,{'action':'verify','code':code},format='json').status_code,400)
        self.assertEqual(Order.objects.get(pk=oid).status,'cancelled');self.p.refresh_from_db();self.assertEqual(self.p.stock,1)
        self.assertTrue(Notification.objects.filter(recipient=self.customer,text__contains='No fue posible verificar').exists())

    def test_offer_requires_accepted_membership_and_excludes_buyer(self):
        from .models import CourierMembership, Notification
        CourierMembership.objects.create(business=self.b,user=self.courier,status='pending')
        CourierMembership.objects.create(business=self.b,user=self.customer,status='accepted')
        oid=self.create_order();self.client.force_authenticate(self.seller)
        self.assertEqual(self.client.post(f'/api/orders/{oid}/transition/',{'status':'accepted'},format='json').status_code,200)
        for u in (self.courier,self.other,self.customer):
            self.client.force_authenticate(u)
            self.assertEqual(self.client.get('/api/courier/offers/').data,[])
            self.assertIn(self.client.post(f'/api/courier/offers/{oid}/claim/',{},format='json').status_code,(400,404))
            self.assertFalse(Notification.objects.filter(recipient=u,kind='delivery',text__contains=f'#{oid}').exists())

    def test_overnight_hours(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from .commerce import is_open
        self.b.enforce_hours=True;self.b.weekly_hours={'0':['18:00','02:00']}
        tz=ZoneInfo('America/Bogota')
        self.assertTrue(is_open(self.b,datetime(2026,12,7,23,tzinfo=tz)))
        self.assertTrue(is_open(self.b,datetime(2026,12,8,1,tzinfo=tz)))
        self.assertFalse(is_open(self.b,datetime(2026,12,8,3,tzinfo=tz)))
    def test_coupon_preview_and_variant_creation(self):
        self.client.force_authenticate(self.customer)
        r=self.client.post('/api/orders/coupon-preview/',{'items':self.payload()['items'],'coupon':'ahorro'},format='json');self.assertEqual(r.status_code,200,r.data);self.assertEqual(r.data['discount'],3600)
        self.p.refresh_from_db();self.assertEqual(self.p.stock,3);self.assertFalse(Order.objects.exists())
        self.client.force_authenticate(self.seller)
        r=self.client.post(f'/api/my-businesses/{self.b.id}/inventory/',{'mode':'variant','name':'Camisa','variant':'L / roja','family':'Camisas','sku':'CAM-L-R','price':21000,'initial_stock':7,'low_stock':2},format='json');self.assertEqual(r.status_code,201,r.data);self.assertEqual(r.data['stock'],7)
    def test_disabled_zone_blocks_catalog_checkout(self):
        self.zone.active=False;self.zone.save()
        self.client.force_authenticate(self.customer)
        r=self.client.get(f'/api/businesses/{self.b.id}/commerce/');self.assertTrue(r.data['zones_required']);self.assertEqual(r.data['zones'],[])
        self.assertEqual(self.client.post('/api/orders/cart/',self.payload(zone=None,expected_delivery_fee=4000),format='json').status_code,400)
