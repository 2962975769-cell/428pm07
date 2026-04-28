import uuid
import logging
from enum import Enum
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import threading

logger = logging.getLogger(__name__)


class TCCState(Enum):
    """TCC事务状态"""
    INITIAL = 'initial'
    TRYING = 'trying'
    TRIED = 'tried'
    CONFIRMING = 'confirming'
    CONFIRMED = 'confirmed'
    CANCELLING = 'cancelling'
    CANCELLED = 'cancelled'
    FAILED = 'failed'


@dataclass
class TCCParticipant:
    """TCC事务参与者"""
    id: str
    name: str
    try_func: Callable
    confirm_func: Callable
    cancel_func: Callable
    state: TCCState = TCCState.INITIAL
    try_result: Any = None
    confirm_result: Any = None
    cancel_result: Any = None
    error: Exception = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class TCCContext:
    """TCC事务上下文"""
    transaction_id: str
    state: TCCState = TCCState.INITIAL
    participants: Dict[str, TCCParticipant] = field(default_factory=dict)
    started_at: datetime = field(default_factory=datetime.now)
    timeout_at: datetime = None
    error: Exception = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def add_participant(
        self,
        name: str,
        try_func: Callable,
        confirm_func: Callable,
        cancel_func: Callable
    ) -> str:
        """
        添加事务参与者
        :return: 参与者ID
        """
        participant_id = str(uuid.uuid4())
        participant = TCCParticipant(
            id=participant_id,
            name=name,
            try_func=try_func,
            confirm_func=confirm_func,
            cancel_func=cancel_func
        )
        self.participants[participant_id] = participant
        return participant_id


