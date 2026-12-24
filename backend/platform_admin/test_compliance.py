from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APITestCase
from market.models import Business,Category,Order,CourierMembership
from .models import (LegalDocument,LegalConsent,DataSubjectRequest,MerchantLegalProfile,
    CourierWorkProfile,CourierWorkSession,OrderPayment,OrderPaymentEvent,PilotEnrollment,ConsumerPQRRecord)
from .mfa import new_secret,encrypt_secret,decrypt_secret,totp_at,verify_totp

U=get_user_model()

def published(slug,version='1.0'):
    reviewer=U.objects.get_or_create(username='legal-reviewer')[0]
    return LegalDocument.objects.create(slug=slug,title=slug,version=version,content=f'Documento {slug}',status='published',effective_at=timezone.now()-timedelta(days=1),legal_review_completed=True,legal_review_reference='Concepto jurídico de prueba',legal_reviewed_at=timezone.now(),legal_reviewed_by=reviewer)

class LegalComplianceTests(APITestCase):
    def setUp(self):
        self.user=U.objects.create_user('legal-user',password='SafePass!234567')
        self.other=U.objects.create_user('legal-other',password='SafePass!234567')

    def test_published_legal_document_requires_review_reference_and_reviewer(self):
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            LegalDocument.objects.create(slug='terms',title='Sin revisión',version='0.0',content='texto',status='published')

    def test_public_documents_expose_published_only(self):
        published('terms');LegalDocument.objects.create(slug='privacy',title='Draft',version='draft',content='No publicar')
        r=self.client.get('/api/platform/legal-documents/')
        self.assertEqual(r.status_code,200);self.assertEqual([x['slug'] for x in r.data],['terms'])
    def test_consent_is_versioned_and_bound_to_authenticated_user(self):
        doc=published('terms');self.client.force_authenticate(self.user)
        r=self.client.post('/api/platform/legal-consents/',{'slug':'terms','purpose':'account','accepted':True},format='json')
        self.assertEqual(r.status_code,201,r.data)
        row=LegalConsent.objects.get(pk=r.data['id'])
        self.assertEqual(row.user,self.user);self.assertEqual(row.document_hash,doc.content_hash);self.assertEqual(row.document_version,'1.0')
        self.assertEqual(self.client.get('/api/platform/legal-consents/').data[0]['slug'],'terms')
    def test_consent_cannot_mislabel_document_purpose(self):
        published('courier_terms');self.client.force_authenticate(self.user)
        r=self.client.post('/api/platform/legal-consents/',{'slug':'courier_terms','purpose':'account','accepted':True},format='json')
        self.assertEqual(r.status_code,400)
    def test_data_requests_are_private(self):
        self.client.force_authenticate(self.user)
        r=self.client.post('/api/platform/data-requests/',{'kind':'access','description':'Quiero conocer mis datos'},format='json')
        self.assertEqual(r.status_code,201)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get('/api/platform/data-requests/').data,[])

    def test_consumer_claim_creates_trackable_pqr_for_customer_and_business(self):
        category=Category.objects.create(name='PQR category')
        owner=U.objects.create_user('pqr-owner')
        business=Business.objects.create(owner=owner,category=category,name='PQR business',address='Centro',approved=True)
        self.client.force_authenticate(self.user)
        r=self.client.post('/api/platform/tickets/',{'business':business.pk,'kind':'retracto','subject':'Solicitud de retracto','message':'Solicito revisión del pedido.'},format='json')
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(r.data['pqr_state'],'open')
        self.assertTrue(ConsumerPQRRecord.objects.filter(ticket_id=r.data['id']).exists())
        self.client.force_authenticate(owner)
        self.assertEqual(self.client.get('/api/platform/tickets/').data[0]['id'],r.data['id'])
        reply=self.client.post(f"/api/platform/tickets/{r.data['id']}/reply/",{'response':'Revisamos la solicitud y te contactaremos con la solución.'},format='json')
        self.assertEqual(reply.status_code,200,reply.data)
        self.assertEqual(reply.data['pqr_state'],'answered')
        self.assertEqual(reply.data['state'],'closed')

    def test_registration_requires_current_documents_and_two_consents_in_production(self):
        published('terms');published('privacy')
        payload={'first_name':'Ana','last_name':'Prueba','username':'legal-new','password':'VeryStrong!Pass2026','accept_terms':True,'accept_privacy':True}
        with override_settings(REQUIRE_LEGAL_CONSENT=True):
            r=self.client.post('/api/auth/register/',payload,format='json')
        self.assertEqual(r.status_code,201,r.data)
        user=U.objects.get(username='legal-new')
        self.assertEqual(LegalConsent.objects.filter(user=user,purpose='account').count(),2)

