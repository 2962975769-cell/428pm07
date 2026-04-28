import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = 'admin', _('管理员')
        CINEMA_MANAGER = 'cinema_manager', _('影院管理员')
        STAFF = 'staff', _('工作人员')
        MEMBER = 'member', _('会员用户')
        REGULAR = 'regular', _('普通用户')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(_('手机号'), max_length=20, unique=True, null=True, blank=True)
    avatar = models.ImageField(_('头像'), upload_to='avatars/', null=True, blank=True)
    role = models.CharField(_('角色'), max_length=20, choices=Role.choices, default=Role.REGULAR)
    is_verified = models.BooleanField(_('是否实名认证'), default=False)
    id_card = models.CharField(_('身份证号'), max_length=18, null=True, blank=True)
    birth_date = models.DateField(_('出生日期'), null=True, blank=True)
    gender = models.CharField(_('性别'), max_length=10, choices=[
        ('male', _('男')),
        ('female', _('女')),
        ('other', _('其他')),
    ], null=True, blank=True)
    last_login_ip = models.GenericIPAddressField(_('最后登录IP'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    is_active = models.BooleanField(_('是否激活'), default=True)
    accessibility_preferences = models.JSONField(_('无障碍偏好设置'), default=dict, blank=True)
    
    class Meta:
        db_table = 'users'
        verbose_name = _('用户')
        verbose_name_plural = _('用户')
        ordering = ['-created_at']
    
    def __str__(self):
        return self.username
    
    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN
    
    @property
    def is_cinema_manager(self):
        return self.role in [self.Role.ADMIN, self.Role.CINEMA_MANAGER]
    
    @property
    def is_staff_user(self):
        return self.role in [self.Role.ADMIN, self.Role.CINEMA_MANAGER, self.Role.STAFF]
    
    def get_full_name(self):
        return f"{self.first_name}{self.last_name}" if self.first_name or self.last_name else self.username


class UserAddress(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='addresses', verbose_name=_('用户'))
    name = models.CharField(_('收货人姓名'), max_length=100)
    phone = models.CharField(_('联系电话'), max_length=20)
    province = models.CharField(_('省份'), max_length=50)
    city = models.CharField(_('城市'), max_length=50)
    district = models.CharField(_('区县'), max_length=50)
    detail = models.CharField(_('详细地址'), max_length=255)
    is_default = models.BooleanField(_('是否默认地址'), default=False)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'user_addresses'
        verbose_name = _('用户地址')
        verbose_name_plural = _('用户地址')
        ordering = ['-is_default', '-created_at']
    
    def __str__(self):
        return f"{self.name} - {self.province}{self.city}{self.district}{self.detail}"


class UserPreference(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='preferences', verbose_name=_('用户'))
    favorite_genres = models.JSONField(_('喜欢的电影类型'), default=list, blank=True)
    favorite_cinemas = models.JSONField(_('喜欢的影院'), default=list, blank=True)
    notification_preferences = models.JSONField(_('通知偏好设置'), default=dict, blank=True)
    language_preference = models.CharField(_('语言偏好'), max_length=10, default='zh-hans')
    theme_preference = models.CharField(_('主题偏好'), max_length=20, default='light')
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'user_preferences'
        verbose_name = _('用户偏好')
        verbose_name_plural = _('用户偏好')
    
    def __str__(self):
        return f"{self.user.username} 的偏好设置"


class UserLoginLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='login_logs', verbose_name=_('用户'))
    ip_address = models.GenericIPAddressField(_('登录IP'))
    user_agent = models.TextField(_('用户代理'))
    device_info = models.JSONField(_('设备信息'), default=dict, blank=True)
    location = models.JSONField(_('登录位置'), default=dict, blank=True)
    login_time = models.DateTimeField(_('登录时间'), auto_now_add=True)
    logout_time = models.DateTimeField(_('登出时间'), null=True, blank=True)
    is_successful = models.BooleanField(_('是否成功'), default=True)
    failure_reason = models.CharField(_('失败原因'), max_length=255, null=True, blank=True)
    
    class Meta:
        db_table = 'user_login_logs'
        verbose_name = _('用户登录日志')
        verbose_name_plural = _('用户登录日志')
        ordering = ['-login_time']
    
    def __str__(self):
        return f"{self.user.username} - {self.login_time}"