class TCCCoordinator:
    """
    TCC事务协调器
    负责协调分布式事务的Try-Confirm-Cancel三个阶段
    """
    
    _instance = None
    _lock = threading.Lock()
    _transactions: Dict[str, TCCContext] = {}
    _timeout_check_thread: threading.Thread = None
    _stop_timeout_check = False
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._start_timeout_checker()
        return cls._instance
    
    def _start_timeout_checker(self):
        """启动超时检查线程"""
        def check_timeouts():
            while not self._stop_timeout_check:
                try:
                    import time
                    time.sleep(5)
                    self._check_timeouts()
                except Exception as e:
                    logger.error(f"超时检查线程异常: {e}")
        
        self._timeout_check_thread = threading.Thread(target=check_timeouts, daemon=True)
        self._timeout_check_thread.start()
    
    def _check_timeouts(self):
        """检查超时事务"""
        now = datetime.now()
        for tx_id, ctx in list(self._transactions.items()):
            if ctx.timeout_at and now > ctx.timeout_at:
                if ctx.state in [TCCState.TRYING, TCCState.TRIED]:
                    logger.warning(f"事务超时，触发回滚: {tx_id}")
                    self.cancel(tx_id)
    
    def start_transaction(self, timeout_seconds: int = 300) -> TCCContext:
        """
        开始一个新的TCC事务
        :param timeout_seconds: 超时时间(秒)
        """
        transaction_id = str(uuid.uuid4())
        ctx = TCCContext(
            transaction_id=transaction_id,
            state=TCCState.INITIAL,
            timeout_at=datetime.now() + timedelta(seconds=timeout_seconds)
        )
        self._transactions[transaction_id] = ctx
        logger.info(f"TCC事务开始: {transaction_id}")
        return ctx
    
    def add_participant(
        self,
        transaction_id: str,
        name: str,
        try_func: Callable,
        confirm_func: Callable,
        cancel_func: Callable
    ) -> str:
        """
        向事务添加参与者
        """
        ctx = self._transactions.get(transaction_id)
        if not ctx:
            raise ValueError(f"事务不存在: {transaction_id}")
        
        return ctx.add_participant(name, try_func, confirm_func, cancel_func)
    
    def try_all(self, transaction_id: str, **kwargs) -> bool:
        """
        执行Try阶段
        """
        ctx = self._transactions.get(transaction_id)
        if not ctx:
            raise ValueError(f"事务不存在: {transaction_id}")
        
        ctx.state = TCCState.TRYING
        all_success = True
        
        for participant_id, participant in ctx.participants.items():
            try:
                logger.info(f"执行Try阶段: {participant.name}")
                participant.state = TCCState.TRYING
                result = participant.try_func(ctx, **kwargs)
                participant.try_result = result
                participant.state = TCCState.TRIED
                logger.info(f"Try阶段成功: {participant.name}")
            except Exception as e:
                all_success = False
                participant.state = TCCState.FAILED
                participant.error = e
                logger.error(f"Try阶段失败: {participant.name}, error: {e}")
                ctx.error = e
                break
        
        if all_success:
            ctx.state = TCCState.TRIED
            logger.info(f"TCC事务Try阶段全部成功: {transaction_id}")
        else:
            logger.warning(f"TCC事务Try阶段部分失败，准备回滚: {transaction_id}")
            self.cancel(transaction_id)
        
        return all_success
    
    def confirm(self, transaction_id: str) -> bool:
        """
        执行Confirm阶段
        """
        ctx = self._transactions.get(transaction_id)
        if not ctx:
            logger.warning(f"确认事务时不存在: {transaction_id}")
            return False
        
        if ctx.state not in [TCCState.TRIED, TCCState.CANCELLING]:
            logger.warning(f"事务状态不正确，无法确认: {ctx.state}")
            return False
        
        ctx.state = TCCState.CONFIRMING
        all_success = True
        
        for participant_id, participant in ctx.participants.items():
            if participant.state == TCCState.TRIED:
                try:
                    logger.info(f"执行Confirm阶段: {participant.name}")
                    participant.state = TCCState.CONFIRMING
                    result = participant.confirm_func(ctx, participant.try_result)
                    participant.confirm_result = result
                    participant.state = TCCState.CONFIRMED
                    logger.info(f"Confirm阶段成功: {participant.name}")
                except Exception as e:
                    all_success = False
                    participant.state = TCCState.FAILED
                    participant.error = e
                    logger.error(f"Confirm阶段失败: {participant.name}, error: {e}")
                    ctx.error = e
        
        if all_success:
            ctx.state = TCCState.CONFIRMED
            logger.info(f"TCC事务Confirm阶段全部成功: {transaction_id}")
            self._cleanup_transaction(transaction_id)
        else:
            ctx.state = TCCState.FAILED
            logger.error(f"TCC事务Confirm阶段部分失败，需要人工处理: {transaction_id}")
        
        return all_success
    
    def cancel(self, transaction_id: str) -> bool:
        """
        执行Cancel阶段（回滚）
        """
        ctx = self._transactions.get(transaction_id)
        if not ctx:
            logger.warning(f"取消事务时不存在: {transaction_id}")
            return False
        
        ctx.state = TCCState.CANCELLING
        all_success = True
        
        for participant_id, participant in list(ctx.participants.items()):
            if participant.state in [TCCState.TRYING, TCCState.TRIED]:
                try:
                    logger.info(f"执行Cancel阶段: {participant.name}")
                    participant.state = TCCState.CANCELLING
                    result = participant.cancel_func(ctx, participant.try_result)
                    participant.cancel_result = result
                    participant.state = TCCState.CANCELLED
                    logger.info(f"Cancel阶段成功: {participant.name}")
                except Exception as e:
                    all_success = False
                    participant.state = TCCState.FAILED
                    participant.error = e
                    logger.error(f"Cancel阶段失败: {participant.name}, error: {e}")
        
        if all_success:
            ctx.state = TCCState.CANCELLED
            logger.info(f"TCC事务Cancel阶段全部成功: {transaction_id}")
            self._cleanup_transaction(transaction_id)
        else:
            ctx.state = TCCState.FAILED
            logger.error(f"TCC事务Cancel阶段部分失败，需要人工处理: {transaction_id}")
        
        return all_success
    
    def _cleanup_transaction(self, transaction_id: str):
        """清理已完成的事务"""
        if transaction_id in self._transactions:
            ctx = self._transactions[transaction_id]
            if ctx.state in [TCCState.CONFIRMED, TCCState.CANCELLED]:
                del self._transactions[transaction_id]
    
    def execute_transaction(
        self,
        participants: List[Dict],
        timeout_seconds: int = 300,
        **kwargs
    ) -> tuple:
        """
        执行完整的TCC事务
        :param participants: 参与者列表，每个包含name, try_func, confirm_func, cancel_func
        :return: (是否成功, 事务ID, 结果)
        """
        ctx = self.start_transaction(timeout_seconds)
        transaction_id = ctx.transaction_id
        
        try:
            for p in participants:
                self.add_participant(
                    transaction_id,
                    p['name'],
                    p['try_func'],
                    p['confirm_func'],
                    p['cancel_func']
                )
            
            if self.try_all(transaction_id, **kwargs):
                if self.confirm(transaction_id):
                    results = {
                        p.id: p.confirm_result
                        for p in ctx.participants.values()
                    }
                    return True, transaction_id, results
                else:
                    return False, transaction_id, ctx.error
            else:
                return False, transaction_id, ctx.error
        
        except Exception as e:
            logger.error(f"TCC事务执行异常: {e}")
            self.cancel(transaction_id)
            return False, transaction_id, e
    
    def get_transaction_state(self, transaction_id: str) -> Optional[TCCState]:
        """获取事务状态"""
        ctx = self._transactions.get(transaction_id)
        return ctx.state if ctx else None


