from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import GenreViewSet, MovieViewSet, MovieImageViewSet, MovieReviewViewSet

router = DefaultRouter()
router.register(r'genres', GenreViewSet, basename='genre')
router.register(r'', MovieViewSet, basename='movie')
router.register(r'images', MovieImageViewSet, basename='movie-image')
router.register(r'reviews', MovieReviewViewSet, basename='movie-review')

urlpatterns = [
    path('', include(router.urls)),
]
