from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import (
    DailySalesReport, MovieSalesReport, CinemaSalesReport,
    UserBehaviorLog, ConversionFunnel, RetentionAnalysis, SystemPerformanceLog
)

User = get_user_model()


class DailySalesReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailySalesReport
        fields = ['id', 'date', 'total_orders', 'total_tickets', 'total_amount',
                  'total_discount', 'actual_amount', 'new_users', 'active_users',
                  'paying_users', 'average_order_value', 'conversion_rate', 'refund_rate',
                  'refund_orders', 'refund_amount', 'coupon_used_count', 'coupon_discount_amount',
                  'membership_income', 'member_orders', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class MovieSalesReportSerializer(serializers.ModelSerializer):
    movie_title = serializers.CharField(source='movie.title', read_only=True)
    movie_poster = serializers.ImageField(source='movie.poster', read_only=True)
    
    class Meta:
        model = MovieSalesReport
        fields = ['id', 'movie', 'movie_title', 'movie_poster', 'date', 'total_orders',
                  'total_tickets', 'total_amount', 'actual_amount', 'average_ticket_price',
                  'occupancy_rate', 'new_viewers', 'repeat_viewers', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class CinemaSalesReportSerializer(serializers.ModelSerializer):
    cinema_name = serializers.CharField(source='cinema.name', read_only=True)
    cinema_city = serializers.CharField(source='cinema.city', read_only=True)
    
    class Meta:
        model = CinemaSalesReport
        fields = ['id', 'cinema', 'cinema_name', 'cinema_city', 'date', 'total_orders',
                  'total_tickets', 'total_amount', 'actual_amount', 'average_ticket_price',
                  'average_occupancy_rate', 'peak_hour_sales', 'peak_hour_tickets',
                  'member_sales', 'member_tickets', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class UserBehaviorLogSerializer(serializers.ModelSerializer):
    action_type_display = serializers.CharField(source='get_action_type_display', read_only=True)
    username = serializers.CharField(source='user.username', read_only=True, allow_null=True)
    
    class Meta:
        model = UserBehaviorLog
        fields = ['id', 'user', 'username', 'session_id', 'action_type', 'action_type_display',
                  'action_target', 'target_id', 'page_url', 'page_title', 'referrer_url',
                  'search_keyword', 'search_filters', 'device_info', 'browser_info',
                  'location_info', 'ip_address', 'user_agent', 'extra_data', 'action_duration',
                  'scroll_depth', 'created_at']
        read_only_fields = ['id', 'created_at']


class ConversionFunnelSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConversionFunnel
        fields = ['id', 'name', 'date', 'steps', 'total_users', 'step_1_users', 'step_2_users',
                  'step_3_users', 'step_4_users', 'step_5_users', 'conversion_rate_1_to_2',
                  'conversion_rate_2_to_3', 'conversion_rate_3_to_4', 'conversion_rate_4_to_5',
                  'overall_conversion_rate', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class RetentionAnalysisSerializer(serializers.ModelSerializer):
    retention_type_display = serializers.CharField(source='get_retention_type_display', read_only=True)
    
    class Meta:
        model = RetentionAnalysis
        fields = ['id', 'cohort_date', 'retention_type', 'retention_type_display',
                  'new_users', 'retained_users', 'retention_rate', 'active_users',
                  'paying_users', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class SystemPerformanceLogSerializer(serializers.ModelSerializer):
    performance_type_display = serializers.CharField(source='get_performance_type_display', read_only=True)
    username = serializers.CharField(source='user.username', read_only=True, allow_null=True)
    
    class Meta:
        model = SystemPerformanceLog
        fields = ['id', 'performance_type', 'performance_type_display', 'endpoint', 'method',
                  'response_time_ms', 'query_count', 'query_time_ms', 'user', 'username',
                  'session_id', 'ip_address', 'user_agent', 'is_error', 'error_message',
                  'error_type', 'extra_data', 'created_at']
        read_only_fields = ['id', 'created_at']


class DashboardSummarySerializer(serializers.Serializer):
    today_orders = serializers.IntegerField()
    today_tickets = serializers.IntegerField()
    today_revenue = serializers.DecimalField(max_digits=12, decimal_places=2)
    today_new_users = serializers.IntegerField()
    
    week_orders = serializers.IntegerField()
    week_tickets = serializers.IntegerField()
    week_revenue = serializers.DecimalField(max_digits=12, decimal_places=2)
    week_new_users = serializers.IntegerField()
    
    month_orders = serializers.IntegerField()
    month_tickets = serializers.IntegerField()
    month_revenue = serializers.DecimalField(max_digits=12, decimal_places=2)
    month_new_users = serializers.IntegerField()
    
    total_members = serializers.IntegerField()
    active_members = serializers.IntegerField()
    conversion_rate = serializers.DecimalField(max_digits=5, decimal_places=2)
    average_order_value = serializers.DecimalField(max_digits=10, decimal_places=2)
    
    top_movies = serializers.ListField(child=serializers.DictField())
    top_cinemas = serializers.ListField(child=serializers.DictField())


class SalesTrendSerializer(serializers.Serializer):
    date = serializers.DateField()
    orders = serializers.IntegerField()
    tickets = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=12, decimal_places=2)
    new_users = serializers.IntegerField()


class UserGrowthSerializer(serializers.Serializer):
    date = serializers.DateField()
    new_users = serializers.IntegerField()
    active_users = serializers.IntegerField()
    total_users = serializers.IntegerField()