class SeatBookingTCC:
    """
    座位预订TCC事务实现
    """
    
    @staticmethod
    def try_lock_seats(ctx: TCCContext, showtime_id: str, seat_ids: List[str], user_id: str, **kwargs) -> Dict:
        """
        Try阶段：锁定座位
        """
        from cinemas.models import Showtime, Seat, SeatLock
        from users.models import User
        from django.utils import timezone
        from core.lock import DistributedLockManager
        
        lock_key = DistributedLockManager.get_lock_key_for_showtime_seats(showtime_id, seat_ids)
        
        with DistributedLockManager.lock(lock_key, expire=60):
            showtime = Showtime.objects.get(id=showtime_id)
            seats = Seat.objects.filter(id__in=seat_ids, auditorium=showtime.auditorium)
            
            now = timezone.now()
            expire_time = now + timedelta(seconds=showtime.lock_expire_seconds)
            
            locks = []
            for seat in seats:
                lock, created = SeatLock.objects.get_or_create(
                    showtime=showtime,
                    seat=seat,
                    defaults={
                        'user_id': user_id,
                        'expire_time': expire_time,
                        'is_released': False
                    }
                )
                
                if not created and not lock.is_released:
                    if lock.user_id != user_id:
                        raise Exception(f"座位 {seat.seat_number} 已被其他用户锁定")
                
                locks.append(lock)
            
            return {
                'showtime_id': showtime_id,
                'seat_ids': seat_ids,
                'lock_ids': [str(l.id) for l in locks],
                'user_id': user_id
            }
    
    @staticmethod
    def confirm_lock_seats(ctx: TCCContext, try_result: Dict) -> bool:
        """
        Confirm阶段：确认座位锁定（关联订单）
        """
        from cinemas.models import SeatLock
        from django.utils import timezone
        
        lock_ids = try_result.get('lock_ids', [])
        order_id = ctx.metadata.get('order_id')
        
        SeatLock.objects.filter(id__in=lock_ids).update(
            order_id=order_id,
            expire_time=timezone.now() + timedelta(hours=24)
        )
        
        return True
    
    @staticmethod
    def cancel_lock_seats(ctx: TCCContext, try_result: Dict) -> bool:
        """
        Cancel阶段：释放座位锁定
        """
        from cinemas.models import SeatLock
        from django.utils import timezone
        
        lock_ids = try_result.get('lock_ids', [])
        
        SeatLock.objects.filter(id__in=lock_ids).update(
            is_released=True,
            release_time=timezone.now(),
            release_reason='事务回滚'
        )
        
        return True


class OrderCreationTCC:
    """
    订单创建TCC事务实现
    """
    
    @staticmethod
    def try_create_order(ctx: TCCContext, **kwargs) -> Dict:
        """
        Try阶段：创建订单记录
        """
        from bookings.models import Order
        from users.models import User
        from cinemas.models import Showtime
        from django.utils import timezone
        
        showtime = Showtime.objects.get(id=kwargs['showtime_id'])
        user = User.objects.get(id=kwargs['user_id'])
        
        order = Order.objects.create(
            user=user,
            showtime=showtime,
            contact_name=kwargs.get('contact_name', user.get_full_name()),
            contact_phone=kwargs.get('contact_phone', user.phone or ''),
            ticket_count=len(kwargs['seat_ids']),
            total_amount=kwargs['total_amount'],
            discount_amount=kwargs.get('discount_amount', 0),
            actual_amount=kwargs['actual_amount'],
            status='pending',
            expire_time=timezone.now() + timedelta(minutes=15)
        )
        
        ctx.metadata['order_id'] = str(order.id)
        
        return {
            'order_id': str(order.id),
            'order_number': order.order_number
        }
    
    @staticmethod
    def confirm_create_order(ctx: TCCContext, try_result: Dict) -> bool:
        """
        Confirm阶段：订单已确认（支付成功后）
        """
        return True
    
    @staticmethod
    def cancel_create_order(ctx: TCCContext, try_result: Dict) -> bool:
        """
        Cancel阶段：取消订单
        """
        from bookings.models import Order
        
        order_id = try_result.get('order_id')
        if order_id:
            try:
                order = Order.objects.get(id=order_id)
                order.status = 'cancelled'
                order.cancel_reason = '事务回滚'
                order.save()
            except Order.DoesNotExist:
                pass
        
        return True