class MerchantFinanceTests(APITestCase):
    def setUp(self):
        self.owner=U.objects.create_user('finance-owner');self.other=U.objects.create_user('finance-other');self.buyer=U.objects.create_user('finance-buyer')
        category=Category.objects.create(name='Finanzas test')
        self.business=Business.objects.create(owner=self.owner,category=category,name='Comercio financiero',address='Centro',approved=True)
        self.order=Order.objects.create(business=self.business,customer=self.buyer,item_description='Producto',quantity=1,unit_price=10000,delivery_fee=4000,total=14000,address='Centro',phone='3000000000',status='delivered')
    def test_payment_report_is_scoped_and_audited(self):
        self.client.force_authenticate(self.owner)
        r=self.client.post(f'/api/platform/businesses/{self.business.pk}/orders/{self.order.pk}/payment/',{'state':'paid','amount_received':14000,'reference':'TRX-123'},format='json')
        self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(OrderPayment.objects.get(order=self.order).state,'paid')
        self.assertEqual(OrderPaymentEvent.objects.filter(payment__order=self.order).count(),1)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(f'/api/platform/businesses/{self.business.pk}/orders/{self.order.pk}/payment/',{'state':'paid','amount_received':14000},format='json').status_code,404)
    def test_finance_summary_separates_delivery_and_disclaims_custody(self):
        self.client.force_authenticate(self.owner)
        r=self.client.get(f'/api/platform/businesses/{self.business.pk}/finance/')
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.data['summary']['sales_without_delivery'],10000)
        self.assertEqual(r.data['summary']['delivery_fees'],4000)
        self.assertIn('no recibe',r.data['notice'])
    def test_partial_payment_validation(self):
        self.client.force_authenticate(self.owner)
        url = f'/api/platform/businesses/{self.business.pk}/orders/{self.order.pk}/payment/'
        for amount in (0, self.order.total, self.order.total + 1):
            with self.subTest(amount=amount):
                r = self.client.post(url, {'state': 'partial', 'amount_received': amount}, format='json')
                self.assertEqual(r.status_code, 400, r.data)
                self.assertFalse(OrderPayment.objects.filter(order=self.order).exists())
                self.assertFalse(OrderPaymentEvent.objects.filter(payment__order=self.order).exists())
        r = self.client.post(url, {'state': 'partial', 'amount_received': 7000}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(OrderPayment.objects.get(order=self.order).amount_received, 7000)

class CourierComplianceTests(APITestCase):
    def setUp(self):
        self.courier=U.objects.create_user('courier-legal')
        self.owner=U.objects.create_user('courier-business-owner')
        category=Category.objects.create(name='Courier compliance')
        self.business=Business.objects.create(owner=self.owner,category=category,name='Courier store',address='Centro')
        CourierMembership.objects.create(business=self.business,user=self.courier,status='accepted')
        self.terms=published('courier_terms');self.algorithm=published('algorithm_notice')
        self.profile=CourierWorkProfile.objects.create(user=self.courier,relationship_mode='independent',identity_verified_at=timezone.now(),identity_verification_method='manual',identity_reference_masked='***1234',agreement_document=self.terms,agreement_accepted_at=timezone.now(),algorithm_notice_document=self.algorithm,algorithm_notice_ack_at=timezone.now(),active=True)
        LegalConsent.objects.create(user=self.courier,document=self.terms,document_version=self.terms.version,document_hash=self.terms.content_hash,purpose='courier')
        LegalConsent.objects.create(user=self.courier,document=self.algorithm,document_version=self.algorithm.version,document_hash=self.algorithm.content_hash,purpose='courier')
    def test_work_session_requires_ready_profile_and_is_reported(self):
        self.assertTrue(self.profile.ready_for_dispatch)
        self.client.force_authenticate(self.courier)
        r=self.client.post('/api/platform/courier/work-sessions/start/',{},format='json')
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(CourierWorkSession.objects.filter(user=self.courier,ended_at__isnull=True).count(),1)
        r=self.client.post('/api/platform/courier/work-sessions/end/',{},format='json')
        self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(CourierWorkSession.objects.filter(user=self.courier,ended_at__isnull=True).count(),0)

    def test_production_activation_requires_verified_arl_coverage(self):
        from django.core.exceptions import ValidationError
        from django.test import override_settings
        profile=self.profile
        with override_settings(PRODUCTION=True,REQUIRE_COURIER_COMPLIANCE=True):
            with self.assertRaises(ValidationError):profile.full_clean()


    def test_quarterly_summary_uses_status_history(self):
        from .models import CourierWorkStatusEvent

        admin = U.objects.create_superuser('quarterly-admin', password='SafePass!234567')
        self.client.force_authenticate(admin)
        url = '/api/platform/admin/courier-quarterly-summary/'
        today = timezone.localdate()
        yesterday = today - timedelta(days=1)
        earlier = timezone.now() - timedelta(days=2)
        # El perfil actual es dependiente. Al cierre de ayer era independiente.
        CourierWorkProfile.objects.filter(pk=self.profile.pk).update(
            created_at=earlier, activated_at=earlier, relationship_mode='dependent')
        for mode, when in [('independent', earlier), ('dependent', timezone.now())]:
            CourierWorkStatusEvent.objects.create(
                user=self.courier, relationship_mode=mode, active=True,
                effective_at=when, recorded_by=admin)
        for cutoff, mode in [(yesterday, 'independent'), (today, 'dependent')]:
            with self.subTest(cutoff=cutoff):
                r = self.client.get(url, {'as_of': cutoff.isoformat()})
                self.assertEqual(r.status_code, 200, r.data)
                self.assertEqual(r.data['active_total'], 1)
                self.assertEqual(r.data[mode], 1)

    def test_quarterly_default_uses_bogota_evening(self):
        from datetime import datetime
        from unittest.mock import patch

        admin = U.objects.create_superuser('evening-admin', password='SafePass!234567')
        self.client.force_authenticate(admin)
        url = '/api/platform/admin/courier-quarterly-summary/'
        with patch('platform_admin.api.timezone.now', return_value=datetime.fromisoformat('2026-04-01T01:00:00+00:00')):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(str(r.data['as_of']), '2026-03-31')
            self.assertEqual(self.client.get(url, {'as_of': '2026-04-01'}).status_code, 400)

    def test_courier_can_request_human_review(self):
        self.client.force_authenticate(self.courier)
        r=self.client.post('/api/platform/courier/human-review/',{'reason':'Solicito revisión de la restricción'},format='json')
        self.assertEqual(r.status_code,201,r.data)
        self.profile.refresh_from_db();self.assertEqual(self.profile.human_review_state,'pending')

class PilotReadinessTests(TestCase):
    def test_pilot_requires_business_legal_profile_documents_and_checklist(self):
        owner=U.objects.create_user('pilot-owner');category=Category.objects.create(name='Pilot test')
        business=Business.objects.create(owner=owner,category=category,name='Pilot store',address='Centro',approved=True)
        MerchantLegalProfile.objects.create(business=business,supplier_type='natural',legal_name='Proveedor Test',tax_id='123456789',tax_price_status='included',notification_address='Calle 1',delivery_time_notice='Entrega el mismo día',contact_email='test@example.com',contact_phone='3000000000',verified=True,verified_at=timezone.now(),verified_by=owner)
        for slug in ['terms','privacy','cookies','seller_terms','courier_terms','consumer_policy','algorithm_notice']:published(slug)
        seller_doc=LegalDocument.objects.get(slug='seller_terms')
        LegalConsent.objects.create(user=owner,document=seller_doc,document_version=seller_doc.version,document_hash=seller_doc.content_hash,purpose='seller')
        pilot=PilotEnrollment.objects.create(business=business,merchant_training=True,courier_training=True,test_order_completed=True,legal_review_completed=True,payment_flow_tested=True,support_contact_confirmed=True)
        self.assertTrue(pilot.ready)

class AdminMFATests(TestCase):
    @override_settings(SECRET_KEY='test-secret-key-for-mfa')
    def test_secret_encryption_and_totp_replay_protection(self):
        secret=new_secret();self.assertEqual(decrypt_secret(encrypt_secret(secret)),secret)
        counter=20000000;code=totp_at(secret,counter)
        self.assertEqual(verify_totp(secret,code,now=counter*30,last_counter=counter-1),counter)
        self.assertIsNone(verify_totp(secret,code,now=counter*30,last_counter=counter))
        self.assertIsNone(verify_totp(secret,'12345',now=counter*30,last_counter=-1))

class CourierIncomeAndSafetyTests(APITestCase):
    def setUp(self):
        self.owner=U.objects.create_user('income-owner');self.courier=U.objects.create_user('income-courier');self.buyer=U.objects.create_user('income-buyer')
        category=Category.objects.create(name='Income test')
        self.business=Business.objects.create(owner=self.owner,category=category,name='Income store',address='Centro')
        self.membership=CourierMembership.objects.create(business=self.business,user=self.courier,status='accepted')
        self.order=Order.objects.create(business=self.business,customer=self.buyer,item_description='Entrega',quantity=1,unit_price=10000,delivery_fee=4000,total=14000,address='Centro',phone='3000000000',status='delivered')
        from market.models import Delivery
        self.delivery=Delivery.objects.create(order=self.order,courier=self.membership,verified_at=timezone.now())
    def test_business_records_courier_income_and_payments(self):
        self.client.force_authenticate(self.owner)
        r=self.client.post(f'/api/platform/businesses/{self.business.pk}/orders/{self.order.pk}/courier-income/',{'gross_amount':5000,'payer_type':'business'},format='json')
        self.assertEqual(r.status_code,201,r.data)
        r=self.client.post(f'/api/platform/businesses/{self.business.pk}/orders/{self.order.pk}/courier-income/payments/',{'amount':3000,'reference':'PAGO-1'},format='json')
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(r.data['pending_amount'],2000)
        self.client.force_authenticate(self.courier)
        report=self.client.get('/api/platform/courier/work-sessions/monthly/').data
        self.assertEqual(report['gross_income_recorded'],5000)
        self.assertEqual(report['payments_received_recorded'],3000)
    def test_courier_can_report_incident_and_only_see_own(self):
        self.client.force_authenticate(self.courier)
        r=self.client.post('/api/platform/courier/incidents/',{'delivery':self.delivery.pk,'incident_at':timezone.now().isoformat(),'description':'Incidente vial reportado','location':'Calle 1'},format='json')
        self.assertEqual(r.status_code,201,r.data)
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.get('/api/platform/courier/incidents/').data,[])
