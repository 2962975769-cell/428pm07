import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple
from decimal import Decimal
from enum import Enum
import threading

logger = logging.getLogger(__name__)


class RefundTier(Enum):
    """退票阶梯类型"""
    FREE = 'free'
    LOW = 'low'
    MEDIUM = 'medium'
    HIGH = 'high'
    NO_REFUND = 'no_refund'


class ChangeTier(Enum):
    """改签阶梯类型"""
    FREE = 'free'
    LOW = 'low'
    MEDIUM = 'medium'
    HIGH = 'high'
    NO_CHANGE = 'no_change'


@dataclass
class RefundRule:
    """退票规则"""
    tier: RefundTier
    hours_before_show: int
    fee_percentage: Decimal
    min_fee: Decimal
    max_fee: Optional[Decimal]
    description: str
    
    def calculate_fee(self, amount: Decimal) -> Decimal:
        """计算退票手续费"""
        if self.tier == RefundTier.FREE:
            return Decimal('0.00')
        if self.tier == RefundTier.NO_REFUND:
            return amount
        
        fee = amount * (self.fee_percentage / Decimal('100.00'))
        
        if self.min_fee and fee < self.min_fee:
            fee = self.min_fee
        if self.max_fee and fee > self.max_fee:
            fee = self.max_fee
        
        return fee


@dataclass
class ChangeRule:
    """改签规则"""
    tier: ChangeTier
    hours_before_show: int
    fee_percentage: Decimal
    min_fee: Decimal
    max_fee: Optional[Decimal]
    allow_change_to_same_movie: bool
    allow_change_to_different_movie: bool
    description: str
    
    def calculate_fee(self, amount: Decimal) -> Decimal:
        """计算改签手续费"""
        if self.tier == ChangeTier.FREE:
            return Decimal('0.00')
        if self.tier == ChangeTier.NO_CHANGE:
            raise Exception("该票不支持改签")
        
        fee = amount * (self.fee_percentage / Decimal('100.00'))
        
        if self.min_fee and fee < self.min_fee:
            fee = self.min_fee
        if self.max_fee and fee > self.max_fee:
            fee = self.max_fee
        
        return fee


