import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.validators import MinValueValidator, MaxValueValidator
from decimal import Decimal
import string
import random
from datetime import datetime, timedelta


def generate_coupon_code():
    prefix = 'CP'
    chars = string.ascii_uppercase + string.digits
    random_part = ''.join(random.choices(chars, k=10))
    return f"{prefix}{random_part}"


def generate_promo_code():
    prefix = 'PM'
    chars = string.ascii_uppercase + string.digits
    random_part = ''.join(random.choices(chars, k=8))
    return f"{prefix}{random_part}"


class Coupon(models.Model):
    class CouponType(models.TextChoices):
        FIXED = 'fixed', _('固定金额减免')
        PERCENTAGE = 'percentage', _('百分比折扣')
        BUY_X_GET_Y = 'buy_x_get_y', _('买X赠Y')
        FREE_TICKET = 'free_ticket', _('免费观影券')
        POPCORN = 'popcorn', _('爆米花券')
        DRINK = 'drink', _('饮料券')
        COMBO = 'combo', _('套餐券')
    
    class CouponStatus(models.TextChoices):
        DRAFT = 'draft', _('草稿')
        ACTIVE = 'active', _('已发布')
        PAUSED = 'paused', _('已暂停')
        EXPIRED = 'expired', _('已过期')
        DELETED = 'deleted', _('已删除')
    
    class UsageLimitType(models.TextChoices):
        UNLIMITED = 'unlimited', _('不限次数')
        ONCE_PER_USER = 'once_per_user', _('每人一次')
        MULTIPLE_PER_USER = 'multiple_per_user', _('每人多次')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_('优惠券名称'), max_length=100)
    code = models.CharField(_('优惠券码'), max_length=20, unique=True, default=generate_coupon_code)
    coupon_type = models.CharField(_('优惠券类型'), max_length=20, choices=CouponType.choices, default=CouponType.FIXED)
    description = models.TextField(_('优惠券描述'), null=True, blank=True)
    
    discount_value = models.DecimalField(_('折扣值'), max_digits=10, decimal_places=2, default=Decimal('0.00'),
                                          validators=[MinValueValidator(0.00)])
    discount_percentage = models.DecimalField(_('折扣百分比'), max_digits=5, decimal_places=2, null=True, blank=True,
                                                validators=[MinValueValidator(0.00), MaxValueValidator(100.00)])
    max_discount_amount = models.DecimalField(_('最大折扣金额'), max_digits=10, decimal_places=2, null=True, blank=True,
                                                validators=[MinValueValidator(0.00)])
    
    min_order_amount = models.DecimalField(_('最低订单金额'), max_digits=10, decimal_places=2, default=Decimal('0.00'),
                                             validators=[MinValueValidator(0.00)])
    min_tickets_count = models.IntegerField(_('最低购票数量'), default=0, validators=[MinValueValidator(0)])
    
    applicable_cinemas = models.ManyToManyField('cinemas.Cinema', related_name='coupons', verbose_name=_('适用影院'), blank=True)
    applicable_movies = models.ManyToManyField('movies.Movie', related_name='coupons', verbose_name=_('适用电影'), blank=True)
    applicable_showtimes = models.ManyToManyField('cinemas.Showtime', related_name='coupons', verbose_name=_('适用场次'), blank=True)
    
    applicable_member_levels = models.ManyToManyField('membership.MembershipLevel', related_name='coupons',
                                                        verbose_name=_('适用会员等级'), blank=True)
    
    start_time = models.DateTimeField(_('开始时间'))
    end_time = models.DateTimeField(_('结束时间'))
    
    total_quantity = models.IntegerField(_('总发行量'), default=0, validators=[MinValueValidator(0)])
    used_quantity = models.IntegerField(_('已使用数量'), default=0, validators=[MinValueValidator(0)])
    quantity_per_user = models.IntegerField(_('每人限领数量'), default=1, validators=[MinValueValidator(1)])
    
    usage_limit_type = models.CharField(_('使用限制类型'), max_length=20, choices=UsageLimitType.choices,
                                         default=UsageLimitType.ONCE_PER_USER)
    max_usage_per_user = models.IntegerField(_('每人最大使用次数'), default=1, validators=[MinValueValidator(1)])
    
    is_stackable = models.BooleanField(_('是否可叠加使用'), default=False)
    is_new_user_only = models.BooleanField(_('新用户专享'), default=False)
    is_member_only = models.BooleanField(_('会员专享'), default=False)
    
    status = models.CharField(_('状态'), max_length=20, choices=CouponStatus.choices, default=CouponStatus.DRAFT)
    
    image = models.ImageField(_('优惠券图片'), upload_to='coupons/images/', null=True, blank=True)
    terms = models.TextField(_('使用条款'), null=True, blank=True)
    
    created_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='created_coupons', verbose_name=_('创建人'))
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'coupons'
        verbose_name = _('优惠券')
        verbose_name_plural = _('优惠券')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['code']),
            models.Index(fields=['status']),
            models.Index(fields=['start_time', 'end_time']),
        ]
    
    def __str__(self):
        return f"{self.name} ({self.code})"
    
    @property
    def is_available(self):
        now = datetime.now()
        return (self.status == 'active' and
                self.start_time <= now <= self.end_time and
                (self.total_quantity == 0 or self.used_quantity < self.total_quantity))


