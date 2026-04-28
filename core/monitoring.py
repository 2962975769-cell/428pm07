import uuid
import logging
import time
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple, Set, Callable
from decimal import Decimal
from enum import Enum
from collections import defaultdict, deque

logger = logging.getLogger(__name__)


class MetricType(Enum):
    """监控指标类型"""
    COUNTER = 'counter'
    GAUGE = 'gauge'
    HISTOGRAM = 'histogram'
    TIMER = 'timer'


class AlertLevel(Enum):
    """告警级别"""
    INFO = 'info'
    WARNING = 'warning'
    CRITICAL = 'critical'
    FATAL = 'fatal'


class GrayReleaseStatus(Enum):
    """灰度发布状态"""
    DRAFT = 'draft'
    PENDING = 'pending'
    ACTIVE = 'active'
    PAUSED = 'paused'
    COMPLETED = 'completed'
    ROLLED_BACK = 'rolled_back'


@dataclass
class MetricRecord:
    """监控指标记录"""
    metric_name: str
    metric_type: MetricType
    value: float
    timestamp: datetime
    tags: Dict[str, str] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AlertRecord:
    """告警记录"""
    alert_id: str
    alert_name: str
    level: AlertLevel
    message: str
    triggered_at: datetime
    resolved_at: Optional[datetime] = None
    is_resolved: bool = False
    metric_name: Optional[str] = None
    metric_value: Optional[float] = None
    threshold: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class GrayReleaseRule:
    """灰度发布规则"""
    rule_id: str
    rule_name: str
    release_id: str
    condition_type: str
    condition_value: Any
    weight: int = 100
    is_active: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class GrayRelease:
    """灰度发布"""
    release_id: str
    release_name: str
    version: str
    target_version: str
    status: GrayReleaseStatus
    created_at: datetime
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    rules: List[GrayReleaseRule] = field(default_factory=list)
    traffic_percent: int = 0
    max_traffic_percent: int = 100
    increment_step: int = 10
    increment_interval_minutes: int = 30
    metadata: Dict[str, Any] = field(default_factory=dict)


