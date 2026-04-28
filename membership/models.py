import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.validators import MinValueValidator, MaxValueValidator
from decimal import Decimal
import string
import random
from datetime import datetime, timedelta


def generate_member_card_number():
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    random_chars = ''.join(random.choices(string.digits, k=6))
    return f"MC{timestamp}{random_chars}"


def generate_points_transaction_id():
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    random_chars = ''.join(random.choices(string.digits, k=4))
    return f"PT{timestamp}{random_chars}"


class MembershipLevel(models.Model):
    class LevelType(models.TextChoices):
        REGULAR = 'regular', _('普通会员')
        BRONZE = 'bronze', _('青铜会员')
        SILVER = 'silver', _('白银会员')
        GOLD = 'gold', _('黄金会员')
        PLATINUM = 'platinum', _('铂金会员')
        DIAMOND = 'diamond', _('钻石会员')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_('会员等级名称'), max_length=50, unique=True)
    level_type = models.CharField(_('等级类型'), max_length=20, choices=LevelType.choices, unique=True)
    description = models.TextField(_('等级描述'), null=True, blank=True)
    icon = models.ImageField(_('等级图标'), upload_to='membership/icons/', null=True, blank=True)
    color = models.CharField(_('等级颜色'), max_length=20, default='#000000')
    
    min_experience = models.IntegerField(_('最低经验值'), default=0, validators=[MinValueValidator(0)])
    max_experience = models.IntegerField(_('最高经验值'), null=True, blank=True, validators=[MinValueValidator(0)])
    
    discount_percentage = models.DecimalField(_('折扣百分比'), max_digits=5, decimal_places=2, default=Decimal('0.00'),
                                               validators=[MinValueValidator(0.00), MaxValueValidator(100.00)])
    points_multiplier = models.DecimalField(_('积分倍率'), max_digits=5, decimal_places=2, default=Decimal('1.00'),
                                             validators=[MinValueValidator(0.10), MaxValueValidator(10.00)])
    
    free_tickets_per_month = models.IntegerField(_('每月免费观影次数'), default=0, validators=[MinValueValidator(0)])
    free_popcorn_per_month = models.IntegerField(_('每月免费爆米花次数'), default=0, validators=[MinValueValidator(0)])
    exclusive_advance_booking_days = models.IntegerField(_('专属提前购票天数'), default=0, validators=[MinValueValidator(0)])
    
    priority_booking = models.BooleanField(_('优先购票'), default=False)
    priority_checkin = models.BooleanField(_('优先检票'), default=False)
    special_offers = models.BooleanField(_('专属优惠'), default=False)
    birthday_benefits = models.BooleanField(_('生日福利'), default=False)
    
    requirements = models.JSONField(_('升级要求'), default=dict, blank=True)
    benefits = models.JSONField(_('会员权益'), default=list, blank=True)
    
    is_active = models.BooleanField(_('是否启用'), default=True)
    sort_order = models.IntegerField(_('排序'), default=0)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'membership_levels'
        verbose_name = _('会员等级')
        verbose_name_plural = _('会员等级')
        ordering = ['sort_order', 'min_experience']
    
    def __str__(self):
        return self.name


