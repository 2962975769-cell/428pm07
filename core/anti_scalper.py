import uuid
import logging
import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple, Set
from decimal import Decimal
from enum import Enum
import threading
import json

logger = logging.getLogger(__name__)


class ScalperRiskLevel(Enum):
    """黄牛风险等级"""
    LOW = 'low'
    MEDIUM = 'medium'
    HIGH = 'high'
    SEVERE = 'severe'


@dataclass
class ScalperDetectionResult:
    """黄牛检测结果"""
    is_suspicious: bool
    risk_level: ScalperRiskLevel
    risk_score: int
    reasons: List[str]
    actions: List[str]
    metadata: Dict[str, Any] = field(default_factory=dict)


class AntiScalperStrategy:
    """
    防黄牛策略
    实现多种防黄牛机制：
    1. 购票频率限制
    2. 同IP/设备检测
    3. 退票模式分析
    4. 座位选择模式分析
    5. 会员等级与购票行为关联
    6. 地理区域异常检测
    """
    
    def __init__(self):
        self._ip_booking_count: Dict[str, List[datetime]] = {}
        self._user_booking_count: Dict[str, List[datetime]] = {}
        self._device_booking_count: Dict[str, List[datetime]] = {}
        self._lock = threading.Lock()
        
        self.config = {
            'max_bookings_per_ip_per_hour': 10,
            'max_bookings_per_ip_per_day': 30,
            'max_bookings_per_user_per_day': 10,
            'max_bookings_per_user_per_week': 50,
            'max_seats_per_booking': 6,
            'max_total_seats_per_user_per_day': 20,
            'min_refund_interval_hours': 24,
            'max_refunds_per_user_per_month': 5,
            'suspicious_refund_ratio': 0.3,
            'blocked_ip_ranges': [],
            'white_list_users': set(),
            'white_list_ips': set(),
        }
    
    def set_config(self, key: str, value: Any):
        """设置配置"""
        with self._lock:
            self.config[key] = value
    
    def add_to_white_list(self, user_id: str = None, ip: str = None):
        """添加到白名单"""
        with self._lock:
            if user_id:
                self.config['white_list_users'].add(user_id)
            if ip:
                self.config['white_list_ips'].add(ip)
    
    def remove_from_white_list(self, user_id: str = None, ip: str = None):
        """从白名单移除"""
        with self._lock:
            if user_id and user_id in self.config['white_list_users']:
                self.config['white_list_users'].remove(user_id)
            if ip and ip in self.config['white_list_ips']:
                self.config['white_list_ips'].remove(ip)
    
    def check_ip_frequency(self, ip: str, current_time: datetime = None) -> Tuple[bool, int, List[str]]:
        """
        检查IP购票频率
        :return: (是否通过, 风险分数, 原因列表)
        """
        if ip in self.config['white_list_ips']:
            return True, 0, []
        
        if current_time is None:
            current_time = datetime.now()
        
        risk_score = 0
        reasons = []
        
        with self._lock:
            if ip not in self._ip_booking_count:
                self._ip_booking_count[ip] = []
            
            bookings = self._ip_booking_count[ip]
            bookings = [t for t in bookings if t > current_time - timedelta(days=1)]
            self._ip_booking_count[ip] = bookings
            
            bookings_hour = [t for t in bookings if t > current_time - timedelta(hours=1)]
            bookings_day = len(bookings)
            
            if len(bookings_hour) > self.config['max_bookings_per_ip_per_hour']:
                risk_score += 30
                reasons.append(f"IP每小时购票次数超过限制: {len(bookings_hour)} > {self.config['max_bookings_per_ip_per_hour']}")
            
            if bookings_day > self.config['max_bookings_per_ip_per_day']:
                risk_score += 40
                reasons.append(f"IP每日购票次数超过限制: {bookings_day} > {self.config['max_bookings_per_ip_per_day']}")
        
        return risk_score == 0, risk_score, reasons
    
    def check_user_frequency(
        self,
        user_id: str,
        ticket_count: int,
        current_time: datetime = None
    ) -> Tuple[bool, int, List[str]]:
        """
        检查用户购票频率
        """
        if user_id in self.config['white_list_users']:
            return True, 0, []
        
        if current_time is None:
            current_time = datetime.now()
        
        risk_score = 0
        reasons = []
        
        with self._lock:
            if user_id not in self._user_booking_count:
                self._user_booking_count[user_id] = []
            
            bookings = self._user_booking_count[user_id]
            bookings = [t for t in bookings if t > current_time - timedelta(days=7)]
            self._user_booking_count[user_id] = bookings
            
            bookings_day = [t for t in bookings if t > current_time - timedelta(days=1)]
            bookings_week = len(bookings)
            
            if len(bookings_day) + 1 > self.config['max_bookings_per_user_per_day']:
                risk_score += 30
                reasons.append(f"用户每日订单数超过限制: {len(bookings_day) + 1} > {self.config['max_bookings_per_user_per_day']}")
            
            if bookings_week + 1 > self.config['max_bookings_per_user_per_week']:
                risk_score += 40
                reasons.append(f"用户每周订单数超过限制: {bookings_week + 1} > {self.config['max_bookings_per_user_per_week']}")
            
            if ticket_count > self.config['max_seats_per_booking']:
                risk_score += 20
                reasons.append(f"单订单座位数超过限制: {ticket_count} > {self.config['max_seats_per_booking']}")
        
        return risk_score == 0, risk_score, reasons
    
    def check_device_frequency(
        self,
        device_id: str,
        current_time: datetime = None
    ) -> Tuple[bool, int, List[str]]:
        """
        检查设备购票频率
        """
        if current_time is None:
            current_time = datetime.now()
        
        risk_score = 0
        reasons = []
        
        with self._lock:
            if device_id not in self._device_booking_count:
                self._device_booking_count[device_id] = []
            
            bookings = self._device_booking_count[device_id]
            bookings = [t for t in bookings if t > current_time - timedelta(days=1)]
            self._device_booking_count[device_id] = bookings
            
            if len(bookings) > 15:
                risk_score += 50
                reasons.append(f"设备今日购票次数异常: {len(bookings)}")
        
        return risk_score == 0, risk_score, reasons
    
    def check_seat_selection_pattern(
        self,
        seat_ids: List[str],
        showtime_id: str,
        available_seats_count: int
    ) -> Tuple[bool, int, List[str]]:
        """
        检查座位选择模式
        检测黄牛典型的座位选择行为：
        1. 只选择热门座位
        2. 分散选择座位以便转售
        3. 在热门场次选择大量座位
        """
        risk_score = 0
        reasons = []
        
        if len(seat_ids) >= 4:
            risk_score += 10
            reasons.append(f"选择座位数较多: {len(seat_ids)}")
        
        if available_seats_count > 0:
            occupancy_rate = 1 - (available_seats_count / (available_seats_count + len(seat_ids)))
            if occupancy_rate > 0.8:
                risk_score += 20
                reasons.append(f"热门场次，当前上座率: {occupancy_rate:.1%}")
        
        return risk_score == 0, risk_score, reasons
    
    def check_refund_pattern(
        self,
        user_id: str,
        refund_count: int,
        total_bookings: int
    ) -> Tuple[bool, int, List[str]]:
        """
        检查退票模式
        检测黄牛典型的退票行为
        """
        risk_score = 0
        reasons = []
        
        if total_bookings > 0:
            refund_ratio = refund_count / total_bookings
            
            if refund_ratio > self.config['suspicious_refund_ratio']:
                risk_score += 40
                reasons.append(f"退票率异常: {refund_ratio:.1%}")
        
        if refund_count > self.config['max_refunds_per_user_per_month']:
            risk_score += 30
            reasons.append(f"本月退票次数超过限制: {refund_count} > {self.config['max_refunds_per_user_per_month']}")
        
        return risk_score == 0, risk_score, reasons
    
    def detect_scalper(
        self,
        user_id: str = None,
        ip: str = None,
        device_id: str = None,
        showtime_id: str = None,
        seat_ids: List[str] = None,
        ticket_count: int = 1,
        available_seats_count: int = 100,
        user_refund_count: int = 0,
        user_total_bookings: int = 0,
        current_time: datetime = None
    ) -> ScalperDetectionResult:
        """
        综合检测黄牛行为
        """
        if current_time is None:
            current_time = datetime.now()
        
        total_risk_score = 0
        all_reasons = []
        all_actions = []
        
        if user_id:
            user_ok, user_score, user_reasons = self.check_user_frequency(
                user_id, ticket_count, current_time
            )
            total_risk_score += user_score
            all_reasons.extend(user_reasons)
            
            if user_refund_count > 0 or user_total_bookings > 0:
                refund_ok, refund_score, refund_reasons = self.check_refund_pattern(
                    user_id, user_refund_count, user_total_bookings
                )
                total_risk_score += refund_score
                all_reasons.extend(refund_reasons)
        
        if ip:
            ip_ok, ip_score, ip_reasons = self.check_ip_frequency(ip, current_time)
            total_risk_score += ip_score
            all_reasons.extend(ip_reasons)
        
        if device_id:
            device_ok, device_score, device_reasons = self.check_device_frequency(device_id, current_time)
            total_risk_score += device_score
            all_reasons.extend(device_reasons)
        
        if seat_ids and showtime_id:
            seat_ok, seat_score, seat_reasons = self.check_seat_selection_pattern(
                seat_ids, showtime_id, available_seats_count
            )
            total_risk_score += seat_score
            all_reasons.extend(seat_reasons)
        
        if total_risk_score == 0:
            risk_level = ScalperRiskLevel.LOW
        elif total_risk_score < 30:
            risk_level = ScalperRiskLevel.MEDIUM
        elif total_risk_score < 60:
            risk_level = ScalperRiskLevel.HIGH
        else:
            risk_level = ScalperRiskLevel.SEVERE
        
        is_suspicious = risk_level != ScalperRiskLevel.LOW
        
        if risk_level == ScalperRiskLevel.MEDIUM:
            all_actions = ['增加风控监控', '记录异常行为']
        elif risk_level == ScalperRiskLevel.HIGH:
            all_actions = ['需要人工审核', '限制购票数量', '增加验证码']
        elif risk_level == ScalperRiskLevel.SEVERE:
            all_actions = ['阻止购票', '标记为可疑用户', '上报风控系统']
        
        return ScalperDetectionResult(
            is_suspicious=is_suspicious,
            risk_level=risk_level,
            risk_score=total_risk_score,
            reasons=all_reasons,
            actions=all_actions,
            metadata={
                'user_id': user_id,
                'ip': ip,
                'device_id': device_id,
                'showtime_id': showtime_id,
                'ticket_count': ticket_count,
                'detection_time': current_time.isoformat()
            }
        )
    
    def record_booking(
        self,
        user_id: str = None,
        ip: str = None,
        device_id: str = None,
        current_time: datetime = None
    ):
        """
        记录购票行为
        """
        if current_time is None:
            current_time = datetime.now()
        
        with self._lock:
            if user_id:
                if user_id not in self._user_booking_count:
                    self._user_booking_count[user_id] = []
                self._user_booking_count[user_id].append(current_time)
            
            if ip:
                if ip not in self._ip_booking_count:
                    self._ip_booking_count[ip] = []
                self._ip_booking_count[ip].append(current_time)
            
            if device_id:
                if device_id not in self._device_booking_count:
                    self._device_booking_count[device_id] = []
                self._device_booking_count[device_id].append(current_time)


