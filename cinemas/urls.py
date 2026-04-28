from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    CinemaViewSet, AuditoriumViewSet, SeatViewSet, ShowtimeViewSet,
    PricingRuleViewSet, SeatLockViewSet
)

router = DefaultRouter()
router.register(r'cinemas', CinemaViewSet, basename='cinema')
router.register(r'auditoriums', AuditoriumViewSet, basename='auditorium')
router.register(r'seats', SeatViewSet, basename='seat')
router.register(r'showtimes', ShowtimeViewSet, basename='showtime')
router.register(r'pricing-rules', PricingRuleViewSet, basename='pricing-rule')
router.register(r'seat-locks', SeatLockViewSet, basename='seat-lock')

urlpatterns = [
    path('', include(router.urls)),
]