class RefundRuleManager:
    """
    退改签规则管理器
    实现阶梯手续费与自动释放逻辑
    """
    
    _instance = None
    _lock = threading.Lock()
    
    DEFAULT_REFUND_RULES = [
        RefundRule(
            tier=RefundTier.FREE,
            hours_before_show=72,
            fee_percentage=Decimal('0.00'),
            min_fee=Decimal('0.00'),
            max_fee=None,
            description='开场前72小时以上，免费退票'
        ),
        RefundRule(
            tier=RefundTier.LOW,
            hours_before_show=48,
            fee_percentage=Decimal('5.00'),
            min_fee=Decimal('2.00'),
            max_fee=Decimal('20.00'),
            description='开场前48-72小时，5%手续费，最低2元，最高20元'
        ),
        RefundRule(
            tier=RefundTier.MEDIUM,
            hours_before_show=24,
            fee_percentage=Decimal('10.00'),
            min_fee=Decimal('5.00'),
            max_fee=Decimal('50.00'),
            description='开场前24-48小时，10%手续费，最低5元，最高50元'
        ),
        RefundRule(
            tier=RefundTier.HIGH,
            hours_before_show=2,
            fee_percentage=Decimal('20.00'),
            min_fee=Decimal('10.00'),
            max_fee=Decimal('100.00'),
            description='开场前2-24小时，20%手续费，最低10元，最高100元'
        ),
        RefundRule(
            tier=RefundTier.NO_REFUND,
            hours_before_show=0,
            fee_percentage=Decimal('100.00'),
            min_fee=Decimal('0.00'),
            max_fee=None,
            description='开场前2小时内，不可退票'
        )
    ]
    
    DEFAULT_CHANGE_RULES = [
        ChangeRule(
            tier=ChangeTier.FREE,
            hours_before_show=48,
            fee_percentage=Decimal('0.00'),
            min_fee=Decimal('0.00'),
            max_fee=None,
            allow_change_to_same_movie=True,
            allow_change_to_different_movie=True,
            description='开场前48小时以上，免费改签'
        ),
        ChangeRule(
            tier=ChangeTier.LOW,
            hours_before_show=24,
            fee_percentage=Decimal('5.00'),
            min_fee=Decimal('3.00'),
            max_fee=Decimal('30.00'),
            allow_change_to_same_movie=True,
            allow_change_to_different_movie=True,
            description='开场前24-48小时，5%手续费，最低3元，最高30元'
        ),
        ChangeRule(
            tier=ChangeTier.MEDIUM,
            hours_before_show=12,
            fee_percentage=Decimal('10.00'),
            min_fee=Decimal('5.00'),
            max_fee=Decimal('50.00'),
            allow_change_to_same_movie=True,
            allow_change_to_different_movie=False,
            description='开场前12-24小时，10%手续费，最低5元，最高50元，仅支持改签同电影'
        ),
        ChangeRule(
            tier=ChangeTier.HIGH,
            hours_before_show=2,
            fee_percentage=Decimal('15.00'),
            min_fee=Decimal('8.00'),
            max_fee=Decimal('80.00'),
            allow_change_to_same_movie=True,
            allow_change_to_different_movie=False,
            description='开场前2-12小时，15%手续费，最低8元，最高80元，仅支持改签同电影'
        ),
        ChangeRule(
            tier=ChangeTier.NO_CHANGE,
            hours_before_show=0,
            fee_percentage=Decimal('0.00'),
            min_fee=Decimal('0.00'),
            max_fee=None,
            allow_change_to_same_movie=False,
            allow_change_to_different_movie=False,
            description='开场前2小时内，不可改签'
        )
    ]
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init_rules()
        return cls._instance
    
    def _init_rules(self):
        """初始化规则"""
        self._custom_refund_rules: Dict[str, List[RefundRule]] = {}
        self._custom_change_rules: Dict[str, List[ChangeRule]] = {}
        self._seat_auto_release_rules = {
            'pending_payment_expire_minutes': 15,
            'seat_lock_expire_seconds': 600,
            'auto_check_unpaid_orders': True
        }
    
    def set_refund_rules(self, cinema_id: str, rules: List[RefundRule]):
        """设置影院自定义退票规则"""
        self._custom_refund_rules[cinema_id] = sorted(rules, key=lambda x: -x.hours_before_show)
    
    def set_change_rules(self, cinema_id: str, rules: List[ChangeRule]):
        """设置影院自定义改签规则"""
        self._custom_change_rules[cinema_id] = sorted(rules, key=lambda x: -x.hours_before_show)
    
    def get_refund_rule(
        self,
        showtime: Any,
        current_time: Optional[datetime] = None,
        cinema_id: Optional[str] = None
    ) -> RefundRule:
        """
        获取适用的退票规则
        """
        if current_time is None:
            current_time = datetime.now()
        
        hours_before_show = (showtime.start_time - current_time).total_seconds() / 3600
        
        rules = self.DEFAULT_REFUND_RULES
        if cinema_id and cinema_id in self._custom_refund_rules:
            rules = self._custom_refund_rules[cinema_id]
        
        for rule in rules:
            if hours_before_show >= rule.hours_before_show:
                return rule
        
        return rules[-1]
    
    def get_change_rule(
        self,
        showtime: Any,
        current_time: Optional[datetime] = None,
        cinema_id: Optional[str] = None
    ) -> ChangeRule:
        """
        获取适用的改签规则
        """
        if current_time is None:
            current_time = datetime.now()
        
        hours_before_show = (showtime.start_time - current_time).total_seconds() / 3600
        
        rules = self.DEFAULT_CHANGE_RULES
        if cinema_id and cinema_id in self._custom_change_rules:
            rules = self._custom_change_rules[cinema_id]
        
        for rule in rules:
            if hours_before_show >= rule.hours_before_show:
                return rule
        
        return rules[-1]
    
    def calculate_refund_fee(
        self,
        order: Any,
        showtime: Any,
        current_time: Optional[datetime] = None,
        cinema_id: Optional[str] = None
    ) -> Tuple[Decimal, RefundRule, str]:
        """
        计算退票手续费
        :return: (手续费, 规则, 说明)
        """
        rule = self.get_refund_rule(showtime, current_time, cinema_id)
        
        amount = order.actual_amount if hasattr(order, 'actual_amount') else order.total_amount
        
        if rule.tier == RefundTier.NO_REFUND:
            return amount, rule, "开场前2小时内，不可退票"
        
        fee = rule.calculate_fee(amount)
        refund_amount = amount - fee
        
        explanation = f"{rule.description}，应退金额：{refund_amount}元，手续费：{fee}元"
        
        return fee, rule, explanation
    
    def calculate_change_fee(
        self,
        order: Any,
        showtime: Any,
        current_time: Optional[datetime] = None,
        cinema_id: Optional[str] = None
    ) -> Tuple[Decimal, ChangeRule, str]:
        """
        计算改签手续费
        :return: (手续费, 规则, 说明)
        """
        rule = self.get_change_rule(showtime, current_time, cinema_id)
        
        if rule.tier == ChangeTier.NO_CHANGE:
            raise Exception("该票不支持改签")
        
        amount = order.actual_amount if hasattr(order, 'actual_amount') else order.total_amount
        
        fee = rule.calculate_fee(amount)
        
        explanation = f"{rule.description}，改签手续费：{fee}元"
        
        return fee, rule, explanation
    
    def can_refund(
        self,
        showtime: Any,
        current_time: Optional[datetime] = None,
        cinema_id: Optional[str] = None
    ) -> bool:
        """检查是否可以退票"""
        rule = self.get_refund_rule(showtime, current_time, cinema_id)
        return rule.tier != RefundTier.NO_REFUND
    
    def can_change(
        self,
        showtime: Any,
        current_time: Optional[datetime] = None,
        cinema_id: Optional[str] = None
    ) -> Tuple[bool, bool, ChangeRule]:
        """
        检查是否可以改签
        :return: (是否允许改签, 是否允许改其他电影, 规则)
        """
        rule = self.get_change_rule(showtime, current_time, cinema_id)
        can_change = rule.tier != ChangeTier.NO_CHANGE
        can_change_different = rule.allow_change_to_different_movie
        
        return can_change, can_change_different, rule


