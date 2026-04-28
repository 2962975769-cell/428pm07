from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db.models import Q, Count, Avg
import logging

from .models import Genre, Movie, MovieImage, MovieReview, MovieFavorite, ReviewLike
from .serializers import (
    GenreSerializer, MovieListSerializer, MovieDetailSerializer,
    MovieImageSerializer, MovieReviewSerializer, MovieReviewCreateSerializer,
    MovieFavoriteSerializer, MovieCreateUpdateSerializer
)
from users.permissions import IsAdmin, IsCinemaManager, IsOwnerOrAdmin

logger = logging.getLogger(__name__)


class GenreViewSet(viewsets.ModelViewSet):
    queryset = Genre.objects.filter(is_active=True).order_by('sort_order', 'name')
    serializer_class = GenreSerializer
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'name_en']
    ordering_fields = ['name', 'sort_order']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [AllowAny()]
        return [IsAdmin()]


class MovieViewSet(viewsets.ModelViewSet):
    queryset = Movie.objects.all()
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'is_hot', 'is_recommended']
    search_fields = ['title', 'title_en', 'director', 'actors', 'synopsis']
    ordering_fields = ['rating', 'rating_count', 'popularity', 'release_date', 'created_at']
    
    def get_serializer_class(self):
        if self.action == 'list':
            return MovieListSerializer
        elif self.action in ['create', 'update', 'partial_update']:
            return MovieCreateUpdateSerializer
        return MovieDetailSerializer
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'search', 'hot', 'coming_soon', 'recommended']:
            return [AllowAny()]
        elif self.action in ['favorite', 'unfavorite', 'my_favorites']:
            return [IsAuthenticated()]
        return [IsAdmin()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        status_filter = self.request.query_params.get('status')
        
        if not self.request.user.is_authenticated or not self.request.user.is_staff_user:
            if not status_filter:
                queryset = queryset.filter(Q(status='showing') | Q(status='coming_soon'))
        
        genre_id = self.request.query_params.get('genre')
        if genre_id:
            queryset = queryset.filter(genres__id=genre_id)
        
        date_from = self.request.query_params.get('date_from')
        date_to = self.request.query_params.get('date_to')
        if date_from:
            queryset = queryset.filter(release_date__gte=date_from)
        if date_to:
            queryset = queryset.filter(release_date__lte=date_to)
        
        return queryset
    
    @action(detail=False, methods=['get'])
    def hot(self, request):
        movies = self.get_queryset().filter(is_hot=True, status='showing')[:10]
        serializer = self.get_serializer(movies, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def coming_soon(self, request):
        movies = self.get_queryset().filter(status='coming_soon').order_by('release_date')[:10]
        serializer = self.get_serializer(movies, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def recommended(self, request):
        movies = self.get_queryset().filter(is_recommended=True, status='showing')[:10]
        serializer = self.get_serializer(movies, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def favorite(self, request, pk=None):
        movie = self.get_object()
        favorite, created = MovieFavorite.objects.get_or_create(movie=movie, user=request.user)
        if created:
            logger.info(f"用户 {request.user.username} 收藏了电影 {movie.title}")
            return Response({'message': '收藏成功'}, status=status.HTTP_201_CREATED)
        return Response({'message': '已收藏'}, status=status.HTTP_200_OK)
    
    @action(detail=True, methods=['post'])
    def unfavorite(self, request, pk=None):
        movie = self.get_object()
        try:
            favorite = MovieFavorite.objects.get(movie=movie, user=request.user)
            favorite.delete()
            logger.info(f"用户 {request.user.username} 取消收藏了电影 {movie.title}")
            return Response({'message': '取消收藏成功'}, status=status.HTTP_200_OK)
        except MovieFavorite.DoesNotExist:
            return Response({'error': '未收藏该电影'}, status=status.HTTP_404_NOT_FOUND)
    
    @action(detail=False, methods=['get'])
    def my_favorites(self, request):
        favorites = MovieFavorite.objects.filter(user=request.user).select_related('movie')
        serializer = MovieFavoriteSerializer(favorites, many=True, context={'request': request})
        return Response(serializer.data)


class MovieImageViewSet(viewsets.ModelViewSet):
    queryset = MovieImage.objects.all()
    serializer_class = MovieImageSerializer
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [AllowAny()]
        return [IsAdmin()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        movie_id = self.request.query_params.get('movie')
        if movie_id:
            queryset = queryset.filter(movie_id=movie_id)
        return queryset


class MovieReviewViewSet(viewsets.ModelViewSet):
    queryset = MovieReview.objects.filter(is_approved=True)
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['movie']
    ordering_fields = ['likes', 'created_at', 'rating']
    ordering = ['-likes', '-created_at']
    
    def get_serializer_class(self):
        if self.action in ['create', 'update', 'partial_update']:
            return MovieReviewCreateSerializer
        return MovieReviewSerializer
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [AllowAny()]
        elif self.action in ['like', 'unlike']:
            return [IsAuthenticated()]
        elif self.action in ['update', 'partial_update', 'destroy']:
            return [IsOwnerOrAdmin()]
        return [IsAuthenticated()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user_id = self.request.query_params.get('user')
        if user_id:
            queryset = queryset.filter(user_id=user_id)
        return queryset
    
    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
    
    @action(detail=True, methods=['post'])
    def like(self, request, pk=None):
        review = self.get_object()
        like, created = ReviewLike.objects.get_or_create(review=review, user=request.user)
        if created:
            review.likes += 1
            review.save(update_fields=['likes'])
            return Response({'message': '点赞成功', 'likes': review.likes}, status=status.HTTP_201_CREATED)
        return Response({'message': '已点赞', 'likes': review.likes}, status=status.HTTP_200_OK)
    
    @action(detail=True, methods=['post'])
    def unlike(self, request, pk=None):
        review = self.get_object()
        try:
            like = ReviewLike.objects.get(review=review, user=request.user)
            like.delete()
            review.likes = max(0, review.likes - 1)
            review.save(update_fields=['likes'])
            return Response({'message': '取消点赞成功', 'likes': review.likes}, status=status.HTTP_200_OK)
        except ReviewLike.DoesNotExist:
            return Response({'error': '未点赞该评论'}, status=status.HTTP_404_NOT_FOUND)
