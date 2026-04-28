from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'daily-sales', views.DailySalesReportViewSet, basename='daily-sales-report')
router.register(r'movie-sales', views.MovieSalesReportViewSet, basename='movie-sales-report')
router.register(r'cinema-sales', views.CinemaSalesReportViewSet, basename='cinema-sales-report')
router.register(r'behavior-logs', views.UserBehaviorLogViewSet, basename='user-behavior-log')
router.register(r'conversion-funnels', views.ConversionFunnelViewSet, basename='conversion-funnel')
router.register(r'retention-analysis', views.RetentionAnalysisViewSet, basename='retention-analysis')
router.register(r'performance-logs', views.SystemPerformanceLogViewSet, basename='system-performance-log')

urlpatterns = [
    path('', include(router.urls)),
]