class SeatAutoReleaseManager:
    """
    座位自动释放管理器
    实现座位锁定超时自动释放、订单超时自动取消
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._running = False
                    cls._instance._release_thread = None
        return cls._instance
    
    def release_expired_seat_locks(self) -> Dict[str, int]:
        """
        释放过期的座位锁定
        :return: 释放统计
        """
        from django.utils import timezone
        from cinemas.models import SeatLock
        
        now = timezone.now()
        
        expired_locks = SeatLock.objects.filter(
            is_released=False,
            expire_time__lte=now
        )
        
        released_count = expired_locks.count()
        
        if released_count > 0:
            expired_locks.update(
                is_released=True,
                release_time=now,
                release_reason='锁定超时自动释放'
            )
            
            logger.info(f"自动释放过期座位锁定: {released_count} 个")
        
        return {
            'released_seat_locks': released_count
        }
    
    def cancel_expired_pending_orders(self) -> Dict[str, int]:
        """
        取消过期的待支付订单
        """
        from django.utils import timezone
        from bookings.models import Order, OrderActivity, OrderSeat
        from cinemas.models import SeatLock
        
        now = timezone.now()
        
        expired_orders = Order.objects.filter(
            status='pending',
            expire_time__lte=now
        )
        
        cancelled_count = 0
        
        for order in expired_orders:
            order.status = 'expired'
            order.cancelled_time = now
            order.cancel_reason = '订单超时未支付'
            order.save()
            
            OrderActivity.objects.create(
                order=order,
                activity_type='expired',
                description='订单超时未支付，自动取消',
                operator_name='系统'
            )
            
            SeatLock.objects.filter(order=order).update(
                is_released=True,
                release_time=now,
                release_reason='订单超时自动释放'
            )
            
            cancelled_count += 1
        
        if cancelled_count > 0:
            logger.info(f"自动取消过期待支付订单: {cancelled_count} 个")
        
        return {
            'cancelled_orders': cancelled_count
        }
    
    def run_auto_release_cycle(self) -> Dict:
        """
        执行自动释放周期
        """
        results = {}
        
        results.update(self.release_expired_seat_locks())
        results.update(self.cancel_expired_pending_orders())
        
        return results
    
    def start_auto_release(self, interval_seconds: int = 60):
        """
        启动自动释放线程
        """
        if self._running:
            return
        
        self._running = True
        
        def release_loop():
            import time
            while self._running:
                try:
                    self.run_auto_release_cycle()
                except Exception as e:
                    logger.error(f"自动释放周期异常: {e}")
                time.sleep(interval_seconds)
        
        self._release_thread = threading.Thread(target=release_loop, daemon=True)
        self._release_thread.start()
        logger.info("座位自动释放线程已启动")
    
    def stop_auto_release(self):
        """
        停止自动释放线程
        """
        self._running = False
        if self._release_thread:
            self._release_thread.join(timeout=5)
        logger.info("座位自动释放线程已停止")


class SpecialShowtimeRuleManager:
    """
    特殊场次规则管理器
    管理特殊场次（如首映、点映、明星见面会等）的退改签规则
    """
    
    _instance = None
    _lock = threading.Lock()
    
    SPECIAL_SHOWTYPES = {
        'premiere': {'name': '首映礼', 'refund_allowed': False, 'change_allowed': False},
        'preview': {'name': '点映场', 'refund_allowed': True, 'change_allowed': True, 'hours_before': 72},
        'star_meeting': {'name': '明星见面会', 'refund_allowed': False, 'change_allowed': False},
        'vip_screening': {'name': 'VIP专场', 'refund_allowed': True, 'change_allowed': True, 'hours_before': 24},
        'marathon': {'name': '电影马拉松', 'refund_allowed': True, 'change_allowed': False, 'hours_before': 48},
        'festival': {'name': '电影节展映', 'refund_allowed': False, 'change_allowed': False},
    }
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._custom_rules = {}
        return cls._instance
    
    def is_special_showtime(self, showtime: Any) -> Tuple[bool, Optional[str], Optional[Dict]]:
        """
        检查是否为特殊场次
        :return: (是否特殊场次, 场次类型, 规则配置)
        """
        showtype = getattr(showtime, 'showtype', None)
        
        if showtype and showtype in self.SPECIAL_SHOWTYPES:
            return True, showtype, self.SPECIAL_SHOWTYPES[showtype]
        
        tags = getattr(showtime, 'tags', [])
        for tag in tags:
            if tag in self.SPECIAL_SHOWTYPES:
                return True, tag, self.SPECIAL_SHOWTYPES[tag]
        
        return False, None, None
    
    def can_refund_special(
        self,
        showtime: Any,
        current_time: Optional[datetime] = None
    ) -> Tuple[bool, str]:
        """
        检查特殊场次是否可以退票
        """
        is_special, showtype, config = self.is_special_showtime(showtime)
        
        if not is_special:
            return True, "普通场次，按常规规则处理"
        
        if not config['refund_allowed']:
            return False, f"{config['name']}不支持退票"
        
        if current_time is None:
            current_time = datetime.now()
        
        hours_before = config.get('hours_before', 72)
        hours_before_show = (showtime.start_time - current_time).total_seconds() / 3600
        
        if hours_before_show < hours_before:
            return False, f"{config['name']}需在开场前{hours_before}小时以上申请退票"
        
        return True, f"{config['name']}可以退票"
    
    def can_change_special(
        self,
        showtime: Any,
        current_time: Optional[datetime] = None
    ) -> Tuple[bool, str]:
        """
        检查特殊场次是否可以改签
        """
        is_special, showtype, config = self.is_special_showtime(showtime)
        
        if not is_special:
            return True, "普通场次，按常规规则处理"
        
        if not config['change_allowed']:
            return False, f"{config['name']}不支持改签"
        
        if current_time is None:
            current_time = datetime.now()
        
        hours_before = config.get('hours_before', 72)
        hours_before_show = (showtime.start_time - current_time).total_seconds() / 3600
        
        if hours_before_show < hours_before:
            return False, f"{config['name']}需在开场前{hours_before}小时以上申请改签"
        
        return True, f"{config['name']}可以改签"


def get_refund_rule_manager() -> RefundRuleManager:
    """获取退改签规则管理器实例"""
    return RefundRuleManager()


def get_seat_release_manager() -> SeatAutoReleaseManager:
    """获取座位自动释放管理器实例"""
    return SeatAutoReleaseManager()


def get_special_showtime_manager() -> SpecialShowtimeRuleManager:
    """获取特殊场次规则管理器实例"""
    return SpecialShowtimeRuleManager()
