import uuid
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple
from decimal import Decimal
from enum import Enum
import threading

logger = logging.getLogger(__name__)


class GroupTicketStatus(Enum):
    """团体票状态"""
    PENDING = 'pending'
    CONFIRMED = 'confirmed'
    PARTIALLY_USED = 'partially_used'
    FULLY_USED = 'fully_used'
    EXPIRED = 'expired'
    CANCELLED = 'cancelled'
    REFUNDED = 'refunded'


@dataclass
class GroupTicketTier:
    """团体票阶梯定价"""
    min_tickets: int
    max_tickets: Optional[int]
    discount_percent: Decimal
    description: str


class GroupTicketManager:
    """
    团体票管理器
    支持团体票购买、使用、管理
    """
    
    _instance = None
    _lock = threading.Lock()
    
    DEFAULT_GROUP_TIERS = [
        GroupTicketTier(
            min_tickets=10,
            max_tickets=29,
            discount_percent=Decimal('5.00'),
            description='10-29张，95折'
        ),
        GroupTicketTier(
            min_tickets=30,
            max_tickets=49,
            discount_percent=Decimal('10.00'),
            description='30-49张，9折'
        ),
        GroupTicketTier(
            min_tickets=50,
            max_tickets=99,
            discount_percent=Decimal('15.00'),
            description='50-99张，85折'
        ),
        GroupTicketTier(
            min_tickets=100,
            max_tickets=None,
            discount_percent=Decimal('20.00'),
            description='100张以上，8折'
        )
    ]
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._custom_tiers = {}
        return cls._instance
    
    def set_group_tiers(self, cinema_id: str, tiers: List[GroupTicketTier]):
        """设置影院自定义团体票阶梯"""
        self._custom_tiers[cinema_id] = sorted(tiers, key=lambda x: x.min_tickets)
    
    def get_group_tier(
        self,
        ticket_count: int,
        cinema_id: Optional[str] = None
    ) -> Optional[GroupTicketTier]:
        """
        获取适用的团体票阶梯
        """
        tiers = self.DEFAULT_GROUP_TIERS
        if cinema_id and cinema_id in self._custom_tiers:
            tiers = self._custom_tiers[cinema_id]
        
        for tier in reversed(tiers):
            if ticket_count >= tier.min_tickets:
                if tier.max_tickets is None or ticket_count <= tier.max_tickets:
                    return tier
        
        return None
    
    def calculate_group_discount(
        self,
        base_price: Decimal,
        ticket_count: int,
        cinema_id: Optional[str] = None
    ) -> Tuple[Decimal, Decimal, Optional[GroupTicketTier]]:
        """
        计算团体票折扣
        :return: (原价, 优惠后价格, 适用阶梯)
        """
        original_amount = base_price * Decimal(ticket_count)
        
        tier = self.get_group_tier(ticket_count, cinema_id)
        
        if tier is None:
            return original_amount, original_amount, None
        
        discount_multiplier = (Decimal('100.00') - tier.discount_percent) / Decimal('100.00')
        discounted_amount = original_amount * discount_multiplier
        
        return original_amount, discounted_amount, tier
    
    def validate_group_ticket_usage(
        self,
        group_ticket: Any,
        usage_count: int
    ) -> Tuple[bool, str]:
        """
        验证团体票使用
        """
        if group_ticket.status not in ['pending', 'confirmed', 'partially_used']:
            return False, f"团体票状态不正确: {group_ticket.status}"
        
        remaining = group_ticket.total_count - group_ticket.used_count
        
        if usage_count > remaining:
            return False, f"剩余票数不足，剩余: {remaining}, 尝试使用: {usage_count}"
        
        if group_ticket.expire_time and datetime.now() > group_ticket.expire_time:
            return False, "团体票已过期"
        
        return True, "验证通过"


