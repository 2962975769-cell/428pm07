from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import (
    Coupon, CouponIssuance, Promotion, PromotionParticipation,
    Notification, UserNotification
)

User = get_user_model()


class CouponSerializer(serializers.ModelSerializer):
    coupon_type_display = serializers.CharField(source='get_coupon_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    usage_limit_type_display = serializers.CharField(source='get_usage_limit_type_display', read_only=True)
    remaining_quantity = serializers.SerializerMethodField()
    
    class Meta:
        model = Coupon
        fields = ['id', 'name', 'code', 'coupon_type', 'coupon_type_display',
                  'description', 'discount_value', 'discount_percentage', 'max_discount_amount',
                  'min_order_amount', 'min_tickets_count', 'start_time', 'end_time',
                  'total_quantity', 'used_quantity', 'remaining_quantity', 'quantity_per_user',
                  'usage_limit_type', 'usage_limit_type_display', 'max_usage_per_user',
                  'is_stackable', 'is_new_user_only', 'is_member_only', 'status',
                  'status_display', 'image', 'terms', 'created_by', 'created_at', 'updated_at']
        read_only_fields = ['id', 'code', 'used_quantity', 'remaining_quantity',
                            'created_by', 'created_at', 'updated_at']
    
    def get_remaining_quantity(self, obj):
        if obj.total_quantity == 0:
            return None
        return obj.total_quantity - obj.used_quantity


class CouponCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Coupon
        fields = ['name', 'coupon_type', 'description', 'discount_value',
                  'discount_percentage', 'max_discount_amount', 'min_order_amount',
                  'min_tickets_count', 'start_time', 'end_time', 'total_quantity',
                  'quantity_per_user', 'usage_limit_type', 'max_usage_per_user',
                  'is_stackable', 'is_new_user_only', 'is_member_only', 'image', 'terms']


class CouponIssuanceSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    coupon_name = serializers.CharField(source='coupon.name', read_only=True)
    coupon_type = serializers.CharField(source='coupon.coupon_type', read_only=True)
    coupon_discount_value = serializers.DecimalField(source='coupon.discount_value', max_digits=10, decimal_places=2, read_only=True)
    coupon_discount_percentage = serializers.DecimalField(source='coupon.discount_percentage', max_digits=5, decimal_places=2, read_only=True)
    coupon_min_order_amount = serializers.DecimalField(source='coupon.min_order_amount', max_digits=10, decimal_places=2, read_only=True)
    coupon_expire_at = serializers.DateTimeField(source='coupon.end_time', read_only=True)
    
    class Meta:
        model = CouponIssuance
        fields = ['id', 'coupon', 'coupon_name', 'coupon_type', 'coupon_discount_value',
                  'coupon_discount_percentage', 'coupon_min_order_amount', 'coupon_expire_at',
                  'user', 'unique_code', 'status', 'status_display', 'issued_at',
                  'used_at', 'expire_at', 'used_order', 'discount_amount',
                  'issued_by', 'notes', 'created_at', 'updated_at']
        read_only_fields = ['id', 'unique_code', 'issued_at', 'used_at', 'expire_at',
                            'used_order', 'discount_amount', 'created_at', 'updated_at']


class PromotionSerializer(serializers.ModelSerializer):
    promotion_type_display = serializers.CharField(source='get_promotion_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = Promotion
        fields = ['id', 'name', 'promotion_type', 'promotion_type_display',
                  'description', 'banner', 'cover_image', 'promo_code',
                  'discount_percentage', 'discount_amount', 'max_discount',
                  'min_order_amount', 'min_tickets', 'start_time', 'end_time',
                  'max_participants', 'current_participants', 'max_usage_per_user',
                  'status', 'status_display', 'is_new_user_only', 'is_member_only',
                  'is_auto_apply', 'terms', 'rules', 'sort_order', 'is_featured',
                  'is_popup', 'created_by', 'created_at', 'updated_at']
        read_only_fields = ['id', 'promo_code', 'current_participants', 'status',
                            'created_by', 'created_at', 'updated_at']


class PromotionParticipationSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    promotion_name = serializers.CharField(source='promotion.name', read_only=True)
    promotion_type = serializers.CharField(source='promotion.promotion_type', read_only=True)
    
    class Meta:
        model = PromotionParticipation
        fields = ['id', 'promotion', 'promotion_name', 'promotion_type', 'user',
                  'status', 'status_display', 'participation_count', 'participation_data',
                  'reward_given', 'reward_type', 'reward_value', 'reward_issued_at',
                  'related_order', 'discount_amount', 'notes', 'created_at', 'updated_at']
        read_only_fields = ['id', 'status', 'reward_given', 'reward_issued_at',
                            'created_at', 'updated_at']


class NotificationSerializer(serializers.ModelSerializer):
    notification_type_display = serializers.CharField(source='get_notification_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = Notification
        fields = ['id', 'title', 'content', 'notification_type', 'notification_type_display',
                  'is_broadcast', 'is_popup', 'is_sms', 'is_push', 'is_email',
                  'status', 'status_display', 'scheduled_time', 'sent_time',
                  'related_order', 'related_promotion', 'related_coupon',
                  'action_url', 'action_text', 'image', 'sent_count', 'read_count',
                  'click_count', 'created_by', 'created_at', 'updated_at']
        read_only_fields = ['id', 'status', 'sent_time', 'sent_count', 'read_count',
                            'click_count', 'created_by', 'created_at', 'updated_at']


class UserNotificationSerializer(serializers.ModelSerializer):
    notification_title = serializers.CharField(source='notification.title', read_only=True)
    notification_content = serializers.CharField(source='notification.content', read_only=True)
    notification_type = serializers.CharField(source='notification.notification_type', read_only=True)
    notification_action_url = serializers.URLField(source='notification.action_url', read_only=True, allow_null=True)
    notification_image = serializers.ImageField(source='notification.image', read_only=True)
    notification_created_at = serializers.DateTimeField(source='notification.created_at', read_only=True)
    
    class Meta:
        model = UserNotification
        fields = ['id', 'notification', 'notification_title', 'notification_content',
                  'notification_type', 'notification_action_url', 'notification_image',
                  'notification_created_at', 'user', 'is_read', 'read_time',
                  'is_clicked', 'click_time', 'is_deleted', 'deleted_time',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'notification', 'user', 'created_at', 'updated_at']


class CouponRedeemSerializer(serializers.Serializer):
    coupon_code = serializers.CharField(required=True, max_length=20)
    order_amount = serializers.DecimalField(required=True, max_digits=12, decimal_places=2, min_value=Decimal('0.00'))
    ticket_count = serializers.IntegerField(required=False, default=0, min_value=0)


class CouponClaimSerializer(serializers.Serializer):
    coupon_id = serializers.UUIDField(required=True)
