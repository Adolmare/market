from django.urls import path,include
from rest_framework.routers import DefaultRouter
from . import views, communication, operations
router=DefaultRouter()
for prefix,view,base in [('categories',views.CategoryView,'category'),('businesses',views.BusinessView,'business'),('my-businesses',views.MyBusinessView,'my-business'),('my-products',views.MyProductView,'my-product'),('inquiries',views.InquiryView,'inquiry'),('orders',views.OrderView,'order')]: router.register(prefix,view,basename=base)
router.register("addresses",communication.AddressView,basename="address")
router.register("conversations",communication.ConversationView,basename="conversation")
router.register("notifications",communication.NotificationView,basename="notification")
urlpatterns=[path("chat-images/<int:pk>/",communication.chat_image),path('auth/register/',views.register),path('auth/login/',views.login),path('auth/logout/',views.logout),path('',include(router.urls))]

urlpatterns=[
 path('my-businesses/<int:pk>/config/',operations.config),
 path('businesses/<int:pk>/commerce/',operations.public_config),
 path('my-businesses/<int:pk>/inventory/',operations.inventory),
 path('my-businesses/<int:pk>/resources/<str:kind>/',operations.resources),
 path('my-businesses/<int:pk>/couriers/',operations.couriers),
 path('courier/offers/',operations.courier_offers),
 path('courier/offers/<int:pk>/claim/',operations.claim),
 path('courier/invitations/',operations.invitations),
 path('courier/invitations/<int:pk>/',operations.respond_invitation),
 path('courier/orders/',operations.courier_orders),
 path('courier/orders/<int:pk>/',operations.courier_action),
]+urlpatterns
