from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase
class SecurityTests(APITestCase):
    def setUp(self):cache.clear();self.user=get_user_model().objects.create_user('secure-user',password='strong-test-password-593')
    @override_settings(TOKEN_MAX_AGE_SECONDS=60)
    def test_expired_token_is_rotated_on_login(self):
        t=Token.objects.create(user=self.user);Token.objects.filter(pk=t.pk).update(created=timezone.now()-timedelta(seconds=61))
        self.client.credentials(HTTP_AUTHORIZATION='Token '+t.key);self.assertEqual(self.client.get('/api/orders/').status_code,401)
        r=self.client.post('/api/auth/login/',{'username':self.user.username,'password':'strong-test-password-593'},format='json');self.assertEqual(r.status_code,200,r.data);self.assertNotEqual(r.data['token'],t.key)
        self.client.credentials(HTTP_AUTHORIZATION='Token '+r.data['token']);self.assertEqual(self.client.get('/api/orders/').status_code,200)
    def test_health_endpoint_and_no_store(self):
        r=self.client.get('/api/health/');self.assertEqual(r.status_code,200);self.assertEqual(r.json(),{'status':'ok'});self.assertEqual(r['Cache-Control'],'private, no-store');self.assertTrue(r['X-Request-ID'])
