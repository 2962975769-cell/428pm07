from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db import transaction
from decimal import Decimal
import logging

from .models import (
    MembershipLevel, MembershipCard, PointsTransaction, ExperienceTransaction,
    MembershipBenefit, LevelBenefit, MembershipUpgradeRule, MemberBenefitUsage
)
from .serializers import (
    MembershipLevelSerializer, MembershipCardSerializer, PointsTransactionSerializer,
    ExperienceTransactionSerializer, MembershipBenefitSerializer, LevelBenefitSerializer,
    MembershipUpgradeRuleSerializer, MemberBenefitUsageSerializer
)
from users.permissions import IsAdmin, IsCinemaManager, IsOwnerOrAdmin

logger = logging.getLogger(__name__)


class MembershipLevelViewSet(viewsets.ModelViewSet):
    queryset = MembershipLevel.objects.all()
    serializer_class = MembershipLevelSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['level_type', 'is_active']
    search_fields = ['name', 'description']
    ordering_fields = ['sort_order', 'min_experience', 'created_at']
    ordering = ['sort_order', 'min_experience']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [AllowAny()]
        return [IsAdmin()]
    
    @action(detail=False, methods=['get'])
    def active(self, request):
        queryset = self.get_queryset().filter(is_active=True).order_by('sort_order')
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class MembershipCardViewSet(viewsets.ModelViewSet):
    queryset = MembershipCard.objects.all()
    serializer_class = MembershipCardSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['level', 'status']
    search_fields = ['card_number', 'user__username', 'user__phone']
    ordering_fields = ['join_date', 'total_spent', 'created_at']
    ordering = ['-created_at']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [IsAuthenticated()]
        elif self.action in ['my_card', 'upgrade', 'redeem_points', 'use_benefit']:
            return [IsAuthenticated()]
        return [IsAdmin()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_staff_user:
            queryset = queryset.filter(user=user)
        
        return queryset
    
    @action(detail=False, methods=['get'])
    def my_card(self, request):
        try:
            card = MembershipCard.objects.get(user=request.user)
            serializer = self.get_serializer(card)
            return Response(serializer.data)
        except MembershipCard.DoesNotExist:
            from membership.models import MembershipLevel
            regular_level = MembershipLevel.objects.filter(level_type='regular').first()
            if regular_level:
                card = MembershipCard.objects.create(
                    user=request.user,
                    level=regular_level,
                    status='active'
                )
                serializer = self.get_serializer(card)
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            return Response({'error': '无法创建会员卡'}, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def upgrade(self, request, pk=None):
        card = self.get_object()
        
        if card.user != request.user and not request.user.is_admin:
            return Response({'error': '无权操作此会员卡'}, status=status.HTTP_403_FORBIDDEN)
        
        target_level_id = request.data.get('target_level_id')
        if not target_level_id:
            return Response({'error': '请指定目标等级'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            target_level = MembershipLevel.objects.get(id=target_level_id, is_active=True)
        except MembershipLevel.DoesNotExist:
            return Response({'error': '目标等级不存在'}, status=status.HTTP_404_NOT_FOUND)
        
        try:
            upgrade_rule = MembershipUpgradeRule.objects.get(from_level=card.level, to_level=target_level, is_active=True)
        except MembershipUpgradeRule.DoesNotExist:
            return Response({'error': '无法升级到此等级'}, status=status.HTTP_400_BAD_REQUEST)
        
        if card.total_experience < upgrade_rule.required_experience:
            return Response({
                'error': '经验值不足',
                'required': upgrade_rule.required_experience,
                'current': card.total_experience
            }, status=status.HTTP_400_BAD_REQUEST)
        
        old_level = card.level
        card.level = target_level
        card.current_experience = card.total_experience - upgrade_rule.required_experience
        card.save()
        
        ExperienceTransaction.objects.create(
            membership_card=card,
            user=request.user,
            transaction_type='level_up',
            experience=upgrade_rule.required_experience,
            experience_before=card.total_experience + upgrade_rule.required_experience,
            experience_after=card.total_experience,
            level_before=old_level,
            level_after=target_level,
            description=f'从 {old_level.name} 升级到 {target_level.name}'
        )
        
        if upgrade_rule.upgrade_bonus > 0:
            card.available_points += upgrade_rule.upgrade_bonus
            card.total_points += upgrade_rule.upgrade_bonus
            card.save()
            
            PointsTransaction.objects.create(
                membership_card=card,
                user=request.user,
                transaction_type='bonus',
                points=upgrade_rule.upgrade_bonus,
                points_before=card.available_points - upgrade_rule.upgrade_bonus,
                points_after=card.available_points,
                reason='升级奖励',
                description=upgrade_rule.upgrade_bonus_description or '升级奖励积分'
            )
        
        logger.info(f"会员卡升级成功: {card.card_number}, 从 {old_level.name} 升级到 {target_level.name}")
        
        return Response({
            'message': '升级成功',
            'card': MembershipCardSerializer(card, context={'request': request}).data
        })
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def redeem_points(self, request, pk=None):
        card = self.get_object()
        
        if card.user != request.user and not request.user.is_admin:
            return Response({'error': '无权操作此会员卡'}, status=status.HTTP_403_FORBIDDEN)
        
        points = request.data.get('points', 0)
        if points <= 0:
            return Response({'error': '请指定要兑换的积分数量'}, status=status.HTTP_400_BAD_REQUEST)
        
        if card.available_points < points:
            return Response({
                'error': '积分不足',
                'required': points,
                'current': card.available_points
            }, status=status.HTTP_400_BAD_REQUEST)
        
        card.available_points -= points
        card.save()
        
        PointsTransaction.objects.create(
            membership_card=card,
            user=request.user,
            transaction_type='spent',
            points=points,
            points_before=card.available_points + points,
            points_after=card.available_points,
            reason='积分兑换',
            description=request.data.get('description', '积分兑换消费')
        )
        
        logger.info(f"积分兑换: {card.card_number}, 兑换积分: {points}")
        
        return Response({
            'message': '积分兑换成功',
            'remaining_points': card.available_points,
            'card': MembershipCardSerializer(card, context={'request': request}).data
        })
    
    @action(detail=True, methods=['get'])
    def available_benefits(self, request, pk=None):
        card = self.get_object()
        
        level_benefits = LevelBenefit.objects.filter(
            level=card.level,
            is_active=True
        ).select_related('benefit')
        
        benefits = []
        for lb in level_benefits:
            benefit_data = MembershipBenefitSerializer(lb.benefit).data
            benefit_data['custom_value'] = float(lb.custom_value) if lb.custom_value else None
            benefit_data['custom_max_usage'] = lb.custom_max_usage
            benefits.append(benefit_data)
        
        return Response(benefits)


class PointsTransactionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PointsTransaction.objects.all()
    serializer_class = PointsTransactionSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['transaction_type', 'status']
    search_fields = ['transaction_id', 'reason', 'description']
    ordering_fields = ['created_at', 'points']
    ordering = ['-created_at']
    
    def get_permissions(self):
        return [IsAuthenticated()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_admin:
            queryset = queryset.filter(user=user)
        
        membership_card_id = self.request.query_params.get('membership_card')
        if membership_card_id:
            queryset = queryset.filter(membership_card_id=membership_card_id)
        
        return queryset
    
    @action(detail=False, methods=['get'])
    def my_transactions(self, request):
        queryset = self.get_queryset().filter(user=request.user)
        
        transaction_type = request.query_params.get('type')
        if transaction_type:
            if transaction_type == 'earned':
                queryset = queryset.filter(transaction_type__in=['earned', 'bonus', 'promotion'])
            elif transaction_type == 'spent':
                queryset = queryset.filter(transaction_type__in=['spent', 'expired'])
        
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class ExperienceTransactionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ExperienceTransaction.objects.all()
    serializer_class = ExperienceTransactionSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['transaction_type']
    search_fields = ['reason', 'description']
    ordering_fields = ['created_at', 'experience']
    ordering = ['-created_at']
    
    def get_permissions(self):
        return [IsAuthenticated()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_admin:
            queryset = queryset.filter(user=user)
        
        membership_card_id = self.request.query_params.get('membership_card')
        if membership_card_id:
            queryset = queryset.filter(membership_card_id=membership_card_id)
        
        return queryset


class MembershipBenefitViewSet(viewsets.ModelViewSet):
    queryset = MembershipBenefit.objects.all()
    serializer_class = MembershipBenefitSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['benefit_type', 'is_active']
    search_fields = ['name', 'description']
    ordering_fields = ['sort_order', 'created_at']
    ordering = ['sort_order', '-created_at']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [AllowAny()]
        return [IsAdmin()]


class LevelBenefitViewSet(viewsets.ModelViewSet):
    queryset = LevelBenefit.objects.all()
    serializer_class = LevelBenefitSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['level', 'benefit', 'is_active']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [AllowAny()]
        return [IsAdmin()]


class MembershipUpgradeRuleViewSet(viewsets.ModelViewSet):
    queryset = MembershipUpgradeRule.objects.all()
    serializer_class = MembershipUpgradeRuleSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['from_level', 'to_level', 'is_active']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [AllowAny()]
        return [IsAdmin()]


class MemberBenefitUsageViewSet(viewsets.ModelViewSet):
    queryset = MemberBenefitUsage.objects.all()
    serializer_class = MemberBenefitUsageSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['benefit', 'status']
    search_fields = ['notes']
    ordering_fields = ['usage_date', 'created_at']
    ordering = ['-created_at']
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [IsAuthenticated()]
        return [IsAdmin()]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not user.is_staff_user:
            queryset = queryset.filter(user=user)
        
        return queryset