class MetricsCollector:
    """
    指标收集器
    收集业务关键指标
    """
    
    _instance = None
    _lock = threading.Lock()
    
    MAX_METRIC_HISTORY = 10000
    METRIC_FLUSH_INTERVAL = 60
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init_collector()
        return cls._instance
    
    def _init_collector(self):
        """初始化收集器"""
        self._metrics: Dict[str, List[MetricRecord]] = defaultdict(list)
        self._counters: Dict[str, float] = defaultdict(float)
        self._gauges: Dict[str, float] = defaultdict(float)
        self._timers: Dict[str, deque] = defaultdict(lambda: deque(maxlen=1000))
        self._histograms: Dict[str, deque] = defaultdict(lambda: deque(maxlen=1000))
        
        self._flush_thread: Optional[threading.Thread] = None
        self._running = False
        self._on_flush_callbacks: List[Callable] = []
        
        self.config = {
            'max_history': self.MAX_METRIC_HISTORY,
            'flush_interval': self.METRIC_FLUSH_INTERVAL,
            'enable_auto_flush': True
        }
    
    def increment(
        self,
        metric_name: str,
        value: float = 1.0,
        tags: Dict[str, str] = None
    ):
        """
        增加计数器
        """
        with self._lock:
            self._counters[metric_name] += value
            
            record = MetricRecord(
                metric_name=metric_name,
                metric_type=MetricType.COUNTER,
                value=value,
                timestamp=datetime.now(),
                tags=tags or {}
            )
            self._metrics[metric_name].append(record)
            
            if len(self._metrics[metric_name]) > self.config['max_history']:
                self._metrics[metric_name] = self._metrics[metric_name][-self.config['max_history']:]
    
    def set_gauge(
        self,
        metric_name: str,
        value: float,
        tags: Dict[str, str] = None
    ):
        """
        设置仪表盘值
        """
        with self._lock:
            self._gauges[metric_name] = value
            
            record = MetricRecord(
                metric_name=metric_name,
                metric_type=MetricType.GAUGE,
                value=value,
                timestamp=datetime.now(),
                tags=tags or {}
            )
            self._metrics[metric_name].append(record)
            
            if len(self._metrics[metric_name]) > self.config['max_history']:
                self._metrics[metric_name] = self._metrics[metric_name][-self.config['max_history']:]
    
    def record_timer(
        self,
        metric_name: str,
        duration_seconds: float,
        tags: Dict[str, str] = None
    ):
        """
        记录计时器值
        """
        with self._lock:
            self._timers[metric_name].append(duration_seconds)
            
            record = MetricRecord(
                metric_name=metric_name,
                metric_type=MetricType.TIMER,
                value=duration_seconds,
                timestamp=datetime.now(),
                tags=tags or {}
            )
            self._metrics[metric_name].append(record)
            
            if len(self._metrics[metric_name]) > self.config['max_history']:
                self._metrics[metric_name] = self._metrics[metric_name][-self.config['max_history']:]
    
    def record_histogram(
        self,
        metric_name: str,
        value: float,
        tags: Dict[str, str] = None
    ):
        """
        记录直方图值
        """
        with self._lock:
            self._histograms[metric_name].append(value)
            
            record = MetricRecord(
                metric_name=metric_name,
                metric_type=MetricType.HISTOGRAM,
                value=value,
                timestamp=datetime.now(),
                tags=tags or {}
            )
            self._metrics[metric_name].append(record)
            
            if len(self._metrics[metric_name]) > self.config['max_history']:
                self._metrics[metric_name] = self._metrics[metric_name][-self.config['max_history']:]
    
    def get_counter(self, metric_name: str) -> float:
        """获取计数器值"""
        with self._lock:
            return self._counters.get(metric_name, 0.0)
    
    def get_gauge(self, metric_name: str) -> float:
        """获取仪表盘值"""
        with self._lock:
            return self._gauges.get(metric_name, 0.0)
    
    def get_timer_stats(self, metric_name: str) -> Dict[str, float]:
        """获取计时器统计"""
        with self._lock:
            timers = list(self._timers.get(metric_name, []))
        
        if not timers:
            return {'count': 0, 'avg': 0, 'min': 0, 'max': 0, 'p50': 0, 'p95': 0, 'p99': 0}
        
        timers.sort()
        count = len(timers)
        
        return {
            'count': count,
            'avg': sum(timers) / count,
            'min': timers[0],
            'max': timers[-1],
            'p50': timers[int(count * 0.5)],
            'p95': timers[int(count * 0.95)] if count > 0 else 0,
            'p99': timers[int(count * 0.99)] if count > 0 else 0
        }
    
    def get_histogram_stats(self, metric_name: str) -> Dict[str, float]:
        """获取直方图统计"""
        with self._lock:
            values = list(self._histograms.get(metric_name, []))
        
        if not values:
            return {'count': 0, 'avg': 0, 'min': 0, 'max': 0}
        
        return {
            'count': len(values),
            'avg': sum(values) / len(values),
            'min': min(values),
            'max': max(values)
        }
    
    def get_metric_history(
        self,
        metric_name: str,
        since: Optional[datetime] = None
    ) -> List[MetricRecord]:
        """获取指标历史"""
        with self._lock:
            records = list(self._metrics.get(metric_name, []))
        
        if since:
            records = [r for r in records if r.timestamp >= since]
        
        return records
    
    def start_flush(self):
        """启动自动刷新"""
        if self._running:
            return
        
        self._running = True
        
        def flush_loop():
            while self._running:
                try:
                    time.sleep(self.config['flush_interval'])
                    self.flush()
                except Exception as e:
                    logger.error(f"指标刷新线程异常: {e}")
        
        self._flush_thread = threading.Thread(target=flush_loop, daemon=True)
        self._flush_thread.start()
        logger.info("指标自动刷新线程已启动")
    
    def stop_flush(self):
        """停止自动刷新"""
        self._running = False
        if self._flush_thread:
            self._flush_thread.join(timeout=5)
        logger.info("指标自动刷新线程已停止")
    
    def flush(self):
        """刷新指标"""
        with self._lock:
            metrics_to_flush = dict(self._metrics)
            self._metrics.clear()
        
        for callback in self._on_flush_callbacks:
            try:
                callback(metrics_to_flush)
            except Exception as e:
                logger.error(f"指标刷新回调异常: {e}")
    
    def add_flush_callback(self, callback: Callable):
        """添加刷新回调"""
        self._on_flush_callbacks.append(callback)
    
    def get_all_stats(self) -> Dict[str, Any]:
        """获取所有统计"""
        with self._lock:
            return {
                'counters': dict(self._counters),
                'gauges': dict(self._gauges),
                'timers': {
                    name: self.get_timer_stats(name)
                    for name in self._timers
                },
                'histograms': {
                    name: self.get_histogram_stats(name)
                    for name in self._histograms
                }
            }


