from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db import transaction
from decimal import Decimal
import logging

from .models import (
    Coupon, CouponIssuance, Promotion, PromotionParticipation,
    Notification, UserNotification
)
from .serializers import (
    CouponSerializer, CouponCreateSerializer, CouponIssuanceSerializer,
    PromotionSerializer, PromotionParticipationSerializer,
    NotificationSerializer, UserNotificationSerializer,
    CouponRedeemSerializer, CouponClaimSerializer
)
from users.permissions import IsAdmin, IsCinemaManager, IsOwnerOrAdmin

logger = logging.getLogger(__name__)


class CouponViewSet(viewsets.ModelViewSet):
    queryset = Coupon.objects.all()
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['coupon_type', 'status', 'is_new_user_only', 'is_member_only']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['start_time', 'end_time', 'created_at']
    ordering = ['-created_at']
    
    def get_serializer_class(self):
        if self.action == 'create':
            return CouponCreateSerializer
        return CouponSerializer
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'available', 'my_coupons']:
            return [IsAuthenticated()]
        elif self.action in ['claim', 'redeem', 'check_validity']:
            return [IsAuthenticated()]
        return [IsAdmin()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_staff_user:
            queryset = queryset.filter(status='active')
        
        return queryset
    
    @action(detail=False, methods=['get'])
    def available(self, request):
        from django.utils import timezone
        now = timezone.now()
        
        queryset = self.get_queryset().filter(
            status='active',
            start_time__lte=now,
            end_time__gt=now
        )
        
        if not request.user.is_staff_user:
            queryset = queryset.exclude(is_new_user_only=True)
            if not request.user.is_authenticated:
                queryset = queryset.exclude(is_member_only=True)
        
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def my_coupons(self, request):
        status_filter = request.query_params.get('status', 'all')
        
        queryset = CouponIssuance.objects.filter(user=request.user)
        
        if status_filter == 'available':
            queryset = queryset.filter(status='issued', expire_at__gt=timezone.now())
        elif status_filter == 'used':
            queryset = queryset.filter(status='used')
        elif status_filter == 'expired':
            queryset = queryset.filter(status='expired')
        
        queryset = queryset.select_related('coupon').order_by('-issued_at')
        
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = CouponIssuanceSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = CouponIssuanceSerializer(queryset, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def claim(self, request, pk=None):
        coupon = self.get_object()
        
        if coupon.status != 'active':
            return Response({'error': '优惠券不可用'}, status=status.HTTP_400_BAD_REQUEST)
        
        if coupon.total_quantity > 0 and coupon.used_quantity >= coupon.total_quantity:
            return Response({'error': '优惠券已领完'}, status=status.HTTP_400_BAD_REQUEST)
        
        user_claimed = CouponIssuance.objects.filter(user=request.user, coupon=coupon).count()
        if user_claimed >= coupon.quantity_per_user:
            return Response({
                'error': '已达到领取上限',
                'limit': coupon.quantity_per_user,
                'current': user_claimed
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if coupon.is_new_user_only:
            from bookings.models import Order
            user_orders = Order.objects.filter(user=request.user).count()
            if user_orders > 0:
                return Response({'error': '该优惠券仅限新用户'}, status=status.HTTP_400_BAD_REQUEST)
        
        if coupon.is_member_only:
            from membership.models import MembershipCard
            try:
                MembershipCard.objects.get(user=request.user, status='active')
            except MembershipCard.DoesNotExist:
                return Response({'error': '该优惠券仅限会员'}, status=status.HTTP_400_BAD_REQUEST)
        
        issuance = CouponIssuance.objects.create(
            coupon=coupon,
            user=request.user,
            expire_at=coupon.end_time,
            issued_by=request.user if request.user.is_staff_user else None
        )
        
        coupon.used_quantity += 1
        coupon.save()
        
        logger.info(f"用户领取优惠券: {request.user.username}, 优惠券: {coupon.name}")
        
        return Response({
            'message': '领取成功',
            'coupon': CouponIssuanceSerializer(issuance, context={'request': request}).data
        }, status=status.HTTP_201_CREATED)
    
    @action(detail=False, methods=['post'])
    def check_validity(self, request):
        serializer = CouponRedeemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        coupon_code = serializer.validated_data['coupon_code']
        order_amount = serializer.validated_data['order_amount']
        ticket_count = serializer.validated_data['ticket_count']
        
        try:
            issuance = CouponIssuance.objects.get(
                unique_code=coupon_code,
                user=request.user,
                status='issued'
            )
        except CouponIssuance.DoesNotExist:
            try:
                coupon = Coupon.objects.get(code=coupon_code, status='active')
                issuance = None
            except Coupon.DoesNotExist:
                return Response({
                    'valid': False,
                    'error': '优惠券不存在或已过期'
                }, status=status.HTTP_400_BAD_REQUEST)
        
        if issuance:
            coupon = issuance.coupon
        
        now = timezone.now()
        if coupon.start_time > now or coupon.end_time <= now:
            return Response({
                'valid': False,
                'error': '优惠券不在有效期内'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if order_amount < coupon.min_order_amount:
            return Response({
                'valid': False,
                'error': f'订单金额需满{coupon.min_order_amount}元',
                'min_amount': float(coupon.min_order_amount)
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if ticket_count < coupon.min_tickets_count:
            return Response({
                'valid': False,
                'error': f'需购买{coupon.min_tickets_count}张电影票',
                'min_tickets': coupon.min_tickets_count
            }, status=status.HTTP_400_BAD_REQUEST)
        
        discount_amount = Decimal('0.00')
        if coupon.coupon_type == 'fixed':
            discount_amount = coupon.discount_value
        elif coupon.coupon_type == 'percentage':
            discount_amount = order_amount * (coupon.discount_percentage / Decimal('100.00'))
            if coupon.max_discount_amount and discount_amount > coupon.max_discount_amount:
                discount_amount = coupon.max_discount_amount
        
        return Response({
            'valid': True,
            'coupon': {
                'id': str(coupon.id),
                'name': coupon.name,
                'type': coupon.coupon_type,
                'discount_value': float(coupon.discount_value) if coupon.discount_value else None,
                'discount_percentage': float(coupon.discount_percentage) if coupon.discount_percentage else None,
                'max_discount_amount': float(coupon.max_discount_amount) if coupon.max_discount_amount else None
            },
            'discount_amount': float(discount_amount),
            'issuance_id': str(issuance.id) if issuance else None
        })


class CouponIssuanceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CouponIssuance.objects.all()
    serializer_class = CouponIssuanceSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['coupon', 'status']
    search_fields = ['unique_code']
    ordering_fields = ['issued_at', 'used_at']
    ordering = ['-issued_at']
    
    def get_permissions(self):
        return [IsAuthenticated()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_staff_user:
            queryset = queryset.filter(user=user)
        
        return queryset


class PromotionViewSet(viewsets.ModelViewSet):
    queryset = Promotion.objects.all()
    serializer_class = PromotionSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['promotion_type', 'status', 'is_new_user_only', 'is_member_only', 'is_featured']
    search_fields = ['name', 'promo_code', 'description']
    ordering_fields = ['start_time', 'end_time', 'sort_order', 'created_at']
    ordering = ['sort_order', '-created_at']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'active', 'my_participations']:
            return [AllowAny()]
        elif self.action in ['participate']:
            return [IsAuthenticated()]
        return [IsAdmin()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_staff_user:
            queryset = queryset.filter(status='active')
        
        return queryset
    
    @action(detail=False, methods=['get'])
    def active(self, request):
        from django.utils import timezone
        now = timezone.now()
        
        queryset = self.get_queryset().filter(
            status='active',
            start_time__lte=now,
            end_time__gt=now
        ).order_by('sort_order', '-start_time')
        
        featured = request.query_params.get('featured')
        if featured:
            queryset = queryset.filter(is_featured=True)
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def participate(self, request, pk=None):
        promotion = self.get_object()
        
        if promotion.status != 'active':
            return Response({'error': '活动未开始或已结束'}, status=status.HTTP_400_BAD_REQUEST)
        
        now = timezone.now()
        if promotion.start_time > now or promotion.end_time <= now:
            return Response({'error': '活动不在有效期内'}, status=status.HTTP_400_BAD_REQUEST)
        
        if promotion.max_participants > 0 and promotion.current_participants >= promotion.max_participants:
            return Response({'error': '活动参与人数已满'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            participation = PromotionParticipation.objects.get(promotion=promotion, user=request.user)
            if participation.participation_count >= promotion.max_usage_per_user:
                return Response({
                    'error': '已达到参与上限',
                    'limit': promotion.max_usage_per_user,
                    'current': participation.participation_count
                }, status=status.HTTP_400_BAD_REQUEST)
            participation.participation_count += 1
            participation.save()
        except PromotionParticipation.DoesNotExist:
            participation = PromotionParticipation.objects.create(
                promotion=promotion,
                user=request.user,
                participation_data=request.data.get('data', {})
            )
            promotion.current_participants += 1
            promotion.save()
        
        logger.info(f"用户参与活动: {request.user.username}, 活动: {promotion.name}")
        
        return Response({
            'message': '参与成功',
            'participation': PromotionParticipationSerializer(participation, context={'request': request}).data
        }, status=status.HTTP_201_CREATED)


class PromotionParticipationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PromotionParticipation.objects.all()
    serializer_class = PromotionParticipationSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['promotion', 'status']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
    
    def get_permissions(self):
        return [IsAuthenticated()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_staff_user:
            queryset = queryset.filter(user=user)
        
        return queryset


class NotificationViewSet(viewsets.ModelViewSet):
    queryset = Notification.objects.all()
    serializer_class = NotificationSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['notification_type', 'status']
    search_fields = ['title', 'content']
    ordering_fields = ['scheduled_time', 'created_at']
    ordering = ['-created_at']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [IsAdmin()]
        return [IsAdmin()]
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def send(self, request, pk=None):
        notification = self.get_object()
        
        if notification.status not in ['draft', 'scheduled']:
            return Response({'error': '通知状态异常'}, status=status.HTTP_400_BAD_REQUEST)
        
        users = []
        if notification.is_broadcast:
            from django.contrib.auth import get_user_model
            User = get_user_model()
            users = User.objects.filter(is_active=True)
        else:
            users = notification.target_users.all()
        
        user_notifications = []
        for user in users:
            user_notifications.append(UserNotification(
                notification=notification,
                user=user
            ))
        
        UserNotification.objects.bulk_create(user_notifications)
        
        notification.status = 'sent'
        notification.sent_time = timezone.now()
        notification.sent_count = len(users)
        notification.save()
        
        logger.info(f"发送通知: {notification.title}, 接收用户数: {len(users)}")
        
        return Response({
            'message': '发送成功',
            'sent_count': len(users)
        })


class UserNotificationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = UserNotification.objects.all()
    serializer_class = UserNotificationSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['notification', 'is_read', 'is_clicked', 'is_deleted']
    ordering_fields = ['created_at', 'read_time']
    ordering = ['-created_at']
    
    def get_permissions(self):
        return [IsAuthenticated()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        queryset = queryset.filter(user=user, is_deleted=False)
        
        return queryset
    
    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        user_notification = self.get_object()
        
        if user_notification.user != request.user:
            return Response({'error': '无权操作'}, status=status.HTTP_403_FORBIDDEN)
        
        if not user_notification.is_read:
            user_notification.is_read = True
            user_notification.read_time = timezone.now()
            user_notification.save()
            
            notification = user_notification.notification
            notification.read_count += 1
            notification.save()
        
        return Response({
            'message': '已标记为已读',
            'notification': UserNotificationSerializer(user_notification, context={'request': request}).data
        })
    
    @action(detail=False, methods=['post'])
    def mark_all_read(self, request):
        unread = UserNotification.objects.filter(user=request.user, is_read=False)
        count = unread.update(is_read=True, read_time=timezone.now())
        
        return Response({
            'message': f'已标记{count}条通知为已读',
            'count': count
        })
    
    @action(detail=True, methods=['post'])
    def mark_deleted(self, request, pk=None):
        user_notification = self.get_object()
        
        if user_notification.user != request.user:
            return Response({'error': '无权操作'}, status=status.HTTP_403_FORBIDDEN)
        
        user_notification.is_deleted = True
        user_notification.deleted_time = timezone.now()
        user_notification.save()
        
        return Response({'message': '已删除'})
    
    @action(detail=False, methods=['get'])
    def unread_count(self, request):
        count = UserNotification.objects.filter(user=request.user, is_read=False, is_deleted=False).count()
        return Response({'unread_count': count})
