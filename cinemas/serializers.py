from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Cinema, Auditorium, Seat, Showtime, SeatLock, PricingRule

User = get_user_model()


class CinemaListSerializer(serializers.ModelSerializer):
    distance = serializers.SerializerMethodField()
    
    class Meta:
        model = Cinema
        fields = ['id', 'name', 'brand', 'logo', 'cover_image', 'province', 'city',
                  'district', 'address', 'latitude', 'longitude', 'phone', 'business_hours',
                  'amenities', 'rating', 'rating_count', 'is_vip', 'distance']
        read_only_fields = ['id', 'distance']
    
    def get_distance(self, obj):
        return None


class CinemaDetailSerializer(serializers.ModelSerializer):
    manager = serializers.SerializerMethodField()
    auditoriums_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Cinema
        fields = ['id', 'name', 'name_en', 'brand', 'logo', 'cover_image', 'province', 'city',
                  'district', 'address', 'latitude', 'longitude', 'phone', 'business_hours',
                  'description', 'amenities', 'rating', 'rating_count', 'is_active', 'is_vip',
                  'manager', 'auditoriums_count', 'created_at']
        read_only_fields = ['id', 'rating', 'rating_count', 'auditoriums_count', 'created_at']
    
    def get_manager(self, obj):
        if obj.manager:
            return {
                'id': str(obj.manager.id),
                'username': obj.manager.username,
                'phone': obj.manager.phone
            }
        return None
    
    def get_auditoriums_count(self, obj):
        return obj.auditoriums.filter(is_active=True).count()


class AuditoriumSerializer(serializers.ModelSerializer):
    cinema_name = serializers.CharField(source='cinema.name', read_only=True)
    available_seats = serializers.SerializerMethodField()
    
    class Meta:
        model = Auditorium
        fields = ['id', 'cinema', 'cinema_name', 'name', 'auditorium_type',
                  'total_seats', 'rows', 'cols', 'is_active', 'description',
                  'available_seats', 'created_at']
        read_only_fields = ['id', 'cinema_name', 'available_seats', 'created_at']
    
    def get_available_seats(self, obj):
        return obj.seats.filter(status='available').count()


class SeatSerializer(serializers.ModelSerializer):
    auditorium_name = serializers.CharField(source='auditorium.name', read_only=True)
    
    class Meta:
        model = Seat
        fields = ['id', 'auditorium', 'auditorium_name', 'row', 'col',
                  'seat_number', 'seat_type', 'status', 'is_reserved',
                  'x_coordinate', 'y_coordinate', 'created_at']
        read_only_fields = ['id', 'auditorium_name', 'created_at']


class SeatLayoutSerializer(serializers.Serializer):
    row = serializers.IntegerField()
    col = serializers.IntegerField()
    seat_number = serializers.CharField()
    seat_type = serializers.CharField()
    status = serializers.CharField()
    is_locked = serializers.BooleanField(default=False)
    price = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)


class ShowtimeListSerializer(serializers.ModelSerializer):
    movie_title = serializers.CharField(source='movie.title', read_only=True)
    movie_poster = serializers.ImageField(source='movie.poster', read_only=True)
    cinema_name = serializers.CharField(source='cinema.name', read_only=True)
    auditorium_name = serializers.CharField(source='auditorium.name', read_only=True)
    auditorium_type = serializers.CharField(source='auditorium.auditorium_type', read_only=True)
    
    class Meta:
        model = Showtime
        fields = ['id', 'movie', 'movie_title', 'movie_poster', 'cinema', 'cinema_name',
                  'auditorium', 'auditorium_name', 'auditorium_type', 'start_time', 'end_time',
                  'status', 'language', 'is_3d', 'is_imax', 'base_price', 'vip_price',
                  'couple_price', 'premium_price', 'sold_seats_count', 'available_seats_count']
        read_only_fields = ['id', 'sold_seats_count', 'available_seats_count']


class ShowtimeDetailSerializer(serializers.ModelSerializer):
    movie_title = serializers.CharField(source='movie.title', read_only=True)
    movie_poster = serializers.ImageField(source='movie.poster', read_only=True)
    movie_duration = serializers.IntegerField(source='movie.duration', read_only=True)
    cinema_name = serializers.CharField(source='cinema.name', read_only=True)
    cinema_address = serializers.CharField(source='cinema.address', read_only=True)
    auditorium_name = serializers.CharField(source='auditorium.name', read_only=True)
    auditorium_type = serializers.CharField(source='auditorium.auditorium_type', read_only=True)
    seat_layout = serializers.SerializerMethodField()
    
    class Meta:
        model = Showtime
        fields = ['id', 'movie', 'movie_title', 'movie_poster', 'movie_duration',
                  'cinema', 'cinema_name', 'cinema_address', 'auditorium', 'auditorium_name',
                  'auditorium_type', 'start_time', 'end_time', 'status', 'language',
                  'subtitle_language', 'is_3d', 'is_imax', 'base_price', 'vip_price',
                  'couple_price', 'premium_price', 'sold_seats_count', 'available_seats_count',
                  'lock_expire_seconds', 'seat_layout', 'created_at']
        read_only_fields = ['id', 'sold_seats_count', 'available_seats_count', 'seat_layout', 'created_at']
    
    def get_seat_layout(self, obj):
        from datetime import datetime, timedelta
        from django.utils import timezone
        
        seats = obj.auditorium.seats.select_related().all()
        locked_seats = set()
        current_time = timezone.now()
        
        for lock in obj.seat_locks.filter(is_released=False, expire_time__gt=current_time):
            locked_seats.add(lock.seat.id)
        
        layout = []
        for seat in seats:
            seat_data = {
                'id': str(seat.id),
                'row': seat.row,
                'col': seat.col,
                'seat_number': seat.seat_number,
                'seat_type': seat.seat_type,
                'status': seat.status,
                'is_locked': seat.id in locked_seats,
                'price': obj.get_price_for_seat_type(seat.seat_type)
            }
            layout.append(seat_data)
        
        return layout


class PricingRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = PricingRule
        fields = ['id', 'cinema', 'movie', 'showtime', 'name', 'rule_type',
                  'discount_type', 'discount_value', 'min_tickets', 'max_tickets',
                  'start_date', 'end_date', 'start_time', 'end_time', 'applicable_days',
                  'is_active', 'priority', 'description', 'created_at']
        read_only_fields = ['id', 'created_at']


class SeatLockSerializer(serializers.ModelSerializer):
    seat = SeatSerializer(read_only=True)
    user = serializers.SerializerMethodField()
    
    class Meta:
        model = SeatLock
        fields = ['id', 'showtime', 'seat', 'user', 'lock_time', 'expire_time',
                  'is_released', 'release_time', 'release_reason']
        read_only_fields = ['id', 'lock_time', 'expire_time', 'is_released',
                            'release_time', 'release_reason']
    
    def get_user(self, obj):
        return {
            'id': str(obj.user.id),
            'username': obj.user.username
        }
