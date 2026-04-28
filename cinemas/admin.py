from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from .models import Cinema, Auditorium, Seat, Showtime, SeatLock, PricingRule


class AuditoriumInline(admin.TabularInline):
    model = Auditorium
    extra = 0
    fields = ['name', 'auditorium_type', 'total_seats', 'rows', 'cols', 'is_active']


@admin.register(Cinema)
class CinemaAdmin(admin.ModelAdmin):
    list_display = ['name', 'brand', 'city', 'district', 'phone', 'rating', 'rating_count', 'is_active', 'is_vip', 'manager', 'created_at']
    list_filter = ['city', 'district', 'is_active', 'is_vip', 'created_at']
    search_fields = ['name', 'brand', 'address', 'phone', 'description']
    ordering = ['sort_order', 'city', 'district', 'name']
    readonly_fields = ['rating', 'rating_count', 'created_at', 'updated_at']
    date_hierarchy = 'created_at'
    inlines = [AuditoriumInline]
    
    fieldsets = (
        (_('基本信息'), {'fields': ('name', 'name_en', 'brand', 'logo', 'cover_image')}),
        (_('位置信息'), {'fields': ('province', 'city', 'district', 'address', 'latitude', 'longitude')}),
        (_('联系信息'), {'fields': ('phone', 'business_hours')}),
        (_('详细信息'), {'fields': ('description', 'amenities')}),
        (_('评分与状态'), {'fields': ('rating', 'rating_count', 'is_active', 'is_vip', 'sort_order')}),
        (_('管理员'), {'fields': ('manager',)}),
        (_('时间戳'), {'fields': ('created_at', 'updated_at')}),
    )


class SeatInline(admin.TabularInline):
    model = Seat
    extra = 0
    fields = ['row', 'col', 'seat_number', 'seat_type', 'status', 'is_reserved']


@admin.register(Auditorium)
class AuditoriumAdmin(admin.ModelAdmin):
    list_display = ['cinema', 'name', 'auditorium_type', 'total_seats', 'rows', 'cols', 'is_active', 'created_at']
    list_filter = ['auditorium_type', 'is_active', 'created_at']
    search_fields = ['name', 'cinema__name', 'cinema__city']
    ordering = ['cinema', 'name']
    readonly_fields = ['created_at', 'updated_at']
    inlines = [SeatInline]
    
    fieldsets = (
        (_('基本信息'), {'fields': ('cinema', 'name', 'auditorium_type', 'description')}),
        (_('座位信息'), {'fields': ('total_seats', 'rows', 'cols')}),
        (_('状态'), {'fields': ('is_active',)}),
        (_('时间戳'), {'fields': ('created_at', 'updated_at')}),
    )


@admin.register(Seat)
class SeatAdmin(admin.ModelAdmin):
    list_display = ['auditorium', 'seat_number', 'row', 'col', 'seat_type', 'status', 'is_reserved', 'created_at']
    list_filter = ['seat_type', 'status', 'is_reserved', 'created_at']
    search_fields = ['seat_number', 'auditorium__name', 'auditorium__cinema__name']
    ordering = ['auditorium', 'row', 'col']
    readonly_fields = ['created_at', 'updated_at']
    
    fieldsets = (
        (_('基本信息'), {'fields': ('auditorium', 'row', 'col', 'seat_number')}),
        (_('座位类型'), {'fields': ('seat_type',)}),
        (_('状态'), {'fields': ('status', 'is_reserved')}),
        (_('坐标'), {'fields': ('x_coordinate', 'y_coordinate')}),
        (_('时间戳'), {'fields': ('created_at', 'updated_at')}),
    )


@admin.register(Showtime)
class ShowtimeAdmin(admin.ModelAdmin):
    list_display = ['movie', 'cinema', 'auditorium', 'start_time', 'end_time', 'status', 'language', 'base_price', 'sold_seats_count', 'available_seats_count', 'created_at']
    list_filter = ['status', 'language', 'is_3d', 'is_imax', 'start_time', 'created_at']
    search_fields = ['movie__title', 'cinema__name', 'auditorium__name']
    ordering = ['-start_time']
    readonly_fields = ['sold_seats_count', 'available_seats_count', 'created_at', 'updated_at']
    date_hierarchy = 'start_time'
    raw_id_fields = ['movie', 'cinema', 'auditorium']
    
    fieldsets = (
        (_('基本信息'), {'fields': ('movie', 'cinema', 'auditorium')}),
        (_('时间信息'), {'fields': ('start_time', 'end_time')}),
        (_('场次属性'), {'fields': ('status', 'language', 'subtitle_language', 'is_3d', 'is_imax')}),
        (_('定价信息'), {'fields': ('base_price', 'vip_price', 'couple_price', 'premium_price')}),
        (_('售票信息'), {'fields': ('advance_sale_days', 'sale_start_time', 'sold_seats_count', 'available_seats_count', 'lock_expire_seconds')}),
        (_('时间戳'), {'fields': ('created_at', 'updated_at')}),
    )
    
    list_per_page = 50


@admin.register(SeatLock)
class SeatLockAdmin(admin.ModelAdmin):
    list_display = ['showtime', 'seat', 'user', 'lock_time', 'expire_time', 'is_released', 'release_time', 'release_reason']
    list_filter = ['is_released', 'lock_time', 'expire_time']
    search_fields = ['showtime__movie__title', 'showtime__cinema__name', 'seat__seat_number', 'user__username']
    ordering = ['-lock_time']
    readonly_fields = ['lock_time', 'expire_time', 'release_time']
    date_hierarchy = 'lock_time'
    raw_id_fields = ['showtime', 'seat', 'user', 'order']
    
    fieldsets = (
        (_('基本信息'), {'fields': ('showtime', 'seat', 'user', 'order')}),
        (_('锁定时间'), {'fields': ('lock_time', 'expire_time')}),
        (_('释放状态'), {'fields': ('is_released', 'release_time', 'release_reason')}),
    )


@admin.register(PricingRule)
class PricingRuleAdmin(admin.ModelAdmin):
    list_display = ['name', 'cinema', 'movie', 'showtime', 'rule_type', 'discount_type', 'discount_value', 'is_active', 'priority', 'created_at']
    list_filter = ['rule_type', 'discount_type', 'is_active', 'created_at']
    search_fields = ['name', 'cinema__name', 'movie__title', 'description']
    ordering = ['-priority', '-created_at']
    readonly_fields = ['created_at', 'updated_at']
    date_hierarchy = 'created_at'
    raw_id_fields = ['cinema', 'movie', 'showtime']
    
    fieldsets = (
        (_('基本信息'), {'fields': ('name', 'rule_type', 'description')}),
        (_('适用范围'), {'fields': ('cinema', 'movie', 'showtime')}),
        (_('折扣信息'), {'fields': ('discount_type', 'discount_value', 'min_tickets', 'max_tickets')}),
        (_('时间限制'), {'fields': ('start_date', 'end_date', 'start_time', 'end_time', 'applicable_days')}),
        (_('状态'), {'fields': ('is_active', 'priority')}),
        (_('时间戳'), {'fields': ('created_at', 'updated_at')}),
    )