class SpecialShowtimeManager:
    """
    特殊场次管理器
    管理首映、点映、明星见面会等特殊场次
    """
    
    _instance = None
    _lock = threading.Lock()
    
    SPECIAL_SHOWTYPE_CONFIG = {
        'premiere': {
            'name': '首映礼',
            'icon': '🎬',
            'tags': ['special', 'limited'],
            'refund_allowed': False,
            'change_allowed': False,
            'price_multiplier': Decimal('1.50'),
            'seat_limit': 2,
            'advance_sale_days': 7,
            'description': '电影首映礼，明星到场'
        },
        'preview': {
            'name': '点映场',
            'icon': '🎞️',
            'tags': ['special', 'early'],
            'refund_allowed': True,
            'change_allowed': True,
            'price_multiplier': Decimal('1.20'),
            'seat_limit': 4,
            'advance_sale_days': 3,
            'refund_hours_before': 72,
            'description': '提前点映场'
        },
        'star_meeting': {
            'name': '明星见面会',
            'icon': '⭐',
            'tags': ['special', 'exclusive'],
            'refund_allowed': False,
            'change_allowed': False,
            'price_multiplier': Decimal('2.00'),
            'seat_limit': 2,
            'advance_sale_days': 10,
            'description': '明星见面会场次'
        },
        'vip_screening': {
            'name': 'VIP专场',
            'icon': '👑',
            'tags': ['vip', 'special'],
            'refund_allowed': True,
            'change_allowed': True,
            'price_multiplier': Decimal('1.30'),
            'seat_limit': 4,
            'advance_sale_days': 5,
            'refund_hours_before': 24,
            'description': 'VIP会员专享场'
        },
        'marathon': {
            'name': '电影马拉松',
            'icon': '🏃',
            'tags': ['special', 'marathon'],
            'refund_allowed': True,
            'change_allowed': False,
            'price_multiplier': Decimal('0.80'),
            'seat_limit': 6,
            'advance_sale_days': 7,
            'refund_hours_before': 48,
            'description': '连映多场电影'
        },
        'festival': {
            'name': '电影节展映',
            'icon': '🏆',
            'tags': ['festival', 'special'],
            'refund_allowed': False,
            'change_allowed': False,
            'price_multiplier': Decimal('1.00'),
            'seat_limit': 4,
            'advance_sale_days': 14,
            'description': '电影节官方展映'
        },
        'midnight': {
            'name': '零点场',
            'icon': '🌙',
            'tags': ['midnight', 'special'],
            'refund_allowed': True,
            'change_allowed': True,
            'price_multiplier': Decimal('0.90'),
            'seat_limit': 6,
            'advance_sale_days': 3,
            'refund_hours_before': 12,
            'description': '午夜首映场'
        },
        'morning': {
            'name': '早场特惠',
            'icon': '🌅',
            'tags': ['discount', 'morning'],
            'refund_allowed': True,
            'change_allowed': True,
            'price_multiplier': Decimal('0.70'),
            'seat_limit': 10,
            'advance_sale_days': 7,
            'refund_hours_before': 4,
            'description': '早场特惠场次'
        }
    }
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._custom_config = {}
        return cls._instance
    
    def get_special_showtype_config(self, showtype: str) -> Optional[Dict]:
        """获取特殊场次配置"""
        return self.SPECIAL_SHOWTYPE_CONFIG.get(showtype)
    
    def is_special_showtime(self, showtime: Any) -> Tuple[bool, Optional[str], Optional[Dict]]:
        """
        检查是否为特殊场次
        """
        showtype = getattr(showtime, 'showtype', None)
        if showtype and showtype in self.SPECIAL_SHOWTYPE_CONFIG:
            return True, showtype, self.SPECIAL_SHOWTYPE_CONFIG[showtype]
        
        tags = getattr(showtime, 'tags', [])
        for tag in tags:
            if tag in self.SPECIAL_SHOWTYPE_CONFIG:
                return True, tag, self.SPECIAL_SHOWTYPE_CONFIG[tag]
        
        return False, None, None
    
    def calculate_special_price(
        self,
        base_price: Decimal,
        showtime: Any
    ) -> Tuple[Decimal, Optional[str]]:
        """
        计算特殊场次价格
        """
        is_special, showtype, config = self.is_special_showtime(showtime)
        
        if not is_special or not config:
            return base_price, None
        
        multiplier = config.get('price_multiplier', Decimal('1.00'))
        special_price = base_price * multiplier
        
        return special_price, showtype
    
    def can_book_special(
        self,
        showtime: Any,
        ticket_count: int,
        current_time: Optional[datetime] = None
    ) -> Tuple[bool, str]:
        """
        检查是否可以预订特殊场次
        """
        is_special, showtype, config = self.is_special_showtime(showtime)
        
        if not is_special:
            return True, "普通场次，可正常预订"
        
        if current_time is None:
            current_time = datetime.now()
        
        seat_limit = config.get('seat_limit', 10)
        if ticket_count > seat_limit:
            return False, f"{config['name']}每单最多可订{seat_limit}张"
        
        advance_days = config.get('advance_sale_days', 7)
        sale_start = showtime.start_time - timedelta(days=advance_days)
        
        if current_time < sale_start:
            days_until_sale = (sale_start - current_time).days + 1
            return False, f"{config['name']}提前{advance_days}天开售，{days_until_sale}天后开售"
        
        return True, f"{config['name']}，可预订{ticket_count}张"
    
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
        
        if not config.get('refund_allowed', False):
            return False, f"{config['name']}不支持退票"
        
        if current_time is None:
            current_time = datetime.now()
        
        refund_hours = config.get('refund_hours_before', 24)
        hours_before_show = (showtime.start_time - current_time).total_seconds() / 3600
        
        if hours_before_show < refund_hours:
            return False, f"{config['name']}需在开场前{refund_hours}小时以上申请退票"
        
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
        
        if not config.get('change_allowed', False):
            return False, f"{config['name']}不支持改签"
        
        if current_time is None:
            current_time = datetime.now()
        
        refund_hours = config.get('refund_hours_before', 24)
        hours_before_show = (showtime.start_time - current_time).total_seconds() / 3600
        
        if hours_before_show < refund_hours:
            return False, f"{config['name']}需在开场前{refund_hours}小时以上申请改签"
        
        return True, f"{config['name']}可以改签"


