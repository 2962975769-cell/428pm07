import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.validators import MinValueValidator
from decimal import Decimal
import string
import random


def generate_transaction_id():
    timestamp = uuid.uuid4().hex[:8].upper()
    random_chars = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
    return f"TXN{timestamp}{random_chars}"


class Payment(models.Model):
    class PaymentStatus(models.TextChoices):
        PENDING = 'pending', _('待支付')
        PROCESSING = 'processing', _('处理中')
        SUCCESS = 'success', _('支付成功')
        FAILED = 'failed', _('支付失败')
        CANCELLED = 'cancelled', _('已取消')
        REFUNDED = 'refunded', _('已退款')
        PARTIAL_REFUNDED = 'partial_refunded', _('部分退款')
    
    class PaymentMethod(models.TextChoices):
        ALIPAY = 'alipay', _('支付宝')
        WECHAT = 'wechat', _('微信支付')
        UNIONPAY = 'unionpay', _('银联支付')
        BALANCE = 'balance', _('余额支付')
        CREDIT_CARD = 'credit_card', _('信用卡')
        DEBIT_CARD = 'debit_card', _('借记卡')
        COUPON = 'coupon', _('优惠券')
        POINTS = 'points', _('积分抵扣')
        COMBINED = 'combined', _('组合支付')
    
    class PaymentChannel(models.TextChoices):
        WEB = 'web', _('网页端')
        MOBILE_WEB = 'mobile_web', _('移动端网页')
        MINI_PROGRAM = 'mini_program', _('小程序')
        APP = 'app', _('APP')
        QR_CODE = 'qr_code', _('扫码支付')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transaction_id = models.CharField(_('交易单号'), max_length=32, unique=True, default=generate_transaction_id)
    order = models.ForeignKey('bookings.Order', on_delete=models.CASCADE, related_name='payments', verbose_name=_('订单'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='payments', verbose_name=_('用户'))
    
    payment_method = models.CharField(_('支付方式'), max_length=20, choices=PaymentMethod.choices)
    payment_channel = models.CharField(_('支付渠道'), max_length=20, choices=PaymentChannel.choices, default=PaymentChannel.WEB)
    status = models.CharField(_('支付状态'), max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.PENDING)
    
    total_amount = models.DecimalField(_('订单总金额'), max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    discount_amount = models.DecimalField(_('优惠金额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    actual_amount = models.DecimalField(_('实付金额'), max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    
    coupon_amount = models.DecimalField(_('优惠券抵扣'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    points_amount = models.DecimalField(_('积分抵扣'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    balance_amount = models.DecimalField(_('余额抵扣'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    third_party_transaction_id = models.CharField(_('第三方交易号'), max_length=100, null=True, blank=True)
    third_party_response = models.JSONField(_('第三方响应数据'), default=dict, blank=True)
    
    notify_time = models.DateTimeField(_('通知时间'), null=True, blank=True)
    paid_time = models.DateTimeField(_('支付完成时间'), null=True, blank=True)
    expire_time = models.DateTimeField(_('支付过期时间'), null=True, blank=True)
    
    is_refunded = models.BooleanField(_('是否已退款'), default=False)
    refund_amount = models.DecimalField(_('退款金额'), max_digits=12, decimal_places=2, null=True, blank=True)
    refund_time = models.DateTimeField(_('退款时间'), null=True, blank=True)
    refund_reason = models.TextField(_('退款原因'), null=True, blank=True)
    
    client_ip = models.GenericIPAddressField(_('客户端IP'), null=True, blank=True)
    user_agent = models.TextField(_('用户代理'), null=True, blank=True)
    device_info = models.JSONField(_('设备信息'), default=dict, blank=True)
    
    failure_reason = models.TextField(_('失败原因'), null=True, blank=True)
    error_code = models.CharField(_('错误码'), max_length=50, null=True, blank=True)
    
    notes = models.TextField(_('备注'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'payments'
        verbose_name = _('支付记录')
        verbose_name_plural = _('支付记录')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['transaction_id']),
            models.Index(fields=['order']),
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['status']),
            models.Index(fields=['third_party_transaction_id']),
        ]
    
    def __str__(self):
        return self.transaction_id


class Refund(models.Model):
    class RefundStatus(models.TextChoices):
        PENDING = 'pending', _('待处理')
        PROCESSING = 'processing', _('处理中')
        SUCCESS = 'success', _('退款成功')
        FAILED = 'failed', _('退款失败')
        CANCELLED = 'cancelled', _('已取消')
    
    class RefundReason(models.TextChoices):
        USER_REQUEST = 'user_request', _('用户申请')
        SCHEDULE_CHANGE = 'schedule_change', _('场次变更')
        SCHEDULE_CANCEL = 'schedule_cancel', _('场次取消')
        OVERBOOKED = 'overbooked', _('超售')
        OTHER = 'other', _('其他原因')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    refund_number = models.CharField(_('退款单号'), max_length=32, unique=True, default=generate_transaction_id)
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name='refunds', verbose_name=_('支付记录'))
    order = models.ForeignKey('bookings.Order', on_delete=models.CASCADE, related_name='refunds', verbose_name=_('订单'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='refunds', verbose_name=_('用户'))
    
    refund_amount = models.DecimalField(_('退款金额'), max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    refund_reason = models.CharField(_('退款原因'), max_length=30, choices=RefundReason.choices, default=RefundReason.USER_REQUEST)
    refund_description = models.TextField(_('退款说明'), null=True, blank=True)
    
    status = models.CharField(_('退款状态'), max_length=20, choices=RefundStatus.choices, default=RefundStatus.PENDING)
    third_party_refund_id = models.CharField(_('第三方退款单号'), max_length=100, null=True, blank=True)
    
    apply_time = models.DateTimeField(_('申请时间'), auto_now_add=True)
    process_time = models.DateTimeField(_('处理时间'), null=True, blank=True)
    complete_time = models.DateTimeField(_('完成时间'), null=True, blank=True)
    expire_time = models.DateTimeField(_('过期时间'), null=True, blank=True)
    
    operator = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='processed_refunds', verbose_name=_('处理人'))
    operator_notes = models.TextField(_('处理备注'), null=True, blank=True)
    
    failure_reason = models.TextField(_('失败原因'), null=True, blank=True)
    error_code = models.CharField(_('错误码'), max_length=50, null=True, blank=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'refunds'
        verbose_name = _('退款记录')
        verbose_name_plural = _('退款记录')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['refund_number']),
            models.Index(fields=['payment']),
            models.Index(fields=['order']),
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['status']),
        ]
    
    def __str__(self):
        return self.refund_number


class Transaction(models.Model):
    class TransactionType(models.TextChoices):
        RECHARGE = 'recharge', _('充值')
        PAYMENT = 'payment', _('支付')
        REFUND = 'refund', _('退款')
        WITHDRAW = 'withdraw', _('提现')
        TRANSFER_IN = 'transfer_in', _('转入')
        TRANSFER_OUT = 'transfer_out', _('转出')
        BONUS = 'bonus', _('奖励')
        DEDUCTION = 'deduction', _('扣款')
        ADJUSTMENT = 'adjustment', _('调账')
    
    class TransactionStatus(models.TextChoices):
        PENDING = 'pending', _('处理中')
        SUCCESS = 'success', _('成功')
        FAILED = 'failed', _('失败')
        CANCELLED = 'cancelled', _('已取消')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transaction_number = models.CharField(_('交易号'), max_length=32, unique=True, default=generate_transaction_id)
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='transactions', verbose_name=_('用户'))
    
    transaction_type = models.CharField(_('交易类型'), max_length=20, choices=TransactionType.choices)
    amount = models.DecimalField(_('交易金额'), max_digits=12, decimal_places=2)
    balance_before = models.DecimalField(_('交易前余额'), max_digits=12, decimal_places=2)
    balance_after = models.DecimalField(_('交易后余额'), max_digits=12, decimal_places=2)
    
    status = models.CharField(_('交易状态'), max_length=20, choices=TransactionStatus.choices, default=TransactionStatus.PENDING)
    
    related_order = models.ForeignKey('bookings.Order', on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name='balance_transactions', verbose_name=_('关联订单'))
    related_payment = models.ForeignKey(Payment, on_delete=models.SET_NULL, null=True, blank=True,
                                         related_name='balance_transactions', verbose_name=_('关联支付'))
    related_refund = models.ForeignKey(Refund, on_delete=models.SET_NULL, null=True, blank=True,
                                        related_name='balance_transactions', verbose_name=_('关联退款'))
    
    description = models.TextField(_('交易描述'), null=True, blank=True)
    notes = models.TextField(_('备注'), null=True, blank=True)
    
    operator = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='operator_transactions', verbose_name=_('操作人'))
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    completed_at = models.DateTimeField(_('完成时间'), null=True, blank=True)
    
    class Meta:
        db_table = 'transactions'
        verbose_name = _('交易记录')
        verbose_name_plural = _('交易记录')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['transaction_number']),
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['transaction_type']),
            models.Index(fields=['status']),
        ]
    
    def __str__(self):
        return self.transaction_number


class UserBalance(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField('users.User', on_delete=models.CASCADE, related_name='balance', verbose_name=_('用户'))
    
    total_balance = models.DecimalField(_('总余额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    available_balance = models.DecimalField(_('可用余额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    frozen_balance = models.DecimalField(_('冻结余额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    gift_balance = models.DecimalField(_('赠送余额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    total_recharge = models.DecimalField(_('累计充值'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_spent = models.DecimalField(_('累计消费'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_refund = models.DecimalField(_('累计退款'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    is_active = models.BooleanField(_('是否激活'), default=True)
    last_transaction_at = models.DateTimeField(_('最后交易时间'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'user_balances'
        verbose_name = _('用户余额')
        verbose_name_plural = _('用户余额')
    
    def __str__(self):
        return f"{self.user.username} - 余额: {self.available_balance}"


class PaymentCallbackLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment_method = models.CharField(_('支付方式'), max_length=20)
    transaction_id = models.CharField(_('交易号'), max_length=100, null=True, blank=True)
    order_id = models.CharField(_('订单号'), max_length=100, null=True, blank=True)
    
    callback_data = models.JSONField(_('回调数据'), default=dict)
    callback_headers = models.JSONField(_('回调头信息'), default=dict, blank=True)
    
    is_processed = models.BooleanField(_('是否已处理'), default=False)
    processed_time = models.DateTimeField(_('处理时间'), null=True, blank=True)
    processing_result = models.TextField(_('处理结果'), null=True, blank=True)
    error_message = models.TextField(_('错误信息'), null=True, blank=True)
    
    client_ip = models.GenericIPAddressField(_('客户端IP'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    
    class Meta:
        db_table = 'payment_callback_logs'
        verbose_name = _('支付回调日志')
        verbose_name_plural = _('支付回调日志')
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.payment_method} - {self.transaction_id or 'N/A'}"
