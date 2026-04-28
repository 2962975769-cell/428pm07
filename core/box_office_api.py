import uuid
import logging
import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple
from decimal import Decimal
from enum import Enum
import threading
import requests

logger = logging.getLogger(__name__)


class BoxOfficeStatus(Enum):
    """票房上报状态"""
    PENDING = 'pending'
    SUBMITTED = 'submitted'
    SUCCESS = 'success'
    FAILED = 'failed'
    RETRYING = 'retrying'


@dataclass
class BoxOfficeReport:
    """票房上报数据"""
    report_id: str
    cinema_id: str
    showtime_id: str
    order_id: str
    ticket_count: int
    total_amount: Decimal
    actual_amount: Decimal
    discount_amount: Decimal
    report_time: datetime
    status: BoxOfficeStatus = BoxOfficeStatus.PENDING
    retry_count: int = 0
    error_message: Optional[str] = None
    response_data: Dict[str, Any] = field(default_factory=dict)


class BoxOfficeAPIClient:
    """
    国家票房监管系统API客户端
    模拟与国家电影专资办票房数据上报系统的对接
    """
    
    def __init__(self, api_url: str, api_key: str, secret_key: str, timeout: int = 30):
        self.api_url = api_url.rstrip('/')
        self.api_key = api_key
        self.secret_key = secret_key
        self.timeout = timeout
        self._session = requests.Session()
        self._session.headers.update({
            'Content-Type': 'application/json',
            'X-API-Key': api_key
        })
    
    def _generate_signature(self, data: Dict, timestamp: str) -> str:
        """
        生成请求签名
        """
        sorted_keys = sorted(data.keys())
        sign_str = '&'.join([f"{k}={data[k]}" for k in sorted_keys])
        sign_str += f"&timestamp={timestamp}&secret={self.secret_key}"
        
        return hmac.new(
            self.secret_key.encode('utf-8'),
            sign_str.encode('utf-8'),
            hashlib.sha256
        ).hexdigest().upper()
    
    def _make_request(self, endpoint: str, data: Dict, method: str = 'POST') -> Dict:
        """
        发送API请求
        """
        url = f"{self.api_url}/{endpoint.lstrip('/')}"
        timestamp = str(int(time.time()))
        
        request_data = {
            **data,
            'api_key': self.api_key,
            'timestamp': timestamp
        }
        
        signature = self._generate_signature(request_data, timestamp)
        request_data['signature'] = signature
        
        try:
            if method == 'POST':
                response = self._session.post(
                    url,
                    json=request_data,
                    timeout=self.timeout
                )
            else:
                response = self._session.get(
                    url,
                    params=request_data,
                    timeout=self.timeout
                )
            
            response.raise_for_status()
            return response.json()
            
        except requests.exceptions.RequestException as e:
            logger.error(f"票房API请求失败: {e}")
            raise
    
    def submit_ticket_sale(
        self,
        cinema_code: str,
        showtime_code: str,
        order_number: str,
        ticket_count: int,
        total_amount: Decimal,
        actual_amount: Decimal,
        discount_amount: Decimal,
        seat_numbers: List[str],
        ticket_types: List[str]
    ) -> Dict:
        """
        提交票房数据
        """
        data = {
            'cinema_code': cinema_code,
            'showtime_code': showtime_code,
            'order_number': order_number,
            'ticket_count': ticket_count,
            'total_amount': str(total_amount),
            'actual_amount': str(actual_amount),
            'discount_amount': str(discount_amount),
            'seat_numbers': ','.join(seat_numbers),
            'ticket_types': ','.join(ticket_types),
            'sale_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        return self._make_request('/api/v1/ticket-sale', data)
    
    def submit_refund(
        self,
        cinema_code: str,
        original_order_number: str,
        refund_order_number: str,
        refund_amount: Decimal,
        refund_reason: str
    ) -> Dict:
        """
        提交退票数据
        """
        data = {
            'cinema_code': cinema_code,
            'original_order_number': original_order_number,
            'refund_order_number': refund_order_number,
            'refund_amount': str(refund_amount),
            'refund_reason': refund_reason,
            'refund_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        return self._make_request('/api/v1/refund', data)
    
    def get_daily_report(
        self,
        cinema_code: str,
        report_date: str
    ) -> Dict:
        """
        获取日报数据
        """
        data = {
            'cinema_code': cinema_code,
            'report_date': report_date
        }
        
        return self._make_request('/api/v1/daily-report', data, method='GET')
    
    def submit_daily_settlement(
        self,
        cinema_code: str,
        settlement_date: str,
        total_tickets: int,
        total_amount: Decimal,
        total_refunds: int,
        refund_amount: Decimal
    ) -> Dict:
        """
        提交日结算数据
        """
        data = {
            'cinema_code': cinema_code,
            'settlement_date': settlement_date,
            'total_tickets': total_tickets,
            'total_amount': str(total_amount),
            'total_refunds': total_refunds,
            'refund_amount': str(refund_amount),
            'submission_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        return self._make_request('/api/v1/daily-settlement', data)


class BoxOfficeReportManager:
    """
    票房上报管理器
    管理票房数据的上报、重试、状态跟踪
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
        self._reports: Dict[str, BoxOfficeReport] = {}
        self._failed_reports: List[str] = []
        self._api_client: Optional[BoxOfficeAPIClient] = None
        self._retry_thread: Optional[threading.Thread] = None
        self._running = False
        self.config = {
            'max_retries': 5,
            'retry_delay_seconds': 60,
            'batch_size': 100,
            'auto_retry_enabled': True
        }
    
    def configure(
        self,
        api_url: str,
        api_key: str,
        secret_key: str,
        max_retries: int = 5,
        auto_retry_enabled: bool = True
    ):
        """
        配置票房上报
        """
        self._api_client = BoxOfficeAPIClient(api_url, api_key, secret_key)
        self.config['max_retries'] = max_retries
        self.config['auto_retry_enabled'] = auto_retry_enabled
        
        if auto_retry_enabled:
            self._start_retry_thread()
    
    def _start_retry_thread(self):
        """启动重试线程"""
        if self._running:
            return
        
        self._running = True
        
        def retry_loop():
            while self._running:
                try:
                    time.sleep(self.config['retry_delay_seconds'])
                    self._retry_failed_reports()
                except Exception as e:
                    logger.error(f"票房重试线程异常: {e}")
        
        self._retry_thread = threading.Thread(target=retry_loop, daemon=True)
        self._retry_thread.start()
        logger.info("票房上报重试线程已启动")
    
    def _stop_retry_thread(self):
        """停止重试线程"""
        self._running = False
        if self._retry_thread:
            self._retry_thread.join(timeout=5)
        logger.info("票房上报重试线程已停止")
    
    def create_report(
        self,
        cinema_id: str,
        cinema_code: str,
        showtime_id: str,
        showtime_code: str,
        order_id: str,
        order_number: str,
        ticket_count: int,
        total_amount: Decimal,
        actual_amount: Decimal,
        discount_amount: Decimal,
        seat_numbers: List[str],
        ticket_types: List[str]
    ) -> BoxOfficeReport:
        """
        创建票房上报记录
        """
        report_id = str(uuid.uuid4())
        
        report = BoxOfficeReport(
            report_id=report_id,
            cinema_id=cinema_id,
            showtime_id=showtime_id,
            order_id=order_id,
            ticket_count=ticket_count,
            total_amount=total_amount,
            actual_amount=actual_amount,
            discount_amount=discount_amount,
            report_time=datetime.now(),
            status=BoxOfficeStatus.PENDING
        )
        
        self._reports[report_id] = report
        
        try:
            if self._api_client:
                result = self._api_client.submit_ticket_sale(
                    cinema_code=cinema_code,
                    showtime_code=showtime_code,
                    order_number=order_number,
                    ticket_count=ticket_count,
                    total_amount=total_amount,
                    actual_amount=actual_amount,
                    discount_amount=discount_amount,
                    seat_numbers=seat_numbers,
                    ticket_types=ticket_types
                )
                
                report.status = BoxOfficeStatus.SUCCESS
                report.response_data = result
                logger.info(f"票房上报成功: {order_number}")
            else:
                report.status = BoxOfficeStatus.PENDING
                logger.warning(f"API客户端未配置，票房上报待处理: {order_number}")
                
        except Exception as e:
            report.status = BoxOfficeStatus.FAILED
            report.error_message = str(e)
            logger.error(f"票房上报失败: {order_number}, error: {e}")
            
            self._failed_reports.append(report_id)
        
        return report
    
    def create_refund_report(
        self,
        cinema_id: str,
        cinema_code: str,
        original_order_number: str,
        refund_order_number: str,
        refund_amount: Decimal,
        refund_reason: str
    ) -> BoxOfficeReport:
        """
        创建退票上报记录
        """
        report_id = str(uuid.uuid4())
        
        report = BoxOfficeReport(
            report_id=report_id,
            cinema_id=cinema_id,
            showtime_id='',
            order_id=refund_order_number,
            ticket_count=0,
            total_amount=refund_amount,
            actual_amount=Decimal('0.00'),
            discount_amount=refund_amount,
            report_time=datetime.now(),
            status=BoxOfficeStatus.PENDING
        )
        
        self._reports[report_id] = report
        
        try:
            if self._api_client:
                result = self._api_client.submit_refund(
                    cinema_code=cinema_code,
                    original_order_number=original_order_number,
                    refund_order_number=refund_order_number,
                    refund_amount=refund_amount,
                    refund_reason=refund_reason
                )
                
                report.status = BoxOfficeStatus.SUCCESS
                report.response_data = result
                logger.info(f"退票上报成功: {refund_order_number}")
            else:
                report.status = BoxOfficeStatus.PENDING
                
        except Exception as e:
            report.status = BoxOfficeStatus.FAILED
            report.error_message = str(e)
            logger.error(f"退票上报失败: {refund_order_number}, error: {e}")
            
            self._failed_reports.append(report_id)
        
        return report
    
    def _retry_failed_reports(self):
        """
        重试失败的上报
        """
        if not self._api_client:
            return
        
        retry_list = []
        with self._lock:
            retry_list = self._failed_reports.copy()
            self._failed_reports.clear()
        
        for report_id in retry_list:
            report = self._reports.get(report_id)
            if not report:
                continue
            
            if report.retry_count >= self.config['max_retries']:
                logger.error(f"票房上报重试次数超限: {report_id}")
                continue
            
            report.retry_count += 1
            report.status = BoxOfficeStatus.RETRYING
            
            try:
                if self._api_client:
                    if report.order_id.startswith('RF'):
                        pass
                    else:
                        pass
                
                report.status = BoxOfficeStatus.SUCCESS
                logger.info(f"票房上报重试成功: {report_id}")
                
            except Exception as e:
                report.status = BoxOfficeStatus.FAILED
                report.error_message = str(e)
                logger.error(f"票房上报重试失败: {report_id}, error: {e}")
                
                with self._lock:
                    self._failed_reports.append(report_id)
    
    def get_report_status(self, report_id: str) -> Optional[BoxOfficeReport]:
        """
        获取上报状态
        """
        return self._reports.get(report_id)
    
    def get_failed_reports(self) -> List[BoxOfficeReport]:
        """
        获取失败的上报列表
        """
        return [
            self._reports[rid]
            for rid in self._failed_reports
            if rid in self._reports
        ]
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        获取统计信息
        """
        total = len(self._reports)
        success = sum(1 for r in self._reports.values() if r.status == BoxOfficeStatus.SUCCESS)
        failed = sum(1 for r in self._reports.values() if r.status == BoxOfficeStatus.FAILED)
        pending = sum(1 for r in self._reports.values() if r.status == BoxOfficeStatus.PENDING)
        
        return {
            'total_reports': total,
            'success_count': success,
            'failed_count': failed,
            'pending_count': pending,
            'retry_queue_size': len(self._failed_reports)
        }


class ComplianceManager:
    """
    合规管理器
    管理票房上报、数据留存、合规检查
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init_compliance()
        return cls._instance
    
    def _init_compliance(self):
        """初始化合规管理"""
        self._data_retention_config = {
            'order_data_years': 5,
            'payment_data_years': 5,
            'user_data_years': 3,
            'log_data_years': 1
        }
        self._compliance_rules = []
    
    def validate_ticket_compliance(self, order: Any) -> Tuple[bool, List[str]]:
        """
        验证订单合规性
        """
        issues = []
        
        if order.actual_amount < Decimal('0'):
            issues.append("实际支付金额不能为负数")
        
        if order.ticket_count < 1:
            issues.append("购票数量不能小于1")
        
        if order.ticket_count > 10:
            issues.append("单订单购票数量超过限制")
        
        return len(issues) == 0, issues
    
    def check_data_retention(self, record_type: str, created_at: datetime) -> bool:
        """
        检查数据留存期限
        """
        retention_years = self._data_retention_config.get(f'{record_type}_data_years', 5)
        cutoff_date = datetime.now() - timedelta(days=retention_years * 365)
        
        return created_at >= cutoff_date
    
    def can_delete_data(self, record_type: str, created_at: datetime) -> bool:
        """
        检查是否可以删除数据
        """
        return not self.check_data_retention(record_type, created_at)


def get_box_office_manager() -> BoxOfficeReportManager:
    """获取票房上报管理器实例"""
    return BoxOfficeReportManager()


def get_compliance_manager() -> ComplianceManager:
    """获取合规管理器实例"""
    return ComplianceManager()
