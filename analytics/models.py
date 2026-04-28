import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.validators import MinValueValidator
from decimal import Decimal


class DailySalesReport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField(_('日期'), unique=True)
    
    total_orders = models.IntegerField(_('总订单数'), default=0)
    total_tickets = models.IntegerField(_('总售票数'), default=0)
    total_amount = models.DecimalField(_('总销售额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_discount = models.DecimalField(_('总优惠金额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    actual_amount = models.DecimalField(_('实际收入'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    new_users = models.IntegerField(_('新用户数'), default=0)
    active_users = models.IntegerField(_('活跃用户数'), default=0)
    paying_users = models.IntegerField(_('付费用户数'), default=0)
    
    average_order_value = models.DecimalField(_('平均客单价'), max_digits=10, decimal_places=2, default=Decimal('0.00'))
    conversion_rate = models.DecimalField(_('转化率'), max_digits=5, decimal_places=2, default=Decimal('0.00'))
    refund_rate = models.DecimalField(_('退款率'), max_digits=5, decimal_places=2, default=Decimal('0.00'))
    
    refund_orders = models.IntegerField(_('退款订单数'), default=0)
    refund_amount = models.DecimalField(_('退款金额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    coupon_used_count = models.IntegerField(_('优惠券使用数'), default=0)
    coupon_discount_amount = models.DecimalField(_('优惠券优惠金额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    membership_income = models.DecimalField(_('会员收入'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    member_orders = models.IntegerField(_('会员订单数'), default=0)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'daily_sales_reports'
        verbose_name = _('每日销售报表')
        verbose_name_plural = _('每日销售报表')
        ordering = ['-date']
        indexes = [
            models.Index(fields=['date']),
        ]
    
    def __str__(self):
        return f"销售报表 - {self.date}"


class MovieSalesReport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    movie = models.ForeignKey('movies.Movie', on_delete=models.CASCADE, related_name='sales_reports', verbose_name=_('电影'))
    date = models.DateField(_('日期'))
    
    total_orders = models.IntegerField(_('订单数'), default=0)
    total_tickets = models.IntegerField(_('售票数'), default=0)
    total_amount = models.DecimalField(_('销售额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    actual_amount = models.DecimalField(_('实际收入'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    average_ticket_price = models.DecimalField(_('平均票价'), max_digits=10, decimal_places=2, default=Decimal('0.00'))
    occupancy_rate = models.DecimalField(_('上座率'), max_digits=5, decimal_places=2, default=Decimal('0.00'))
    
    new_viewers = models.IntegerField(_('新观众数'), default=0)
    repeat_viewers = models.IntegerField(_('回头客数'), default=0)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'movie_sales_reports'
        verbose_name = _('电影销售报表')
        verbose_name_plural = _('电影销售报表')
        ordering = ['-date', '-total_tickets']
        indexes = [
            models.Index(fields=['movie', 'date']),
            models.Index(fields=['date']),
        ]
        unique_together = ['movie', 'date']
    
    def __str__(self):
        return f"{self.movie.title} - {self.date}"


class CinemaSalesReport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cinema = models.ForeignKey('cinemas.Cinema', on_delete=models.CASCADE, related_name='sales_reports', verbose_name=_('影院'))
    date = models.DateField(_('日期'))
    
    total_orders = models.IntegerField(_('订单数'), default=0)
    total_tickets = models.IntegerField(_('售票数'), default=0)
    total_amount = models.DecimalField(_('销售额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    actual_amount = models.DecimalField(_('实际收入'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    
    average_ticket_price = models.DecimalField(_('平均票价'), max_digits=10, decimal_places=2, default=Decimal('0.00'))
    average_occupancy_rate = models.DecimalField(_('平均上座率'), max_digits=5, decimal_places=2, default=Decimal('0.00'))
    
    peak_hour_sales = models.DecimalField(_('高峰时段销售额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    peak_hour_tickets = models.IntegerField(_('高峰时段售票数'), default=0)
    
    member_sales = models.DecimalField(_('会员销售额'), max_digits=12, decimal_places=2, default=Decimal('0.00'))
    member_tickets = models.IntegerField(_('会员售票数'), default=0)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'cinema_sales_reports'
        verbose_name = _('影院销售报表')
        verbose_name_plural = _('影院销售报表')
        ordering = ['-date', '-total_amount']
        indexes = [
            models.Index(fields=['cinema', 'date']),
            models.Index(fields=['date']),
        ]
        unique_together = ['cinema', 'date']
    
    def __str__(self):
        return f"{self.cinema.name} - {self.date}"


class UserBehaviorLog(models.Model):
    class ActionType(models.TextChoices):
        VIEW = 'view', _('浏览')
        CLICK = 'click', _('点击')
        SEARCH = 'search', _('搜索')
        FAVORITE = 'favorite', _('收藏')
        BOOKING = 'booking', _('订票')
        PAYMENT = 'payment', _('支付')
        LOGIN = 'login', _('登录')
        LOGOUT = 'logout', _('登出')
        PAGE_VIEW = 'page_view', _('页面访问')
        BUTTON_CLICK = 'button_click', _('按钮点击')
        FORM_SUBMIT = 'form_submit', _('表单提交')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                             related_name='behavior_logs', verbose_name=_('用户'))
    session_id = models.CharField(_('会话ID'), max_length=100, null=True, blank=True)
    
    action_type = models.CharField(_('行为类型'), max_length=30, choices=ActionType.choices)
    action_target = models.CharField(_('行为目标'), max_length=100, null=True, blank=True)
    target_id = models.UUIDField(_('目标ID'), null=True, blank=True)
    
    page_url = models.URLField(_('页面URL'), null=True, blank=True)
    page_title = models.CharField(_('页面标题'), max_length=200, null=True, blank=True)
    referrer_url = models.URLField(_('来源URL'), null=True, blank=True)
    
    search_keyword = models.CharField(_('搜索关键词'), max_length=200, null=True, blank=True)
    search_filters = models.JSONField(_('搜索筛选条件'), default=dict, blank=True)
    
    device_info = models.JSONField(_('设备信息'), default=dict, blank=True)
    browser_info = models.JSONField(_('浏览器信息'), default=dict, blank=True)
    location_info = models.JSONField(_('地理位置信息'), default=dict, blank=True)
    
    ip_address = models.GenericIPAddressField(_('IP地址'), null=True, blank=True)
    user_agent = models.TextField(_('用户代理'), null=True, blank=True)
    
    extra_data = models.JSONField(_('额外数据'), default=dict, blank=True)
    
    action_duration = models.IntegerField(_('行为时长(毫秒)'), null=True, blank=True)
    scroll_depth = models.IntegerField(_('滚动深度'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True, db_index=True)
    
    class Meta:
        db_table = 'user_behavior_logs'
        verbose_name = _('用户行为日志')
        verbose_name_plural = _('用户行为日志')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['session_id']),
            models.Index(fields=['action_type']),
            models.Index(fields=['-created_at']),
        ]
    
    def __str__(self):
        return f"{self.user.username if self.user else '匿名'} - {self.get_action_type_display()}"


class ConversionFunnel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_('漏斗名称'), max_length=100)
    date = models.DateField(_('日期'))
    
    steps = models.JSONField(_('漏斗步骤配置'), default=list)
    
    total_users = models.IntegerField(_('总用户数'), default=0)
    step_1_users = models.IntegerField(_('第1步用户数'), default=0)
    step_2_users = models.IntegerField(_('第2步用户数'), default=0)
    step_3_users = models.IntegerField(_('第3步用户数'), default=0)
    step_4_users = models.IntegerField(_('第4步用户数'), default=0)
    step_5_users = models.IntegerField(_('第5步用户数'), default=0)
    
    conversion_rate_1_to_2 = models.DecimalField(_('1到2转化率'), max_digits=5, decimal_places=2, default=Decimal('0.00'))
    conversion_rate_2_to_3 = models.DecimalField(_('2到3转化率'), max_digits=5, decimal_places=2, default=Decimal('0.00'))
    conversion_rate_3_to_4 = models.DecimalField(_('3到4转化率'), max_digits=5, decimal_places=2, default=Decimal('0.00'))
    conversion_rate_4_to_5 = models.DecimalField(_('4到5转化率'), max_digits=5, decimal_places=2, default=Decimal('0.00'))
    
    overall_conversion_rate = models.DecimalField(_('总转化率'), max_digits=5, decimal_places=2, default=Decimal('0.00'))
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'conversion_funnels'
        verbose_name = _('转化漏斗')
        verbose_name_plural = _('转化漏斗')
        ordering = ['-date']
        indexes = [
            models.Index(fields=['date']),
        ]
    
    def __str__(self):
        return f"{self.name} - {self.date}"


class RetentionAnalysis(models.Model):
    class RetentionType(models.TextChoices):
        DAY_1 = 'day_1', _('次日留存')
        DAY_7 = 'day_7', _('7日留存')
        DAY_14 = 'day_14', _('14日留存')
        DAY_30 = 'day_30', _('30日留存')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cohort_date = models.DateField(_('群组日期'))
    retention_type = models.CharField(_('留存类型'), max_length=20, choices=RetentionType.choices)
    
    new_users = models.IntegerField(_('新用户数'), default=0)
    retained_users = models.IntegerField(_('留存用户数'), default=0)
    retention_rate = models.DecimalField(_('留存率'), max_digits=5, decimal_places=2, default=Decimal('0.00'))
    
    active_users = models.IntegerField(_('活跃用户数'), default=0)
    paying_users = models.IntegerField(_('付费用户数'), default=0)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'retention_analysis'
        verbose_name = _('留存分析')
        verbose_name_plural = _('留存分析')
        ordering = ['-cohort_date', 'retention_type']
        indexes = [
            models.Index(fields=['cohort_date']),
            models.Index(fields=['retention_type']),
        ]
        unique_together = ['cohort_date', 'retention_type']
    
    def __str__(self):
        return f"{self.cohort_date} - {self.get_retention_type_display()}"


class SystemPerformanceLog(models.Model):
    class PerformanceType(models.TextChoices):
        API_RESPONSE = 'api_response', _('API响应')
        DATABASE_QUERY = 'database_query', _('数据库查询')
        PAGE_LOAD = 'page_load', _('页面加载')
        CACHE_HIT = 'cache_hit', _('缓存命中')
        ERROR_RATE = 'error_rate', _('错误率')
        CONCURRENT_USERS = 'concurrent_users', _('并发用户')
        MEMORY_USAGE = 'memory_usage', _('内存使用')
        CPU_USAGE = 'cpu_usage', _('CPU使用')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    performance_type = models.CharField(_('性能类型'), max_length=30, choices=PerformanceType.choices)
    
    endpoint = models.CharField(_('端点/页面'), max_length=255, null=True, blank=True)
    method = models.CharField(_('请求方法'), max_length=10, null=True, blank=True)
    
    response_time_ms = models.IntegerField(_('响应时间(毫秒)'), null=True, blank=True)
    query_count = models.IntegerField(_('查询次数'), default=0)
    query_time_ms = models.IntegerField(_('查询时间(毫秒)'), null=True, blank=True)
    
    user = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True,
                             related_name='performance_logs', verbose_name=_('用户'))
    session_id = models.CharField(_('会话ID'), max_length=100, null=True, blank=True)
    
    ip_address = models.GenericIPAddressField(_('IP地址'), null=True, blank=True)
    user_agent = models.TextField(_('用户代理'), null=True, blank=True)
    
    is_error = models.BooleanField(_('是否错误'), default=False)
    error_message = models.TextField(_('错误信息'), null=True, blank=True)
    error_type = models.CharField(_('错误类型'), max_length=100, null=True, blank=True)
    
    extra_data = models.JSONField(_('额外数据'), default=dict, blank=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True, db_index=True)
    
    class Meta:
        db_table = 'system_performance_logs'
        verbose_name = _('系统性能日志')
        verbose_name_plural = _('系统性能日志')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['performance_type']),
            models.Index(fields=['-created_at']),
            models.Index(fields=['is_error']),
        ]
    
    def __str__(self):
        return f"{self.get_performance_type_display()} - {self.response_time_ms}ms"
