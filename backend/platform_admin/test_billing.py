from datetime import date,datetime
from zoneinfo import ZoneInfo
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.core.management import call_command
from io import StringIO
from market.models import Business,Category
from .models import Plan,Subscription,Revenue
class BillingTests(TestCase):
    def test_preview_and_duplicate_billing(self):
        user=get_user_model().objects.create_user('billing-owner');c=Category.objects.create(name='Test billing');b=Business.objects.create(owner=user,category=c,name='Negocio',address='Centro');p=Plan.objects.create(name='Plan',monthly_price=20000)
        tz=ZoneInfo('America/Bogota');Subscription.objects.create(business=b,plan=p,starts_at=datetime(2026,6,1,tzinfo=tz),ends_at=datetime(2026,8,1,tzinfo=tz))
        call_command('bill_subscriptions',month='2026-07',stdout=StringIO());self.assertFalse(Revenue.objects.exists())
        for _ in range(2):call_command('bill_subscriptions',month='2026-07',apply=True,stdout=StringIO())
        self.assertEqual(Revenue.objects.count(),1);r=Revenue.objects.get();self.assertEqual(r.billing_period,date(2026,7,1));self.assertEqual(r.amount,20000);self.assertEqual(r.state,'pending')
