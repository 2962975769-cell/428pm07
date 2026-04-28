import uuid
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple, Set
from decimal import Decimal
from enum import Enum
import threading

logger = logging.getLogger(__name__)


class SeatPreferenceType(Enum):
    """座位偏好类型"""
    CENTER = 'center'
    FRONT = 'front'
    BACK = 'back'
    LEFT = 'left'
    RIGHT = 'right'
    VIP = 'vip'
    COUPLE = 'couple'
    HANDICAP = 'handicap'


@dataclass
class RecommendedSeat:
    """推荐座位"""
    seat_id: str
    seat_number: str
    row: int
    col: int
    seat_type: str
    score: float
    price: Decimal
    reason: str
    is_available: bool = True
    distance_from_original: float = 0.0


@dataclass
class SeatRecommendationResult:
    """座位推荐结果"""
    success: bool
    original_seats: List[str]
    recommended_seats: List[RecommendedSeat]
    conflict_seats: List[str]
    total_recommendations: int
    suggestion: str


class SeatRecommendationEngine:
    """
    座位推荐引擎
    实现：
    1. 座位冲突时智能推荐
    2. 基于用户偏好的座位推荐
    3. 邻近座位推荐
    """
    
    def __init__(self):
        self._user_preferences: Dict[str, Dict] = {}
        self._lock = threading.Lock()
        
        self.config = {
            'max_recommendations': 10,
            'preference_weight': 0.3,
            'proximity_weight': 0.4,
            'price_weight': 0.2,
            'view_weight': 0.1,
            'center_row_offset': 2,
            'center_col_offset': 2,
        }
    
    def set_user_preference(
        self,
        user_id: str,
        preference_type: SeatPreferenceType,
        strength: float = 1.0
    ):
        """
        设置用户座位偏好
        """
        with self._lock:
            if user_id not in self._user_preferences:
                self._user_preferences[user_id] = {}
            
            self._user_preferences[user_id][preference_type.value] = {
                'strength': strength,
                'last_updated': datetime.now()
            }
    
    def get_user_preferences(self, user_id: str) -> Dict[str, Dict]:
        """
        获取用户座位偏好
        """
        with self._lock:
            return self._user_preferences.get(user_id, {})
    
    def calculate_seat_score(
        self,
        seat: Any,
        showtime: Any,
        user_preferences: Dict[str, Dict],
        original_seat: Optional[Any] = None,
        total_rows: int = 10,
        total_cols: int = 15
    ) -> float:
        """
        计算座位评分
        """
        score = 0.0
        
        row = seat.row
        col = seat.col
        
        center_row = total_rows // 2
        center_col = total_cols // 2
        
        view_score = 0.0
        distance_from_center = math.sqrt(
            (row - center_row) ** 2 + (col - center_col) ** 2
        )
        max_distance = math.sqrt(
            (total_rows // 2) ** 2 + (total_cols // 2) ** 2
        )
        view_score = (1 - distance_from_center / max_distance) * 100
        
        score += view_score * self.config['view_weight']
        
        user_score = 0.0
        for pref_type, pref_data in user_preferences.items():
            strength = pref_data.get('strength', 1.0)
            
            if pref_type == SeatPreferenceType.CENTER.value:
                user_score += (
                    (1 - distance_from_center / max_distance) * 100 * strength
                )
            elif pref_type == SeatPreferenceType.FRONT.value:
                front_penalty = (row - 1) / max(1, total_rows)
                user_score += (1 - front_penalty) * 100 * strength
            elif pref_type == SeatPreferenceType.BACK.value:
                back_penalty = (total_rows - row) / max(1, total_rows)
                user_score += (1 - back_penalty) * 100 * strength
            elif pref_type == SeatPreferenceType.LEFT.value:
                left_penalty = (col - 1) / max(1, total_cols)
                user_score += (1 - left_penalty) * 100 * strength
            elif pref_type == SeatPreferenceType.RIGHT.value:
                right_penalty = (total_cols - col) / max(1, total_cols)
                user_score += (1 - right_penalty) * 100 * strength
            elif pref_type == SeatPreferenceType.VIP.value:
                if seat.seat_type == 'vip':
                    user_score += 100 * strength
        
        score += user_score * self.config['preference_weight']
        
        if original_seat:
            proximity_score = 0.0
            distance = math.sqrt(
                ((row - original_seat.row) ** 2 + (col - original_seat.col) ** 2)
            )
            
            max_possible_distance = math.sqrt(total_rows ** 2 + total_cols ** 2)
            proximity_score = (1 - distance / max_possible_distance) * 100
            
            score += proximity_score * self.config['proximity_weight']
        
        if seat.seat_type == 'handicap':
            score -= 20
        elif seat.seat_type == 'vip':
            score += 10
        elif seat.seat_type == 'premium':
            score += 5
        
        return score
    
    def find_alternative_seats(
        self,
        showtime: Any,
        original_seats: List[Any],
        available_seats: List[Any],
        user_id: str = None,
        max_recommendations: int = None
    ) -> SeatRecommendationResult:
        """
        查找替代座位
        当用户选择的座位已被占有时，推荐邻近的可用座位
        """
        if max_recommendations is None:
            max_recommendations = self.config['max_recommendations']
        
        user_preferences = {}
        if user_id:
            user_preferences = self.get_user_preferences(user_id)
        
        auditorium = showtime.auditorium
        total_rows = auditorium.rows
        total_cols = auditorium.cols
        
        conflict_seats = []
        available_original_seats = []
        
        original_seat_set = {s.id for s in original_seats}
        available_seat_set = {s.id for s in available_seats}
        
        for seat in original_seats:
            if seat.id not in available_seat_set:
                conflict_seats.append(seat)
            else:
                available_original_seats.append(seat)
        
        if not conflict_seats:
            return SeatRecommendationResult(
                success=True,
                original_seats=[s.id for s in original_seats],
                recommended_seats=[],
                conflict_seats=[],
                total_recommendations=0,
                suggestion="所有座位均可用"
            )
        
        all_recommendations = []
        
        for conflict_seat in conflict_seats:
            for available_seat in available_seats:
                if available_seat.id in [s.id for s in original_seats]:
                    continue
                
                if available_seat.id in [r.seat_id for r in all_recommendations]:
                    continue
                
                score = self.calculate_seat_score(
                    available_seat,
                    showtime,
                    user_preferences,
                    conflict_seat,
                    total_rows,
                    total_cols
                )
                
                distance = math.sqrt(
                    (available_seat.row - conflict_seat.row) ** 2 +
                    (available_seat.col - conflict_seat.col) ** 2
                )
                
                recommended = RecommendedSeat(
                    seat_id=str(available_seat.id),
                    seat_number=available_seat.seat_number,
                    row=available_seat.row,
                    col=available_seat.col,
                    seat_type=available_seat.seat_type,
                    score=score,
                    price=showtime.get_price_for_seat_type(available_seat.seat_type),
                    reason=f"原座位 {conflict_seat.seat_number} 的替代座位，距离 {distance:.1f} 格",
                    distance_from_original=distance
                )
                
                all_recommendations.append(recommended)
        
        all_recommendations.sort(key=lambda x: (-x.score, x.distance_from_original))
        
        final_recommendations = all_recommendations[:max_recommendations]
        
        suggestion = ""
        if len(conflict_seats) == len(original_seats):
            suggestion = f"您选择的 {len(conflict_seats)} 个座位均已被占用，已为您推荐 {len(final_recommendations)} 个替代座位"
        else:
            suggestion = f"您选择的 {len(conflict_seats)} 个座位已被占用（剩余 {len(available_original_seats)} 个座位可用），已为您推荐 {len(final_recommendations)} 个替代座位"
        
        return SeatRecommendationResult(
            success=len(final_recommendations) > 0,
            original_seats=[s.id for s in original_seats],
            recommended_seats=final_recommendations,
            conflict_seats=[s.id for s in conflict_seats],
            total_recommendations=len(final_recommendations),
            suggestion=suggestion
        )
    
    def find_best_seats(
        self,
        showtime: Any,
        available_seats: List[Any],
        seat_count: int = 1,
        user_id: str = None,
        prefer_adjacent: bool = True
    ) -> List[RecommendedSeat]:
        """
        为用户推荐最佳座位
        """
        user_preferences = {}
        if user_id:
            user_preferences = self.get_user_preferences(user_id)
        
        auditorium = showtime.auditorium
        total_rows = auditorium.rows
        total_cols = auditorium.cols
        
        seat_map = {}
        for seat in available_seats:
            key = (seat.row, seat.col)
            seat_map[key] = seat
        
        scored_seats = []
        for seat in available_seats:
            score = self.calculate_seat_score(
                seat,
                showtime,
                user_preferences,
                total_rows=total_rows,
                total_cols=total_cols
            )
            scored_seats.append((seat, score))
        
        scored_seats.sort(key=lambda x: -x[1])
        
        if seat_count == 1:
            seat, score = scored_seats[0]
            return [
                RecommendedSeat(
                    seat_id=str(seat.id),
                    seat_number=seat.seat_number,
                    row=seat.row,
                    col=seat.col,
                    seat_type=seat.seat_type,
                    score=score,
                    price=showtime.get_price_for_seat_type(seat.seat_type),
                    reason="根据您的偏好推荐的最佳座位"
                )
            ]
        
        best_group = []
        best_score = -1
        
        for i, (seat, _) in enumerate(scored_seats):
            if prefer_adjacent:
                adjacent_seats = self._find_adjacent_seats(
                    seat,
                    seat_count,
                    seat_map,
                    total_cols
                )
                
                if len(adjacent_seats) >= seat_count:
                    group = adjacent_seats[:seat_count]
                    group_score = sum(
                        self.calculate_seat_score(s, showtime, user_preferences, total_rows=total_rows, total_cols=total_cols)
                        for s in group
                    )
                    
                    if group_score > best_score:
                        best_score = group_score
                        best_group = group
        
        if not best_group:
            best_group = [s[0] for s in scored_seats[:seat_count]]
        
        recommendations = []
        for seat in best_group:
            score = self.calculate_seat_score(
                seat,
                showtime,
                user_preferences,
                total_rows=total_rows,
                total_cols=total_cols
            )
            recommendations.append(
                RecommendedSeat(
                    seat_id=str(seat.id),
                    seat_number=seat.seat_number,
                    row=seat.row,
                    col=seat.col,
                    seat_type=seat.seat_type,
                    score=score,
                    price=showtime.get_price_for_seat_type(seat.seat_type),
                    reason="根据您的偏好推荐的座位"
                )
            )
        
        return recommendations
    
    def _find_adjacent_seats(
        self,
        start_seat: Any,
        count: int,
        seat_map: Dict[Tuple[int, int], Any],
        total_cols: int
    ) -> List[Any]:
        """
        查找相邻座位
        """
        row = start_seat.row
        col = start_seat.col
        
        adjacent = [start_seat]
        
        left_col = col - 1
        while left_col >= 1 and len(adjacent) < count:
            key = (row, left_col)
            if key in seat_map:
                adjacent.append(seat_map[key])
            else:
                break
            left_col -= 1
        
        right_col = col + 1
        while right_col <= total_cols and len(adjacent) < count:
            key = (row, right_col)
            if key in seat_map:
                adjacent.append(seat_map[key])
            else:
                break
            right_col += 1
        
        return adjacent


class EmergencyRefundManager:
    """
    应急退票补偿管理器
    处理：
    1. 场次取消自动退票
    2. 影院设备故障应急处理
    3. 自动补偿机制
    """
    
    _instance = None
    _lock = threading.Lock()
    
    class EmergencyType(Enum):
        """应急类型"""
        SHOWTIME_CANCELLED = 'showtime_cancelled'
        EQUIPMENT_FAILURE = 'equipment_failure'
        TECHNICAL_ISSUE = 'technical_issue'
        EMERGENCY_EVACUATION = 'emergency_evacuation'
        WEATHER_EMERGENCY = 'weather_emergency'
    
    class CompensationType(Enum):
        """补偿类型"""
        FULL_REFUND = 'full_refund'
        REFUND_PLUS_DISCOUNT = 'refund_plus_discount'
        FREE_VOUCHER = 'free_voucher'
        DOUBLE_POINTS = 'double_points'
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init_manager()
        return cls._instance
    
    def _init_manager(self):
        """初始化管理器"""
        self._compensation_rules = {
            self.EmergencyType.SHOWTIME_CANCELLED: {
                'compensation_type': self.CompensationType.REFUND_PLUS_DISCOUNT,
                'refund_fee_percent': 0,
                'discount_percent': Decimal('20.00'),
                'voucher_value': Decimal('0.00'),
                'points_multiplier': 1
            },
            self.EmergencyType.EQUIPMENT_FAILURE: {
                'compensation_type': self.CompensationType.FREE_VOUCHER,
                'refund_fee_percent': 0,
                'discount_percent': Decimal('0.00'),
                'voucher_value': Decimal('30.00'),
                'points_multiplier': 2
            },
            self.EmergencyType.TECHNICAL_ISSUE: {
                'compensation_type': self.CompensationType.REFUND_PLUS_DISCOUNT,
                'refund_fee_percent': 0,
                'discount_percent': Decimal('15.00'),
                'voucher_value': Decimal('0.00'),
                'points_multiplier': 1
            },
            self.EmergencyType.EMERGENCY_EVACUATION: {
                'compensation_type': self.CompensationType.FREE_VOUCHER,
                'refund_fee_percent': 0,
                'discount_percent': Decimal('0.00'),
                'voucher_value': Decimal('50.00'),
                'points_multiplier': 3
            },
            self.EmergencyType.WEATHER_EMERGENCY: {
                'compensation_type': self.CompensationType.FULL_REFUND,
                'refund_fee_percent': 0,
                'discount_percent': Decimal('0.00'),
                'voucher_value': Decimal('0.00'),
                'points_multiplier': 1
            }
        }
        self._emergency_records: Dict[str, Dict] = {}
    
    def handle_emergency(
        self,
        emergency_type: EmergencyType,
        showtime: Any = None,
        cinema: Any = None,
        reason: str = "",
        affected_order_ids: List[str] = None
    ) -> Dict[str, Any]:
        """
        处理应急事件
        """
        emergency_id = str(uuid.uuid4())
        
        emergency_record = {
            'emergency_id': emergency_id,
            'type': emergency_type.value,
            'showtime_id': str(showtime.id) if showtime else None,
            'cinema_id': str(cinema.id) if cinema else None,
            'reason': reason,
            'created_at': datetime.now(),
            'affected_orders': affected_order_ids or [],
            'processed_orders': [],
            'status': 'processing'
        }
        
        self._emergency_records[emergency_id] = emergency_record
        
        compensation_rule = self._compensation_rules.get(emergency_type, {})
        
        results = {
            'emergency_id': emergency_id,
            'compensation_type': compensation_rule.get('compensation_type'),
            'processed_orders': [],
            'total_refund_amount': Decimal('0.00'),
            'vouchers_issued': 0,
            'discounts_issued': 0
        }
        
        from bookings.models import Order
        
        affected_orders = []
        if affected_order_ids:
            affected_orders = Order.objects.filter(id__in=affected_order_ids)
        elif showtime:
            affected_orders = Order.objects.filter(
                showtime=showtime, status__in=['paid', 'confirmed'])
        elif cinema:
            affected_orders = Order.objects.filter(
                showtime__cinema=cinema,
                showtime__start_time__gte=datetime.now(),
                status__in=['paid', 'confirmed']
            )
        
        for order in affected_orders:
            result = self._process_order_compensation(order, emergency_type, compensation_rule)
            results['processed_orders'].append(str(order.id))
            results['total_refund_amount'] += result.get('refund_amount', Decimal('0.00'))
            results['vouchers_issued'] += result.get('voucher_issued', 0)
            results['discounts_issued'] += result.get('discount_issued', 0)
            
            emergency_record['processed_orders'].append(str(order.id))
        
        emergency_record['status'] = 'completed'
        
        return results
    
    def _process_order_compensation(
        self,
        order: Any,
        emergency_type: EmergencyType,
        compensation_rule: Dict
    ) -> Dict:
        """
        处理单个订单的补偿
        """
        result = {
            'refund_amount': Decimal('0.00'),
            'voucher_issued': 0,
            'discount_issued': 0
        }
        
        compensation_type = compensation_rule.get('compensation_type')
        
        if compensation_type in [
            self.CompensationType.FULL_REFUND,
            self.CompensationType.REFUND_PLUS_DISCOUNT
        ]:
            refund_amount = order.actual_amount
            result['refund_amount'] = refund_amount
            
            order.status = 'refunded'
            order.refund_amount = refund_amount
            order.refund_time = datetime.now()
            order.save()
            
            from cinemas.models import SeatLock
            SeatLock.objects.filter(order=order).update(
                is_released=True,
                release_time=datetime.now(),
                release_reason='应急退票'
            )
        
        if compensation_type == self.CompensationType.REFUND_PLUS_DISCOUNT:
            discount_percent = compensation_rule.get('discount_percent', Decimal('0.00'))
            if discount_percent > 0:
                result['discount_issued'] = 1
        
        if compensation_type == self.CompensationType.FREE_VOUCHER:
            voucher_value = compensation_rule.get('voucher_value', Decimal('0.00'))
            if voucher_value > 0:
                result['voucher_issued'] = 1
        
        if compensation_type == self.CompensationType.DOUBLE_POINTS:
            pass
        
        return result
    
    def get_emergency_record(self, emergency_id: str) -> Optional[Dict]:
        """
        获取应急事件记录
        """
        return self._emergency_records.get(emergency_id)
    
    def get_compensation_rules(self) -> Dict:
        """
        获取补偿规则
        """
        return {
            k.value: {
                'compensation_type': v['compensation_type'].value,
                'refund_fee_percent': v['refund_fee_percent'],
                'discount_percent': float(v['discount_percent']),
                'voucher_value': float(v['voucher_value']),
                'points_multiplier': v['points_multiplier']
            }
            for k, v in self._compensation_rules.items()
        }


def get_seat_recommendation_engine() -> SeatRecommendationEngine:
    """获取座位推荐引擎实例"""
    return SeatRecommendationEngine()


def get_emergency_refund_manager() -> EmergencyRefundManager:
    """获取应急退票管理器实例"""
    return EmergencyRefundManager()
