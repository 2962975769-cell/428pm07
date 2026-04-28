from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Order, OrderSeat, OrderActivity, CheckInRecord

User = get_user_model()


class OrderSeatSerializer(serializers.ModelSerializer):
    seat_number = serializers.CharField(source='seat.seat_number', read_only=True)
    seat_row = serializers.IntegerField(source='seat.row', read_only=True)
    seat_col = serializers.IntegerField(source='seat.col', read_only=True)
    seat_type = serializers.CharField(source='seat.seat_type', read_only=True)
    
    class Meta:
        model = OrderSeat
        fields = ['id', 'seat_number', 'seat_row', 'seat_col', 'seat_type',
                  'ticket_number', 'original_price', 'discount_price', 'actual_price',
                  'is_checked_in', 'check_in_time']
        read_only_fields = ['id', 'ticket_number', 'is_checked_in', 'check_in_time']


class OrderListSerializer(serializers.ModelSerializer):
    movie_title = serializers.CharField(source='showtime.movie.title', read_only=True)
    movie_poster = serializers.ImageField(source='showtime.movie.poster', read_only=True)
    cinema_name = serializers.CharField(source='showtime.cinema.name', read_only=True)
    auditorium_name = serializers.CharField(source='showtime.auditorium.name', read_only=True)
    showtime_start = serializers.DateTimeField(source='showtime.start_time', read_only=True)
    showtime_end = serializers.DateTimeField(source='showtime.end_time', read_only=True)
    ticket_count = serializers.IntegerField(read_only=True)
    
    class Meta:
        model = Order
        fields = ['id', 'order_number', 'movie_title', 'movie_poster', 'cinema_name',
                  'auditorium_name', 'showtime_start', 'showtime_end', 'ticket_count',
                  'total_amount', 'discount_amount', 'actual_amount', 'status',
                  'payment_method', 'is_checked_in', 'created_at', 'paid_time']
        read_only_fields = ['id', 'order_number', 'created_at', 'paid_time']


class OrderDetailSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    showtime = serializers.SerializerMethodField()
    order_seats = OrderSeatSerializer(many=True, read_only=True)
    activities = serializers.SerializerMethodField()
    
    class Meta:
        model = Order
        fields = ['id', 'order_number', 'user', 'showtime', 'contact_name', 'contact_phone',
                  'ticket_count', 'total_amount', 'discount_amount', 'actual_amount',
                  'payment_method', 'status', 'expire_time', 'paid_time', 'confirmed_time',
                  'cancelled_time', 'cancel_reason', 'refund_amount', 'refund_time',
                  'membership_discount', 'notes', 'is_checked_in', 'check_in_time',
                  'order_seats', 'activities', 'created_at', 'updated_at']
        read_only_fields = ['id', 'order_number', 'ticket_count', 'total_amount',
                            'actual_amount', 'status', 'created_at', 'updated_at']
    
    def get_user(self, obj):
        return {
            'id': str(obj.user.id),
            'username': obj.user.username,
            'phone': obj.user.phone
        }
    
    def get_showtime(self, obj):
        showtime = obj.showtime
        return {
            'id': str(showtime.id),
            'movie': {
                'id': str(showtime.movie.id),
                'title': showtime.movie.title,
                'poster': showtime.movie.poster.url if showtime.movie.poster else None,
                'duration': showtime.movie.duration
            },
            'cinema': {
                'id': str(showtime.cinema.id),
                'name': showtime.cinema.name,
                'address': showtime.cinema.address
            },
            'auditorium': {
                'id': str(showtime.auditorium.id),
                'name': showtime.auditorium.name,
                'type': showtime.auditorium.get_auditorium_type_display()
            },
            'start_time': showtime.start_time,
            'end_time': showtime.end_time,
            'language': showtime.language,
            'is_3d': showtime.is_3d,
            'is_imax': showtime.is_imax,
            'base_price': showtime.base_price
        }
    
    def get_activities(self, obj):
        activities = obj.activities.all().order_by('-created_at')[:20]
        return [{
            'id': str(act.id),
            'activity_type': act.activity_type,
            'activity_type_display': act.get_activity_type_display(),
            'description': act.description,
            'operator_name': act.operator_name,
            'created_at': act.created_at
        } for act in activities]