class MembershipCard(models.Model):
    class CardStatus(models.TextChoices):
        ACTIVE = 'active', _('正常')
        SUSPENDED = 'suspended', _('已冻结')
        EXPIRED = 'expired', _('已过期')
        CANCELLED = 'cancelled', _('已注销')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    card_number = models.CharField(_('会员卡号'), max_length=30, unique=True, default=generate_member_card_number)
    user = models.OneToOneField('users.User', on_delete=models.CASCADE, related_name='membership_card', verbose_name=_('用户'))
    level = models.ForeignKey(MembershipLevel, on_delete=models.PROTECT, related_name='cards', verbose_name=_('会员等级'))
    
    total_experience = models.IntegerField(_('总经验值'), default=0, validators=[MinValueValidator(0)])
    current_experience = models.IntegerField(_('当前等级经验值'), default=0, validators=[MinValueValidator(0)])
    experience_to_next_level = models.IntegerField(_('升级所需经验值'), default=0, validators=[MinValueValidator(0)])
    
    total_points = models.IntegerField(_('累计积分'), default=0, validators=[MinValueValidator(0)])
    available_points = models.IntegerField(_('可用积分'), default=0, validators=[MinValueValidator(0)])
    frozen_points = models.IntegerField(_('冻结积分'), default=0, validators=[MinValueValidator(0)])
    expired_points = models.IntegerField(_('已过期积分'), default=0, validators=[MinValueValidator(0)])
    
    join_date = models.DateTimeField(_('入会时间'), auto_now_add=True)
    expiry_date = models.DateTimeField(_('到期时间'), null=True, blank=True)
    last_renewal_date = models.DateTimeField(_('最后续费时间'), null=True, blank=True)
    
    status = models.CharField(_('卡片状态'), max_length=20, choices=CardStatus.choices, default=CardStatus.ACTIVE)
    
    free_tickets_used = models.IntegerField(_('当月已用免费观影次数'), default=0)
    free_popcorn_used = models.IntegerField(_('当月已用免费爆米花次数'), default=0)
    
    total_orders = models.IntegerField(_('累计订单数'), default=0)
    total_spent = models.DecimalField(_('累计消费金额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_savings = models.DecimalField(_('累计节省金额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    is_auto_renewal = models.BooleanField(_('是否自动续费'), default=False)
    auto_renewal_amount = models.DecimalField(_('自动续费金额'), max_digits=10, decimal_places=2, null=True, blank=True)
    
    notes = models.TextField(_('备注'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'membership_cards'
        verbose_name = _('会员卡')
        verbose_name_plural = _('会员卡')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['card_number']),
            models.Index(fields=['user']),
            models.Index(fields=['level']),
            models.Index(fields=['status']),
        ]
    
    def __str__(self):
        return f"{self.card_number} - {self.user.username}"
    
    def calculate_discount(self, amount):
        if self.level.discount_percentage > 0:
            return amount * (Decimal('100.00') - self.level.discount_percentage) / Decimal('100.00')
        return amount


class PointsTransaction(models.Model):
    class TransactionType(models.TextChoices):
        EARNED = 'earned', _('获得积分')
        SPENT = 'spent', _('消费积分')
        EXPIRED = 'expired', _('积分过期')
        REFUNDED = 'refunded', _('退还积分')
        ADJUSTED = 'adjusted', _('调整积分')
        BONUS = 'bonus', _('奖励积分')
        PROMOTION = 'promotion', _('活动赠送')
    
    class TransactionStatus(models.TextChoices):
        PENDING = 'pending', _('待确认')
        COMPLETED = 'completed', _('已完成')
        CANCELLED = 'cancelled', _('已取消')
        EXPIRED = 'expired', _('已过期')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transaction_id = models.CharField(_('交易单号'), max_length=32, unique=True, default=generate_points_transaction_id)
    membership_card = models.ForeignKey(MembershipCard, on_delete=models.CASCADE, related_name='points_transactions', verbose_name=_('会员卡'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='points_transactions', verbose_name=_('用户'))
    
    transaction_type = models.CharField(_('交易类型'), max_length=20, choices=TransactionType.choices)
    points = models.IntegerField(_('积分数'))
    points_before = models.IntegerField(_('交易前积分'))
    points_after = models.IntegerField(_('交易后积分'))
    
    status = models.CharField(_('交易状态'), max_length=20, choices=TransactionStatus.choices, default=TransactionStatus.COMPLETED)
    
    related_order = models.ForeignKey('bookings.Order', on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name='points_transactions', verbose_name=_('关联订单'))
    related_payment = models.ForeignKey('payments.Payment', on_delete=models.SET_NULL, null=True, blank=True,
                                         related_name='points_transactions', verbose_name=_('关联支付'))
    
    reason = models.CharField(_('交易原因'), max_length=255, null=True, blank=True)
    description = models.TextField(_('交易描述'), null=True, blank=True)
    
    expire_date = models.DateTimeField(_('积分过期时间'), null=True, blank=True)
    
    operator = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='points_operations', verbose_name=_('操作人'))
    operator_notes = models.TextField(_('操作备注'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    completed_at = models.DateTimeField(_('完成时间'), null=True, blank=True)
    
    class Meta:
        db_table = 'points_transactions'
        verbose_name = _('积分交易记录')
        verbose_name_plural = _('积分交易记录')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['transaction_id']),
            models.Index(fields=['membership_card', '-created_at']),
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['transaction_type']),
            models.Index(fields=['status']),
        ]
    
    def __str__(self):
        return self.transaction_id


class ExperienceTransaction(models.Model):
    class TransactionType(models.TextChoices):
        EARNED = 'earned', _('获得经验')
        ADJUSTED = 'adjusted', _('调整经验')
        BONUS = 'bonus', _('奖励经验')
        DEDUCTED = 'deducted', _('扣除经验')
        LEVEL_UP = 'level_up', _('升级')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membership_card = models.ForeignKey(MembershipCard, on_delete=models.CASCADE, related_name='experience_transactions', verbose_name=_('会员卡'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='experience_transactions', verbose_name=_('用户'))
    
    transaction_type = models.CharField(_('交易类型'), max_length=20, choices=TransactionType.choices)
    experience = models.IntegerField(_('经验值'))
    experience_before = models.IntegerField(_('交易前经验值'))
    experience_after = models.IntegerField(_('交易后经验值'))
    
    level_before = models.ForeignKey(MembershipLevel, on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name='transactions_before', verbose_name=_('交易前等级'))
    level_after = models.ForeignKey(MembershipLevel, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name='transactions_after', verbose_name=_('交易后等级'))
    
    related_order = models.ForeignKey('bookings.Order', on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name='experience_transactions', verbose_name=_('关联订单'))
    reason = models.CharField(_('交易原因'), max_length=255, null=True, blank=True)
    description = models.TextField(_('交易描述'), null=True, blank=True)
    
    operator = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='experience_operations', verbose_name=_('操作人'))
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    
    class Meta:
        db_table = 'experience_transactions'
        verbose_name = _('经验值交易记录')
        verbose_name_plural = _('经验值交易记录')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['membership_card', '-created_at']),
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['transaction_type']),
        ]
    
    def __str__(self):
        return f"{self.user.username} - {self.get_transaction_type_display()}: {self.experience}"


