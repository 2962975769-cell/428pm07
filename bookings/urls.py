from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import OrderViewSet, OrderActivityViewSet, CheckInRecordViewSet

router = DefaultRouter()
router.register(r'orders', OrderViewSet, basename='order')
router.register(r'activities', OrderActivityViewSet, basename='order-activity')
router.register(r'checkins', CheckInRecordViewSet, basename='checkin-record')

urlpatterns = [
    path('', include(router.urls)),
]
