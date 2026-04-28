import uuid
import logging
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple, Set
from decimal import Decimal
from enum import Enum
import threading

logger = logging.getLogger(__name__)


class TicketMachineStatus(Enum):
    """取票机状态"""
    ONLINE = 'online'
    OFFLINE = 'offline'
    MAINTENANCE = 'maintenance'
    ERROR = 'error'
    BUSY = 'busy'


class BackupCheckInMethod(Enum):
    """备用检票方式"""
    QR_CODE = 'qr_code'
    MANUAL = 'manual'
    SMS_CODE = 'sms_code'
    FACE_RECOGNITION = 'face_recognition'
    ID_CARD = 'id_card'


@dataclass
class TicketMachine:
    """取票机设备"""
    machine_id: str
    machine_name: str
    cinema_id: str
    auditorium_id: Optional[str]
    location: str
    status: TicketMachineStatus
    check_in_methods: List[BackupCheckInMethod]
    last_heartbeat: Optional[datetime] = None
    error_message: Optional[str] = None
    queue_length: int = 0
    max_queue_length: int = 50
    created_at: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CheckInBackupRecord:
    """备用检票记录"""
    record_id: str
    order_id: str
    ticket_number: str
    machine_id: Optional[str]
    check_in_method: BackupCheckInMethod
    check_in_time: datetime
    operator_id: Optional[str]
    operator_name: Optional[str]
    is_backup: bool = True
    notes: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class TicketMachineManager:
    """
    取票机管理器
    实现：
    1. 取票机状态监控
    2. 心跳检测
    3. 故障检测与自动切换
    4. 负载均衡
    """
    
    _instance = None
    _lock = threading.Lock()
    
    HEARTBEAT_TIMEOUT_SECONDS = 60
    STATUS_CHECK_INTERVAL_SECONDS = 30
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init_manager()
        return cls._instance
    
    def _init_manager(self):
        """初始化管理器"""
        self._machines: Dict[str, TicketMachine] = {}
        self._cinema_machine_map: Dict[str, List[str]] = {}
        self._monitor_thread: Optional[threading.Thread] = None
        self._running = False
        self._on_machine_failure_callbacks: List[callable] = []
        
        self.config = {
            'heartbeat_timeout_seconds': self.HEARTBEAT_TIMEOUT_SECONDS,
            'max_retry_attempts': 3,
            'failover_enabled': True,
            'load_balancing_enabled': True
        }
    
    def register_machine(
        self,
        machine_id: str,
        machine_name: str,
        cinema_id: str,
        auditorium_id: Optional[str],
        location: str,
        check_in_methods: List[BackupCheckInMethod] = None
    ) -> TicketMachine:
        """
        注册取票机
        """
        if check_in_methods is None:
            check_in_methods = [
                BackupCheckInMethod.QR_CODE,
                BackupCheckInMethod.MANUAL
            ]
        
        machine = TicketMachine(
            machine_id=machine_id,
            machine_name=machine_name,
            cinema_id=cinema_id,
            auditorium_id=auditorium_id,
            location=location,
            status=TicketMachineStatus.OFFLINE,
            check_in_methods=check_in_methods,
            last_heartbeat=None
        )
        
        with self._lock:
            self._machines[machine_id] = machine
            
            if cinema_id not in self._cinema_machine_map:
                self._cinema_machine_map[cinema_id] = []
            if machine_id not in self._cinema_machine_map[cinema_id]:
                self._cinema_machine_map[cinema_id].append(machine_id)
        
        logger.info(f"注册取票机: {machine_id} ({machine_name})")
        return machine
    
    def unregister_machine(self, machine_id: str):
        """
        注销取票机
        """
        with self._lock:
            if machine_id in self._machines:
                machine = self._machines[machine_id]
                cinema_id = machine.cinema_id
                
                del self._machines[machine_id]
                
                if cinema_id in self._cinema_machine_map:
                    if machine_id in self._cinema_machine_map[cinema_id]:
                        self._cinema_machine_map[cinema_id].remove(machine_id)
                
                logger.info(f"注销取票机: {machine_id}")
    
    def heartbeat(
        self,
        machine_id: str,
        status: TicketMachineStatus = TicketMachineStatus.ONLINE,
        queue_length: int = 0,
        error_message: str = None
    ) -> bool:
        """
        取票机心跳上报
        """
        with self._lock:
            if machine_id not in self._machines:
                logger.warning(f"收到未知取票机心跳: {machine_id}")
                return False
            
            machine = self._machines[machine_id]
            machine.last_heartbeat = datetime.now()
            machine.queue_length = queue_length
            machine.error_message = error_message
            
            old_status = machine.status
            machine.status = status
            
            if old_status != TicketMachineStatus.ERROR and status == TicketMachineStatus.ERROR:
                logger.error(f"取票机故障: {machine_id}, 错误: {error_message}")
                self._on_machine_failure(machine)
            
            if old_status in [TicketMachineStatus.ERROR, TicketMachineStatus.OFFLINE] and status == TicketMachineStatus.ONLINE:
                logger.info(f"取票机恢复: {machine_id}")
            
            return True
    
    def _on_machine_failure(self, machine: TicketMachine):
        """
        处理取票机故障
        """
        for callback in self._on_machine_failure_callbacks:
            try:
                callback(machine)
            except Exception as e:
                logger.error(f"故障回调执行失败: {e}")
    
    def get_machine(self, machine_id: str) -> Optional[TicketMachine]:
        """
        获取取票机信息
        """
        return self._machines.get(machine_id)
    
    def get_cinema_machines(self, cinema_id: str, auditorium_id: str = None) -> List[TicketMachine]:
        """
        获取影院的取票机列表
        """
        machine_ids = self._cinema_machine_map.get(cinema_id, [])
        
        machines = []
        for machine_id in machine_ids:
            if machine_id in self._machines:
                machine = self._machines[machine_id]
                if auditorium_id and machine.auditorium_id != auditorium_id:
                    continue
                machines.append(machine)
        
        return machines
    
    def select_best_machine(
        self,
        cinema_id: str,
        auditorium_id: str = None,
        preferred_method: BackupCheckInMethod = BackupCheckInMethod.QR_CODE
    ) -> Optional[TicketMachine]:
        """
        选择最佳取票机（负载均衡）
        """
        machines = self.get_cinema_machines(cinema_id, auditorium_id)
        
        available_machines = [
            m for m in machines
            if m.status == TicketMachineStatus.ONLINE
            and preferred_method in m.check_in_methods
        ]
        
        if not available_machines:
            available_machines = [
                m for m in machines
                if m.status == TicketMachineStatus.ONLINE
            ]
        
        if not available_machines:
            logger.warning(f"影院 {cinema_id} 没有可用的取票机")
            return None
        
        if self.config['load_balancing_enabled']:
            available_machines.sort(key=lambda m: m.queue_length)
            return available_machines[0]
        
        return random.choice(available_machines)
    
    def check_machine_health(self, machine_id: str) -> Tuple[bool, str]:
        """
        检查取票机健康状态
        """
        machine = self._machines.get(machine_id)
        if not machine:
            return False, "取票机不存在"
        
        if machine.status == TicketMachineStatus.ERROR:
            return False, f"取票机故障: {machine.error_message}"
        
        if machine.status in [TicketMachineStatus.OFFLINE, TicketMachineStatus.MAINTENANCE]:
            return False, f"取票机状态: {machine.status.value}"
        
        if machine.last_heartbeat:
            timeout_seconds = self.config['heartbeat_timeout_seconds']
            if (datetime.now() - machine.last_heartbeat).total_seconds() > timeout_seconds:
                machine.status = TicketMachineStatus.OFFLINE
                return False, f"取票机心跳超时（超过{timeout_seconds}秒）"
        
        return True, "取票机正常"
    
    def start_monitor(self):
        """
        启动监控线程
        """
        if self._running:
            return
        
        self._running = True
        
        def monitor_loop():
            while self._running:
                try:
                    import time
                    time.sleep(self.STATUS_CHECK_INTERVAL_SECONDS)
                    self._check_all_machines_health()
                except Exception as e:
                    logger.error(f"取票机监控线程异常: {e}")
        
        self._monitor_thread = threading.Thread(target=monitor_loop, daemon=True)
        self._monitor_thread.start()
        logger.info("取票机监控线程已启动")
    
    def stop_monitor(self):
        """
        停止监控线程
        """
        self._running = False
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5)
        logger.info("取票机监控线程已停止")
    
    def _check_all_machines_health(self):
        """
        检查所有取票机健康状态
        """
        timeout_seconds = self.config['heartbeat_timeout_seconds']
        now = datetime.now()
        
        with self._lock:
            for machine_id, machine in self._machines.items():
                if machine.status == TicketMachineStatus.ONLINE:
                    if machine.last_heartbeat:
                        elapsed = (now - machine.last_heartbeat).total_seconds()
                        if elapsed > timeout_seconds:
                            logger.warning(f"取票机心跳超时: {machine_id}, 最后心跳: {elapsed:.0f}秒前")
                            machine.status = TicketMachineStatus.OFFLINE
    
    def add_failure_callback(self, callback: callable):
        """
        添加故障回调
        """
        self._on_machine_failure_callbacks.append(callback)
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        获取统计信息
        """
        total = len(self._machines)
        online = sum(1 for m in self._machines.values() if m.status == TicketMachineStatus.ONLINE)
        offline = sum(1 for m in self._machines.values() if m.status == TicketMachineStatus.OFFLINE)
        error = sum(1 for m in self._machines.values() if m.status == TicketMachineStatus.ERROR)
        maintenance = sum(1 for m in self._machines.values() if m.status == TicketMachineStatus.MAINTENANCE)
        
        return {
            'total_machines': total,
            'online': online,
            'offline': offline,
            'error': error,
            'maintenance': maintenance,
            'cinema_count': len(self._cinema_machine_map)
        }


class BackupCheckInManager:
    """
    备用检票管理器
    实现：
    1. 多渠道检票方式
    2. 取票机故障自动切换
    3. 人工检票接口
    4. 短信验证码检票
    """
    
    _instance = None
    _lock = threading.Lock()
    
    SMS_CODE_EXPIRE_MINUTES = 5
    SMS_CODE_LENGTH = 6
    MAX_SEND_ATTEMPTS = 3
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init_manager()
        return cls._instance
    
    def _init_manager(self):
        """初始化管理器"""
        self._machine_manager = TicketMachineManager()
        self._sms_codes: Dict[str, Dict] = {}
        self._check_in_records: Dict[str, CheckInBackupRecord] = {}
        
        self.config = {
            'sms_code_expire_minutes': self.SMS_CODE_EXPIRE_MINUTES,
            'sms_code_length': self.SMS_CODE_LENGTH,
            'max_send_attempts': self.MAX_SEND_ATTEMPTS,
            'enable_manual_checkin': True,
            'enable_sms_checkin': True,
            'enable_face_recognition': False
        }
    
    def generate_sms_code(self, order_id: str, phone: str) -> Tuple[str, bool]:
        """
        生成短信验证码
        :return: (验证码, 是否成功)
        """
        if not self.config['enable_sms_checkin']:
            return "", False
        
        with self._lock:
            key = f"sms:{order_id}"
            
            if key in self._sms_codes:
                record = self._sms_codes[key]
                if record['send_attempts'] >= self.config['max_send_attempts']:
                    logger.warning(f"短信验证码发送次数超限: {order_id}")
                    return "", False
            
            code = ''.join([str(random.randint(0, 9)) for _ in range(self.config['sms_code_length'])])
            
            self._sms_codes[key] = {
                'code': code,
                'phone': phone,
                'order_id': order_id,
                'created_at': datetime.now(),
                'send_attempts': self._sms_codes.get(key, {}).get('send_attempts', 0) + 1,
                'verified': False
            }
            
            logger.info(f"生成短信验证码: order={order_id}, code={code}")
            
            return code, True
    
    def verify_sms_code(self, order_id: str, code: str) -> Tuple[bool, str]:
        """
        验证短信验证码
        :return: (是否验证通过, 消息)
        """
        key = f"sms:{order_id}"
        
        with self._lock:
            if key not in self._sms_codes:
                return False, "验证码不存在或已过期"
            
            record = self._sms_codes[key]
            
            expire_minutes = self.config['sms_code_expire_minutes']
            if (datetime.now() - record['created_at']).total_seconds() > expire_minutes * 60:
                del self._sms_codes[key]
                return False, "验证码已过期"
            
            if record['code'] != code:
                return False, "验证码错误"
            
            record['verified'] = True
            
            return True, "验证成功"
    
    def check_in_with_method(
        self,
        order_id: str,
        ticket_number: str,
        check_in_method: BackupCheckInMethod,
        machine_id: str = None,
        operator_id: str = None,
        operator_name: str = None,
        verification_data: Dict = None
    ) -> Tuple[bool, Optional[CheckInBackupRecord]]:
        """
        使用指定方式检票
        """
        if check_in_method == BackupCheckInMethod.SMS_CODE:
            if not self.config['enable_sms_checkin']:
                return False, None
            
            code = (verification_data or {}).get('code')
            if not code:
                return False, None
            
            verified, message = self.verify_sms_code(order_id, code)
            if not verified:
                logger.warning(f"短信验证码验证失败: {message}")
                return False, None
        
        elif check_in_method == BackupCheckInMethod.MANUAL:
            if not self.config['enable_manual_checkin']:
                return False, None
        
        elif check_in_method == BackupCheckInMethod.FACE_RECOGNITION:
            if not self.config['enable_face_recognition']:
                return False, None
        
        if machine_id:
            machine_health, _ = self._machine_manager.check_machine_health(machine_id)
            if not machine_health:
                logger.warning(f"取票机 {machine_id} 不可用，使用备用方式")
        
        record = CheckInBackupRecord(
            record_id=str(uuid.uuid4()),
            order_id=order_id,
            ticket_number=ticket_number,
            machine_id=machine_id,
            check_in_method=check_in_method,
            check_in_time=datetime.now(),
            operator_id=operator_id,
            operator_name=operator_name,
            is_backup=machine_id is None,
            notes=f"检票方式: {check_in_method.value}"
        )
        
        with self._lock:
            self._check_in_records[record.record_id] = record
        
        logger.info(f"检票成功: order={order_id}, method={check_in_method.value}")
        
        return True, record
    
    def get_backup_method_for_cinema(
        self,
        cinema_id: str,
        preferred_method: BackupCheckInMethod = BackupCheckInMethod.QR_CODE
    ) -> List[Tuple[BackupCheckInMethod, str]]:
        """
        获取影院可用的备用检票方式
        """
        methods = []
        
        machines = self._machine_manager.get_cinema_machines(cinema_id)
        online_machines = [m for m in machines if m.status == TicketMachineStatus.ONLINE]
        
        if online_machines:
            if preferred_method in [m.check_in_methods for m in online_machines]:
                methods.append((preferred_method, f"自动取票机（{len(online_machines)}台可用）"))
        
        if self.config['enable_manual_checkin']:
            methods.append((BackupCheckInMethod.MANUAL, "人工检票"))
        
        if self.config['enable_sms_checkin']:
            methods.append((BackupCheckInMethod.SMS_CODE, "短信验证码检票"))
        
        if self.config['enable_face_recognition']:
            methods.append((BackupCheckInMethod.FACE_RECOGNITION, "人脸识别检票"))
        
        methods.append((BackupCheckInMethod.ID_CARD, "身份证检票"))
        
        return methods
    
    def handle_machine_failure(self, machine: TicketMachine):
        """
        处理取票机故障
        """
        logger.warning(f"取票机故障，自动切换到备用方案: {machine.machine_id}")
        
        cinema_id = machine.cinema_id
        backup_methods = self.get_backup_method_for_cinema(cinema_id)
        
        if not backup_methods:
            logger.error(f"影院 {cinema_id} 没有可用的检票方式！")
        
        logger.info(f"可用备用检票方式: {[m[1] for m in backup_methods]}")
    
    def start(self):
        """
        启动服务
        """
        self._machine_manager.start_monitor()
        self._machine_manager.add_failure_callback(self.handle_machine_failure)
        logger.info("备用检票管理器已启动")
    
    def stop(self):
        """
        停止服务
        """
        self._machine_manager.stop_monitor()
        logger.info("备用检票管理器已停止")
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        获取统计信息
        """
        machine_stats = self._machine_manager.get_statistics()
        
        method_counts = {}
        for record in self._check_in_records.values():
            method = record.check_in_method.value
            method_counts[method] = method_counts.get(method, 0) + 1
        
        return {
            'machines': machine_stats,
            'check_in_records': len(self._check_in_records),
            'method_distribution': method_counts,
            'pending_sms_codes': len(self._sms_codes)
        }


def get_ticket_machine_manager() -> TicketMachineManager:
    """获取取票机管理器实例"""
    return TicketMachineManager()


def get_backup_checkin_manager() -> BackupCheckInManager:
    """获取备用检票管理器实例"""
    return BackupCheckInManager()
