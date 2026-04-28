import uuid
import logging
import json
import pickle
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple, Type, Callable, Union
from decimal import Decimal
from enum import Enum
import threading
import hashlib

logger = logging.getLogger(__name__)


class CacheConsistencyMode(Enum):
    """缓存一致性模式"""
    CACHE_ASIDE = 'cache_aside'
    WRITE_THROUGH = 'write_through'
    WRITE_BEHIND = 'write_behind'
    DOUBLE_WRITE = 'double_write'


class CacheWriteStatus(Enum):
    """缓存写入状态"""
    PENDING = 'pending'
    SUCCESS = 'success'
    FAILED = 'failed'
    RETRYING = 'retrying'


@dataclass
class CacheEntry:
    """缓存条目"""
    key: str
    value: Any
    created_at: datetime
    expire_at: Optional[datetime]
    version: int = 1
    checksum: str = ""


@dataclass
class DoubleWriteRecord:
    """双写记录"""
    record_id: str
    cache_key: str
    db_operation: str
    db_model: str
    db_pk: Any
    status: CacheWriteStatus
    retry_count: int
    created_at: datetime
    last_attempt_at: Optional[datetime]
    error_message: Optional[str]


class CacheDoubleWriteStrategy:
    """
    缓存双写策略
    保障数据库与缓存的数据一致性
    
    实现策略：
    1. Cache-Aside Pattern：读时先查缓存，不命中查数据库，然后写入缓存
    2. Write-Through Pattern：写时同时更新数据库和缓存
    3. Write-Behind Pattern：写时先写缓存，异步更新数据库
    4. Double-Write Pattern：先写数据库，再写缓存，失败重试
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init_strategy()
        return cls._instance
    
    def _init_strategy(self):
        """初始化策略"""
        self._redis_client: Optional[Any] = None
        self._cache_store: Dict[str, CacheEntry] = {}
        self._double_write_queue: List[DoubleWriteRecord] = []
        self._retry_thread: Optional[threading.Thread] = None
        self._running = False
        
        self.config = {
            'consistency_mode': CacheConsistencyMode.DOUBLE_WRITE,
            'default_ttl_seconds': 3600,
            'max_retries': 5,
            'retry_delay_seconds': 60,
            'enable_logging': True,
            'enable_stats': True,
            'max_cache_size': 10000
        }
        
        self._stats = {
            'cache_hits': 0,
            'cache_misses': 0,
            'db_reads': 0,
            'db_writes': 0,
            'cache_writes': 0,
            'double_write_success': 0,
            'double_write_failed': 0,
            'retries_executed': 0
        }
    
    def configure(
        self,
        redis_client: Optional[Any] = None,
        consistency_mode: CacheConsistencyMode = CacheConsistencyMode.DOUBLE_WRITE,
        default_ttl_seconds: int = 3600,
        max_retries: int = 5
    ):
        """
        配置缓存策略
        """
        self._redis_client = redis_client
        self.config['consistency_mode'] = consistency_mode
        self.config['default_ttl_seconds'] = default_ttl_seconds
        self.config['max_retries'] = max_retries
        
        if not self._running:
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
                    self._process_retry_queue()
                except Exception as e:
                    logger.error(f"缓存重试线程异常: {e}")
        
        self._retry_thread = threading.Thread(target=retry_loop, daemon=True)
        self._retry_thread.start()
        logger.info("缓存双写重试线程已启动")
    
    def _stop_retry_thread(self):
        """停止重试线程"""
        self._running = False
        if self._retry_thread:
            self._retry_thread.join(timeout=5)
        logger.info("缓存双写重试线程已停止")
    
    def _generate_key(self, model_class: Type, pk: Any, suffix: str = "") -> str:
        """
        生成缓存键
        """
        model_name = model_class.__name__.lower()
        pk_str = str(pk)
        
        if suffix:
            return f"cache:{model_name}:{pk_str}:{suffix}"
        
        return f"cache:{model_name}:{pk_str}"
    
    def _generate_checksum(self, value: Any) -> str:
        """
        生成数据校验和
        """
        try:
            data_str = json.dumps(value, default=str, sort_keys=True)
            return hashlib.md5(data_str.encode('utf-8')).hexdigest()
        except Exception:
            return str(id(value))
    
    def _serialize_value(self, value: Any) -> bytes:
        """
        序列化值
        """
        return pickle.dumps(value)
    
    def _deserialize_value(self, data: bytes) -> Any:
        """
        反序列化值
        """
        return pickle.loads(data)
    
    def _is_expired(self, entry: CacheEntry) -> bool:
        """
        检查是否过期
        """
        if entry.expire_at is None:
            return False
        return datetime.now() > entry.expire_at
    
    def _get_from_cache(self, key: str) -> Optional[CacheEntry]:
        """
        从缓存获取
        """
        if self._redis_client:
            try:
                data = self._redis_client.get(key)
                if data:
                    try:
                        entry_data = self._deserialize_value(data)
                        return CacheEntry(**entry_data)
                    except Exception:
                        pass
            except Exception as e:
                logger.error(f"Redis读取失败: {e}")
        
        if key in self._cache_store:
            entry = self._cache_store[key]
            if self._is_expired(entry):
                del self._cache_store[key]
                return None
            return entry
        
        return None
    
    def _set_to_cache(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> bool:
        """
        写入缓存
        """
        if ttl_seconds is None:
            ttl_seconds = self.config['default_ttl_seconds']
        
        entry = CacheEntry(
            key=key,
            value=value,
            created_at=datetime.now(),
            expire_at=datetime.now() + timedelta(seconds=ttl_seconds) if ttl_seconds else None,
            checksum=self._generate_checksum(value)
        )
        
        success = False
        
        if self._redis_client:
            try:
                entry_dict = {
                    'key': entry.key,
                    'value': entry.value,
                    'created_at': entry.created_at,
                    'expire_at': entry.expire_at,
                    'version': entry.version,
                    'checksum': entry.checksum
                }
                
                serialized = self._serialize_value(entry_dict)
                
                if ttl_seconds:
                    self._redis_client.setex(key, ttl_seconds, serialized)
                else:
                    self._redis_client.set(key, serialized)
                
                success = True
            except Exception as e:
                logger.error(f"Redis写入失败: {e}")
        
        if len(self._cache_store) >= self.config['max_cache_size']:
            self._cleanup_expired_entries()
        
        self._cache_store[key] = entry
        
        if self.config['enable_stats']:
            self._stats['cache_writes'] += 1
        
        return success or True
    
    def _delete_from_cache(self, key: str) -> bool:
        """
        从缓存删除
        """
        success = False
        
        if self._redis_client:
            try:
                result = self._redis_client.delete(key)
                success = result > 0
            except Exception as e:
                logger.error(f"Redis删除失败: {e}")
        
        if key in self._cache_store:
            del self._cache_store[key]
        
        return success or True
    
    def _cleanup_expired_entries(self):
        """
        清理过期缓存
        """
        expired_keys = [
            key for key, entry in self._cache_store.items()
            if self._is_expired(entry)
        ]
        
        for key in expired_keys:
            del self._cache_store[key]
    
    def get_or_load(
        self,
        model_class: Type,
        pk: Any,
        load_func: Callable[[Any], Any],
        ttl_seconds: Optional[int] = None
    ) -> Tuple[Any, bool]:
        """
        Cache-Aside 模式：获取或加载数据
        :return: (数据, 是否来自缓存)
        """
        key = self._generate_key(model_class, pk)
        
        entry = self._get_from_cache(key)
        
        if entry:
            if self.config['enable_stats']:
                self._stats['cache_hits'] += 1
            return entry.value, True
        
        if self.config['enable_stats']:
            self._stats['cache_misses'] += 1
        
        if self.config['enable_stats']:
            self._stats['db_reads'] += 1
        
        value = load_func(pk)
        
        if value is not None:
            self._set_to_cache(key, value, ttl_seconds)
        
        return value, False
    
    def write_with_cache(
        self,
        model_class: Type,
        pk: Any,
        value: Any,
        write_func: Callable[[Any], Any],
        ttl_seconds: Optional[int] = None,
        consistency_mode: Optional[CacheConsistencyMode] = None
    ) -> Tuple[Any, bool]:
        """
        写入数据并更新缓存
        :return: (写入结果, 缓存同步是否成功)
        """
        if consistency_mode is None:
            consistency_mode = self.config['consistency_mode']
        
        key = self._generate_key(model_class, pk)
        
        if self.config['enable_stats']:
            self._stats['db_writes'] += 1
        
        if consistency_mode == CacheConsistencyMode.WRITE_THROUGH:
            return self._write_through(key, value, write_func, ttl_seconds)
        elif consistency_mode == CacheConsistencyMode.WRITE_BEHIND:
            return self._write_behind(key, value, write_func, ttl_seconds)
        elif consistency_mode == CacheConsistencyMode.DOUBLE_WRITE:
            return self._double_write(key, value, write_func, ttl_seconds, model_class, pk)
        else:
            return self._cache_aside_write(key, value, write_func, ttl_seconds)
    
    def _write_through(
        self,
        key: str,
        value: Any,
        write_func: Callable,
        ttl_seconds: Optional[int]
    ) -> Tuple[Any, bool]:
        """
        Write-Through 模式：同时写入数据库和缓存
        """
        try:
            result = write_func(value)
            
            cache_success = self._set_to_cache(key, value, ttl_seconds)
            
            if self.config['enable_stats']:
                self._stats['double_write_success'] += 1
            
            return result, cache_success
            
        except Exception as e:
            logger.error(f"Write-Through 失败: {e}")
            raise
    
    def _write_behind(
        self,
        key: str,
        value: Any,
        write_func: Callable,
        ttl_seconds: Optional[int]
    ) -> Tuple[Any, bool]:
        """
        Write-Behind 模式：先写缓存，异步写数据库
        """
        cache_success = self._set_to_cache(key, value, ttl_seconds)
        
        def async_write():
            try:
                write_func(value)
            except Exception as e:
                logger.error(f"Write-Behind 异步写入失败: {e}")
        
        thread = threading.Thread(target=async_write, daemon=True)
        thread.start()
        
        return value, cache_success
    
    def _double_write(
        self,
        key: str,
        value: Any,
        write_func: Callable,
        ttl_seconds: Optional[int],
        model_class: Type,
        pk: Any
    ) -> Tuple[Any, bool]:
        """
        Double-Write 模式：先写数据库，再写缓存，失败重试
        """
        result = write_func(value)
        
        try:
            cache_success = self._set_to_cache(key, value, ttl_seconds)
            
            if cache_success:
                if self.config['enable_stats']:
                    self._stats['double_write_success'] += 1
                return result, True
            else:
                raise Exception("缓存写入失败")
                
        except Exception as e:
            logger.warning(f"Double-Write 缓存写入失败，加入重试队列: {e}")
            
            record = DoubleWriteRecord(
                record_id=str(uuid.uuid4()),
                cache_key=key,
                db_operation='update',
                db_model=model_class.__name__,
                db_pk=pk,
                status=CacheWriteStatus.RETRYING,
                retry_count=0,
                created_at=datetime.now(),
                last_attempt_at=datetime.now(),
                error_message=str(e)
            )
            
            with self._lock:
                self._double_write_queue.append(record)
            
            if self.config['enable_stats']:
                self._stats['double_write_failed'] += 1
            
            return result, False
    
    def _cache_aside_write(
        self,
        key: str,
        value: Any,
        write_func: Callable,
        ttl_seconds: Optional[int]
    ) -> Tuple[Any, bool]:
        """
        Cache-Aside 写入：先写数据库，再删除缓存
        """
        result = write_func(value)
        
        self._delete_from_cache(key)
        
        return result, True
    
    def _process_retry_queue(self):
        """
        处理重试队列
        """
        with self._lock:
            retry_records = self._double_write_queue.copy()
            self._double_write_queue = []
        
        for record in retry_records:
            if record.retry_count >= self.config['max_retries']:
                record.status = CacheWriteStatus.FAILED
                logger.error(f"缓存双写重试次数超限: {record.cache_key}")
                continue
            
            try:
                entry = self._get_from_cache(record.cache_key)
                
                if entry:
                    self._set_to_cache(
                        record.cache_key,
                        entry.value,
                        self.config['default_ttl_seconds']
                    )
                    record.status = CacheWriteStatus.SUCCESS
                    record.last_attempt_at = datetime.now()
                    
                    if self.config['enable_stats']:
                        self._stats['retries_executed'] += 1
                        self._stats['double_write_success'] += 1
                    
                    logger.info(f"缓存双写重试成功: {record.cache_key}")
                else:
                    record.status = CacheWriteStatus.PENDING
                    record.retry_count += 1
                    record.last_attempt_at = datetime.now()
                    
                    with self._lock:
                        self._double_write_queue.append(record)
                    
            except Exception as e:
                record.status = CacheWriteStatus.RETRYING
                record.retry_count += 1
                record.last_attempt_at = datetime.now()
                record.error_message = str(e)
                
                with self._lock:
                    self._double_write_queue.append(record)
                
                if self.config['enable_stats']:
                    self._stats['retries_executed'] += 1
                
                logger.warning(f"缓存双写重试失败: {record.cache_key}, 重试次数: {record.retry_count}")
    
    def invalidate_cache(self, model_class: Type, pk: Any, suffix: str = "") -> bool:
        """
        使缓存失效
        """
        key = self._generate_key(model_class, pk, suffix)
        
        return self._delete_from_cache(key)
    
    def invalidate_pattern(self, pattern: str) -> int:
        """
        按模式使缓存失效
        """
        count = 0
        
        if self._redis_client:
            try:
                keys = self._redis_client.keys(pattern)
                if keys:
                    count = self._redis_client.delete(*keys)
            except Exception as e:
                logger.error(f"Redis按模式删除失败: {e}")
        
        keys_to_delete = [
            key for key in self._cache_store.keys()
            if self._match_pattern(key, pattern)
        ]
        
        for key in keys_to_delete:
            del self._cache_store[key]
            count += 1
        
        return count
    
    def _match_pattern(self, key: str, pattern: str) -> bool:
        """简单的模式匹配"""
        import fnmatch
        return fnmatch.fnmatch(key, pattern)
    
    def get_stats(self) -> Dict[str, Any]:
        """
        获取统计信息
        """
        hit_ratio = 0.0
        total_requests = self._stats['cache_hits'] + self._stats['cache_misses']
        if total_requests > 0:
            hit_ratio = self._stats['cache_hits'] / total_requests
        
        return {
            **self._stats,
            'cache_hit_ratio': hit_ratio,
            'retry_queue_size': len(self._double_write_queue),
            'cache_size': len(self._cache_store)
        }
    
    def clear_stats(self):
        """
        清除统计信息
        """
        for key in self._stats:
            self._stats[key] = 0


class CacheManager:
    """
    缓存管理器
    提供集中的缓存管理接口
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
        self.strategy = CacheDoubleWriteStrategy()
        self._model_cache_configs: Dict[str, Dict] = {}
    
    def configure_model_cache(
        self,
        model_class: Type,
        ttl_seconds: int = 3600,
        cache_fields: Optional[List[str]] = None,
        auto_invalidate: bool = True
    ):
        """
        配置模型缓存
        """
        model_name = model_class.__name__.lower()
        
        self._model_cache_configs[model_name] = {
            'ttl_seconds': ttl_seconds,
            'cache_fields': cache_fields,
            'auto_invalidate': auto_invalidate
        }
    
    def get_model_cache_config(self, model_class: Type) -> Dict:
        """
        获取模型缓存配置
        """
        model_name = model_class.__name__.lower()
        return self._model_cache_configs.get(model_name, {
            'ttl_seconds': 3600,
            'cache_fields': None,
            'auto_invalidate': True
        })


def get_cache_strategy() -> CacheDoubleWriteStrategy:
    """获取缓存双写策略实例"""
    return CacheDoubleWriteStrategy()


def get_cache_manager() -> CacheManager:
    """获取缓存管理器实例"""
    return CacheManager()