class AlertManager:
    """
    告警管理器
    管理告警规则和通知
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
        self._alerts: Dict[str, AlertRecord] = {}
        self._alert_rules: Dict[str, Dict] = {}
        self._on_alert_callbacks: List[Callable] = []
        
        self.config = {
            'cooldown_minutes': 5,
            'auto_resolve_enabled': True
        }
        
        self._register_default_rules()
    
    def _register_default_rules(self):
        """注册默认告警规则"""
        default_rules = [
            {
                'rule_name': 'high_error_rate',
                'metric_name': 'api_error_rate',
                'threshold': 0.05,
                'operator': '>',
                'level': AlertLevel.CRITICAL,
                'message': 'API错误率超过阈值'
            },
            {
                'rule_name': 'high_latency',
                'metric_name': 'api_latency_p99',
                'threshold': 3.0,
                'operator': '>',
                'level': AlertLevel.WARNING,
                'message': 'API延迟P99超过阈值'
            },
            {
                'rule_name': 'low_availability',
                'metric_name': 'system_availability',
                'threshold': 0.99,
                'operator': '<',
                'level': AlertLevel.CRITICAL,
                'message': '系统可用性低于阈值'
            },
            {
                'rule_name': 'high_cpu_usage',
                'metric_name': 'cpu_usage',
                'threshold': 80.0,
                'operator': '>',
                'level': AlertLevel.WARNING,
                'message': 'CPU使用率过高'
            },
            {
                'rule_name': 'high_memory_usage',
                'metric_name': 'memory_usage',
                'threshold': 85.0,
                'operator': '>',
                'level': AlertLevel.WARNING,
                'message': '内存使用率过高'
            },
            {
                'rule_name': 'payment_failure_rate',
                'metric_name': 'payment_failure_rate',
                'threshold': 0.1,
                'operator': '>',
                'level': AlertLevel.CRITICAL,
                'message': '支付失败率过高'
            },
            {
                'rule_name': 'order_creation_rate',
                'metric_name': 'order_creation_rate',
                'threshold': 100,
                'operator': '>',
                'level': AlertLevel.INFO,
                'message': '订单创建速率异常'
            }
        ]
        
        for rule in default_rules:
            self._alert_rules[rule['rule_name']] = rule
    
    def register_alert_rule(
        self,
        rule_name: str,
        metric_name: str,
        threshold: float,
        operator: str,
        level: AlertLevel,
        message: str
    ):
        """注册告警规则"""
        with self._lock:
            self._alert_rules[rule_name] = {
                'rule_name': rule_name,
                'metric_name': metric_name,
                'threshold': threshold,
                'operator': operator,
                'level': level,
                'message': message
            }
        
        logger.info(f"注册告警规则: {rule_name}")
    
    def check_alert_rules(self, metrics: Dict[str, Any]):
        """检查告警规则"""
        for rule_name, rule in self._alert_rules.items():
            metric_name = rule['metric_name']
            threshold = rule['threshold']
            operator = rule['operator']
            level = rule['level']
            message = rule['message']
            
            metric_value = self._get_metric_value(metric_name, metrics)
            if metric_value is None:
                continue
            
            should_alert = False
            if operator == '>':
                should_alert = metric_value > threshold
            elif operator == '>=':
                should_alert = metric_value >= threshold
            elif operator == '<':
                should_alert = metric_value < threshold
            elif operator == '<=':
                should_alert = metric_value <= threshold
            elif operator == '==':
                should_alert = metric_value == threshold
            
            if should_alert:
                self.trigger_alert(
                    alert_name=rule_name,
                    level=level,
                    message=f"{message}: {metric_value} (阈值: {threshold})",
                    metric_name=metric_name,
                    metric_value=metric_value,
                    threshold=threshold
                )
    
    def _get_metric_value(self, metric_name: str, metrics: Dict[str, Any]) -> Optional[float]:
        """从指标中获取值"""
        if 'gauges' in metrics and metric_name in metrics['gauges']:
            return metrics['gauges'][metric_name]
        
        if 'counters' in metrics and metric_name in metrics['counters']:
            return metrics['counters'][metric_name]
        
        if 'timers' in metrics and metric_name in metrics['timers']:
            timer_stats = metrics['timers'][metric_name]
            if 'p99' in metric_name:
                return timer_stats.get('p99')
            elif 'p95' in metric_name:
                return timer_stats.get('p95')
            elif 'avg' in metric_name:
                return timer_stats.get('avg')
            return timer_stats.get('max')
        
        return None
    
    def trigger_alert(
        self,
        alert_name: str,
        level: AlertLevel,
        message: str,
        metric_name: str = None,
        metric_value: float = None,
        threshold: float = None,
        metadata: Dict[str, Any] = None
    ) -> AlertRecord:
        """触发告警"""
        with self._lock:
            active_alert = None
            for alert in self._alerts.values():
                if alert.alert_name == alert_name and not alert.is_resolved:
                    active_alert = alert
                    break
            
            if active_alert:
                cooldown_seconds = self.config['cooldown_minutes'] * 60
                if (datetime.now() - active_alert.triggered_at).total_seconds() < cooldown_seconds:
                    return active_alert
            
            alert_id = str(uuid.uuid4())
            
            record = AlertRecord(
                alert_id=alert_id,
                alert_name=alert_name,
                level=level,
                message=message,
                triggered_at=datetime.now(),
                metric_name=metric_name,
                metric_value=metric_value,
                threshold=threshold,
                metadata=metadata or {}
            )
            
            self._alerts[alert_id] = record
            
            logger.warning(f"触发告警 [{level.value}]: {alert_name} - {message}")
            
            for callback in self._on_alert_callbacks:
                try:
                    callback(record)
                except Exception as e:
                    logger.error(f"告警回调执行失败: {e}")
            
            return record
    
    def resolve_alert(self, alert_id: str) -> bool:
        """解决告警"""
        with self._lock:
            if alert_id not in self._alerts:
                return False
            
            alert = self._alerts[alert_id]
            alert.is_resolved = True
            alert.resolved_at = datetime.now()
            
            logger.info(f"告警已解决: {alert.alert_name}")
            
            return True
    
    def get_active_alerts(self) -> List[AlertRecord]:
        """获取活跃告警"""
        with self._lock:
            return [
                alert for alert in self._alerts.values()
                if not alert.is_resolved
            ]
    
    def get_alert_history(
        self,
        since: Optional[datetime] = None,
        level: Optional[AlertLevel] = None
    ) -> List[AlertRecord]:
        """获取告警历史"""
        with self._lock:
            alerts = list(self._alerts.values())
        
        if since:
            alerts = [a for a in alerts if a.triggered_at >= since]
        
        if level:
            alerts = [a for a in alerts if a.level == level]
        
        return alerts
    
    def add_alert_callback(self, callback: Callable):
        """添加告警回调"""
        self._on_alert_callbacks.append(callback)


class GrayReleaseManager:
    """
    灰度发布管理器
    实现：
    1. 灰度规则管理
    2. 流量自动递增
    3. 自动回滚
    4. 多维度灰度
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
        self._releases: Dict[str, GrayRelease] = {}
        self._monitor_thread: Optional[threading.Thread] = None
        self._running = False
        
        self.config = {
            'auto_increment_enabled': True,
            'auto_rollback_enabled': True,
            'rollback_error_threshold': 0.05,
            'rollback_latency_threshold': 5.0
        }
    
    def create_release(
        self,
        release_name: str,
        version: str,
        target_version: str,
        initial_traffic_percent: int = 10,
        max_traffic_percent: int = 100,
        increment_step: int = 10,
        increment_interval_minutes: int = 30
    ) -> GrayRelease:
        """
        创建灰度发布
        """
        release_id = str(uuid.uuid4())
        
        release = GrayRelease(
            release_id=release_id,
            release_name=release_name,
            version=version,
            target_version=target_version,
            status=GrayReleaseStatus.DRAFT,
            created_at=datetime.now(),
            traffic_percent=initial_traffic_percent,
            max_traffic_percent=max_traffic_percent,
            increment_step=increment_step,
            increment_interval_minutes=increment_interval_minutes
        )
        
        with self._lock:
            self._releases[release_id] = release
        
        logger.info(f"创建灰度发布: {release_name} ({version} -> {target_version})")
        
        return release
    
    def add_rule(
        self,
        release_id: str,
        rule_name: str,
        condition_type: str,
        condition_value: Any,
        weight: int = 100
    ) -> Optional[GrayReleaseRule]:
        """
        添加灰度规则
        
        条件类型:
        - user_id: 按用户ID
        - user_group: 按用户分组
        - ip_range: 按IP范围
        - region: 按地区
        - percentage: 按流量百分比
        - device: 按设备类型
        """
        with self._lock:
            if release_id not in self._releases:
                logger.error(f"灰度发布不存在: {release_id}")
                return None
            
            release = self._releases[release_id]
            
            rule = GrayReleaseRule(
                rule_id=str(uuid.uuid4()),
                rule_name=rule_name,
                release_id=release_id,
                condition_type=condition_type,
                condition_value=condition_value,
                weight=weight
            )
            
            release.rules.append(rule)
        
        logger.info(f"添加灰度规则: {rule_name} to {release.release_name}")
        
        return rule
    
    def start_release(self, release_id: str) -> bool:
        """
        启动灰度发布
        """
        with self._lock:
            if release_id not in self._releases:
                return False
            
            release = self._releases[release_id]
            release.status = GrayReleaseStatus.ACTIVE
            release.start_time = datetime.now()
        
        logger.info(f"启动灰度发布: {release.release_name}")
        
        if not self._running:
            self._start_monitor()
        
        return True
    
    def pause_release(self, release_id: str) -> bool:
        """
        暂停灰度发布
        """
        with self._lock:
            if release_id not in self._releases:
                return False
            
            release = self._releases[release_id]
            release.status = GrayReleaseStatus.PAUSED
        
        logger.info(f"暂停灰度发布: {release.release_name}")
        return True
    
    def resume_release(self, release_id: str) -> bool:
        """
        恢复灰度发布
        """
        with self._lock:
            if release_id not in self._releases:
                return False
            
            release = self._releases[release_id]
            release.status = GrayReleaseStatus.ACTIVE
        
        logger.info(f"恢复灰度发布: {release.release_name}")
        return True
    
    def complete_release(self, release_id: str) -> bool:
        """
        完成灰度发布
        """
        with self._lock:
            if release_id not in self._releases:
                return False
            
            release = self._releases[release_id]
            release.status = GrayReleaseStatus.COMPLETED
            release.end_time = datetime.now()
            release.traffic_percent = 100
        
        logger.info(f"完成灰度发布: {release.release_name}")
        return True
    
    def rollback_release(self, release_id: str, reason: str = "") -> bool:
        """
        回滚灰度发布
        """
        with self._lock:
            if release_id not in self._releases:
                return False
            
            release = self._releases[release_id]
            release.status = GrayReleaseStatus.ROLLED_BACK
            release.end_time = datetime.now()
            release.traffic_percent = 0
            release.metadata['rollback_reason'] = reason
        
        logger.warning(f"回滚灰度发布: {release.release_name}, 原因: {reason}")
        return True
    
    def should_use_new_version(
        self,
        release_id: str,
        user_id: str = None,
        user_group: str = None,
        ip_address: str = None,
        region: str = None,
        device_type: str = None
    ) -> Tuple[bool, str]:
        """
        判断是否应该使用新版本
        :return: (是否使用新版本, 匹配的规则名称)
        """
        with self._lock:
            if release_id not in self._releases:
                return False, ""
            
            release = self._releases[release_id]
            
            if release.status not in [GrayReleaseStatus.ACTIVE, GrayReleaseStatus.PAUSED]:
                return False, ""
            
            if release.traffic_percent <= 0:
                return False, ""
            
            if release.traffic_percent >= 100:
                return True, "full_traffic"
            
            for rule in release.rules:
                if not rule.is_active:
                    continue
                
                matched = False
                
                if rule.condition_type == 'user_id' and user_id:
                    matched = user_id in rule.condition_value
                
                elif rule.condition_type == 'user_group' and user_group:
                    matched = user_group == rule.condition_value
                
                elif rule.condition_type == 'ip_range' and ip_address:
                    matched = self._ip_in_range(ip_address, rule.condition_value)
                
                elif rule.condition_type == 'region' and region:
                    matched = region == rule.condition_value
                
                elif rule.condition_type == 'percentage':
                    hash_value = self._hash_user(user_id or ip_address or str(uuid.uuid4()))
                    matched = hash_value % 100 < release.traffic_percent
                
                elif rule.condition_type == 'device' and device_type:
                    matched = device_type == rule.condition_value
                
                if matched:
                    return True, rule.rule_name
            
            hash_value = self._hash_user(user_id or ip_address or str(uuid.uuid4()))
            if hash_value % 100 < release.traffic_percent:
                return True, "percentage_match"
            
            return False, ""
    
    def _hash_user(self, value: str) -> int:
        """
        简单的哈希函数，用于百分比判断
        """
        import hashlib
        hash_result = hashlib.md5(value.encode('utf-8')).hexdigest()
        return int(hash_result[:8], 16)
    
    def _ip_in_range(self, ip: str, ip_range: str) -> bool:
        """
        检查IP是否在范围内
        """
        try:
            import ipaddress
            ip_obj = ipaddress.ip_address(ip)
            network = ipaddress.ip_network(ip_range, strict=False)
            return ip_obj in network
        except Exception:
            return False
    
    def _start_monitor(self):
        """
        启动监控线程
        """
        if self._running:
            return
        
        self._running = True
        
        def monitor_loop():
            while self._running:
                try:
                    time.sleep(60)
                    self._monitor_releases()
                except Exception as e:
                    logger.error(f"灰度发布监控线程异常: {e}")
        
        self._monitor_thread = threading.Thread(target=monitor_loop, daemon=True)
        self._monitor_thread.start()
        logger.info("灰度发布监控线程已启动")
    
    def _monitor_releases(self):
        """
        监控灰度发布
        """
        with self._lock:
            releases_to_process = [
                r for r in self._releases.values()
                if r.status == GrayReleaseStatus.ACTIVE
            ]
        
        for release in releases_to_process:
            if self.config['auto_increment_enabled']:
                if release.start_time:
                    elapsed_minutes = (datetime.now() - release.start_time).total_seconds() / 60
                    increments = int(elapsed_minutes / release.increment_interval_minutes)
                    
                    new_percent = min(
                        release.traffic_percent + (increments * release.increment_step),
                        release.max_traffic_percent
                    )
                    
                    if new_percent > release.traffic_percent:
                        release.traffic_percent = new_percent
                        logger.info(f"灰度发布流量递增: {release.release_name} -> {new_percent}%")
            
            if self.config['auto_rollback_enabled']:
                metrics = MetricsCollector().get_all_stats()
                
                error_rate = metrics.get('counters', {}).get('api_error_rate', 0)
                if error_rate > self.config['rollback_error_threshold']:
                    self.rollback_release(release.release_id, f"错误率过高: {error_rate}")
                    continue
                
                latency_stats = metrics.get('timers', {}).get('api_latency', {})
                p99_latency = latency_stats.get('p99', 0)
                if p99_latency > self.config['rollback_latency_threshold']:
                    self.rollback_release(release.release_id, f"延迟过高: {p99_latency}s")
    
    def get_release(self, release_id: str) -> Optional[GrayRelease]:
        """获取灰度发布"""
        return self._releases.get(release_id)
    
    def get_active_releases(self) -> List[GrayRelease]:
        """获取活跃的灰度发布"""
        return [
            r for r in self._releases.values()
            if r.status in [GrayReleaseStatus.ACTIVE, GrayReleaseStatus.PAUSED]
        ]
    
    def stop_monitor(self):
        """停止监控"""
        self._running = False
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5)
        logger.info("灰度发布监控线程已停止")


