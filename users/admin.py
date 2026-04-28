from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _
from .models import User, UserAddress, UserPreference, UserLoginLog


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ['username', 'email', 'phone', 'role', 'is_verified', 'is_active', 'last_login', 'created_at']
    list_filter = ['role', 'is_verified', 'is_active', 'created_at']
    search_fields = ['username', 'email', 'phone', 'first_name', 'last_name']
    ordering = ['-created_at']
    readonly_fields = ['created_at', 'updated_at', 'last_login', 'last_login_ip']
    
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        (_('个人信息'), {'fields': ('first_name', 'last_name', 'email', 'phone', 'avatar', 'id_card', 'birth_date', 'gender')}),
        (_('权限与角色'), {'fields': ('role', 'is_verified', 'is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        (_('登录信息'), {'fields': ('last_login', 'last_login_ip', 'date_joined', 'created_at', 'updated_at')}),
        (_('无障碍设置'), {'fields': ('accessibility_preferences',)}),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'phone', 'password1', 'password2', 'role', 'is_active'),
        }),
    )


@admin.register(UserAddress)
class UserAddressAdmin(admin.ModelAdmin):
    list_display = ['user', 'name', 'phone', 'province', 'city', 'district', 'is_default', 'created_at']
    list_filter = ['is_default', 'province', 'city', 'created_at']
    search_fields = ['user__username', 'name', 'phone', 'address']
    ordering = ['-is_default', '-created_at']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(UserPreference)
class UserPreferenceAdmin(admin.ModelAdmin):
    list_display = ['user', 'language_preference', 'theme_preference', 'updated_at']
    list_filter = ['language_preference', 'theme_preference']
    search_fields = ['user__username']
    ordering = ['-updated_at']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(UserLoginLog)
class UserLoginLogAdmin(admin.ModelAdmin):
    list_display = ['user', 'ip_address', 'is_successful', 'login_time', 'logout_time']
    list_filter = ['is_successful', 'login_time']
    search_fields = ['user__username', 'ip_address', 'user_agent']
    ordering = ['-login_time']
    readonly_fields = ['login_time', 'logout_time']
    date_hierarchy = 'login_time'
