import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection,close_old_connections
from django.test import TransactionTestCase
from rest_framework.test import APIClient
from .models import Business,Category,Product,Order,Delivery,CourierMembership
@skipUnless(connection.vendor=='postgresql','Requiere PostgreSQL real')
class ConcurrentCommerceTests(TransactionTestCase):
    def setUp(self):
        cache.clear();U=get_user_model();self.owner=U.objects.create_user('owner-concurrent');self.a=U.objects.create_user('a-concurrent');self.b=U.objects.create_user('b-concurrent');cat=Category.objects.create(name='Concurrent');self.store=Business.objects.create(owner=self.owner,category=cat,name='Tienda',address='Centro',approved=True);self.p=Product.objects.create(business=self.store,name='Última unidad',price=1000,availability='available',stock=1)
    def race(self,path,user_ids,payload):
        gate=Barrier(len(user_ids))
        def worker(uid):
            close_old_connections()
            try:
                client=APIClient();client.force_authenticate(get_user_model().objects.get(pk=uid));gate.wait(timeout=10);return client.post(path,payload(),format='json').status_code
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=len(user_ids)) as pool:return sorted(pool.map(worker,user_ids))
    def test_two_buyers_one_unit(self):
        codes=self.race('/api/orders/cart/',[self.a.id,self.b.id],lambda:{'items':[{'product':self.p.id,'quantity':1,'expected_unit_price':1000}],'expected_delivery_fee':4000,'address':'Centro','phone':'300','checkout_key':str(uuid.uuid4())})
        self.assertEqual(codes,[201,400]);self.p.refresh_from_db();self.assertEqual(self.p.stock,0);self.assertEqual(Order.objects.count(),1)
    def test_two_couriers_one_order(self):
        U=get_user_model();buyer=U.objects.create_user('buyer-concurrent');o=Order.objects.create(customer=buyer,business=self.store,item_description='Producto',quantity=1,unit_price=1000,delivery_fee=4000,total=5000,address='Centro',phone='300',status='accepted')
        for u in (self.a,self.b):CourierMembership.objects.create(user=u,business=self.store,status='accepted')
        codes=self.race(f'/api/courier/offers/{o.pk}/claim/',[self.a.id,self.b.id],lambda:{})
        self.assertEqual(codes,[201,409]);self.assertEqual(Delivery.objects.filter(order=o).count(),1)
