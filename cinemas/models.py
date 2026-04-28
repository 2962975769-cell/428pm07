import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.validators import MinValueValidator, MaxValueValidator
from decimal import Decimal


class Cinema(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_('影院名称'), max_length=200)
    name_en = models.CharField(_('英文名称'), max_length=200, null=True, blank=True)
    brand = models.CharField(_('品牌'), max_length=100, null=True, blank=True)
    logo = models.ImageField(_('影院Logo'), upload_to='cinemas/logos/', null=True, blank=True)
    cover_image = models.ImageField(_('封面图片'), upload_to='cinemas/covers/', null=True, blank=True)
    province = models.CharField(_('省份'), max_length=50)
    city = models.CharField(_('城市'), max_length=50)
    district = models.CharField(_('区县'), max_length=50)
    address = models.CharField(_('详细地址'), max_length=255)
    latitude = models.DecimalField(_('纬度'), max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(_('经度'), max_digits=10, decimal_places=7, null=True, blank=True)
    phone = models.CharField(_('联系电话'), max_length=50, null=True, blank=True)
    business_hours = models.CharField(_('营业时间'), max_length=100, null=True, blank=True)
    description = models.TextField(_('影院简介'), null=True, blank=True)
    amenities = models.JSONField(_('设施服务'), default=list, blank=True)
    rating = models.DecimalField(_('评分'), max_digits=3, decimal_places=1, default=5.0,
                                   validators=[MinValueValidator(0.0), MaxValueValidator(5.0)])
    rating_count = models.IntegerField(_('评分人数'), default=0)
    is_active = models.BooleanField(_('是否营业'), default=True)
    is_vip = models.BooleanField(_('是否VIP影院'), default=False)
    sort_order = models.IntegerField(_('排序'), default=0)
    manager = models.ForeignKey(
        'users.User', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='managed_cinemas', verbose_name=_('影院管理员')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'cinemas'
        verbose_name = _('影院')
        verbose_name_plural = _('影院')
        ordering = ['sort_order', 'city', 'district', 'name']
        indexes = [
            models.Index(fields=['city', 'district']),
            models.Index(fields=['is_active']),
        ]
    
    def __str__(self):
        return self.name
    
    def get_full_address(self):
        return f"{self.province}{self.city}{self.district}{self.address}"


class Auditorium(models.Model):
    class AuditoriumType(models.TextChoices):
        STANDARD = 'standard', _('标准厅')
        IMAX = 'imax', _('IMAX厅')
        DOLBY = 'dolby', _('杜比厅')
        VIP = 'vip', _('VIP厅')
        LUXE = 'luxe', _('LUXE厅')
        SCREENX = 'screenx', _('ScreenX厅')
        FOURDX = '4dx', _('4DX厅')
        CHILDREN = 'children', _('亲子厅')
        LOVE = 'love', _('情侣厅')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cinema = models.ForeignKey(Cinema, on_delete=models.CASCADE, related_name='auditoriums', verbose_name=_('影院'))
    name = models.CharField(_('影厅名称'), max_length=100)
    auditorium_type = models.CharField(_('影厅类型'), max_length=20, choices=AuditoriumType.choices, default=AuditoriumType.STANDARD)
    total_seats = models.IntegerField(_('总座位数'), validators=[MinValueValidator(1)])
    rows = models.IntegerField(_('行数'), validators=[MinValueValidator(1)])
    cols = models.IntegerField(_('列数'), validators=[MinValueValidator(1)])
    is_active = models.BooleanField(_('是否启用'), default=True)
    description = models.TextField(_('影厅描述'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'auditoriums'
        verbose_name = _('影厅')
        verbose_name_plural = _('影厅')
        ordering = ['cinema', 'name']
    
    def __str__(self):
        return f"{self.cinema.name} - {self.name}"


class Seat(models.Model):
    class SeatType(models.TextChoices):
        REGULAR = 'regular', _('普通座')
        VIP = 'vip', _('VIP座')
        COUPLE = 'couple', _('情侣座')
        HANDICAP = 'handicap', _('无障碍座')
        PREMIUM = 'premium', _('优选座')
    
    class SeatStatus(models.TextChoices):
        AVAILABLE = 'available', _('可用')
        MAINTENANCE = 'maintenance', _('维护中')
        DISABLED = 'disabled', _('禁用')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    auditorium = models.ForeignKey(Auditorium, on_delete=models.CASCADE, related_name='seats', verbose_name=_('影厅'))
    row = models.IntegerField(_('行号'), validators=[MinValueValidator(1)])
    col = models.IntegerField(_('列号'), validators=[MinValueValidator(1)])
    seat_number = models.CharField(_('座位号'), max_length=20)
    seat_type = models.CharField(_('座位类型'), max_length=20, choices=SeatType.choices, default=SeatType.REGULAR)
    status = models.CharField(_('座位状态'), max_length=20, choices=SeatStatus.choices, default=SeatStatus.AVAILABLE)
    is_reserved = models.BooleanField(_('是否已预订'), default=False)
    x_coordinate = models.IntegerField(_('X坐标'), null=True, blank=True)
    y_coordinate = models.IntegerField(_('Y坐标'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'seats'
        verbose_name = _('座位')
        verbose_name_plural = _('座位')
        ordering = ['auditorium', 'row', 'col']
        unique_together = ['auditorium', 'row', 'col']
    
    def __str__(self):
        return f"{self.auditorium.name} - {self.seat_number}"


class Showtime(models.Model):
    class ShowtimeStatus(models.TextChoices):
        SCHEDULED = 'scheduled', _('已排片')
        ON_SALE = 'on_sale', _('在售中')
        PAUSED = 'paused', _('暂停售票')
        ENDED = 'ended', _('已结束')
        CANCELLED = 'cancelled', _('已取消')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    movie = models.ForeignKey('movies.Movie', on_delete=models.CASCADE, related_name='showtimes', verbose_name=_('电影'))
    cinema = models.ForeignKey(Cinema, on_delete=models.CASCADE, related_name='showtimes', verbose_name=_('影院'))
    auditorium = models.ForeignKey(Auditorium, on_delete=models.CASCADE, related_name='showtimes', verbose_name=_('影厅'))
    start_time = models.DateTimeField(_('开始时间'))
    end_time = models.DateTimeField(_('结束时间'))
    status = models.CharField(_('状态'), max_length=20, choices=ShowtimeStatus.choices, default=ShowtimeStatus.SCHEDULED)
    language = models.CharField(_('语言版本'), max_length=50, default='国语')
    subtitle_language = models.CharField(_('字幕语言'), max_length=50, null=True, blank=True)
    is_3d = models.BooleanField(_('是否3D'), default=False)
    is_imax = models.BooleanField(_('是否IMAX'), default=False)
    base_price = models.DecimalField(_('基础票价'), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    vip_price = models.DecimalField(_('VIP票价'), max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    couple_price = models.DecimalField(_('情侣座票价'), max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    premium_price = models.DecimalField(_('优选座票价'), max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    advance_sale_days = models.IntegerField(_('提前预售天数'), default=7)
    sale_start_time = models.DateTimeField(_('开售时间'), null=True, blank=True)
    sold_seats_count = models.IntegerField(_('已售座位数'), default=0)
    available_seats_count = models.IntegerField(_('可用座位数'), default=0)
    lock_expire_seconds = models.IntegerField(_('座位锁定时间(秒)'), default=600)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'showtimes'
        verbose_name = _('场次')
        verbose_name_plural = _('场次')
        ordering = ['cinema', '-start_time']
        indexes = [
            models.Index(fields=['movie', 'start_time']),
            models.Index(fields=['cinema', 'start_time']),
            models.Index(fields=['status']),
        ]
    
    def __str__(self):
        return f"{self.movie.title} - {self.cinema.name} - {self.start_time.strftime('%Y-%m-%d %H:%M')}"
    
    def get_price_for_seat_type(self, seat_type):
        price_map = {
            'regular': self.base_price,
            'vip': self.vip_price or self.base_price,
            'couple': self.couple_price or (self.base_price * Decimal('1.5')),
            'handicap': self.base_price,
            'premium': self.premium_price or self.base_price,
        }
        return price_map.get(seat_type, self.base_price)


class SeatLock(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    showtime = models.ForeignKey(Showtime, on_delete=models.CASCADE, related_name='seat_locks', verbose_name=_('场次'))
    seat = models.ForeignKey(Seat, on_delete=models.CASCADE, related_name='seat_locks', verbose_name=_('座位'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='seat_locks', verbose_name=_('用户'))
    order = models.ForeignKey('bookings.Order', on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='seat_locks', verbose_name=_('订单'))
    lock_time = models.DateTimeField(_('锁定时间'), auto_now_add=True)
    expire_time = models.DateTimeField(_('过期时间'))
    is_released = models.BooleanField(_('是否已释放'), default=False)
    release_time = models.DateTimeField(_('释放时间'), null=True, blank=True)
    release_reason = models.CharField(_('释放原因'), max_length=100, null=True, blank=True)
    
    class Meta:
        db_table = 'seat_locks'
        verbose_name = _('座位锁定')
        verbose_name_plural = _('座位锁定')
        ordering = ['-lock_time']
        unique_together = ['showtime', 'seat']
    
    def __str__(self):
        return f"{self.seat} - 锁定到 {self.expire_time}"


class PricingRule(models.Model):
    class RuleType(models.TextChoices):
        WEEKDAY = 'weekday', _('工作日优惠')
        WEEKEND = 'weekend', _('周末加价')
        MORNING = 'morning', _('早场优惠')
        NIGHT = 'night', _('夜场优惠')
        HOLIDAY = 'holiday', _('节假日加价')
        MEMBER_DISCOUNT = 'member_discount', _('会员折扣')
        GROUP_BUY = 'group_buy', _('团购优惠')
        COUPON = 'coupon', _('优惠券')
    
    class DiscountType(models.TextChoices):
        PERCENTAGE = 'percentage', _('百分比折扣')
        FIXED = 'fixed', _('固定金额减免')
        FIXED_PRICE = 'fixed_price', _('固定价格')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cinema = models.ForeignKey(Cinema, on_delete=models.CASCADE, related_name='pricing_rules', 
                                verbose_name=_('影院'), null=True, blank=True,
                                help_text=_('为空则适用于所有影院'))
    movie = models.ForeignKey('movies.Movie', on_delete=models.CASCADE, related_name='pricing_rules',
                               verbose_name=_('电影'), null=True, blank=True,
                               help_text=_('为空则适用于所有电影'))
    showtime = models.ForeignKey(Showtime, on_delete=models.CASCADE, related_name='pricing_rules',
                                  verbose_name=_('场次'), null=True, blank=True,
                                  help_text=_('为空则适用于所有场次'))
    name = models.CharField(_('规则名称'), max_length=100)
    rule_type = models.CharField(_('规则类型'), max_length=20, choices=RuleType.choices)
    discount_type = models.CharField(_('折扣类型'), max_length=20, choices=DiscountType.choices)
    discount_value = models.DecimalField(_('折扣值'), max_digits=10, decimal_places=2)
    min_tickets = models.IntegerField(_('最低购买票数'), default=1, validators=[MinValueValidator(1)])
    max_tickets = models.IntegerField(_('最高购买票数'), null=True, blank=True, validators=[MinValueValidator(1)])
    start_date = models.DateField(_('开始日期'), null=True, blank=True)
    end_date = models.DateField(_('结束日期'), null=True, blank=True)
    start_time = models.TimeField(_('开始时间'), null=True, blank=True)
    end_time = models.TimeField(_('结束时间'), null=True, blank=True)
    applicable_days = models.JSONField(_('适用星期'), default=list, blank=True,
                                         help_text=_('例如: [1,2,3,4,5] 表示周一到周五'))
    is_active = models.BooleanField(_('是否启用'), default=True)
    priority = models.IntegerField(_('优先级'), default=0, help_text=_('数值越大优先级越高'))
    description = models.TextField(_('规则描述'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'pricing_rules'
        verbose_name = _('定价规则')
        verbose_name_plural = _('定价规则')
        ordering = ['-priority', '-created_at']
    
    def __str__(self):
        return self.name
