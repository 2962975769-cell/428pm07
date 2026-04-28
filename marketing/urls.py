from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'coupons', views.CouponViewSet, basename='coupon')
router.register(r'coupon-issuances', views.CouponIssuanceViewSet, basename='coupon-issuance')
router.register(r'promotions', views.PromotionViewSet, basename='promotion')
router.register(r'promotion-participations', views.PromotionParticipationViewSet, basename='promotion-participation')
router.register(r'notifications', views.NotificationViewSet, basename='notification')
router.register(r'user-notifications', views.UserNotificationViewSet, basename='user-notification')

urlpatterns = [
    path('', include(router.urls)),
]