class CouponIssuance(models.Model):
    class IssuanceStatus(models.TextChoices):
        ISSUED = 'issued', _('已发放')
        USED = 'used', _('已使用')
        EXPIRED = 'expired', _('已过期')
        CANCELLED = 'cancelled', _('已取消')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    coupon = models.ForeignKey(Coupon, on_delete=models.CASCADE, related_name='issuances', verbose_name=_('优惠券'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='coupons', verbose_name=_('用户'))
    
    unique_code = models.CharField(_('唯一券码'), max_length=32, unique=True, null=True, blank=True)
    status = models.CharField(_('状态'), max_length=20, choices=IssuanceStatus.choices, default=IssuanceStatus.ISSUED)
    
    issued_at = models.DateTimeField(_('发放时间'), auto_now_add=True)
    used_at = models.DateTimeField(_('使用时间'), null=True, blank=True)
    expire_at = models.DateTimeField(_('过期时间'), null=True, blank=True)
    
    used_order = models.ForeignKey('bookings.Order', on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='used_coupons', verbose_name=_('使用订单'))
    discount_amount = models.DecimalField(_('实际减免金额'), max_digits=10, decimal_places=2, null=True, blank=True)
    
    issued_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='issued_coupons', verbose_name=_('发放人'))
    notes = models.TextField(_('备注'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'coupon_issuances'
        verbose_name = _('优惠券发放记录')
        verbose_name_plural = _('优惠券发放记录')
        ordering = ['-issued_at']
        indexes = [
            models.Index(fields=['user', '-issued_at']),
            models.Index(fields=['coupon']),
            models.Index(fields=['status']),
            models.Index(fields=['unique_code']),
        ]
    
    def __str__(self):
        return f"{self.user.username} - {self.coupon.name}"


class Promotion(models.Model):
    class PromotionType(models.TextChoices):
        DISCOUNT = 'discount', _('限时折扣')
        FLASH_SALE = 'flash_sale', _('秒杀活动')
        GROUP_BUY = 'group_buy', _('团购活动')
        LUCKY_DRAW = 'lucky_draw', _('抽奖活动')
        SIGN_IN = 'sign_in', _('签到活动')
        SHARE = 'share', _('分享活动')
        REFERRAL = 'referral', _('邀请活动')
        BIRTHDAY = 'birthday', _('生日活动')
        NEW_YEAR = 'new_year', _('新年活动')
        HOLIDAY = 'holiday', _('节日活动')
    
    class PromotionStatus(models.TextChoices):
        DRAFT = 'draft', _('草稿')
        SCHEDULED = 'scheduled', _('待开始')
        ACTIVE = 'active', _('进行中')
        PAUSED = 'paused', _('已暂停')
        ENDED = 'ended', _('已结束')
        CANCELLED = 'cancelled', _('已取消')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_('活动名称'), max_length=200)
    promotion_type = models.CharField(_('活动类型'), max_length=20, choices=PromotionType.choices)
    description = models.TextField(_('活动描述'), null=True, blank=True)
    
    banner = models.ImageField(_('活动banner'), upload_to='promotions/banners/', null=True, blank=True)
    cover_image = models.ImageField(_('活动封面'), upload_to='promotions/covers/', null=True, blank=True)
    
    promo_code = models.CharField(_('活动码'), max_length=20, unique=True, null=True, blank=True, default=generate_promo_code)
    
    discount_percentage = models.DecimalField(_('折扣百分比'), max_digits=5, decimal_places=2, null=True, blank=True,
                                                validators=[MinValueValidator(0.00), MaxValueValidator(100.00)])
    discount_amount = models.DecimalField(_('固定减免金额'), max_digits=10, decimal_places=2, null=True, blank=True)
    max_discount = models.DecimalField(_('最大减免金额'), max_digits=10, decimal_places=2, null=True, blank=True)
    
    min_order_amount = models.DecimalField(_('最低消费金额'), max_digits=10, decimal_places=2, default=Decimal('0.00'))
    min_tickets = models.IntegerField(_('最低购票数量'), default=0)
    
    applicable_cinemas = models.ManyToManyField('cinemas.Cinema', related_name='promotions', verbose_name=_('适用影院'), blank=True)
    applicable_movies = models.ManyToManyField('movies.Movie', related_name='promotions', verbose_name=_('适用电影'), blank=True)
    applicable_member_levels = models.ManyToManyField('membership.MembershipLevel', related_name='promotions',
                                                        verbose_name=_('适用会员等级'), blank=True)
    
    start_time = models.DateTimeField(_('开始时间'))
    end_time = models.DateTimeField(_('结束时间'))
    
    max_participants = models.IntegerField(_('最大参与人数'), default=0)
    current_participants = models.IntegerField(_('当前参与人数'), default=0)
    max_usage_per_user = models.IntegerField(_('每人最大参与次数'), default=1)
    
    status = models.CharField(_('状态'), max_length=20, choices=PromotionStatus.choices, default=PromotionStatus.DRAFT)
    
    is_new_user_only = models.BooleanField(_('新用户专享'), default=False)
    is_member_only = models.BooleanField(_('会员专享'), default=False)
    is_auto_apply = models.BooleanField(_('自动应用'), default=False)
    
    terms = models.TextField(_('活动条款'), null=True, blank=True)
    rules = models.JSONField(_('活动规则配置'), default=dict, blank=True)
    
    sort_order = models.IntegerField(_('排序'), default=0)
    is_featured = models.BooleanField(_('是否推荐'), default=False)
    is_popup = models.BooleanField(_('是否弹窗显示'), default=False)
    
    created_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='created_promotions', verbose_name=_('创建人'))
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'promotions'
        verbose_name = _('营销活动')
        verbose_name_plural = _('营销活动')
        ordering = ['sort_order', '-created_at']
        indexes = [
            models.Index(fields=['promotion_type']),
            models.Index(fields=['status']),
            models.Index(fields=['start_time', 'end_time']),
            models.Index(fields=['is_featured']),
        ]
    
    def __str__(self):
        return self.name


