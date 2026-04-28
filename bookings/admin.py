from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from .models import Order, OrderSeat, OrderActivity, CheckInRecord


class OrderSeatInline(admin.TabularInline):
    model = OrderSeat
    extra = 0
    fields = ['seat', 'seat_number', 'seat_type', 'original_price', 'discount_price', 'actual_price', 'is_checked_in', 'check_in_time']
    readonly_fields = ['seat_number', 'is_checked_in', 'check_in_time']


class OrderActivityInline(admin.TabularInline):
    model = OrderActivity
    extra = 0
    fields = ['activity_type', 'description', 'operator_name', 'created_at']
    readonly_fields = ['created_at']


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['order_number', 'user', 'showtime', 'ticket_count', 'total_amount', 'discount_amount', 'actual_amount', 'status', 'payment_method', 'is_checked_in', 'created_at']
    list_filter = ['status', 'payment_method', 'is_checked_in', 'created_at']
    search_fields = ['order_number', 'user__username', 'user__phone', 'contact_name', 'contact_phone']
    ordering = ['-created_at']
    readonly_fields = ['order_number', 'ticket_count', 'total_amount', 'actual_amount', 'is_checked_in', 'check_in_time', 'created_at', 'updated_at']
    date_hierarchy = 'created_at'
    raw_id_fields = ['user', 'showtime', 'coupon']
    inlines = [OrderSeatInline, OrderActivityInline]
    list_per_page = 50
    
    fieldsets = (
        (_('基本信息'), {'fields': ('order_number', 'user', 'showtime')}),
        (_('联系人信息'), {'fields': ('contact_name', 'contact_phone')}),
        (_('价格信息'), {'fields': ('ticket_count', 'total_amount', 'discount_amount', 'actual_amount', 'membership_discount', 'coupon')}),
        (_('支付信息'), {'fields': ('payment_method', 'status', 'expire_time', 'paid_time', 'confirmed_time')}),
        (_('取消/退款信息'), {'fields': ('cancelled_time', 'cancel_reason', 'refund_amount', 'refund_time')}),
        (_('检票信息'), {'fields': ('is_checked_in', 'check_in_time')}),
        (_('备注'), {'fields': ('notes',)}),
        (_('时间戳'), {'fields': ('created_at', 'updated_at')}),
    )
    
    actions = ['mark_as_paid', 'mark_as_confirmed', 'mark_as_cancelled']
    
    def mark_as_paid(self, request, queryset):
        from django.utils import timezone
        for order in queryset.filter(status='pending'):
            order.status = 'paid'
            order.paid_time = timezone.now()
            order.save()
    mark_as_paid.short_description = _('标记选中的订单为已支付')
    
    def mark_as_confirmed(self, request, queryset):
        from django.utils import timezone
        for order in queryset.filter(status='paid'):
            order.status = 'confirmed'
            order.confirmed_time = timezone.now()
            order.save()
    mark_as_confirmed.short_description = _('标记选中的订单为已确认')
    
    def mark_as_cancelled(self, request, queryset):
        from django.utils import timezone
        for order in queryset.filter(status__in=['pending', 'paid']):
            order.status = 'cancelled'
            order.cancelled_time = timezone.now()
            order.save()
    mark_as_cancelled.short_description = _('取消选中的订单')


@admin.register(OrderActivity)
class OrderActivityAdmin(admin.ModelAdmin):
    list_display = ['order', 'activity_type', 'description', 'operator_name', 'created_at']
    list_filter = ['activity_type', 'created_at']
    search_fields = ['order__order_number', 'description', 'operator_name']
    ordering = ['-created_at']
    readonly_fields = ['created_at']
    date_hierarchy = 'created_at'
    raw_id_fields = ['order', 'operator']
    
    fieldsets = (
        (_('基本信息'), {'fields': ('order', 'activity_type', 'description')}),
        (_('操作信息'), {'fields': ('operator', 'operator_name', 'extra_data')}),
        (_('时间戳'), {'fields': ('created_at',)}),
    )


@admin.register(CheckInRecord)
class CheckInRecordAdmin(admin.ModelAdmin):
    list_display = ['ticket_number', 'order', 'user', 'showtime', 'seat', 'check_in_time', 'check_in_method', 'operator']
    list_filter = ['check_in_method', 'check_in_time']
    search_fields = ['ticket_number', 'order__order_number', 'user__username', 'seat__seat_number']
    ordering = ['-check_in_time']
    readonly_fields = ['check_in_time']
    date_hierarchy = 'check_in_time'
    raw_id_fields = ['order_seat', 'order', 'user', 'showtime', 'seat', 'operator']
    
    fieldsets = (
        (_('基本信息'), {'fields': ('order_seat', 'order', 'user', 'showtime', 'seat', 'ticket_number')}),
        (_('检票信息'), {'fields': ('check_in_time', 'check_in_method', 'device_id', 'operator')}),
        (_('备注'), {'fields': ('notes',)}),
    )
