from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db.models import Sum, Count, Avg, F
from django.db.models.functions import TruncDate, TruncMonth, TruncWeek
from decimal import Decimal
from datetime import datetime, timedelta
import logging

from .models import (
    DailySalesReport, MovieSalesReport, CinemaSalesReport,
    UserBehaviorLog, ConversionFunnel, RetentionAnalysis, SystemPerformanceLog
)
from .serializers import (
    DailySalesReportSerializer, MovieSalesReportSerializer, CinemaSalesReportSerializer,
    UserBehaviorLogSerializer, ConversionFunnelSerializer, RetentionAnalysisSerializer,
    SystemPerformanceLogSerializer, DashboardSummarySerializer,
    SalesTrendSerializer, UserGrowthSerializer
)
from users.permissions import IsAdmin, IsCinemaManager

logger = logging.getLogger(__name__)


class DailySalesReportViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = DailySalesReport.objects.all()
    serializer_class = DailySalesReportSerializer
    permission_classes = [IsAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['date']
    ordering_fields = ['date', 'total_orders', 'total_amount']
    ordering = ['-date']
    
    @action(detail=False, methods=['get'])
    def summary(self, request):
        today = timezone.now().date()
        week_ago = today - timedelta(days=7)
        month_ago = today - timedelta(days=30)
        
        today_report = DailySalesReport.objects.filter(date=today).first()
        week_reports = DailySalesReport.objects.filter(date__gte=week_ago, date__lte=today)
        month_reports = DailySalesReport.objects.filter(date__gte=month_ago, date__lte=today)
        
        from django.contrib.auth import get_user_model
        User = get_user_model()
        total_users = User.objects.count()
        active_users = User.objects.filter(last_login__gte=timezone.now() - timedelta(days=7)).count()
        
        from membership.models import MembershipCard
        total_members = MembershipCard.objects.count()
        active_members = MembershipCard.objects.filter(status='active').count()
        
        data = {
            'today_orders': today_report.total_orders if today_report else 0,
            'today_tickets': today_report.total_tickets if today_report else 0,
            'today_revenue': today_report.actual_amount if today_report else Decimal('0.00'),
            'today_new_users': today_report.new_users if today_report else 0,
            
            'week_orders': week_reports.aggregate(sum=Sum('total_orders'))['sum'] or 0,
            'week_tickets': week_reports.aggregate(sum=Sum('total_tickets'))['sum'] or 0,
            'week_revenue': week_reports.aggregate(sum=Sum('actual_amount'))['sum'] or Decimal('0.00'),
            'week_new_users': week_reports.aggregate(sum=Sum('new_users'))['sum'] or 0,
            
            'month_orders': month_reports.aggregate(sum=Sum('total_orders'))['sum'] or 0,
            'month_tickets': month_reports.aggregate(sum=Sum('total_tickets'))['sum'] or 0,
            'month_revenue': month_reports.aggregate(sum=Sum('actual_amount'))['sum'] or Decimal('0.00'),
            'month_new_users': month_reports.aggregate(sum=Sum('new_users'))['sum'] or 0,
            
            'total_members': total_members,
            'active_members': active_members,
            'conversion_rate': Decimal('0.00'),
            'average_order_value': Decimal('0.00'),
            
            'top_movies': [],
            'top_cinemas': []
        }
        
        serializer = DashboardSummarySerializer(data)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def sales_trend(self, request):
        period = request.query_params.get('period', 'week')
        today = timezone.now().date()
        
        if period == 'day':
            start_date = today
            reports = DailySalesReport.objects.filter(date=start_date)
        elif period == 'week':
            start_date = today - timedelta(days=7)
            reports = DailySalesReport.objects.filter(date__gte=start_date, date__lte=today).order_by('date')
        elif period == 'month':
            start_date = today - timedelta(days=30)
            reports = DailySalesReport.objects.filter(date__gte=start_date, date__lte=today).order_by('date')
        elif period == 'year':
            start_date = today - timedelta(days=365)
            reports = DailySalesReport.objects.filter(date__gte=start_date, date__lte=today).order_by('date')
        else:
            start_date = today - timedelta(days=7)
            reports = DailySalesReport.objects.filter(date__gte=start_date, date__lte=today).order_by('date')
        
        trend_data = []
        for report in reports:
            trend_data.append({
                'date': report.date,
                'orders': report.total_orders,
                'tickets': report.total_tickets,
                'revenue': report.actual_amount,
                'new_users': report.new_users
            })
        
        serializer = SalesTrendSerializer(trend_data, many=True)
        return Response(serializer.data)


class MovieSalesReportViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MovieSalesReport.objects.all()
    serializer_class = MovieSalesReportSerializer
    permission_classes = [IsAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['movie', 'date']
    search_fields = ['movie__title']
    ordering_fields = ['date', 'total_orders', 'total_tickets', 'total_amount']
    ordering = ['-date', '-total_tickets']
    
    @action(detail=False, methods=['get'])
    def top_movies(self, request):
        limit = int(request.query_params.get('limit', 10))
        period = request.query_params.get('period', 'week')
        today = timezone.now().date()
        
        if period == 'day':
            start_date = today
        elif period == 'week':
            start_date = today - timedelta(days=7)
        elif period == 'month':
            start_date = today - timedelta(days=30)
        else:
            start_date = today - timedelta(days=7)
        
        from movies.models import Movie
        from bookings.models import Order
        
        orders = Order.objects.filter(
            status__in=['paid', 'confirmed'],
            created_at__date__gte=start_date,
            created_at__date__lte=today
        )
        
        movie_stats = {}
        for order in orders:
            movie_id = str(order.showtime.movie.id)
            if movie_id not in movie_stats:
                movie_stats[movie_id] = {
                    'id': movie_id,
                    'title': order.showtime.movie.title,
                    'poster': order.showtime.movie.poster.url if order.showtime.movie.poster else None,
                    'orders': 0,
                    'tickets': 0,
                    'revenue': Decimal('0.00')
                }
            movie_stats[movie_id]['orders'] += 1
            movie_stats[movie_id]['tickets'] += order.ticket_count
            movie_stats[movie_id]['revenue'] += order.actual_amount
        
        top_movies = sorted(movie_stats.values(), key=lambda x: x['tickets'], reverse=True)[:limit]
        
        return Response(top_movies)


class CinemaSalesReportViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CinemaSalesReport.objects.all()
    serializer_class = CinemaSalesReportSerializer
    permission_classes = [IsAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['cinema', 'date']
    search_fields = ['cinema__name', 'cinema__city']
    ordering_fields = ['date', 'total_orders', 'total_tickets', 'total_amount']
    ordering = ['-date', '-total_tickets']
    
    @action(detail=False, methods=['get'])
    def top_cinemas(self, request):
        limit = int(request.query_params.get('limit', 10))
        period = request.query_params.get('period', 'week')
        today = timezone.now().date()
        
        if period == 'day':
            start_date = today
        elif period == 'week':
            start_date = today - timedelta(days=7)
        elif period == 'month':
            start_date = today - timedelta(days=30)
        else:
            start_date = today - timedelta(days=7)
        
        from cinemas.models import Cinema
        from bookings.models import Order
        
        orders = Order.objects.filter(
            status__in=['paid', 'confirmed'],
            created_at__date__gte=start_date,
            created_at__date__lte=today
        )
        
        cinema_stats = {}
        for order in orders:
            cinema_id = str(order.showtime.cinema.id)
            if cinema_id not in cinema_stats:
                cinema_stats[cinema_id] = {
                    'id': cinema_id,
                    'name': order.showtime.cinema.name,
                    'city': order.showtime.cinema.city,
                    'orders': 0,
                    'tickets': 0,
                    'revenue': Decimal('0.00')
                }
            cinema_stats[cinema_id]['orders'] += 1
            cinema_stats[cinema_id]['tickets'] += order.ticket_count
            cinema_stats[cinema_id]['revenue'] += order.actual_amount
        
        top_cinemas = sorted(cinema_stats.values(), key=lambda x: x['tickets'], reverse=True)[:limit]
        
        return Response(top_cinemas)


class UserBehaviorLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = UserBehaviorLog.objects.all()
    serializer_class = UserBehaviorLogSerializer
    permission_classes = [IsAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['user', 'action_type', 'session_id']
    search_fields = ['page_url', 'page_title', 'search_keyword']
    ordering_fields = ['created_at', 'action_duration']
    ordering = ['-created_at']
    
    @action(detail=False, methods=['get'])
    def user_journey(self, request):
        user_id = request.query_params.get('user_id')
        session_id = request.query_params.get('session_id')
        limit = int(request.query_params.get('limit', 50))
        
        queryset = self.get_queryset()
        
        if user_id:
            queryset = queryset.filter(user_id=user_id)
        if session_id:
            queryset = queryset.filter(session_id=session_id)
        
        logs = queryset.order_by('created_at')[:limit]
        
        journey = []
        for log in logs:
            journey.append({
                'id': str(log.id),
                'action_type': log.action_type,
                'action_type_display': log.get_action_type_display(),
                'action_target': log.action_target,
                'page_url': log.page_url,
                'page_title': log.page_title,
                'search_keyword': log.search_keyword,
                'action_duration': log.action_duration,
                'created_at': log.created_at
            })
        
        return Response(journey)
    
    @action(detail=False, methods=['get'])
    def popular_pages(self, request):
        period = request.query_params.get('period', 'week')
        limit = int(request.query_params.get('limit', 20))
        today = timezone.now().date()
        
        if period == 'day':
            start_date = today
        elif period == 'week':
            start_date = today - timedelta(days=7)
        elif period == 'month':
            start_date = today - timedelta(days=30)
        else:
            start_date = today - timedelta(days=7)
        
        queryset = self.get_queryset().filter(
            action_type='page_view',
            created_at__date__gte=start_date,
            created_at__date__lte=today
        )
        
        page_stats = {}
        for log in queryset:
            page_url = log.page_url or 'unknown'
            page_title = log.page_title or 'Unknown Page'
            if page_url not in page_stats:
                page_stats[page_url] = {
                    'page_url': page_url,
                    'page_title': page_title,
                    'views': 0,
                    'unique_users': set()
                }
            page_stats[page_url]['views'] += 1
            if log.user:
                page_stats[page_url]['unique_users'].add(str(log.user.id))
        
        for page in page_stats.values():
            page['unique_users'] = len(page['unique_users'])
        
        popular_pages = sorted(page_stats.values(), key=lambda x: x['views'], reverse=True)[:limit]
        
        return Response(popular_pages)


class ConversionFunnelViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ConversionFunnel.objects.all()
    serializer_class = ConversionFunnelSerializer
    permission_classes = [IsAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['date']
    search_fields = ['name']
    ordering_fields = ['date', 'overall_conversion_rate']
    ordering = ['-date']
    
    @action(detail=False, methods=['get'])
    def current_funnel(self, request):
        today = timezone.now().date()
        
        from django.contrib.auth import get_user_model
        User = get_user_model()
        from bookings.models import Order
        from payments.models import Payment
        
        total_visitors = UserBehaviorLog.objects.filter(
            created_at__date=today,
            action_type='page_view'
        ).values('session_id').distinct().count()
        
        total_users = User.objects.filter(
            date_joined__date=today
        ).count()
        
        total_orders = Order.objects.filter(
            created_at__date=today
        ).count()
        
        paid_orders = Order.objects.filter(
            created_at__date=today,
            status__in=['paid', 'confirmed']
        ).count()
        
        check_ins = Order.objects.filter(
            showtime__start_time__date=today,
            is_checked_in=True
        ).count()
        
        funnel_data = {
            'name': f'当日转化漏斗 - {today}',
            'date': today,
            'total_users': total_visitors,
            'step_1_users': total_visitors,
            'step_2_users': total_users,
            'step_3_users': total_orders,
            'step_4_users': paid_orders,
            'step_5_users': check_ins,
            'conversion_rate_1_to_2': round((total_users / total_visitors * 100) if total_visitors > 0 else 0, 2),
            'conversion_rate_2_to_3': round((total_orders / total_users * 100) if total_users > 0 else 0, 2),
            'conversion_rate_3_to_4': round((paid_orders / total_orders * 100) if total_orders > 0 else 0, 2),
            'conversion_rate_4_to_5': round((check_ins / paid_orders * 100) if paid_orders > 0 else 0, 2),
            'overall_conversion_rate': round((check_ins / total_visitors * 100) if total_visitors > 0 else 0, 2)
        }
        
        return Response(funnel_data)


class RetentionAnalysisViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = RetentionAnalysis.objects.all()
    serializer_class = RetentionAnalysisSerializer
    permission_classes = [IsAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['cohort_date', 'retention_type']
    ordering_fields = ['cohort_date', 'retention_rate']
    ordering = ['-cohort_date', 'retention_type']
    
    @action(detail=False, methods=['get'])
    def retention_matrix(self, request):
        periods = int(request.query_params.get('periods', 7))
        
        from django.contrib.auth import get_user_model
        User = get_user_model()
        from bookings.models import Order
        
        cohorts = []
        today = timezone.now().date()
        
        for i in range(periods):
            cohort_date = today - timedelta(days=i * 7)
            cohort_end = cohort_date + timedelta(days=6)
            
            new_users = User.objects.filter(
                date_joined__date__gte=cohort_date,
                date_joined__date__lte=cohort_end
            )
            
            new_user_ids = set(new_users.values_list('id', flat=True))
            
            if not new_user_ids:
                continue
            
            cohort_data = {
                'cohort_date': cohort_date,
                'cohort_end': cohort_end,
                'new_users': len(new_user_ids),
                'retention': []
            }
            
            for week in range(periods - i):
                week_start = cohort_date + timedelta(days=week * 7)
                week_end = week_start + timedelta(days=6)
                
                if week_end > today:
                    break
                
                active_users = Order.objects.filter(
                    user_id__in=new_user_ids,
                    created_at__date__gte=week_start,
                    created_at__date__lte=week_end
                ).values('user_id').distinct().count()
                
                retention_rate = round((active_users / len(new_user_ids) * 100) if len(new_user_ids) > 0 else 0, 2)
                
                cohort_data['retention'].append({
                    'week': week,
                    'week_start': week_start,
                    'week_end': week_end,
                    'active_users': active_users,
                    'retention_rate': retention_rate
                })
            
            cohorts.append(cohort_data)
        
        return Response(cohorts)


class SystemPerformanceLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = SystemPerformanceLog.objects.all()
    serializer_class = SystemPerformanceLogSerializer
    permission_classes = [IsAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['performance_type', 'user', 'is_error', 'method']
    search_fields = ['endpoint', 'error_message', 'error_type']
    ordering_fields = ['created_at', 'response_time_ms', 'query_count']
    ordering = ['-created_at']
    
    @action(detail=False, methods=['get'])
    def api_performance(self, request):
        period = request.query_params.get('period', 'hour')
        now = timezone.now()
        
        if period == 'hour':
            start_time = now - timedelta(hours=1)
        elif period == 'day':
            start_time = now - timedelta(days=1)
        elif period == 'week':
            start_time = now - timedelta(days=7)
        else:
            start_time = now - timedelta(hours=1)
        
        queryset = self.get_queryset().filter(
            performance_type='api_response',
            created_at__gte=start_time
        )
        
        total_requests = queryset.count()
        error_requests = queryset.filter(is_error=True).count()
        error_rate = round((error_requests / total_requests * 100) if total_requests > 0 else 0, 2)
        
        avg_response = queryset.aggregate(avg=Avg('response_time_ms'))['avg'] or 0
        avg_response = round(avg_response, 2)
        
        slow_requests = queryset.filter(response_time_ms__gt=3000).count()
        slow_rate = round((slow_requests / total_requests * 100) if total_requests > 0 else 0, 2)
        
        endpoint_stats = queryset.values('endpoint', 'method').annotate(
            count=Count('id'),
            avg_response=Avg('response_time_ms'),
            error_count=Count('id', filter=Q(is_error=True))
        ).order_by('-count')[:20]
        
        return Response({
            'period': period,
            'total_requests': total_requests,
            'error_requests': error_requests,
            'error_rate': error_rate,
            'avg_response_ms': avg_response,
            'slow_requests': slow_requests,
            'slow_rate': slow_rate,
            'top_endpoints': list(endpoint_stats)
        })
    
    @action(detail=False, methods=['get'])
    def error_summary(self, request):
        period = request.query_params.get('period', 'day')
        now = timezone.now()
        
        if period == 'hour':
            start_time = now - timedelta(hours=1)
        elif period == 'day':
            start_time = now - timedelta(days=1)
        elif period == 'week':
            start_time = now - timedelta(days=7)
        else:
            start_time = now - timedelta(days=1)
        
        queryset = self.get_queryset().filter(
            is_error=True,
            created_at__gte=start_time
        )
        
        total_errors = queryset.count()
        
        error_types = queryset.values('error_type').annotate(
            count=Count('id')
        ).order_by('-count')
        
        error_messages = queryset.values('error_message').annotate(
            count=Count('id')
        ).order_by('-count')[:10]
        
        return Response({
            'period': period,
            'total_errors': total_errors,
            'error_types': list(error_types),
            'top_errors': list(error_messages)
        })
