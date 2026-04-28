from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db import transaction
from decimal import Decimal
import logging

from .models import Payment, Refund, Transaction, UserBalance, PaymentCallbackLog
from .serializers import (
    PaymentSerializer, PaymentCreateSerializer, RefundSerializer, RefundCreateSerializer,
    TransactionSerializer, UserBalanceSerializer, RechargeSerializer, PaymentCallbackLogSerializer
)
from users.permissions import IsAdmin, IsCinemaManager, IsOwnerOrAdmin

logger = logging.getLogger(__name__)


class PaymentViewSet(viewsets.ModelViewSet):
    queryset = Payment.objects.all()
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'payment_method', 'payment_channel', 'is_refunded']
    search_fields = ['transaction_id', 'third_party_transaction_id', 'order__order_number']
    ordering_fields = ['created_at', 'paid_time', 'actual_amount']
    ordering = ['-created_at']
    
    def get_serializer_class(self):
        if self.action == 'create':
            return PaymentCreateSerializer
        return PaymentSerializer
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [IsAuthenticated()]
        elif self.action == 'create':
            return [IsAuthenticated()]
        elif self.action in ['callback', 'notify']:
            return [AllowAny()]
        return [IsAdmin()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_staff_user:
            queryset = queryset.filter(user=user)
        
        order_id = self.request.query_params.get('order')
        if order_id:
            queryset = queryset.filter(order_id=order_id)
        
        return queryset
    
    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        order = serializer.validated_data['order']
        payment_method = serializer.validated_data.get('payment_method')
        payment_channel = serializer.validated_data.get('payment_channel', 'web')
        use_balance = serializer.validated_data.get('use_balance', False)
        use_points = serializer.validated_data.get('use_points', False)
        points_amount = serializer.validated_data.get('points_amount', Decimal('0.00'))
        notes = serializer.validated_data.get('notes', '')
        
        user = request.user
        total_amount = order.actual_amount
        
        balance_amount = Decimal('0.00')
        if use_balance:
            try:
                user_balance = UserBalance.objects.get(user=user)
                balance_amount = min(user_balance.available_balance, total_amount)
            except UserBalance.DoesNotExist:
                pass
        
        points_used = Decimal('0.00')
        if use_points and points_amount > 0:
            from membership.models import MembershipCard
            try:
                membership = MembershipCard.objects.get(user=user)
                points_used = min(Decimal(membership.available_points), points_amount, total_amount - balance_amount)
            except MembershipCard.DoesNotExist:
                pass
        
        actual_pay_amount = total_amount - balance_amount - points_used
        
        payment = Payment.objects.create(
            order=order,
            user=user,
            payment_method=payment_method,
            payment_channel=payment_channel,
            total_amount=total_amount,
            discount_amount=order.discount_amount,
            actual_amount=total_amount,
            coupon_amount=order.coupon.discount_value if order.coupon else Decimal('0.00'),
            points_amount=points_used,
            balance_amount=balance_amount,
            status='pending',
            client_ip=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
            notes=notes
        )
        
        logger.info(f"支付创建成功: {payment.transaction_id}, 订单: {order.order_number}, 用户: {user.username}")
        
        return Response(
            PaymentSerializer(payment, context={'request': request}).data,
            status=status.HTTP_201_CREATED
        )
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def process_payment(self, request, pk=None):
        payment = self.get_object()
        
        if payment.status != 'pending':
            return Response(
                {'error': '支付状态异常'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        payment.status = 'processing'
        payment.save()
        
        payment.status = 'success'
        payment.paid_time = timezone.now()
        payment.actual_amount = payment.total_amount - payment.balance_amount - payment.points_amount
        payment.save()
        
        order = payment.order
        order.status = 'paid'
        order.paid_time = payment.paid_time
        order.payment_method = payment.payment_method
        order.save()
        
        from bookings.models import OrderActivity
        OrderActivity.objects.create(
            order=order,
            activity_type='payment_success',
            description=f'支付成功，金额：{payment.actual_amount}元',
            operator=request.user,
            operator_name=request.user.username
        )
        
        if payment.balance_amount > 0:
            try:
                from payments.models import UserBalance, Transaction
                user_balance = UserBalance.objects.get(user=payment.user)
                old_balance = user_balance.available_balance
                user_balance.available_balance -= payment.balance_amount
                user_balance.total_spent += payment.balance_amount
                user_balance.last_transaction_at = timezone.now()
                user_balance.save()
                
                Transaction.objects.create(
                    transaction_number='',
                    user=payment.user,
                    transaction_type='payment',
                    amount=payment.balance_amount,
                    balance_before=old_balance,
                    balance_after=user_balance.available_balance,
                    status='success',
                    related_order=order,
                    related_payment=payment,
                    description='购票支付-余额抵扣',
                    completed_at=timezone.now()
                )
            except UserBalance.DoesNotExist:
                pass
        
        logger.info(f"支付处理成功: {payment.transaction_id}, 订单: {order.order_number}")
        
        return Response({
            'message': '支付成功',
            'payment': PaymentSerializer(payment, context={'request': request}).data
        })
    
    @action(detail=False, methods=['post'])
    @transaction.atomic
    def callback(self, request):
        payment_method = request.data.get('payment_method')
        transaction_id = request.data.get('transaction_id')
        order_id = request.data.get('order_id')
        status = request.data.get('status')
        amount = request.data.get('amount')
        
        callback_log = PaymentCallbackLog.objects.create(
            payment_method=payment_method or 'unknown',
            transaction_id=transaction_id,
            order_id=order_id,
            callback_data=request.data,
            callback_headers=dict(request.headers),
            client_ip=request.META.get('REMOTE_ADDR'),
            is_processed=False
        )
        
        try:
            if transaction_id:
                payment = Payment.objects.get(transaction_id=transaction_id)
            elif order_id:
                payment = Payment.objects.filter(order__order_number=order_id, status='pending').first()
            else:
                callback_log.processing_result = '无法找到对应的支付记录'
                callback_log.save()
                return Response({'status': 'error', 'message': '无法找到对应的支付记录'}, status=400)
            
            if payment.status != 'pending':
                callback_log.processing_result = '支付状态已处理'
                callback_log.is_processed = True
                callback_log.processed_time = timezone.now()
                callback_log.save()
                return Response({'status': 'success', 'message': '支付状态已处理'})
            
            if status == 'success' or status == 'paid':
                payment.status = 'success'
                payment.paid_time = timezone.now()
                payment.third_party_transaction_id = transaction_id
                payment.save()
                
                order = payment.order
                order.status = 'paid'
                order.paid_time = payment.paid_time
                order.payment_method = payment.payment_method
                order.save()
                
                from bookings.models import OrderActivity
                OrderActivity.objects.create(
                    order=order,
                    activity_type='payment_success',
                    description=f'支付成功，金额：{payment.actual_amount}元',
                    operator=payment.user,
                    operator_name=payment.user.username
                )
                
                callback_log.processing_result = '支付处理成功'
                callback_log.is_processed = True
                callback_log.processed_time = timezone.now()
                callback_log.save()
                
                logger.info(f"支付回调处理成功: {payment.transaction_id}")
                
                return Response({'status': 'success', 'message': '支付处理成功'})
            else:
                payment.status = 'failed'
                payment.failure_reason = request.data.get('message', '支付失败')
                payment.save()
                
                callback_log.processing_result = f'支付失败: {payment.failure_reason}'
                callback_log.is_processed = True
                callback_log.processed_time = timezone.now()
                callback_log.save()
                
                return Response({'status': 'success', 'message': '支付失败已记录'})
        
        except Exception as e:
            callback_log.error_message = str(e)
            callback_log.save()
            logger.error(f"支付回调处理异常: {str(e)}")
            return Response({'status': 'error', 'message': str(e)}, status=500)
    
    @action(detail=False, methods=['get'])
    def my_payments(self, request):
        status_filter = request.query_params.get('status', 'all')
        queryset = self.get_queryset().filter(user=request.user)
        
        if status_filter != 'all':
            queryset = queryset.filter(status=status_filter)
        
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True, context={'request': request})
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(queryset, many=True, context={'request': request})
        return Response(serializer.data)


class RefundViewSet(viewsets.ModelViewSet):
    queryset = Refund.objects.all()
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'refund_reason']
    search_fields = ['refund_number', 'third_party_refund_id', 'order__order_number']
    ordering_fields = ['created_at', 'complete_time', 'refund_amount']
    ordering = ['-created_at']
    
    def get_serializer_class(self):
        if self.action == 'create':
            return RefundCreateSerializer
        return RefundSerializer
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [IsAuthenticated()]
        elif self.action == 'create':
            return [IsAuthenticated()]
        return [IsAdmin()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_staff_user:
            queryset = queryset.filter(user=user)
        
        order_id = self.request.query_params.get('order')
        if order_id:
            queryset = queryset.filter(order_id=order_id)
        
        return queryset
    
    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        order = serializer.validated_data['order']
        refund_amount = serializer.validated_data.get('refund_amount', order.actual_amount)
        refund_reason = serializer.validated_data.get('refund_reason', 'user_request')
        refund_description = serializer.validated_data.get('refund_description', '')
        
        refund = Refund.objects.create(
            payment=order.payments.filter(status='success').first(),
            order=order,
            user=request.user,
            refund_amount=refund_amount,
            refund_reason=refund_reason,
            refund_description=refund_description,
            status='pending'
        )
        
        order.status = 'refunding'
        order.save()
        
        from bookings.models import OrderActivity
        OrderActivity.objects.create(
            order=order,
            activity_type='refund_requested',
            description=f'申请退款，金额：{refund_amount}元，原因：{refund_description}',
            operator=request.user,
            operator_name=request.user.username
        )
        
        logger.info(f"退款申请创建成功: {refund.refund_number}, 订单: {order.order_number}")
        
        return Response(
            RefundSerializer(refund, context={'request': request}).data,
            status=status.HTTP_201_CREATED
        )
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def approve(self, request, pk=None):
        refund = self.get_object()
        
        if refund.status != 'pending':
            return Response(
                {'error': '退款状态异常'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        refund.status = 'processing'
        refund.process_time = timezone.now()
        refund.operator = request.user
        refund.save()
        
        refund.status = 'success'
        refund.complete_time = timezone.now()
        refund.save()
        
        order = refund.order
        order.status = 'refunded'
        order.refund_amount = refund.refund_amount
        order.refund_time = timezone.now()
        order.save()
        
        from bookings.models import OrderActivity
        OrderActivity.objects.create(
            order=order,
            activity_type='refunded',
            description=f'退款成功，金额：{refund.refund_amount}元',
            operator=request.user,
            operator_name=request.user.username
        )
        
        from cinemas.models import SeatLock
        SeatLock.objects.filter(order=order).update(
            is_released=True,
            release_time=timezone.now(),
            release_reason='订单退款'
        )
        
        logger.info(f"退款审批通过: {refund.refund_number}, 订单: {order.order_number}")
        
        return Response({
            'message': '退款审批通过',
            'refund': RefundSerializer(refund, context={'request': request}).data
        })
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reject(self, request, pk=None):
        refund = self.get_object()
        
        if refund.status != 'pending':
            return Response(
                {'error': '退款状态异常'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        refund.status = 'failed'
        refund.failure_reason = request.data.get('reason', '退款被拒绝')
        refund.operator = request.user
        refund.save()
        
        order = refund.order
        order.status = 'paid'
        order.save()
        
        from bookings.models import OrderActivity
        OrderActivity.objects.create(
            order=order,
            activity_type='cancelled',
            description=f'退款申请被拒绝，原因：{refund.failure_reason}',
            operator=request.user,
            operator_name=request.user.username
        )
        
        logger.info(f"退款被拒绝: {refund.refund_number}, 订单: {order.order_number}")
        
        return Response({
            'message': '退款申请被拒绝',
            'refund': RefundSerializer(refund, context={'request': request}).data
        })


class TransactionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Transaction.objects.all()
    serializer_class = TransactionSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['transaction_type', 'status']
    search_fields = ['transaction_number', 'description']
    ordering_fields = ['created_at', 'amount']
    ordering = ['-created_at']
    
    def get_permissions(self):
        return [IsAuthenticated()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_admin:
            queryset = queryset.filter(user=user)
        
        return queryset


class UserBalanceViewSet(viewsets.ModelViewSet):
    queryset = UserBalance.objects.all()
    serializer_class = UserBalanceSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['is_active']
    ordering_fields = ['created_at', 'total_balance']
    ordering = ['-created_at']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [IsAuthenticated()]
        elif self.action in ['recharge', 'my_balance']:
            return [IsAuthenticated()]
        return [IsAdmin()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_admin:
            queryset = queryset.filter(user=user)
        
        return queryset
    
    @action(detail=False, methods=['get'])
    def my_balance(self, request):
        user_balance, created = UserBalance.objects.get_or_create(user=request.user)
        serializer = self.get_serializer(user_balance)
        return Response(serializer.data)
    
    @action(detail=False, methods=['post'])
    @transaction.atomic
    def recharge(self, request):
        serializer = RechargeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        amount = serializer.validated_data['amount']
        payment_method = serializer.validated_data['payment_method']
        notes = serializer.validated_data.get('notes', '')
        
        user_balance, created = UserBalance.objects.get_or_create(user=request.user)
        
        old_balance = user_balance.available_balance
        user_balance.total_balance += amount
        user_balance.available_balance += amount
        user_balance.total_recharge += amount
        user_balance.last_transaction_at = timezone.now()
        user_balance.save()
        
        transaction = Transaction.objects.create(
            transaction_number='',
            user=request.user,
            transaction_type='recharge',
            amount=amount,
            balance_before=old_balance,
            balance_after=user_balance.available_balance,
            status='success',
            description=f'账户充值-{amount}元',
            notes=notes,
            completed_at=timezone.now()
        )
        
        logger.info(f"用户充值成功: {request.user.username}, 金额: {amount}元")
        
        return Response({
            'message': '充值成功',
            'balance': UserBalanceSerializer(user_balance, context={'request': request}).data,
            'transaction': TransactionSerializer(transaction, context={'request': request}).data
        })


class PaymentCallbackLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PaymentCallbackLog.objects.all()
    serializer_class = PaymentCallbackLogSerializer
    permission_classes = [IsAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['payment_method', 'is_processed']
    search_fields = ['transaction_id', 'order_id']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