class BusinessMetrics:
    """
    业务关键指标
    定义和记录关键业务指标
    """
    
    METRIC_ORDER_CREATED = 'order_created'
    METRIC_ORDER_CANCELLED = 'order_cancelled'
    METRIC_ORDER_COMPLETED = 'order_completed'
    METRIC_PAYMENT_SUCCESS = 'payment_success'
    METRIC_PAYMENT_FAILED = 'payment_failed'
    METRIC_REFUND_REQUESTED = 'refund_requested'
    METRIC_REFUND_COMPLETED = 'refund_completed'
    METRIC_SEAT_LOCKED = 'seat_locked'
    METRIC_SEAT_RELEASED = 'seat_released'
    METRIC_API_REQUEST = 'api_request'
    METRIC_API_ERROR = 'api_error'
    METRIC_API_LATENCY = 'api_latency'
    METRIC_USER_LOGIN = 'user_login'
    METRIC_USER_REGISTER = 'user_register'
    METRIC_CINEMA_CHECKIN = 'cinema_checkin'
    METRIC_TICKET_PRINTED = 'ticket_printed'
    
    @classmethod
    def record_order_created(cls, order_id: str, cinema_id: str = None):
        """记录订单创建"""
        MetricsCollector().increment(
            cls.METRIC_ORDER_CREATED,
            tags={'cinema_id': cinema_id or 'unknown'}
        )
    
    @classmethod
    def record_order_cancelled(cls, order_id: str, reason: str = None):
        """记录订单取消"""
        MetricsCollector().increment(
            cls.METRIC_ORDER_CANCELLED,
            tags={'reason': reason or 'unknown'}
        )
    
    @classmethod
    def record_order_completed(cls, order_id: str):
        """记录订单完成"""
        MetricsCollector().increment(cls.METRIC_ORDER_COMPLETED)
    
    @classmethod
    def record_payment_success(cls, amount: float, method: str = None):
        """记录支付成功"""
        MetricsCollector().increment(
            cls.METRIC_PAYMENT_SUCCESS,
            tags={'method': method or 'unknown'}
        )
        MetricsCollector().record_histogram(
            'payment_amount',
            amount
        )
    
    @classmethod
    def record_payment_failed(cls, error_code: str = None):
        """记录支付失败"""
        MetricsCollector().increment(
            cls.METRIC_PAYMENT_FAILED,
            tags={'error_code': error_code or 'unknown'}
        )
    
    @classmethod
    def record_api_latency(cls, endpoint: str, duration_seconds: float, is_error: bool = False):
        """记录API延迟"""
        MetricsCollector().record_timer(
            f"{cls.METRIC_API_LATENCY}_{endpoint}",
            duration_seconds
        )
        MetricsCollector().increment(cls.METRIC_API_REQUEST)
        
        if is_error:
            MetricsCollector().increment(cls.METRIC_API_ERROR)
    
    @classmethod
    def record_checkin(cls, method: str = None):
        """记录检票"""
        MetricsCollector().increment(
            cls.METRIC_CINEMA_CHECKIN,
            tags={'method': method or 'unknown'}
        )
    
    @classmethod
    def get_order_metrics(cls) -> Dict[str, Any]:
        """获取订单指标"""
        collector = MetricsCollector()
        return {
            'created': collector.get_counter(cls.METRIC_ORDER_CREATED),
            'cancelled': collector.get_counter(cls.METRIC_ORDER_CANCELLED),
            'completed': collector.get_counter(cls.METRIC_ORDER_COMPLETED)
        }
    
    @classmethod
    def get_payment_metrics(cls) -> Dict[str, Any]:
        """获取支付指标"""
        collector = MetricsCollector()
        success = collector.get_counter(cls.METRIC_PAYMENT_SUCCESS)
        failed = collector.get_counter(cls.METRIC_PAYMENT_FAILED)
        total = success + failed
        
        return {
            'success': success,
            'failed': failed,
            'total': total,
            'success_rate': success / total if total > 0 else 1.0,
            'failure_rate': failed / total if total > 0 else 0.0
        }
    
    @classmethod
    def get_api_metrics(cls) -> Dict[str, Any]:
        """获取API指标"""
        collector = MetricsCollector()
        requests = collector.get_counter(cls.METRIC_API_REQUEST)
        errors = collector.get_counter(cls.METRIC_API_ERROR)
        
        return {
            'total_requests': requests,
            'total_errors': errors,
            'error_rate': errors / requests if requests > 0 else 0.0,
            'latency_stats': collector.get_timer_stats(cls.METRIC_API_LATENCY)
        }


def get_metrics_collector() -> MetricsCollector:
    """获取指标收集器实例"""
    return MetricsCollector()


def get_alert_manager() -> AlertManager:
    """获取告警管理器实例"""
    return AlertManager()


def get_gray_release_manager() -> GrayReleaseManager:
    """获取灰度发布管理器实例"""
    return GrayReleaseManager()