class ShowtimeExtensionManager:
    """
    场次扩展管理器
    管理场次的特殊属性、区域定价等
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._region_pricing = {}
        return cls._instance
    
    def set_region_pricing(
        self,
        cinema_id: str,
        region: str,
        base_price: Decimal,
        vip_price: Optional[Decimal] = None,
        premium_price: Optional[Decimal] = None
    ):
        """
        设置区域定价
        """
        key = f"{cinema_id}:{region}"
        self._region_pricing[key] = {
            'base_price': base_price,
            'vip_price': vip_price,
            'premium_price': premium_price
        }
    
    def get_showtime_price(
        self,
        showtime: Any,
        seat_type: str = 'regular',
        region: Optional[str] = None
    ) -> Decimal:
        """
        获取场次价格（考虑区域定价）
        """
        if region:
            cinema_id = str(showtime.cinema_id)
            key = f"{cinema_id}:{region}"
            if key in self._region_pricing:
                region_config = self._region_pricing[key]
                if seat_type == 'regular':
                    return region_config['base_price']
                elif seat_type == 'vip' and region_config.get('vip_price'):
                    return region_config['vip_price']
                elif seat_type == 'premium' and region_config.get('premium_price'):
                    return region_config['premium_price']
        
        price_map = {
            'regular': showtime.base_price,
            'vip': getattr(showtime, 'vip_price', None) or showtime.base_price,
            'couple': getattr(showtime, 'couple_price', None) or (showtime.base_price * Decimal('1.5')),
            'handicap': showtime.base_price,
            'premium': getattr(showtime, 'premium_price', None) or showtime.base_price,
        }
        return price_map.get(seat_type, showtime.base_price)


def get_group_ticket_manager() -> GroupTicketManager:
    """获取团体票管理器实例"""
    return GroupTicketManager()


def get_special_showtime_manager() -> SpecialShowtimeManager:
    """获取特殊场次管理器实例"""
    return SpecialShowtimeManager()


def get_showtime_extension_manager() -> ShowtimeExtensionManager:
    """获取场次扩展管理器实例"""
    return ShowtimeExtensionManager()
