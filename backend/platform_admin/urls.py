from django.urls import path,include
from rest_framework.routers import DefaultRouter
from .api import (TicketView,my_plan,legal_documents,LegalConsentView,DataSubjectRequestView,
    merchant_legal_profile,business_finance,update_order_payment,business_finance_csv,
    courier_profile,start_courier_session,end_courier_session,courier_monthly_hours,
    courier_contributions,courier_human_review,courier_quarterly_summary,CourierIncidentView,acknowledge_courier_ppe,
    create_courier_income,add_courier_income_payment,business_pilot,business_pilot_csv)
router=DefaultRouter();router.register('tickets',TicketView,basename='ticket');router.register('data-requests',DataSubjectRequestView,basename='data-request');router.register('courier/incidents',CourierIncidentView,basename='courier-incident')
urlpatterns=[
    path('legal-documents/',legal_documents),path('legal-consents/',LegalConsentView.as_view()),
    path('my-plan/<int:pk>/',my_plan),path('businesses/<int:pk>/legal-profile/',merchant_legal_profile),
    path('businesses/<int:pk>/finance/',business_finance),path('businesses/<int:pk>/finance/export.csv',business_finance_csv),
    path('businesses/<int:pk>/orders/<int:order_id>/payment/',update_order_payment),
    path('businesses/<int:pk>/orders/<int:order_id>/courier-income/',create_courier_income),
    path('businesses/<int:pk>/orders/<int:order_id>/courier-income/payments/',add_courier_income_payment),
    path('businesses/<int:pk>/pilot/',business_pilot),path('businesses/<int:pk>/pilot/report.csv',business_pilot_csv),
    path('courier/profile/',courier_profile),path('courier/work-sessions/start/',start_courier_session),
    path('courier/work-sessions/end/',end_courier_session),path('courier/work-sessions/monthly/',courier_monthly_hours),
    path('courier/contributions/',courier_contributions),path('courier/ppe/<int:pk>/acknowledge/',acknowledge_courier_ppe),path('courier/human-review/',courier_human_review),path('admin/courier-quarterly-summary/',courier_quarterly_summary),path('',include(router.urls))]