class OrderCreateSerializer(serializers.ModelSerializer):
    seat_ids = serializers.ListField(
        child=serializers.UUIDField(),
        write_only=True,
        required=True
    )
    coupon_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    
    class Meta:
        model = Order
        fields = ['id', 'showtime', 'contact_name', 'contact_phone', 'seat_ids', 'coupon_id', 'notes']
        read_only_fields = ['id']
    
    def validate(self, attrs):
        from datetime import timedelta
        from django.utils import timezone
        from cinemas.models import Showtime, Seat, SeatLock
        
        showtime = attrs.get('showtime')
        seat_ids = attrs.get('seat_ids')
        
        if showtime.start_time <= timezone.now():
            raise serializers.ValidationError("该场次已开始，无法购票")
        
        if showtime.status not in ['on_sale', 'scheduled']:
            raise serializers.ValidationError("该场次暂不售票")
        
        seats = Seat.objects.filter(id__in=seat_ids, auditorium=showtime.auditorium)
        if seats.count() != len(seat_ids):
            raise serializers.ValidationError("部分座位不存在或不属于该影厅")
        
        current_time = timezone.now()
        locked_seats = SeatLock.objects.filter(
            showtime=showtime,
            seat_id__in=seat_ids,
            is_released=False,
            expire_time__gt=current_time
        )
        
        user = self.context['request'].user
        other_users_locked = locked_seats.exclude(user=user)
        
        if other_users_locked.exists():
            raise serializers.ValidationError("部分座位已被其他用户锁定")
        
        available_seats = seats.filter(status='available')
        if available_seats.count() != seats.count():
            raise serializers.ValidationError("部分座位不可用")
        
        return attrs
    
    def create(self, validated_data):
        seat_ids = validated_data.pop('seat_ids')
        coupon_id = validated_data.pop('coupon_id', None)
        user = self.context['request'].user
        
        from decimal import Decimal
        from datetime import timedelta
        from django.utils import timezone
        from cinemas.models import Seat, SeatLock
        from marketing.models import Coupon, CouponIssuance
        from membership.models import MembershipCard
        
        showtime = validated_data.get('showtime')
        seats = Seat.objects.filter(id__in=seat_ids)
        
        total_amount = Decimal('0.00')
        order_seats_data = []
        
        for seat in seats:
            price = showtime.get_price_for_seat_type(seat.seat_type)
            total_amount += price
            order_seats_data.append({
                'seat': seat,
                'seat_type': seat.seat_type,
                'original_price': price,
                'discount_price': price,
                'actual_price': price
            })
        
        discount_amount = Decimal('0.00')
        membership_discount = Decimal('0.00')
        coupon = None
        
        try:
            membership_card = MembershipCard.objects.get(user=user)
            if membership_card.level.discount_percentage > 0:
                membership_discount = total_amount * (membership_card.level.discount_percentage / Decimal('100.00'))
                discount_amount += membership_discount
        except MembershipCard.DoesNotExist:
            pass
        
        if coupon_id:
            try:
                coupon_issuance = CouponIssuance.objects.get(
                    id=coupon_id,
                    user=user,
                    status='issued'
                )
                coupon = coupon_issuance.coupon
                
                if coupon.coupon_type == 'fixed':
                    discount_amount += coupon.discount_value
                elif coupon.coupon_type == 'percentage':
                    percent_discount = total_amount * (coupon.discount_percentage / Decimal('100.00'))
                    if coupon.max_discount_amount and percent_discount > coupon.max_discount_amount:
                        percent_discount = coupon.max_discount_amount
                    discount_amount += percent_discount
                
            except CouponIssuance.DoesNotExist:
                pass
        
        actual_amount = max(total_amount - discount_amount, Decimal('0.00'))
        
        expire_time = timezone.now() + timedelta(minutes=15)
        
        order = Order.objects.create(
            user=user,
            showtime=showtime,
            contact_name=validated_data.get('contact_name', user.get_full_name() or user.username),
            contact_phone=validated_data.get('contact_phone', user.phone or ''),
            ticket_count=len(seat_ids),
            total_amount=total_amount,
            discount_amount=discount_amount,
            actual_amount=actual_amount,
            membership_discount=membership_discount,
            coupon=coupon,
            expire_time=expire_time,
            status='pending',
            notes=validated_data.get('notes', '')
        )
        
        for seat_data in order_seats_data:
            seat_data['order'] = order
            OrderSeat.objects.create(**seat_data)
        
        current_time = timezone.now()
        SeatLock.objects.filter(
            showtime=showtime,
            seat_id__in=seat_ids,
            user=user,
            is_released=False,
            expire_time__gt=current_time
        ).update(order=order)
        
        OrderActivity.objects.create(
            order=order,
            activity_type='created',
            description='订单创建成功',
            operator=user,
            operator_name=user.username
        )
        
        return order


class OrderActivitySerializer(serializers.ModelSerializer):
    activity_type_display = serializers.CharField(source='get_activity_type_display', read_only=True)
    
    class Meta:
        model = OrderActivity
        fields = ['id', 'activity_type', 'activity_type_display', 'description',
                  'operator_name', 'created_at']
        read_only_fields = fields


class CheckInRecordSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source='order.order_number', read_only=True)
    movie_title = serializers.CharField(source='showtime.movie.title', read_only=True)
    cinema_name = serializers.CharField(source='showtime.cinema.name', read_only=True)
    auditorium_name = serializers.CharField(source='showtime.auditorium.name', read_only=True)
    seat_number = serializers.CharField(source='seat.seat_number', read_only=True)
    
    class Meta:
        model = CheckInRecord
        fields = ['id', 'order_number', 'movie_title', 'cinema_name', 'auditorium_name',
                  'ticket_number', 'seat_number', 'check_in_time', 'check_in_method',
                  'operator_name']
        read_only_fields = fields
