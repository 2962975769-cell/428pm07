import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.validators import MinValueValidator, MaxValueValidator
from decimal import Decimal
import string
import random


def generate_order_number():
    timestamp = uuid.uuid4().hex[:6].upper()
    random_chars = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"ORD{timestamp}{random_chars}"


def generate_ticket_number():
    timestamp = uuid.uuid4().hex[:4].upper()
    random_chars = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
    return f"TKT{timestamp}{random_chars}"


class Order(models.Model):
    class OrderStatus(models.TextChoices):
        PENDING = 'pending', _('待支付')
        PAID = 'paid', _('已支付')
        CONFIRMED = 'confirmed', _('已确认')
        CANCELLED = 'cancelled', _('已取消')
        REFUNDING = 'refunding', _('退款中')
        REFUNDED = 'refunded', _('已退款')
        EXPIRED = 'expired', _('已过期')
    
    class PaymentMethod(models.TextChoices):
        ALIPAY = 'alipay', _('支付宝')
        WECHAT = 'wechat', _('微信支付')
        UNIONPAY = 'unionpay', _('银联')
        BALANCE = 'balance', _('余额支付')
        CREDIT_CARD = 'credit_card', _('信用卡')
        COUPON = 'coupon', _('优惠券')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_number = models.CharField(_('订单号'), max_length=20, unique=True, default=generate_order_number)
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='orders', verbose_name=_('用户'))
    showtime = models.ForeignKey('cinemas.Showtime', on_delete=models.PROTECT, related_name='orders', verbose_name=_('场次'))
    contact_name = models.CharField(_('联系人姓名'), max_length=100)
    contact_phone = models.CharField(_('联系电话'), max_length=20)
    
    ticket_count = models.IntegerField(_('购票数量'), validators=[MinValueValidator(1), MaxValueValidator(10)])
    total_amount = models.DecimalField(_('订单总金额'), max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    discount_amount = models.DecimalField(_('优惠金额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    actual_amount = models.DecimalField(_('实付金额'), max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    
    payment_method = models.CharField(_('支付方式'), max_length=20, choices=PaymentMethod.choices, null=True, blank=True)
    status = models.CharField(_('订单状态'), max_length=20, choices=OrderStatus.choices, default=OrderStatus.PENDING)
    
    expire_time = models.DateTimeField(_('过期时间'), null=True, blank=True)
    paid_time = models.DateTimeField(_('支付时间'), null=True, blank=True)
    confirmed_time = models.DateTimeField(_('确认时间'), null=True, blank=True)
    cancelled_time = models.DateTimeField(_('取消时间'), null=True, blank=True)
    
    cancel_reason = models.TextField(_('取消原因'), null=True, blank=True)
    refund_amount = models.DecimalField(_('退款金额'), max_digits=12, decimal_places=2, null=True, blank=True)
    refund_time = models.DateTimeField(_('退款时间'), null=True, blank=True)
    
    coupon = models.ForeignKey('marketing.Coupon', on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='orders', verbose_name=_('使用的优惠券'))
    membership_discount = models.DecimalField(_('会员折扣'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    notes = models.TextField(_('备注'), null=True, blank=True)
    is_checked_in = models.BooleanField(_('是否已检票'), default=False)
    check_in_time = models.DateTimeField(_('检票时间'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'orders'
        verbose_name = _('订单')
        verbose_name_plural = _('订单')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['order_number']),
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['status']),
            models.Index(fields=['showtime']),
        ]
    
    def __str__(self):
        return self.order_number


class OrderSeat(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='order_seats', verbose_name=_('订单'))
    seat = models.ForeignKey('cinemas.Seat', on_delete=models.PROTECT, related_name='order_seats', verbose_name=_('座位'))
    ticket_number = models.CharField(_('票号'), max_length=16, unique=True, default=generate_ticket_number)
    seat_type = models.CharField(_('座位类型'), max_length=20)
    original_price = models.DecimalField(_('原价'), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    discount_price = models.DecimalField(_('折扣价'), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    actual_price = models.DecimalField(_('实付价'), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    is_checked_in = models.BooleanField(_('是否已检票'), default=False)
    check_in_time = models.DateTimeField(_('检票时间'), null=True, blank=True)
    
    class Meta:
        db_table = 'order_seats'
        verbose_name = _('订单座位')
        verbose_name_plural = _('订单座位')
        ordering = ['seat__row', 'seat__col']
        unique_together = ['order', 'seat']
    
    def __str__(self):
        return f"{self.order.order_number} - {self.seat.seat_number}"


class OrderActivity(models.Model):
    class ActivityType(models.TextChoices):
        CREATED = 'created', _('订单创建')
        PAYMENT_INITIATED = 'payment_initiated', _('支付发起')
        PAYMENT_FAILED = 'payment_failed', _('支付失败')
        PAYMENT_SUCCESS = 'payment_success', _('支付成功')
        CONFIRMED = 'confirmed', _('订单确认')
        CHECKIN = 'checkin', _('检票入场')
        CANCEL_REQUESTED = 'cancel_requested', _('申请取消')
        CANCELLED = 'cancelled', _('订单取消')
        REFUND_REQUESTED = 'refund_requested', _('申请退款')
        REFUNDING = 'refunding', _('退款处理中')
        REFUNDED = 'refunded', _('退款完成')
        EXPIRED = 'expired', _('订单过期')
        MODIFIED = 'modified', _('订单修改')
        REMINDER = 'reminder', _('提醒通知')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='activities', verbose_name=_('订单'))
    activity_type = models.CharField(_('活动类型'), max_length=30, choices=ActivityType.choices)
    description = models.TextField(_('活动描述'), null=True, blank=True)
    operator = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='order_activities', verbose_name=_('操作人'))
    operator_name = models.CharField(_('操作人名称'), max_length=100, null=True, blank=True)
    extra_data = models.JSONField(_('额外数据'), default=dict, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    
    class Meta:
        db_table = 'order_activities'
        verbose_name = _('订单活动记录')
        verbose_name_plural = _('订单活动记录')
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.order.order_number} - {self.get_activity_type_display()}"


class CheckInRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_seat = models.OneToOneField(OrderSeat, on_delete=models.CASCADE, related_name='checkin_record', verbose_name=_('订单座位'))
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='checkin_records', verbose_name=_('订单'))
    user = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                             related_name='checkin_records', verbose_name=_('用户'))
    showtime = models.ForeignKey('cinemas.Showtime', on_delete=models.PROTECT, related_name='checkin_records', verbose_name=_('场次'))
    seat = models.ForeignKey('cinemas.Seat', on_delete=models.PROTECT, related_name='checkin_records', verbose_name=_('座位'))
    ticket_number = models.CharField(_('票号'), max_length=16)
    check_in_time = models.DateTimeField(_('检票时间'), auto_now_add=True)
    check_in_method = models.CharField(_('检票方式'), max_length=20, choices=[
        ('qr_code', _('二维码扫描')),
        ('manual', _('人工检票')),
        ('face_recognition', _('人脸识别')),
    ], default='qr_code')
    device_id = models.CharField(_('检票设备ID'), max_length=100, null=True, blank=True)
    operator = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='checkin_operations', verbose_name=_('检票员'))
    notes = models.TextField(_('备注'), null=True, blank=True)
    
    class Meta:
        db_table = 'checkin_records'
        verbose_name = _('检票记录')
        verbose_name_plural = _('检票记录')
        ordering = ['-check_in_time']
        indexes = [
            models.Index(fields=['ticket_number']),
            models.Index(fields=['showtime', '-check_in_time']),
        ]
    
    def __str__(self):
        return f"{self.ticket_number} - {self.check_in_time}"