class MembershipBenefit(models.Model):
    class BenefitType(models.TextChoices):
        DISCOUNT = 'discount', _('消费折扣')
        FREE_TICKET = 'free_ticket', _('免费观影')
        FREE_POPCORN = 'free_popcorn', _('免费爆米花')
        POINTS_BONUS = 'points_bonus', _('积分加成')
        ADVANCE_BOOKING = 'advance_booking', _('提前购票')
        PRIORITY_CHECKIN = 'priority_checkin', _('优先检票')
        BIRTHDAY_GIFT = 'birthday_gift', _('生日礼物')
        EXCLUSIVE_OFFER = 'exclusive_offer', _('专属优惠')
        VIP_SERVICE = 'vip_service', _('VIP服务')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_('权益名称'), max_length=100)
    benefit_type = models.CharField(_('权益类型'), max_length=30, choices=BenefitType.choices)
    description = models.TextField(_('权益描述'), null=True, blank=True)
    icon = models.ImageField(_('权益图标'), upload_to='membership/benefits/', null=True, blank=True)
    
    value = models.DecimalField(_('权益值'), max_digits=10, decimal_places=2, default=Decimal('0.00'))
    unit = models.CharField(_('单位'), max_length=20, null=True, blank=True)
    
    max_usage = models.IntegerField(_('最大使用次数'), null=True, blank=True, validators=[MinValueValidator(1)])
    usage_period = models.CharField(_('使用周期'), max_length=20, choices=[
        ('per_day', _('每日')),
        ('per_week', _('每周')),
        ('per_month', _('每月')),
        ('per_year', _('每年')),
        ('per_lifetime', _('终身')),
    ], null=True, blank=True)
    
    is_active = models.BooleanField(_('是否启用'), default=True)
    sort_order = models.IntegerField(_('排序'), default=0)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'membership_benefits'
        verbose_name = _('会员权益')
        verbose_name_plural = _('会员权益')
        ordering = ['sort_order', '-created_at']
    
    def __str__(self):
        return self.name


