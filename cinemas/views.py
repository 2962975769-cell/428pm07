from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db.models import Q, F, Count
from django.db import transaction
from datetime import datetime, timedelta
import logging

from .models import Cinema, Auditorium, Seat, Showtime, SeatLock, PricingRule
from .serializers import (
    CinemaListSerializer, CinemaDetailSerializer, AuditoriumSerializer,
    SeatSerializer, ShowtimeListSerializer, ShowtimeDetailSerializer,
    PricingRuleSerializer, SeatLockSerializer
)
from users.permissions import IsAdmin, IsCinemaManager, IsOwnerOrAdmin

logger = logging.getLogger(__name__)


class CinemaViewSet(viewsets.ModelViewSet):
    queryset = Cinema.objects.all()
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['city', 'district', 'is_vip', 'is_active']
    search_fields = ['name', 'brand', 'address', 'description']
    ordering_fields = ['rating', 'rating_count', 'sort_order', 'created_at']
    ordering = ['sort_order', '-rating']
    
    def get_serializer_class(self):
        if self.action == 'list':
            return CinemaListSerializer
        return CinemaDetailSerializer
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'search', 'nearby']:
            return [AllowAny()]
        return [IsAdmin()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        
        if not self.request.user.is_authenticated or not self.request.user.is_staff_user:
            queryset = queryset.filter(is_active=True)
        
        return queryset
    
    @action(detail=False, methods=['get'])
    def nearby(self, request):
        latitude = request.query_params.get('latitude')
        longitude = request.query_params.get('longitude')
        radius = request.query_params.get('radius', 5)
        
        if not latitude or not longitude:
            return Response({'error': '请提供经纬度参数'}, status=status.HTTP_400_BAD_REQUEST)
        
        cinemas = self.get_queryset().filter(is_active=True)[:20]
        serializer = self.get_serializer(cinemas, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def showtimes(self, request, pk=None):
        cinema = self.get_object()
        date = request.query_params.get('date')
        movie_id = request.query_params.get('movie')
        
        if not date:
            date = timezone.now().date().isoformat()
        
        showtimes = Showtime.objects.filter(
            cinema=cinema,
            start_time__date=date,
            status__in=['on_sale', 'scheduled']
        )
        
        if movie_id:
            showtimes = showtimes.filter(movie_id=movie_id)
        
        showtimes = showtimes.select_related('movie', 'auditorium').order_by('start_time')
        serializer = ShowtimeListSerializer(showtimes, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def movies(self, request, pk=None):
        cinema = self.get_object()
        today = timezone.now().date()
        
        showtimes = Showtime.objects.filter(
            cinema=cinema,
            start_time__date__gte=today,
            status__in=['on_sale', 'scheduled']
        ).select_related('movie')
        
        movies = {}
        for showtime in showtimes:
            movie_id = str(showtime.movie.id)
            if movie_id not in movies:
                movies[movie_id] = {
                    'id': movie_id,
                    'title': showtime.movie.title,
                    'poster': showtime.movie.poster.url if showtime.movie.poster else None,
                    'rating': showtime.movie.rating,
                    'duration': showtime.movie.duration,
                    'genres': [g.name for g in showtime.movie.genres.all()],
                    'showtimes': []
                }
            movies[movie_id]['showtimes'].append({
                'id': str(showtime.id),
                'start_time': showtime.start_time.isoformat(),
                'end_time': showtime.end_time.isoformat(),
                'auditorium': showtime.auditorium.name,
                'language': showtime.language,
                'base_price': float(showtime.base_price),
                'is_3d': showtime.is_3d,
                'is_imax': showtime.is_imax
            })
        
        return Response(list(movies.values()))


class AuditoriumViewSet(viewsets.ModelViewSet):
    queryset = Auditorium.objects.all()
    serializer_class = AuditoriumSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['cinema', 'auditorium_type', 'is_active']
    search_fields = ['name']
    ordering_fields = ['name', 'total_seats']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [AllowAny()]
        return [IsCinemaManager()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        
        if not self.request.user.is_authenticated or not self.request.user.is_staff_user:
            queryset = queryset.filter(is_active=True)
        
        return queryset
    
    @action(detail=True, methods=['get'])
    def seats(self, request, pk=None):
        auditorium = self.get_object()
        seats = auditorium.seats.all().order_by('row', 'col')
        serializer = SeatSerializer(seats, many=True)
        return Response(serializer.data)


class SeatViewSet(viewsets.ModelViewSet):
    queryset = Seat.objects.all()
    serializer_class = SeatSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['auditorium', 'seat_type', 'status']
    ordering_fields = ['row', 'col']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [AllowAny()]
        return [IsCinemaManager()]


class ShowtimeViewSet(viewsets.ModelViewSet):
    queryset = Showtime.objects.all()
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['movie', 'cinema', 'auditorium', 'status', 'is_3d', 'is_imax']
    search_fields = ['movie__title', 'cinema__name']
    ordering_fields = ['start_time', 'base_price', 'sold_seats_count']
    ordering = ['-start_time']
    
    def get_serializer_class(self):
        if self.action == 'list':
            return ShowtimeListSerializer
        return ShowtimeDetailSerializer
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'seat_layout', 'check_availability']:
            return [AllowAny()]
        elif self.action in ['lock_seats', 'unlock_seats']:
            return [IsAuthenticated()]
        return [IsCinemaManager()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        now = timezone.now()
        
        if not self.request.user.is_authenticated or not self.request.user.is_staff_user:
            queryset = queryset.filter(
                Q(status='on_sale') | Q(status='scheduled'),
                end_time__gt=now
            )
        
        date = self.request.query_params.get('date')
        if date:
            try:
                date_obj = datetime.strptime(date, '%Y-%m-%d').date()
                queryset = queryset.filter(start_time__date=date_obj)
            except ValueError:
                pass
        
        return queryset
    
    @action(detail=True, methods=['get'])
    def seat_layout(self, request, pk=None):
        showtime = self.get_object()
        serializer = ShowtimeDetailSerializer(showtime, context={'request': request})
        return Response(serializer.data.get('seat_layout', []))
    
    @action(detail=True, methods=['get'])
    def check_availability(self, request, pk=None):
        showtime = self.get_object()
        seat_ids = request.query_params.getlist('seat_ids')
        
        if not seat_ids:
            return Response({'available': True, 'message': '没有指定座位'})
        
        from datetime import datetime, timedelta
        from django.utils import timezone
        
        current_time = timezone.now()
        locked_seats = SeatLock.objects.filter(
            showtime=showtime,
            seat_id__in=seat_ids,
            is_released=False,
            expire_time__gt=current_time
        )
        
        if locked_seats.exists():
            return Response({
                'available': False,
                'message': '部分座位已被锁定',
                'locked_seats': [str(lock.seat_id) for lock in locked_seats]
            })
        
        seats = Seat.objects.filter(id__in=seat_ids, auditorium=showtime.auditorium)
        unavailable_seats = seats.exclude(status='available')
        
        if unavailable_seats.exists():
            return Response({
                'available': False,
                'message': '部分座位不可用',
                'unavailable_seats': [str(seat.id) for seat in unavailable_seats]
            })
        
        return Response({
            'available': True,
            'message': '座位可用',
            'seats': [{
                'id': str(seat.id),
                'seat_number': seat.seat_number,
                'seat_type': seat.seat_type,
                'price': float(showtime.get_price_for_seat_type(seat.seat_type))
            } for seat in seats]
        })
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def lock_seats(self, request, pk=None):
        showtime = self.get_object()
        seat_ids = request.data.get('seat_ids', [])
        
        if not seat_ids:
            return Response({'error': '请选择座位'}, status=status.HTTP_400_BAD_REQUEST)
        
        from datetime import timedelta
        from django.utils import timezone
        
        current_time = timezone.now()
        expire_time = current_time + timedelta(seconds=showtime.lock_expire_seconds)
        
        existing_locks = SeatLock.objects.filter(
            showtime=showtime,
            seat_id__in=seat_ids,
            is_released=False,
            expire_time__gt=current_time
        )
        
        if existing_locks.exists():
            return Response({
                'error': '部分座位已被锁定',
                'locked_seats': [str(lock.seat_id) for lock in existing_locks]
            }, status=status.HTTP_400_BAD_REQUEST)
        
        seats = Seat.objects.filter(id__in=seat_ids, auditorium=showtime.auditorium, status='available')
        if seats.count() != len(seat_ids):
            return Response({'error': '部分座位不存在或不可用'}, status=status.HTTP_400_BAD_REQUEST)
        
        locks = []
        for seat in seats:
            lock = SeatLock(
                showtime=showtime,
                seat=seat,
                user=request.user,
                expire_time=expire_time
            )
            locks.append(lock)
        
        SeatLock.objects.bulk_create(locks)
        
        logger.info(f"用户 {request.user.username} 锁定了场次 {showtime} 的 {len(locks)} 个座位")
        
        return Response({
            'message': '座位锁定成功',
            'locks': [{
                'id': str(lock.id),
                'seat_id': str(lock.seat_id),
                'expire_time': lock.expire_time.isoformat()
            } for lock in locks],
            'expire_seconds': showtime.lock_expire_seconds
        }, status=status.HTTP_201_CREATED)
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def unlock_seats(self, request, pk=None):
        showtime = self.get_object()
        lock_ids = request.data.get('lock_ids', [])
        
        if not lock_ids:
            return Response({'error': '请指定要解锁的座位'}, status=status.HTTP_400_BAD_REQUEST)
        
        from django.utils import timezone
        
        current_time = timezone.now()
        locks = SeatLock.objects.filter(
            id__in=lock_ids,
            showtime=showtime,
            user=request.user,
            is_released=False
        )
        
        if not locks.exists():
            return Response({'error': '没有找到可解锁的座位'}, status=status.HTTP_404_NOT_FOUND)
        
        locks.update(
            is_released=True,
            release_time=current_time,
            release_reason='用户主动解锁'
        )
        
        logger.info(f"用户 {request.user.username} 解锁了 {locks.count()} 个座位")
        
        return Response({'message': '座位解锁成功', 'unlocked_count': locks.count()})


class PricingRuleViewSet(viewsets.ModelViewSet):
    queryset = PricingRule.objects.all()
    serializer_class = PricingRuleSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['cinema', 'movie', 'showtime', 'rule_type', 'is_active']
    ordering_fields = ['priority', '-created_at']
    ordering = ['-priority', '-created_at']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [AllowAny()]
        return [IsCinemaManager()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        
        if not self.request.user.is_authenticated or not self.request.user.is_staff_user:
            queryset = queryset.filter(is_active=True)
        
        return queryset


class SeatLockViewSet(viewsets.ModelViewSet):
    queryset = SeatLock.objects.all()
    serializer_class = SeatLockSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['showtime', 'user', 'is_released']
    ordering_fields = ['-lock_time', '-expire_time']
    
    def get_permissions(self):
        return [IsAuthenticated()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if not self.request.user.is_staff_user:
            queryset = queryset.filter(user=self.request.user)
        return queryset
