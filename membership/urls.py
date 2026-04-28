from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'levels', views.MembershipLevelViewSet, basename='membership-level')
router.register(r'cards', views.MembershipCardViewSet, basename='membership-card')
router.register(r'points-transactions', views.PointsTransactionViewSet, basename='points-transaction')
router.register(r'experience-transactions', views.ExperienceTransactionViewSet, basename='experience-transaction')
router.register(r'benefits', views.MembershipBenefitViewSet, basename='membership-benefit')
router.register(r'level-benefits', views.LevelBenefitViewSet, basename='level-benefit')
router.register(r'upgrade-rules', views.MembershipUpgradeRuleViewSet, basename='membership-upgrade-rule')
router.register(r'benefit-usages', views.MemberBenefitUsageViewSet, basename='member-benefit-usage')

urlpatterns = [
    path('', include(router.urls)),
]
