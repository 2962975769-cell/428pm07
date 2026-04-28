from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    PaymentViewSet, RefundViewSet, TransactionViewSet,
    UserBalanceViewSet, PaymentCallbackLogViewSet
)

router = DefaultRouter()
router.register(r'payments', PaymentViewSet, basename='payment')
router.register(r'refunds', RefundViewSet, basename='refund')
router.register(r'transactions', TransactionViewSet, basename='transaction')
router.register(r'balances', UserBalanceViewSet, basename='user-balance')
router.register(r'callbacks', PaymentCallbackLogViewSet, basename='payment-callback')

urlpatterns = [
    path('', include(router.urls)),
]
