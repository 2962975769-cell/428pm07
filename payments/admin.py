from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from .models import Payment, Refund, Transaction, UserBalance, PaymentCallbackLog


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['transaction_id', 'order', 'user', 'payment_method', 'payment_channel', 'total_amount', 'actual_amount', 'status', 'paid_time', 'created_at']
    list_filter = ['status', 'payment_method', 'payment_channel', 'is_refunded', 'created_at', 'paid_time']
    search_fields = ['transaction_id', 'third_party_transaction_id', 'order__order_number', 'user__username', 'user__phone']
    ordering = ['-created_at']
    readonly_fields = ['transaction_id', 'created_at', 'updated_at']
    date_hierarchy = 'created_at'
    raw_id_fields = ['order', 'user']
    list_per_page = 50
    
    fieldsets = (
        (_('基本信息'), {'fields': ('transaction_id', 'order', 'user')}),
        (_('支付信息'), {'fields': ('payment_method', 'payment_channel', 'status')}),
        (_('金额信息'), {'fields': ('total_amount', 'discount_amount', 'actual_amount', 'coupon_amount', 'points_amount', 'balance_amount')}),
        (_('第三方信息'), {'fields': ('third_party_transaction_id', 'third_party_response')}),
        (_('时间信息'), {'fields': ('notify_time', 'paid_time', 'expire_time')}),
        (_('退款信息'), {'fields': ('is_refunded', 'refund_amount', 'refund_time', 'refund_reason')}),
        (_('客户端信息'), {'fields': ('client_ip', 'user_agent', 'device_info')}),
        (_('错误信息'), {'fields': ('failure_reason', 'error_code')}),
        (_('备注'), {'fields': ('notes',)}),
        (_('时间戳'), {'fields': ('created_at', 'updated_at')}),
    )
    
    actions = ['mark_as_success', 'mark_as_failed', 'mark_as_refunded']
    
    def mark_as_success(self, request, queryset):
        from django.utils import timezone
        for payment in queryset.filter(status='pending'):
            payment.status = 'success'
            payment.paid_time = timezone.now()
            payment.save()
    mark_as_success.short_description = _('标记选中的支付为成功')
    
    def mark_as_failed(self, request, queryset):
        for payment in queryset.filter(status='pending'):
            payment.status = 'failed'
            payment.failure_reason = '管理员手动标记失败'
            payment.save()
    mark_as_failed.short_description = _('标记选中的支付为失败')
    
    def mark_as_refunded(self, request, queryset):
        from django.utils import timezone
        for payment in queryset.filter(status='success', is_refunded=False):
            payment.is_refunded = True
            payment.refund_amount = payment.actual_amount
            payment.refund_time = timezone.now()
            payment.refund_reason = '管理员手动退款'
            payment.status = 'refunded'
            payment.save()
    mark_as_refunded.short_description = _('标记选中的支付为已退款')


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ['refund_number', 'payment', 'order', 'user', 'refund_amount', 'refund_reason', 'status', 'apply_time', 'complete_time']
    list_filter = ['status', 'refund_reason', 'apply_time', 'complete_time']
    search_fields = ['refund_number', 'third_party_refund_id', 'payment__transaction_id', 'order__order_number', 'user__username']
    ordering = ['-created_at']
    readonly_fields = ['refund_number', 'apply_time', 'process_time', 'complete_time', 'created_at', 'updated_at']
    date_hierarchy = 'apply_time'
    raw_id_fields = ['payment', 'order', 'user', 'operator']
    list_per_page = 50
    
    fieldsets = (
        (_('基本信息'), {'fields': ('refund_number', 'payment', 'order', 'user')}),
        (_('退款信息'), {'fields': ('refund_amount', 'refund_reason', 'refund_description', 'status')}),
        (_('第三方信息'), {'fields': ('third_party_refund_id',)}),
        (_('时间信息'), {'fields': ('apply_time', 'process_time', 'complete_time', 'expire_time')}),
        (_('处理信息'), {'fields': ('operator', 'operator_notes', 'failure_reason', 'error_code')}),
        (_('时间戳'), {'fields': ('created_at', 'updated_at')}),
    )
    
    actions = ['approve_refund', 'reject_refund']
    
    def approve_refund(self, request, queryset):
        from django.utils import timezone
        for refund in queryset.filter(status='pending'):
            refund.status = 'success'
            refund.complete_time = timezone.now()
            refund.operator = request.user
            refund.save()
    approve_refund.short_description = _('批准选中的退款申请')
    
    def reject_refund(self, request, queryset):
        for refund in queryset.filter(status='pending'):
            refund.status = 'failed'
            refund.failure_reason = '管理员拒绝退款'
            refund.operator = request.user
            refund.save()
    reject_refund.short_description = _('拒绝选中的退款申请')


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ['transaction_number', 'user', 'transaction_type', 'amount', 'balance_before', 'balance_after', 'status', 'created_at', 'completed_at']
    list_filter = ['transaction_type', 'status', 'created_at', 'completed_at']
    search_fields = ['transaction_number', 'user__username', 'user__phone', 'description', 'notes']
    ordering = ['-created_at']
    readonly_fields = ['transaction_number', 'created_at', 'completed_at']
    date_hierarchy = 'created_at'
    raw_id_fields = ['user', 'related_order', 'related_payment', 'related_refund', 'operator']
    list_per_page = 50
    
    fieldsets = (
        (_('基本信息'), {'fields': ('transaction_number', 'user')}),
        (_('交易信息'), {'fields': ('transaction_type', 'amount', 'balance_before', 'balance_after', 'status')}),
        (_('关联信息'), {'fields': ('related_order', 'related_payment', 'related_refund')}),
        (_('描述信息'), {'fields': ('description', 'notes')}),
        (_('操作信息'), {'fields': ('operator',)}),
        (_('时间戳'), {'fields': ('created_at', 'completed_at')}),
    )


