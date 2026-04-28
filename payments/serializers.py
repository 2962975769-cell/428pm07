from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Payment, Refund, Transaction, UserBalance, PaymentCallbackLog

User = get_user_model()


class PaymentSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source='order.order_number', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    payment_method_display = serializers.CharField(source='get_payment_method_display', read_only=True)
    payment_channel_display = serializers.CharField(source='get_payment_channel_display', read_only=True)
    
    class Meta:
        model = Payment
        fields = ['id', 'transaction_id', 'order', 'order_number', 'user',
                  'payment_method', 'payment_method_display', 'payment_channel', 'payment_channel_display',
                  'status', 'status_display', 'total_amount', 'discount_amount', 'actual_amount',
                  'coupon_amount', 'points_amount', 'balance_amount',
                  'third_party_transaction_id', 'notify_time', 'paid_time', 'expire_time',
                  'is_refunded', 'refund_amount', 'refund_time', 'refund_reason',
                  'client_ip', 'failure_reason', 'error_code', 'notes',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'transaction_id', 'status', 'status_display',
                            'third_party_transaction_id', 'notify_time', 'paid_time',
                            'is_refunded', 'refund_amount', 'refund_time', 'refund_reason',
                            'failure_reason', 'error_code', 'created_at', 'updated_at']


class PaymentCreateSerializer(serializers.ModelSerializer):
    order_id = serializers.UUIDField(write_only=True, required=True)
    use_balance = serializers.BooleanField(write_only=True, required=False, default=False)
    use_points = serializers.BooleanField(write_only=True, required=False, default=False)
    points_amount = serializers.DecimalField(write_only=True, required=False, max_digits=12, decimal_places=2)
    
    class Meta:
        model = Payment
        fields = ['order_id', 'payment_method', 'payment_channel', 'use_balance',
                  'use_points', 'points_amount', 'notes']
    
    def validate(self, attrs):
        from bookings.models import Order
        from django.utils import timezone
        
        order_id = attrs.get('order_id')
        
        try:
            order = Order.objects.get(id=order_id)
        except Order.DoesNotExist:
            raise serializers.ValidationError({'order_id': '订单不存在'})
        
        if order.status != 'pending':
            raise serializers.ValidationError({'order_id': '订单状态异常，无法支付'})
        
        if order.expire_time and order.expire_time < timezone.now():
            raise serializers.ValidationError({'order_id': '订单已过期'})
        
        user = self.context['request'].user
        if order.user != user and not user.is_staff_user:
            raise serializers.ValidationError({'order_id': '无权支付该订单'})
        
        attrs['order'] = order
        return attrs


class RefundSerializer(serializers.ModelSerializer):
    refund_number = serializers.CharField(read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    refund_reason_display = serializers.CharField(source='get_refund_reason_display', read_only=True)
    payment_transaction_id = serializers.CharField(source='payment.transaction_id', read_only=True)
    order_number = serializers.CharField(source='order.order_number', read_only=True)
    
    class Meta:
        model = Refund
        fields = ['id', 'refund_number', 'payment', 'payment_transaction_id', 'order', 'order_number', 'user',
                  'refund_amount', 'refund_reason', 'refund_reason_display', 'refund_description',
                  'status', 'status_display', 'third_party_refund_id',
                  'apply_time', 'process_time', 'complete_time', 'expire_time',
                  'operator', 'operator_notes', 'failure_reason', 'error_code',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'refund_number', 'status', 'status_display',
                            'third_party_refund_id', 'apply_time', 'process_time', 'complete_time',
                            'operator', 'created_at', 'updated_at']


class RefundCreateSerializer(serializers.ModelSerializer):
    order_id = serializers.UUIDField(write_only=True, required=True)
    
    class Meta:
        model = Refund
        fields = ['order_id', 'refund_amount', 'refund_reason', 'refund_description']
    
    def validate(self, attrs):
        from bookings.models import Order
        from django.utils import timezone
        from datetime import timedelta
        
        order_id = attrs.get('order_id')
        
        try:
            order = Order.objects.get(id=order_id)
        except Order.DoesNotExist:
            raise serializers.ValidationError({'order_id': '订单不存在'})
        
        if order.status not in ['paid', 'confirmed']:
            raise serializers.ValidationError({'order_id': '订单状态异常，无法退款'})
        
        if order.showtime.start_time - timezone.now() < timedelta(hours=2):
            raise serializers.ValidationError({'order_id': '开场前2小时内无法申请退款'})
        
        refund_amount = attrs.get('refund_amount')
        if refund_amount > order.actual_amount:
            raise serializers.ValidationError({'refund_amount': '退款金额不能超过实付金额'})
        
        user = self.context['request'].user
        if order.user != user and not user.is_staff_user:
            raise serializers.ValidationError({'order_id': '无权申请退款'})
        
        attrs['order'] = order
        return attrs


class TransactionSerializer(serializers.ModelSerializer):
    transaction_number = serializers.CharField(read_only=True)
    transaction_type_display = serializers.CharField(source='get_transaction_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = Transaction
        fields = ['id', 'transaction_number', 'user', 'transaction_type', 'transaction_type_display',
                  'amount', 'balance_before', 'balance_after', 'status', 'status_display',
                  'related_order', 'related_payment', 'related_refund',
                  'description', 'notes', 'operator', 'created_at', 'completed_at']
        read_only_fields = ['id', 'transaction_number', 'status', 'status_display',
                            'balance_before', 'balance_after', 'operator',
                            'created_at', 'completed_at']


class UserBalanceSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    
    class Meta:
        model = UserBalance
        fields = ['id', 'user', 'username', 'total_balance', 'available_balance', 'frozen_balance',
                  'gift_balance', 'total_recharge', 'total_spent', 'total_refund',
                  'is_active', 'last_transaction_at', 'created_at', 'updated_at']
        read_only_fields = ['id', 'user', 'username', 'total_balance', 'available_balance', 'frozen_balance',
                            'gift_balance', 'total_recharge', 'total_spent', 'total_refund',
                            'is_active', 'last_transaction_at', 'created_at', 'updated_at']


class RechargeSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('0.01'))
    payment_method = serializers.ChoiceField(choices=['alipay', 'wechat', 'unionpay'])
    notes = serializers.CharField(max_length=255, required=False, allow_blank=True)


class PaymentCallbackLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentCallbackLog
        fields = ['id', 'payment_method', 'transaction_id', 'order_id',
                  'callback_data', 'is_processed', 'processed_time',
                  'processing_result', 'error_message', 'client_ip', 'created_at']
        read_only_fields = fields