class PromotionParticipation(models.Model):
    class ParticipationStatus(models.TextChoices):
        PARTICIPATED = 'participated', _('已参与')
        PENDING = 'pending', _('待确认')
        REWARDED = 'rewarded', _('已领奖')
        CANCELLED = 'cancelled', _('已取消')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    promotion = models.ForeignKey(Promotion, on_delete=models.CASCADE, related_name='participations', verbose_name=_('活动'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='promotions_participated', verbose_name=_('用户'))
    
    status = models.CharField(_('参与状态'), max_length=20, choices=ParticipationStatus.choices, default=ParticipationStatus.PARTICIPATED)
    
    participation_count = models.IntegerField(_('参与次数'), default=1)
    participation_data = models.JSONField(_('参与数据'), default=dict, blank=True)
    
    reward_given = models.BooleanField(_('是否已发奖'), default=False)
    reward_type = models.CharField(_('奖励类型'), max_length=50, null=True, blank=True)
    reward_value = models.CharField(_('奖励内容'), max_length=255, null=True, blank=True)
    reward_issued_at = models.DateTimeField(_('发奖时间'), null=True, blank=True)
    
    related_order = models.ForeignKey('bookings.Order', on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name='promotions_used', verbose_name=_('关联订单'))
    discount_amount = models.DecimalField(_('减免金额'), max_digits=10, decimal_places=2, null=True, blank=True)
    
    notes = models.TextField(_('备注'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('参与时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'promotion_participations'
        verbose_name = _('活动参与记录')
        verbose_name_plural = _('活动参与记录')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['promotion']),
            models.Index(fields=['status']),
        ]
        unique_together = ['promotion', 'user']
    
    def __str__(self):
        return f"{self.user.username} - {self.promotion.name}"


class Notification(models.Model):
    class NotificationType(models.TextChoices):
        SYSTEM = 'system', _('系统通知')
        ORDER = 'order', _('订单通知')
        PAYMENT = 'payment', _('支付通知')
        PROMOTION = 'promotion', _('活动通知')
        MEMBERSHIP = 'membership', _('会员通知')
        MOVIE = 'movie', _('电影通知')
        REMINDER = 'reminder', _('提醒通知')
    
    class NotificationStatus(models.TextChoices):
        DRAFT = 'draft', _('草稿')
        SCHEDULED = 'scheduled', _('待发送')
        SENT = 'sent', _('已发送')
        READ = 'read', _('已阅读')
        FAILED = 'failed', _('发送失败')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(_('通知标题'), max_length=200)
    content = models.TextField(_('通知内容'))
    notification_type = models.CharField(_('通知类型'), max_length=20, choices=NotificationType.choices, default=NotificationType.SYSTEM)
    
    target_users = models.ManyToManyField('users.User', related_name='notifications', verbose_name=_('目标用户'), blank=True)
    target_member_levels = models.ManyToManyField('membership.MembershipLevel', related_name='notifications',
                                                    verbose_name=_('目标会员等级'), blank=True)
    
    is_broadcast = models.BooleanField(_('是否广播'), default=False)
    is_popup = models.BooleanField(_('是否弹窗'), default=False)
    is_sms = models.BooleanField(_('是否发送短信'), default=False)
    is_push = models.BooleanField(_('是否推送'), default=False)
    is_email = models.BooleanField(_('是否发送邮件'), default=False)
    
    status = models.CharField(_('状态'), max_length=20, choices=NotificationStatus.choices, default=NotificationStatus.DRAFT)
    
    scheduled_time = models.DateTimeField(_('预定发送时间'), null=True, blank=True)
    sent_time = models.DateTimeField(_('发送时间'), null=True, blank=True)
    
    related_order = models.ForeignKey('bookings.Order', on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name='notifications', verbose_name=_('关联订单'))
    related_promotion = models.ForeignKey(Promotion, on_delete=models.SET_NULL, null=True, blank=True,
                                            related_name='notifications', verbose_name=_('关联活动'))
    related_coupon = models.ForeignKey(Coupon, on_delete=models.SET_NULL, null=True, blank=True,
                                         related_name='notifications', verbose_name=_('关联优惠券'))
    
    action_url = models.URLField(_('跳转链接'), null=True, blank=True)
    action_text = models.CharField(_('操作按钮文字'), max_length=50, null=True, blank=True)
    
    image = models.ImageField(_('通知图片'), upload_to='notifications/images/', null=True, blank=True)
    
    sent_count = models.IntegerField(_('发送数量'), default=0)
    read_count = models.IntegerField(_('阅读数量'), default=0)
    click_count = models.IntegerField(_('点击数量'), default=0)
    
    created_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='created_notifications', verbose_name=_('创建人'))
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'notifications'
        verbose_name = _('通知')
        verbose_name_plural = _('通知')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['notification_type']),
            models.Index(fields=['status']),
            models.Index(fields=['-created_at']),
        ]
    
    def __str__(self):
        return self.title


class UserNotification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name='user_notifications', verbose_name=_('通知'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='user_notifications', verbose_name=_('用户'))
    
    is_read = models.BooleanField(_('是否已读'), default=False)
    read_time = models.DateTimeField(_('阅读时间'), null=True, blank=True)
    
    is_clicked = models.BooleanField(_('是否已点击'), default=False)
    click_time = models.DateTimeField(_('点击时间'), null=True, blank=True)
    
    is_deleted = models.BooleanField(_('是否删除'), default=False)
    deleted_time = models.DateTimeField(_('删除时间'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'user_notifications'
        verbose_name = _('用户通知记录')
        verbose_name_plural = _('用户通知记录')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['is_read']),
            models.Index(fields=['is_deleted']),
        ]
        unique_together = ['notification', 'user']
    
    def __str__(self):
        return f"{self.user.username} - {self.notification.title}"