class PaymentTCC:
    """
    支付TCC事务实现
    """
    
    @staticmethod
    def try_freeze_balance(ctx: TCCContext, user_id: str, amount: float, **kwargs) -> Dict:
        """
        Try阶段：冻结用户余额
        """
        from payments.models import UserBalance, Transaction
        from users.models import User
        from django.utils import timezone
        from decimal import Decimal
        
        user = User.objects.get(id=user_id)
        
        try:
            balance = UserBalance.objects.get(user=user)
        except UserBalance.DoesNotExist:
            raise Exception("用户余额账户不存在")
        
        amount_dec = Decimal(str(amount))
        
        if balance.available_balance < amount_dec:
            raise Exception("余额不足")
        
        balance.frozen_balance += amount_dec
        balance.available_balance -= amount_dec
        balance.save()
        
        ctx.metadata['balance_id'] = str(balance.id)
        ctx.metadata['frozen_amount'] = float(amount_dec)
        
        return {
            'balance_id': str(balance.id),
            'frozen_amount': float(amount_dec),
            'balance_before': float(balance.available_balance + amount_dec),
            'balance_after': float(balance.available_balance)
        }
    
    @staticmethod
    def confirm_payment(ctx: TCCContext, try_result: Dict) -> bool:
        """
        Confirm阶段：确认扣款
        """
        from payments.models import UserBalance, Transaction
        from decimal import Decimal
        
        balance_id = ctx.metadata.get('balance_id')
        frozen_amount = ctx.metadata.get('frozen_amount', 0)
        
        if balance_id:
            balance = UserBalance.objects.get(id=balance_id)
            balance.frozen_balance -= Decimal(str(frozen_amount))
            balance.total_spent += Decimal(str(frozen_amount))
            balance.last_transaction_at = timezone.now()
            balance.save()
        
        return True
    
    @staticmethod
    def cancel_payment(ctx: TCCContext, try_result: Dict) -> bool:
        """
        Cancel阶段：解冻余额
        """
        from payments.models import UserBalance
        from decimal import Decimal
        
        balance_id = ctx.metadata.get('balance_id')
        frozen_amount = ctx.metadata.get('frozen_amount', 0)
        
        if balance_id:
            balance = UserBalance.objects.get(id=balance_id)
            balance.available_balance += Decimal(str(frozen_amount))
            balance.frozen_balance -= Decimal(str(frozen_amount))
            balance.save()
        
        return True


def execute_seat_booking_transaction(
    showtime_id: str,
    seat_ids: List[str],
    user_id: str,
    contact_name: str,
    contact_phone: str,
    total_amount: float,
    discount_amount: float = 0
) -> tuple:
    """
    执行完整的座位预订TCC事务
    """
    coordinator = TCCCoordinator()
    
    actual_amount = total_amount - discount_amount
    
    participants = [
        {
            'name': 'seat_booking',
            'try_func': lambda ctx, **kw: SeatBookingTCC.try_lock_seats(
                ctx, showtime_id, seat_ids, user_id, **kw
            ),
            'confirm_func': lambda ctx, r: SeatBookingTCC.confirm_lock_seats(ctx, r),
            'cancel_func': lambda ctx, r: SeatBookingTCC.cancel_lock_seats(ctx, r)
        },
        {
            'name': 'order_creation',
            'try_func': lambda ctx, **kw: OrderCreationTCC.try_create_order(
                ctx,
                showtime_id=showtime_id,
                seat_ids=seat_ids,
                user_id=user_id,
                contact_name=contact_name,
                contact_phone=contact_phone,
                total_amount=total_amount,
                discount_amount=discount_amount,
                actual_amount=actual_amount,
                **kw
            ),
            'confirm_func': lambda ctx, r: OrderCreationTCC.confirm_create_order(ctx, r),
            'cancel_func': lambda ctx, r: OrderCreationTCC.cancel_create_order(ctx, r)
        }
    ]
    
    return coordinator.execute_transaction(participants, timeout_seconds=300)