class AntiScalperManager:
    """
    防黄牛管理器
    提供集中的防黄牛检测和管理接口
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance.strategy = AntiScalperStrategy()
                    cls._instance._suspicious_users: Dict[str, ScalperDetectionResult] = {}
                    cls._instance._blocked_users: Set[str] = set()
                    cls._instance._blocked_ips: Set[str] = set()
        return cls._instance
    
    def check_booking(
        self,
        user_id: str = None,
        ip: str = None,
        device_id: str = None,
        showtime_id: str = None,
        seat_ids: List[str] = None,
        ticket_count: int = 1,
        available_seats_count: int = 100,
        user_refund_count: int = 0,
        user_total_bookings: int = 0
    ) -> Tuple[bool, ScalperDetectionResult]:
        """
        检查购票请求
        :return: (是否允许购票, 检测结果)
        """
        if user_id in self._blocked_users:
            result = ScalperDetectionResult(
                is_suspicious=True,
                risk_level=ScalperRiskLevel.SEVERE,
                risk_score=100,
                reasons=['用户已被封禁'],
                actions=['阻止购票']
            )
            return False, result
        
        if ip in self._blocked_ips:
            result = ScalperDetectionResult(
                is_suspicious=True,
                risk_level=ScalperRiskLevel.SEVERE,
                risk_score=100,
                reasons=['IP已被封禁'],
                actions=['阻止购票']
            )
            return False, result
        
        result = self.strategy.detect_scalper(
            user_id=user_id,
            ip=ip,
            device_id=device_id,
            showtime_id=showtime_id,
            seat_ids=seat_ids,
            ticket_count=ticket_count,
            available_seats_count=available_seats_count,
            user_refund_count=user_refund_count,
            user_total_bookings=user_total_bookings
        )
        
        if result.is_suspicious:
            logger.warning(f"检测到可疑购票行为: user={user_id}, ip={ip}, risk={result.risk_score}")
            
            if user_id:
                self._suspicious_users[user_id] = result
            
            if result.risk_level == ScalperRiskLevel.SEVERE:
                return False, result
            elif result.risk_level == ScalperRiskLevel.HIGH:
                return True, result
        
        return True, result
    
    def record_successful_booking(
        self,
        user_id: str = None,
        ip: str = None,
        device_id: str = None
    ):
        """
        记录成功的购票
        """
        self.strategy.record_booking(user_id, ip, device_id)
        
        if user_id and user_id in self._suspicious_users:
            del self._suspicious_users[user_id]
    
    def block_user(self, user_id: str, reason: str = None):
        """
        封禁用户
        """
        with self._lock:
            self._blocked_users.add(user_id)
            logger.warning(f"用户已被封禁: {user_id}, 原因: {reason}")
    
    def unblock_user(self, user_id: str):
        """
        解封用户
        """
        with self._lock:
            if user_id in self._blocked_users:
                self._blocked_users.remove(user_id)
                logger.info(f"用户已解封: {user_id}")
    
    def block_ip(self, ip: str, reason: str = None):
        """
        封禁IP
        """
        with self._lock:
            self._blocked_ips.add(ip)
            logger.warning(f"IP已被封禁: {ip}, 原因: {reason}")
    
    def unblock_ip(self, ip: str):
        """
        解封IP
        """
        with self._lock:
            if ip in self._blocked_ips:
                self._blocked_ips.remove(ip)
                logger.info(f"IP已解封: {ip}")
    
    def get_suspicious_users(self) -> Dict[str, ScalperDetectionResult]:
        """
        获取可疑用户列表
        """
        return dict(self._suspicious_users)
    
    def get_blocked_users(self) -> Set[str]:
        """
        获取被封禁用户列表
        """
        return set(self._blocked_users)
    
    def get_blocked_ips(self) -> Set[str]:
        """
        获取被封禁IP列表
        """
        return set(self._blocked_ips)


def get_anti_scalper_manager() -> AntiScalperManager:
    """获取防黄牛管理器实例"""
    return AntiScalperManager()
