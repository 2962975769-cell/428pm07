from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import (
    MembershipLevel, MembershipCard, PointsTransaction, ExperienceTransaction,
    MembershipBenefit, LevelBenefit, MembershipUpgradeRule, MemberBenefitUsage
)

User = get_user_model()


class MembershipLevelSerializer(serializers.ModelSerializer):
    level_type_display = serializers.CharField(source='get_level_type_display', read_only=True)
    
    class Meta:
        model = MembershipLevel
        fields = ['id', 'name', 'level_type', 'level_type_display', 'description',
                  'icon', 'color', 'min_experience', 'max_experience',
                  'discount_percentage', 'points_multiplier', 'free_tickets_per_month',
                  'free_popcorn_per_month', 'exclusive_advance_booking_days',
                  'priority_booking', 'priority_checkin', 'special_offers', 'birthday_benefits',
                  'requirements', 'benefits', 'is_active', 'sort_order',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class MembershipCardSerializer(serializers.ModelSerializer):
    level_name = serializers.CharField(source='level.name', read_only=True)
    level_icon = serializers.ImageField(source='level.icon', read_only=True)
    level_color = serializers.CharField(source='level.color', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = MembershipCard
        fields = ['id', 'card_number', 'user', 'level', 'level_name', 'level_icon',
                  'level_color', 'total_experience', 'current_experience',
                  'experience_to_next_level', 'total_points', 'available_points',
                  'frozen_points', 'expired_points', 'join_date', 'expiry_date',
                  'last_renewal_date', 'status', 'status_display', 'free_tickets_used',
                  'free_popcorn_used', 'total_orders', 'total_spent', 'total_savings',
                  'is_auto_renewal', 'auto_renewal_amount', 'notes',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'card_number', 'created_at', 'updated_at']


class PointsTransactionSerializer(serializers.ModelSerializer):
    transaction_type_display = serializers.CharField(source='get_transaction_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = PointsTransaction
        fields = ['id', 'transaction_id', 'membership_card', 'user', 'transaction_type',
                  'transaction_type_display', 'points', 'points_before', 'points_after',
                  'status', 'status_display', 'related_order', 'related_payment',
                  'reason', 'description', 'expire_date', 'operator', 'operator_notes',
                  'created_at', 'completed_at']
        read_only_fields = ['id', 'transaction_id', 'created_at', 'completed_at']


class ExperienceTransactionSerializer(serializers.ModelSerializer):
    transaction_type_display = serializers.CharField(source='get_transaction_type_display', read_only=True)
    level_before_name = serializers.CharField(source='level_before.name', read_only=True)
    level_after_name = serializers.CharField(source='level_after.name', read_only=True)
    
    class Meta:
        model = ExperienceTransaction
        fields = ['id', 'membership_card', 'user', 'transaction_type', 'transaction_type_display',
                  'experience', 'experience_before', 'experience_after',
                  'level_before', 'level_before_name', 'level_after', 'level_after_name',
                  'related_order', 'reason', 'description', 'operator', 'created_at']
        read_only_fields = ['id', 'created_at']


class MembershipBenefitSerializer(serializers.ModelSerializer):
    benefit_type_display = serializers.CharField(source='get_benefit_type_display', read_only=True)
    
    class Meta:
        model = MembershipBenefit
        fields = ['id', 'name', 'benefit_type', 'benefit_type_display', 'description',
                  'icon', 'value', 'unit', 'max_usage', 'usage_period',
                  'is_active', 'sort_order', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class LevelBenefitSerializer(serializers.ModelSerializer):
    level_name = serializers.CharField(source='level.name', read_only=True)
    benefit_name = serializers.CharField(source='benefit.name', read_only=True)
    benefit_type = serializers.CharField(source='benefit.benefit_type', read_only=True)
    
    class Meta:
        model = LevelBenefit
        fields = ['id', 'level', 'level_name', 'benefit', 'benefit_name', 'benefit_type',
                  'custom_value', 'custom_max_usage', 'is_active', 'notes',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class MembershipUpgradeRuleSerializer(serializers.ModelSerializer):
    from_level_name = serializers.CharField(source='from_level.name', read_only=True)
    to_level_name = serializers.CharField(source='to_level.name', read_only=True)
    
    class Meta:
        model = MembershipUpgradeRule
        fields = ['id', 'from_level', 'from_level_name', 'to_level', 'to_level_name',
                  'required_experience', 'required_orders', 'required_spent',
                  'upgrade_bonus', 'upgrade_bonus_description', 'is_auto_upgrade',
                  'is_active', 'notes', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class MemberBenefitUsageSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    benefit_name = serializers.CharField(source='benefit.name', read_only=True)
    benefit_type = serializers.CharField(source='benefit.benefit_type', read_only=True)
    membership_card_number = serializers.CharField(source='membership_card.card_number', read_only=True)
    order_number = serializers.CharField(source='related_order.order_number', read_only=True, allow_null=True)
    
    class Meta:
        model = MemberBenefitUsage
        fields = ['id', 'membership_card', 'membership_card_number', 'user', 'benefit',
                  'benefit_name', 'benefit_type', 'status', 'status_display',
                  'related_order', 'order_number', 'usage_date', 'expire_date',
                  'value_used', 'notes', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']
