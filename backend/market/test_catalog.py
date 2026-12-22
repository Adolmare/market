import json
import uuid
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase
from .models import Business, Category, Product, Order, Inquiry
from .catalog import PROFILES
from .serializers import ProductSerializer


class CatalogTests(APITestCase):
    def setUp(self):
        cache.clear()
        users = get_user_model().objects
        self.owner = users.create_user('catalog-owner')
        self.buyer = users.create_user('catalog-customer')
        self.shop = Business.objects.create(owner=self.owner, name='Vet', address='Centro',
            approved=True, category=Category.objects.create(name='Veterinarias'))
        self.url = f'/api/my-businesses/{self.shop.id}/products/'
        self.public = f'/api/businesses/{self.shop.id}/products/'
        self.client.force_authenticate(self.owner)

    def create(self, index=3):
        section = PROFILES['Veterinarias']['sections'][index]
        data = {'section': section['key'], 'details': {'Mascota': 'Gato'}}
        r = self.client.post(self.url, {'catalog':json.dumps(data),'name':'Ejemplo','active':'true',
            'availability':'available','price':10000},format='multipart')
        self.assertEqual(r.status_code,201,r.data)
        return Product.objects.get(pk=r.data['id'])

    def test_profiles(self):
        for name, profile in PROFILES.items():
            self.shop.category.name = name
            for s in profile['sections']:
                data = {'name':'Test','catalog':{'section':s['key'],'details':{k:'a' for k in s['fields']}}}
                ser = ProductSerializer(data=data,context={'business':self.shop})
                self.assertTrue(ser.is_valid(),ser.errors)

    def test_legacy_and_accessories(self):
        Product.objects.create(business=self.shop,name='Antes',price=1,availability='available')
        self.create(0)
        rows = self.client.get(self.public).data
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r['can_order'] and 'sku' not in r for r in rows))
        self.assertEqual(next(r for r in rows if r['name']=='Antes')['catalog'],{})

    def test_service_cannot_be_purchased(self):
        p = self.create()
        self.assertEqual(p.availability,'ask')
        self.client.force_authenticate(self.buyer)
        # Una modificación externa del estado no debe habilitar la compra.
        Product.objects.filter(pk=p.pk).update(availability='available')
        self.assertFalse(self.client.get(self.public).data[0]['can_order'])
        item = {'product':p.pk,'quantity':1,'expected_unit_price':10000}
        common = {'address':'Centro','phone':'3000000000','expected_delivery_fee':4000}
        for path, data in [('direct',item),('cart',{'items':[item],'checkout_key':str(uuid.uuid4())})]:
            r=self.client.post('/api/orders/'+path+'/',{**common,**data},format='json')
            self.assertEqual(r.status_code,400,r.data)
        quote=Inquiry.objects.create(product=p,business=self.shop,customer=self.buyer,
            message='Anterior',quantity=1,status='quoted',unit_price=10000,delivery_fee=4000)
        r=self.client.post(f'/api/inquiries/{quote.pk}/checkout/',{**common,'payment_method':'cash'},format='json')
        self.assertEqual(r.status_code,400,r.data)
        self.assertFalse(Order.objects.exists())

    def test_owner_scope_and_schema(self):
        p=self.create(2)
        self.assertTrue(p.requires_contact)
        url=f'/api/my-products/{p.pk}/'
        for bad in [[],{'section':'restaurantes.1','details':{}},
                    {'section':'veterinarias.1','details':{'Mascota':'A'*81}},
                    {'section':'veterinarias.1','details':{'Otro':'a'}}]:
            self.assertEqual(self.client.patch(url,{'catalog':bad},format='json').status_code,400)
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.patch(url,{'catalog':{}},format='json').status_code,404)