@admin.register(UserBalance)
class UserBalanceAdmin(admin.ModelAdmin):
    list_display = ['user', 'total_balance', 'available_balance', 'frozen_balance', 'gift_balance', 'total_recharge', 'total_spent', 'total_refund', 'is_active', 'last_transaction_at', 'created_at']
    list_filter = ['is_active', 'created_at', 'last_transaction_at']
    search_fields = ['user__username', 'user__phone', 'user__email']
    ordering = ['-created_at']
    readonly_fields = ['created_at', 'updated_at']
    raw_id_fields = ['user']
    list_per_page = 50
    
    fieldsets = (
        (_('基本信息'), {'fields': ('user',)}),
        (_('余额信息'), {'fields': ('total_balance', 'available_balance', 'frozen_balance', 'gift_balance')}),
        (_('统计信息'), {'fields': ('total_recharge', 'total_spent', 'total_refund')}),
        (_('状态信息'), {'fields': ('is_active', 'last_transaction_at')}),
        (_('时间戳'), {'fields': ('created_at', 'updated_at')}),
    )


@admin.register(PaymentCallbackLog)
class PaymentCallbackLogAdmin(admin.ModelAdmin):
    list_display = ['payment_method', 'transaction_id', 'order_id', 'is_processed', 'processed_time', 'processing_result', 'created_at']
    list_filter = ['payment_method', 'is_processed', 'created_at', 'processed_time']
    search_fields = ['transaction_id', 'order_id', 'error_message']
    ordering = ['-created_at']
    readonly_fields = ['created_at', 'processed_time']
    date_hierarchy = 'created_at'
    list_per_page = 100
    
    fieldsets = (
        (_('基本信息'), {'fields': ('payment_method', 'transaction_id', 'order_id')}),
        (_('回调数据'), {'fields': ('callback_data', 'callback_headers')}),
        (_('处理状态'), {'fields': ('is_processed', 'processed_time', 'processing_result', 'error_message')}),
        (_('客户端信息'), {'fields': ('client_ip',)}),
        (_('时间戳'), {'fields': ('created_at',)}),
    )