class LevelBenefit(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    level = models.ForeignKey(MembershipLevel, on_delete=models.CASCADE, related_name='level_benefits', verbose_name=_('会员等级'))
    benefit = models.ForeignKey(MembershipBenefit, on_delete=models.CASCADE, related_name='level_benefits', verbose_name=_('会员权益'))
    
    custom_value = models.DecimalField(_('自定义值'), max_digits=10, decimal_places=2, null=True, blank=True)
    custom_max_usage = models.IntegerField(_('自定义最大使用次数'), null=True, blank=True)
    
    is_active = models.BooleanField(_('是否启用'), default=True)
    notes = models.TextField(_('备注'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'level_benefits'
        verbose_name = _('等级权益配置')
        verbose_name_plural = _('等级权益配置')
        unique_together = ['level', 'benefit']
        ordering = ['level', '-created_at']
    
    def __str__(self):
        return f"{self.level.name} - {self.benefit.name}"


class MembershipUpgradeRule(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    from_level = models.ForeignKey(MembershipLevel, on_delete=models.CASCADE, related_name='upgrade_from_rules', 
                                    verbose_name=_('当前等级'))
    to_level = models.ForeignKey(MembershipLevel, on_delete=models.CASCADE, related_name='upgrade_to_rules',
                                  verbose_name=_('目标等级'))
    
    required_experience = models.IntegerField(_('所需经验值'), default=0, validators=[MinValueValidator(0)])
    required_orders = models.IntegerField(_('所需订单数'), default=0, validators=[MinValueValidator(0)])
    required_spent = models.DecimalField(_('所需消费金额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    upgrade_bonus = models.IntegerField(_('升级奖励积分'), default=0, validators=[MinValueValidator(0)])
    upgrade_bonus_description = models.TextField(_('升级奖励描述'), null=True, blank=True)
    
    is_auto_upgrade = models.BooleanField(_('是否自动升级'), default=True)
    is_active = models.BooleanField(_('是否启用'), default=True)
    
    notes = models.TextField(_('备注'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'membership_upgrade_rules'
        verbose_name = _('会员升级规则')
        verbose_name_plural = _('会员升级规则')
        unique_together = ['from_level', 'to_level']
        ordering = ['from_level', 'to_level']
    
    def __str__(self):
        return f"{self.from_level.name} → {self.to_level.name}"


class MemberBenefitUsage(models.Model):
    class UsageStatus(models.TextChoices):
        PENDING = 'pending', _('待使用')
        USED = 'used', _('已使用')
        EXPIRED = 'expired', _('已过期')
        CANCELLED = 'cancelled', _('已取消')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membership_card = models.ForeignKey(MembershipCard, on_delete=models.CASCADE, related_name='benefit_usages', verbose_name=_('会员卡'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='benefit_usages', verbose_name=_('用户'))
    benefit = models.ForeignKey(MembershipBenefit, on_delete=models.CASCADE, related_name='usages', verbose_name=_('权益'))
    
    status = models.CharField(_('使用状态'), max_length=20, choices=UsageStatus.choices, default=UsageStatus.PENDING)
    
    related_order = models.ForeignKey('bookings.Order', on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name='benefit_usages', verbose_name=_('关联订单'))
    
    usage_date = models.DateTimeField(_('使用时间'), null=True, blank=True)
    expire_date = models.DateTimeField(_('过期时间'), null=True, blank=True)
    
    value_used = models.DecimalField(_('使用价值'), max_digits=10, decimal_places=2, default=Decimal('0.00'))
    notes = models.TextField(_('备注'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'member_benefit_usages'
        verbose_name = _('会员权益使用记录')
        verbose_name_plural = _('会员权益使用记录')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['membership_card', '-created_at']),
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['status']),
        ]
    
    def __str__(self):
        return f"{self.user.username} - {self.benefit.name}"
