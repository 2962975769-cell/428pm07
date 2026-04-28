from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db import transaction
from datetime import timedelta
from decimal import Decimal
import logging

from .models import Order, OrderSeat, OrderActivity, CheckInRecord
from .serializers import (
    OrderListSerializer, OrderDetailSerializer, OrderCreateSerializer,
    OrderActivitySerializer, CheckInRecordSerializer
)
from users.permissions import IsAdmin, IsCinemaManager, IsOwnerOrAdmin

logger = logging.getLogger(__name__)


class OrderViewSet(viewsets.ModelViewSet):
    queryset = Order.objects.all()
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'showtime', 'payment_method', 'is_checked_in']
    search_fields = ['order_number', 'contact_name', 'contact_phone']
    ordering_fields = ['created_at', 'paid_time', 'total_amount']
    ordering = ['-created_at']
    
    def get_serializer_class(self):
        if self.action == 'create':
            return OrderCreateSerializer
        elif self.action == 'list':
            return OrderListSerializer
        return OrderDetailSerializer
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [IsAuthenticated()]
        elif self.action == 'create':
            return [IsAuthenticated()]
        elif self.action in ['cancel', 'refund']:
            return [IsAuthenticated()]
        return [IsAdmin()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_staff_user:
            queryset = queryset.filter(user=user)
        else:
            if user.is_cinema_manager and not user.is_admin:
                from cinemas.models import Cinema
                managed_cinemas = Cinema.objects.filter(manager=user)
                queryset = queryset.filter(showtime__cinema__in=managed_cinemas)
        
        status_filter = self.request.query_params.get('status')
        if status_filter:
            if status_filter == 'active':
                queryset = queryset.filter(status__in=['pending', 'paid', 'confirmed'])
            elif status_filter == 'history':
                queryset = queryset.filter(status__in=['cancelled', 'refunded', 'expired'])
        
        return queryset
    
    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        order = serializer.save()
        
        logger.info(f"订单创建成功: {order.order_number}, 用户: {request.user.username}")
        
        return Response(
            OrderDetailSerializer(order, context={'request': request}).data,
            status=status.HTTP_201_CREATED
        )
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def cancel(self, request, pk=None):
        order = self.get_object()
        
        if order.status not in ['pending', 'paid']:
            return Response(
                {'error': '该订单无法取消'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if order.status == 'paid':
            from datetime import timedelta
            from django.utils import timezone
            
            if order.showtime.start_time - timezone.now() < timedelta(hours=2):
                return Response(
                    {'error': '开场前2小时内无法取消订单'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        
        order.status = 'cancelled'
        order.cancelled_time = timezone.now()
        order.save()
        
        OrderActivity.objects.create(
            order=order,
            activity_type='cancelled',
            description=f'订单已取消，原因：{request.data.get("reason", "用户主动取消")}',
            operator=request.user,
            operator_name=request.user.username
        )
        
        from cinemas.models import SeatLock
        SeatLock.objects.filter(order=order).update(
            is_released=True,
            release_time=timezone.now(),
            release_reason='订单取消'
        )
        
        logger.info(f"订单取消成功: {order.order_number}, 用户: {request.user.username}")
        
        return Response({
            'message': '订单已取消',
            'order': OrderDetailSerializer(order, context={'request': request}).data
        })
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def refund(self, request, pk=None):
        order = self.get_object()
        
        if order.status != 'paid':
            return Response(
                {'error': '只有已支付的订单可以申请退款'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        from datetime import timedelta
        from django.utils import timezone
        
        if order.showtime.start_time - timezone.now() < timedelta(hours=2):
            return Response(
                {'error': '开场前2小时内无法申请退款'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        order.status = 'refunding'
        order.save()
        
        OrderActivity.objects.create(
            order=order,
            activity_type='refund_requested',
            description=f'申请退款，原因：{request.data.get("reason", "用户申请退款")}',
            operator=request.user,
            operator_name=request.user.username
        )
        
        logger.info(f"订单退款申请: {order.order_number}, 用户: {request.user.username}")
        
        return Response({
            'message': '退款申请已提交',
            'order': OrderDetailSerializer(order, context={'request': request}).data
        })
    
    @action(detail=True, methods=['get'])
    def activities(self, request, pk=None):
        order = self.get_object()
        activities = order.activities.all().order_by('-created_at')
        serializer = OrderActivitySerializer(activities, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def my_orders(self, request):
        status_filter = request.query_params.get('status', 'all')
        queryset = self.get_queryset().filter(user=request.user)
        
        if status_filter == 'active':
            queryset = queryset.filter(status__in=['pending', 'paid', 'confirmed'])
        elif status_filter == 'completed':
            queryset = queryset.filter(is_checked_in=True)
        elif status_filter == 'cancelled':
            queryset = queryset.filter(status__in=['cancelled', 'refunded', 'expired'])
        
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = OrderListSerializer(page, many=True, context={'request': request})
            return self.get_paginated_response(serializer.data)
        
        serializer = OrderListSerializer(queryset, many=True, context={'request': request})
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def upcoming(self, request):
        from django.utils import timezone
        now = timezone.now()
        
        queryset = self.get_queryset().filter(
            user=request.user,
            status__in=['paid', 'confirmed'],
            showtime__start_time__gt=now
        ).order_by('showtime__start_time')
        
        serializer = OrderListSerializer(queryset, many=True, context={'request': request})
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def recent(self, request):
        from django.utils import timezone
        from datetime import timedelta
        
        thirty_days_ago = timezone.now() - timedelta(days=30)
        
        queryset = self.get_queryset().filter(
            user=request.user,
            created_at__gte=thirty_days_ago
        ).order_by('-created_at')[:10]
        
        serializer = OrderListSerializer(queryset, many=True, context={'request': request})
        return Response(serializer.data)


class OrderActivityViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = OrderActivity.objects.all()
    serializer_class = OrderActivitySerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_staff_user:
            queryset = queryset.filter(order__user=user)
        
        order_id = self.request.query_params.get('order')
        if order_id:
            queryset = queryset.filter(order_id=order_id)
        
        return queryset


class CheckInRecordViewSet(viewsets.ModelViewSet):
    queryset = CheckInRecord.objects.all()
    serializer_class = CheckInRecordSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['showtime', 'check_in_method']
    search_fields = ['ticket_number', 'order__order_number']
    ordering_fields = ['check_in_time']
    ordering = ['-check_in_time']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [IsCinemaManager()]
        elif self.action == 'create':
            return [IsCinemaManager()]
        return [IsAdmin()]
    
    @transaction.atomic
    def create(self, request, *args, **kwargs):
        ticket_number = request.data.get('ticket_number')
        order_seat_id = request.data.get('order_seat_id')
        
        if not ticket_number and not order_seat_id:
            return Response(
                {'error': '请提供票号或订单座位ID'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            if ticket_number:
                order_seat = OrderSeat.objects.get(ticket_number=ticket_number)
            else:
                order_seat = OrderSeat.objects.get(id=order_seat_id)
        except OrderSeat.DoesNotExist:
            return Response(
                {'error': '未找到对应的票'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        if order_seat.is_checked_in:
            return Response(
                {'error': '该票已检票'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        order = order_seat.order
        
        if order.status not in ['paid', 'confirmed']:
            return Response(
                {'error': '订单状态异常，无法检票'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        from django.utils import timezone
        from datetime import timedelta
        
        showtime = order.showtime
        now = timezone.now()
        
        if now < showtime.start_time - timedelta(minutes=30):
            return Response(
                {'error': '开场前30分钟才能检票'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if now > showtime.end_time:
            return Response(
                {'error': '该场次已结束'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        order_seat.is_checked_in = True
        order_seat.check_in_time = now
        order_seat.save()
        
        if not order.is_checked_in:
            all_checked_in = OrderSeat.objects.filter(order=order, is_checked_in=False).count() == 0
            if all_checked_in:
                order.is_checked_in = True
                order.check_in_time = now
                order.save()
        
        check_in_record = CheckInRecord.objects.create(
            order_seat=order_seat,
            order=order,
            user=order.user,
            showtime=showtime,
            seat=order_seat.seat,
            ticket_number=order_seat.ticket_number,
            check_in_method=request.data.get('check_in_method', 'qr_code'),
            device_id=request.data.get('device_id'),
            operator=request.user,
            notes=request.data.get('notes')
        )
        
        OrderActivity.objects.create(
            order=order,
            activity_type='checkin',
            description=f'检票入场，座位：{order_seat.seat.seat_number}',
            operator=request.user,
            operator_name=request.user.username
        )
        
        logger.info(f"检票成功: {order_seat.ticket_number}, 操作员: {request.user.username}")
        
        return Response(
            CheckInRecordSerializer(check_in_record).data,
            status=status.HTTP_201_CREATED
        )
    
    @action(detail=False, methods=['get'])
    def today(self, request):
        from django.utils import timezone
        from datetime import date
        
        today = date.today()
        queryset = self.get_queryset().filter(
            check_in_time__date=today
        )
        
        cinema_id = request.query_params.get('cinema')
        if cinema_id:
            queryset = queryset.filter(showtime__cinema_id=cinema_id)
        
        showtime_id = request.query_params.get('showtime')
        if showtime_id:
            queryset = queryset.filter(showtime_id=showtime_id)
        
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'count': queryset.count(),
            'records': serializer.data
        })
