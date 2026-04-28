import uuid
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, time
from typing import Optional, Dict, Any, List, Tuple, Set
from decimal import Decimal
from enum import Enum
import threading

logger = logging.getLogger(__name__)


class InventoryShareType(Enum):
    """库存共享类型"""
    NO_SHARE = 'no_share'
    CINEMA_GROUP = 'cinema_group'
    BRAND_WIDE = 'brand_wide'
    REGIONAL = 'regional'
    ALL_CINEMAS = 'all_cinemas'


class RegionTier(Enum):
    """区域等级"""
    TIER_1 = 'tier_1'
    TIER_2 = 'tier_2'
    TIER_3 = 'tier_3'
    TIER_4 = 'tier_4'


@dataclass
class RegionPricingConfig:
    """区域定价配置"""
    region_code: str
    region_name: str
    region_tier: RegionTier
    base_price_multiplier: Decimal
    vip_price_multiplier: Optional[Decimal]
    premium_price_multiplier: Optional[Decimal]
    peak_hours_multiplier: Decimal
    off_peak_hours_multiplier: Decimal
    applicable_cinema_ids: List[str] = field(default_factory=list)
    applicable_provinces: List[str] = field(default_factory=list)
    applicable_cities: List[str] = field(default_factory=list)


@dataclass
class CinemaGroup:
    """影院群组"""
    group_id: str
    group_name: str
    brand: str
    inventory_share_type: InventoryShareType
    region_pricing_enabled: bool = True
    member_benefits_share: bool = True
    inventory_share_threshold: int = 5
    cinema_ids: List[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class SharedInventoryPool:
    """共享库存池"""
    pool_id: str
    pool_name: str
    cinema_group_id: str
    movie_id: str
    total_seats: int
    reserved_seats: int
    available_seats: int
    allocated_cinemas: Dict[str, int] = field(default_factory=dict)
    last_updated: datetime = field(default_factory=datetime.now)


class RegionPricingManager:
    """
    区域定价管理器
    实现：
    1. 区域等级定价
    2. 峰谷时段定价
    3. 节假日定价
    4. 影院群组定价
    """
    
    _instance = None
    _lock = threading.Lock()
    
    DEFAULT_REGION_CONFIGS = {
        'CN_BJ': {
            'region_name': '北京',
            'region_tier': RegionTier.TIER_1,
            'base_price_multiplier': Decimal('1.50'),
            'vip_price_multiplier': Decimal('1.60'),
            'premium_price_multiplier': Decimal('1.40'),
            'peak_hours_multiplier': Decimal('1.30'),
            'off_peak_hours_multiplier': Decimal('0.85')
        },
        'CN_SH': {
            'region_name': '上海',
            'region_tier': RegionTier.TIER_1,
            'base_price_multiplier': Decimal('1.40'),
            'vip_price_multiplier': Decimal('1.50'),
            'premium_price_multiplier': Decimal('1.30'),
            'peak_hours_multiplier': Decimal('1.25'),
            'off_peak_hours_multiplier': Decimal('0.80')
        },
        'CN_GZ': {
            'region_name': '广州',
            'region_tier': RegionTier.TIER_2,
            'base_price_multiplier': Decimal('1.20'),
            'vip_price_multiplier': Decimal('1.30'),
            'premium_price_multiplier': Decimal('1.15'),
            'peak_hours_multiplier': Decimal('1.20'),
            'off_peak_hours_multiplier': Decimal('0.75')
        },
        'CN_SZ': {
            'region_name': '深圳',
            'region_tier': RegionTier.TIER_2,
            'base_price_multiplier': Decimal('1.25'),
            'vip_price_multiplier': Decimal('1.35'),
            'premium_price_multiplier': Decimal('1.20'),
            'peak_hours_multiplier': Decimal('1.20'),
            'off_peak_hours_multiplier': Decimal('0.75')
        },
        'DEFAULT': {
            'region_name': '默认',
            'region_tier': RegionTier.TIER_3,
            'base_price_multiplier': Decimal('1.00'),
            'vip_price_multiplier': Decimal('1.10'),
            'premium_price_multiplier': Decimal('1.05'),
            'peak_hours_multiplier': Decimal('1.15'),
            'off_peak_hours_multiplier': Decimal('0.70')
        }
    }
    
    PEAK_HOURS = [
        (time(9, 0), time(12, 0)),
        (time(18, 0), time(23, 0))
    ]
    
    WEEKEND_PEAK_MULTIPLIER = Decimal('1.10')
    HOLIDAY_PEAK_MULTIPLIER = Decimal('1.20')
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init_manager()
        return cls._instance
    
    def _init_manager(self):
        """初始化管理器"""
        self._region_configs: Dict[str, RegionPricingConfig] = {}
        self._cinema_region_map: Dict[str, str] = {}
        self._holidays: Set[str] = set()
        
        for code, config in self.DEFAULT_REGION_CONFIGS.items():
            self._region_configs[code] = RegionPricingConfig(
                region_code=code,
                **config
            )
    
    def set_cinema_region(self, cinema_id: str, region_code: str):
        """
        设置影院所属区域
        """
        with self._lock:
            self._cinema_region_map[cinema_id] = region_code
        
        if region_code in self._region_configs:
            if cinema_id not in self._region_configs[region_code].applicable_cinema_ids:
                self._region_configs[region_code].applicable_cinema_ids.append(cinema_id)
    
    def get_cinema_region(self, cinema_id: str) -> str:
        """
        获取影院所属区域
        """
        return self._cinema_region_map.get(cinema_id, 'DEFAULT')
    
    def get_region_config(self, region_code: str) -> RegionPricingConfig:
        """
        获取区域配置
        """
        return self._region_configs.get(
            region_code,
            self._region_configs['DEFAULT']
        )
    
    def is_peak_hour(self, check_time: time) -> bool:
        """
        检查是否为高峰时段
        """
        for start, end in self.PEAK_HOURS:
            if start <= check_time <= end:
                return True
        return False
    
    def is_weekend(self, check_date: datetime) -> bool:
        """
        检查是否为周末
        """
        return check_date.weekday() >= 5
    
    def is_holiday(self, check_date: datetime) -> bool:
        """
        检查是否为节假日
        """
        date_str = check_date.strftime('%Y-%m-%d')
        return date_str in self._holidays
    
    def add_holiday(self, date_str: str):
        """
        添加节假日
        """
        with self._lock:
            self._holidays.add(date_str)
    
    def remove_holiday(self, date_str: str):
        """
        移除节假日
        """
        with self._lock:
            if date_str in self._holidays:
                self._holidays.remove(date_str)
    
    def calculate_price(
        self,
        base_price: Decimal,
        cinema_id: str,
        showtime_start: datetime,
        seat_type: str = 'regular',
        is_vip_member: bool = False
    ) -> Tuple[Decimal, Dict[str, Any]]:
        """
        计算区域化价格
        :return: (最终价格, 价格明细)
        """
        region_code = self.get_cinema_region(cinema_id)
        region_config = self.get_region_config(region_code)
        
        price_details = {
            'region_code': region_code,
            'region_name': region_config.region_name,
            'base_price': float(base_price),
            'multipliers': []
        }
        
        final_price = base_price
        
        if seat_type == 'vip' and region_config.vip_price_multiplier:
            final_price = final_price * region_config.vip_price_multiplier
            price_details['multipliers'].append({
                'type': 'vip_seat',
                'multiplier': float(region_config.vip_price_multiplier)
            })
        elif seat_type == 'premium' and region_config.premium_price_multiplier:
            final_price = final_price * region_config.premium_price_multiplier
            price_details['multipliers'].append({
                'type': 'premium_seat',
                'multiplier': float(region_config.premium_price_multiplier)
            })
        else:
            final_price = final_price * region_config.base_price_multiplier
            price_details['multipliers'].append({
                'type': 'region_base',
                'multiplier': float(region_config.base_price_multiplier)
            })
        
        showtime_time = showtime_start.time()
        if self.is_peak_hour(showtime_time):
            final_price = final_price * region_config.peak_hours_multiplier
            price_details['multipliers'].append({
                'type': 'peak_hour',
                'multiplier': float(region_config.peak_hours_multiplier)
            })
            price_details['is_peak_hour'] = True
        else:
            final_price = final_price * region_config.off_peak_hours_multiplier
            price_details['multipliers'].append({
                'type': 'off_peak_hour',
                'multiplier': float(region_config.off_peak_hours_multiplier)
            })
            price_details['is_peak_hour'] = False
        
        if self.is_weekend(showtime_start):
            final_price = final_price * self.WEEKEND_PEAK_MULTIPLIER
            price_details['multipliers'].append({
                'type': 'weekend',
                'multiplier': float(self.WEEKEND_PEAK_MULTIPLIER)
            })
            price_details['is_weekend'] = True
        
        if self.is_holiday(showtime_start):
            final_price = final_price * self.HOLIDAY_PEAK_MULTIPLIER
            price_details['multipliers'].append({
                'type': 'holiday',
                'multiplier': float(self.HOLIDAY_PEAK_MULTIPLIER)
            })
            price_details['is_holiday'] = True
        
        final_price = final_price.quantize(Decimal('0.01'))
        price_details['final_price'] = float(final_price)
        
        return final_price, price_details


class InventoryShareManager:
    """
    库存共享管理器
    实现：
    1. 影院群组库存共享
    2. 动态库存分配
    3. 库存预警
    4. 跨影院调票
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init_manager()
        return cls._instance
    
    def _init_manager(self):
        """初始化管理器"""
        self._cinema_groups: Dict[str, CinemaGroup] = {}
        self._inventory_pools: Dict[str, SharedInventoryPool] = {}
        self._cinema_group_map: Dict[str, str] = {}
        self._inventory_threshold = 5
    
    def create_cinema_group(
        self,
        group_name: str,
        brand: str,
        inventory_share_type: InventoryShareType = InventoryShareType.CINEMA_GROUP,
        cinema_ids: List[str] = None
    ) -> CinemaGroup:
        """
        创建影院群组
        """
        group_id = str(uuid.uuid4())
        
        group = CinemaGroup(
            group_id=group_id,
            group_name=group_name,
            brand=brand,
            inventory_share_type=inventory_share_type,
            cinema_ids=cinema_ids or []
        )
        
        with self._lock:
            self._cinema_groups[group_id] = group
            
            for cinema_id in cinema_ids or []:
                self._cinema_group_map[cinema_id] = group_id
        
        logger.info(f"创建影院群组: {group_name}, ID: {group_id}")
        return group
    
    def add_cinema_to_group(self, group_id: str, cinema_id: str):
        """
        添加影院到群组
        """
        with self._lock:
            if group_id not in self._cinema_groups:
                raise ValueError(f"影院群组不存在: {group_id}")
            
            group = self._cinema_groups[group_id]
            
            if cinema_id not in group.cinema_ids:
                group.cinema_ids.append(cinema_id)
            
            self._cinema_group_map[cinema_id] = group_id
        
        logger.info(f"添加影院到群组: cinema={cinema_id}, group={group_id}")
    
    def remove_cinema_from_group(self, group_id: str, cinema_id: str):
        """
        从群组移除影院
        """
        with self._lock:
            if group_id in self._cinema_groups:
                group = self._cinema_groups[group_id]
                if cinema_id in group.cinema_ids:
                    group.cinema_ids.remove(cinema_id)
                
                if cinema_id in self._cinema_group_map:
                    del self._cinema_group_map[cinema_id]
        
        logger.info(f"从群组移除影院: cinema={cinema_id}, group={group_id}")
    
    def get_cinema_group(self, cinema_id: str) -> Optional[CinemaGroup]:
        """
        获取影院所属群组
        """
        group_id = self._cinema_group_map.get(cinema_id)
        if group_id:
            return self._cinema_groups.get(group_id)
        return None
    
    def get_group_cinemas(self, group_id: str) -> List[str]:
        """
        获取群组内所有影院
        """
        group = self._cinema_groups.get(group_id)
        if group:
            return list(group.cinema_ids)
        return []
    
    def create_inventory_pool(
        self,
        group_id: str,
        movie_id: str,
        pool_name: str = None,
        total_seats: int = 0
    ) -> SharedInventoryPool:
        """
        创建共享库存池
        """
        pool_id = str(uuid.uuid4())
        
        if pool_name is None:
            pool_name = f"Pool_{movie_id[:8]}_{datetime.now().strftime('%Y%m%d')}"
        
        pool = SharedInventoryPool(
            pool_id=pool_id,
            pool_name=pool_name,
            cinema_group_id=group_id,
            movie_id=movie_id,
            total_seats=total_seats,
            reserved_seats=0,
            available_seats=total_seats
        )
        
        with self._lock:
            self._inventory_pools[pool_id] = pool
        
        logger.info(f"创建库存池: {pool_name}, ID: {pool_id}")
        return pool
    
    def allocate_inventory(
        self,
        pool_id: str,
        cinema_id: str,
        seat_count: int
    ) -> bool:
        """
        从共享池分配库存到影院
        """
        with self._lock:
            pool = self._inventory_pools.get(pool_id)
            if not pool:
                logger.error(f"库存池不存在: {pool_id}")
                return False
            
            if pool.available_seats < seat_count:
                logger.warning(f"库存不足: pool={pool_id}, requested={seat_count}, available={pool.available_seats}")
                return False
            
            pool.available_seats -= seat_count
            pool.reserved_seats += seat_count
            
            if cinema_id not in pool.allocated_cinemas:
                pool.allocated_cinemas[cinema_id] = 0
            pool.allocated_cinemas[cinema_id] += seat_count
            
            pool.last_updated = datetime.now()
        
        logger.info(f"分配库存: pool={pool_id}, cinema={cinema_id}, seats={seat_count}")
        return True
    
    def return_inventory(
        self,
        pool_id: str,
        cinema_id: str,
        seat_count: int
    ) -> bool:
        """
        归还库存到共享池
        """
        with self._lock:
            pool = self._inventory_pools.get(pool_id)
            if not pool:
                return False
            
            allocated = pool.allocated_cinemas.get(cinema_id, 0)
            if allocated < seat_count:
                logger.warning(f"归还库存超过已分配: cinema={cinema_id}, allocated={allocated}, returning={seat_count}")
                return False
            
            pool.available_seats += seat_count
            pool.reserved_seats -= seat_count
            pool.allocated_cinemas[cinema_id] -= seat_count
            
            if pool.allocated_cinemas[cinema_id] == 0:
                del pool.allocated_cinemas[cinema_id]
            
            pool.last_updated = datetime.now()
        
        logger.info(f"归还库存: pool={pool_id}, cinema={cinema_id}, seats={seat_count}")
        return True
    
    def transfer_inventory(
        self,
        pool_id: str,
        from_cinema_id: str,
        to_cinema_id: str,
        seat_count: int
    ) -> bool:
        """
        跨影院调票
        """
        with self._lock:
            pool = self._inventory_pools.get(pool_id)
            if not pool:
                return False
            
            from_allocated = pool.allocated_cinemas.get(from_cinema_id, 0)
            if from_allocated < seat_count:
                logger.warning(f"调票库存不足: from={from_cinema_id}, allocated={from_allocated}, requested={seat_count}")
                return False
            
            pool.allocated_cinemas[from_cinema_id] -= seat_count
            if pool.allocated_cinemas[from_cinema_id] == 0:
                del pool.allocated_cinemas[from_cinema_id]
            
            if to_cinema_id not in pool.allocated_cinemas:
                pool.allocated_cinemas[to_cinema_id] = 0
            pool.allocated_cinemas[to_cinema_id] += seat_count
            
            pool.last_updated = datetime.now()
        
        logger.info(f"跨影院调票: pool={pool_id}, from={from_cinema_id}, to={to_cinema_id}, seats={seat_count}")
        return True
    
    def get_inventory_status(self, pool_id: str) -> Optional[Dict]:
        """
        获取库存池状态
        """
        pool = self._inventory_pools.get(pool_id)
        if not pool:
            return None
        
        return {
            'pool_id': pool.pool_id,
            'pool_name': pool.pool_name,
            'cinema_group_id': pool.cinema_group_id,
            'movie_id': pool.movie_id,
            'total_seats': pool.total_seats,
            'reserved_seats': pool.reserved_seats,
            'available_seats': pool.available_seats,
            'allocated_cinemas': dict(pool.allocated_cinemas),
            'last_updated': pool.last_updated.isoformat()
        }
    
    def check_inventory_alert(self, pool_id: str) -> List[Tuple[str, str, int]]:
        """
        检查库存预警
        :return: [(影院ID, 预警类型, 剩余座位数)]
        """
        pool = self._inventory_pools.get(pool_id)
        if not pool:
            return []
        
        alerts = []
        
        if pool.available_seats <= self._inventory_threshold:
            alerts.append(('pool', 'pool_low_inventory', pool.available_seats))
        
        for cinema_id, allocated in pool.allocated_cinemas.items():
            if allocated <= self._inventory_threshold:
                alerts.append((cinema_id, 'cinema_low_inventory', allocated))
        
        return alerts
    
    def find_available_share(
        self,
        cinema_id: str,
        movie_id: str,
        requested_seats: int,
        showtime_start: datetime
    ) -> List[Dict]:
        """
        查找可用的共享库存
        :return: [(群组ID, 影院ID, 可用座位数, 距离)]
        """
        group = self.get_cinema_group(cinema_id)
        if not group:
            return []
        
        if group.inventory_share_type == InventoryShareType.NO_SHARE:
            return []
        
        available_shares = []
        
        for pool_id, pool in self._inventory_pools.items():
            if pool.movie_id != movie_id:
                continue
            
            if pool.cinema_group_id != group.group_id:
                continue
            
            if pool.available_seats >= requested_seats:
                available_shares.append({
                    'pool_id': pool_id,
                    'pool_name': pool.pool_name,
                    'available_seats': pool.available_seats,
                    'cinema_group_id': pool.cinema_group_id
                })
        
        return available_shares


class MultiCinemaCoordinator:
    """
    多影院协调器
    整合区域定价和库存共享功能
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init_coordinator()
        return cls._instance
    
    def _init_coordinator(self):
        """初始化协调器"""
        self.pricing_manager = RegionPricingManager()
        self.inventory_manager = InventoryShareManager()
    
    def get_showtime_price(
        self,
        showtime: Any,
        cinema: Any,
        seat_type: str = 'regular',
        is_vip_member: bool = False
    ) -> Tuple[Decimal, Dict]:
        """
        获取场次价格（考虑区域定价）
        """
        base_price = showtime.base_price
        cinema_id = str(cinema.id)
        showtime_start = showtime.start_time
        
        return self.pricing_manager.calculate_price(
            base_price,
            cinema_id,
            showtime_start,
            seat_type,
            is_vip_member
        )
    
    def check_inventory_and_share(
        self,
        cinema_id: str,
        showtime: Any,
        requested_seats: int
    ) -> Tuple[bool, Optional[Dict]]:
        """
        检查库存并查找共享库存
        :return: (是否有足够库存, 共享信息)
        """
        available_seats = showtime.available_seats_count
        
        if available_seats >= requested_seats:
            return True, None
        
        share_info = self.inventory_manager.find_available_share(
            cinema_id,
            str(showtime.movie_id),
            requested_seats,
            showtime.start_time
        )
        
        if share_info:
            return True, {
                'local_available': available_seats,
                'requested': requested_seats,
                'shared_available': share_info,
                'message': '本地座位不足，但有共享库存可用'
            }
        
        return False, {
            'local_available': available_seats,
            'requested': requested_seats,
            'message': '本地和共享库存均不足'
        }


def get_region_pricing_manager() -> RegionPricingManager:
    """获取区域定价管理器实例"""
    return RegionPricingManager()


def get_inventory_share_manager() -> InventoryShareManager:
    """获取库存共享管理器实例"""
    return InventoryShareManager()


def get_multi_cinema_coordinator() -> MultiCinemaCoordinator:
    """获取多影院协调器实例"""
    return MultiCinemaCoordinator()
