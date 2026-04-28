import uuid
import time
import logging
from threading import Thread, local
from contextlib import contextmanager
from typing import Optional, Callable, Any, Dict
from datetime import datetime, timedelta
import redis

logger = logging.getLogger(__name__)


class RedisDistributedLock:
    """
    Redis分布式锁实现
    支持：
    1. 可重入锁 (基于线程本地存储)
    2. 自动续期 (看门狗机制)
    3. 锁释放安全检查
    """
    
    LOCK_PREFIX = "lock:"
    DEFAULT_EXPIRE = 30
    WATCHDOG_INTERVAL = 10
    
    _thread_local = local()
    
    def __init__(self, redis_client: redis.Redis, lock_key: str, expire: int = DEFAULT_EXPIRE):
        self.redis = redis_client
        self.lock_key = f"{self.LOCK_PREFIX}{lock_key}"
        self.expire = expire
        self.lock_value = None
        self.acquired = False
        self.watchdog_thread: Optional[Thread] = None
        self._stop_watchdog = False
    
    def acquire(self, timeout: Optional[int] = None, blocking: bool = True) -> bool:
        """
        尝试获取锁
        :param timeout: 超时时间(秒)，None表示无限等待
        :param blocking: 是否阻塞等待
        :return: 是否成功获取锁
        """
        if hasattr(self._thread_local, 'locks'):
            current_locks = getattr(self._thread_local, 'locks', {})
            if self.lock_key in current_locks:
                current_locks[self.lock_key] += 1
                logger.debug(f"可重入锁: {self.lock_key}, 计数: {current_locks[self.lock_key]}")
                return True
        
        self.lock_value = str(uuid.uuid4())
        start_time = time.time()
        
        while True:
            result = self.redis.set(
                self.lock_key,
                self.lock_value,
                nx=True,
                ex=self.expire
            )
            
            if result:
                self.acquired = True
                self._start_watchdog()
                
                if not hasattr(self._thread_local, 'locks'):
                    self._thread_local.locks = {}
                self._thread_local.locks[self.lock_key] = 1
                
                logger.debug(f"获取锁成功: {self.lock_key}, value: {self.lock_value}")
                return True
            
            if not blocking:
                logger.debug(f"获取锁失败(非阻塞): {self.lock_key}")
                return False
            
            if timeout is not None and time.time() - start_time > timeout:
                logger.warning(f"获取锁超时: {self.lock_key}")
                return False
            
            time.sleep(0.1)
    
    def release(self) -> bool:
        """
        释放锁
        :return: 是否成功释放
        """
        if hasattr(self._thread_local, 'locks'):
            current_locks = getattr(self._thread_local, 'locks', {})
            if self.lock_key in current_locks:
                current_locks[self.lock_key] -= 1
                if current_locks[self.lock_key] > 0:
                    logger.debug(f"可重入锁递减: {self.lock_key}, 剩余计数: {current_locks[self.lock_key]}")
                    return True
                else:
                    del current_locks[self.lock_key]
        
        if not self.acquired:
            return False
        
        self._stop_watchdog = True
        if self.watchdog_thread:
            self.watchdog_thread.join(timeout=2)
        
        script = """
            if redis.call('get', KEYS[1]) == ARGV[1] then
                return redis.call('del', KEYS[1])
            else
                return 0
            end
        """
        
        result = self.redis.eval(script, 1, self.lock_key, self.lock_value)
        
        self.acquired = False
        logger.debug(f"释放锁: {self.lock_key}, 结果: {result}")
        
        return bool(result)
    
    def _start_watchdog(self):
        """启动看门狗线程，自动续期锁"""
        if self.expire < self.WATCHDOG_INTERVAL * 2:
            return
        
        def watchdog():
            while not self._stop_watchdog:
                time.sleep(self.WATCHDOG_INTERVAL)
                
                if self.acquired and not self._stop_watchdog:
                    try:
                        script = """
                            if redis.call('get', KEYS[1]) == ARGV[1] then
                                return redis.call('pexpire', KEYS[1], ARGV[2])
                            else
                                return 0
                            end
                        """
                        result = self.redis.eval(
                            script, 1, 
                            self.lock_key, self.lock_value,
                            self.expire * 1000
                        )
                        if result:
                            logger.debug(f"锁续期成功: {self.lock_key}")
                    except Exception as e:
                        logger.error(f"锁续期失败: {self.lock_key}, error: {e}")
                        break
        
        self.watchdog_thread = Thread(target=watchdog, daemon=True)
        self.watchdog_thread.start()
    
    def __enter__(self):
        self.acquire()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()
        return False


class DistributedLockManager:
    """
    分布式锁管理器
    提供便捷的锁获取和管理接口
    """
    
    _redis_client: Optional[redis.Redis] = None
    
    @classmethod
    def init_redis(cls, redis_client: redis.Redis):
        """初始化Redis客户端"""
        cls._redis_client = redis_client
    
    @classmethod
    def get_redis(cls) -> redis.Redis:
        """获取Redis客户端"""
        if cls._redis_client is None:
            try:
                import os
                import django
                os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cinema_system.settings')
                django.setup()
                
                from django.conf import settings
                if hasattr(settings, 'CACHES'):
                    cache_config = settings.CACHES.get('default', {})
                    if cache_config.get('BACKEND') == 'django_redis.cache.RedisCache':
                        location = cache_config.get('LOCATION', 'redis://localhost:6379/1')
                        cls._redis_client = redis.from_url(location)
            except Exception as e:
                logger.warning(f"Redis初始化失败，使用本地内存锁: {e}")
                cls._redis_client = None
        
        return cls._redis_client
    
    @classmethod
    @contextmanager
    def lock(cls, key: str, expire: int = 30, timeout: Optional[int] = None):
        """
        获取分布式锁的上下文管理器
        :param key: 锁键
        :param expire: 过期时间(秒)
        :param timeout: 获取超时时间(秒)
        """
        redis_client = cls.get_redis()
        
        if redis_client:
            lock = RedisDistributedLock(redis_client, key, expire)
            try:
                lock.acquire(timeout=timeout)
                yield lock
            finally:
                lock.release()
        else:
            from threading import Lock
            if not hasattr(cls, '_local_locks'):
                cls._local_locks = {}
            
            if key not in cls._local_locks:
                cls._local_locks[key] = Lock()
            
            with cls._local_locks[key]:
                yield None
    
    @classmethod
    def acquire_lock(cls, key: str, expire: int = 30, timeout: Optional[int] = None) -> RedisDistributedLock:
        """
        直接获取锁对象
        """
        redis_client = cls.get_redis()
        
        if redis_client:
            lock = RedisDistributedLock(redis_client, key, expire)
            lock.acquire(timeout=timeout)
            return lock
        else:
            from threading import Lock
            if not hasattr(cls, '_local_locks'):
                cls._local_locks = {}
            
            if key not in cls._local_locks:
                cls._local_locks[key] = Lock()
            
            cls._local_locks[key].acquire(timeout=timeout if timeout else -1)
            return None
    
    @classmethod
    def get_lock_key_for_showtime_seats(cls, showtime_id: str, seat_ids: list) -> str:
        """
        为场次座位生成唯一锁键
        """
        sorted_seats = sorted(seat_ids)
        seats_hash = hash(tuple(sorted_seats))
        return f"showtime:{showtime_id}:seats:{seats_hash}"
    
    @classmethod
    def get_lock_key_for_order(cls, order_id: str) -> str:
        """为订单生成唯一锁键"""
        return f"order:{order_id}"
    
    @classmethod
    def get_lock_key_for_payment(cls, payment_id: str) -> str:
        """为支付生成唯一锁键"""
        return f"payment:{payment_id}"
    
    @classmethod
    def get_lock_key_for_user(cls, user_id: str, operation: str) -> str:
        """为用户操作生成唯一锁键"""
        return f"user:{user_id}:{operation}"


class MemoryLock:
    """
    内存锁，用于单进程环境或Redis不可用的情况
    """
    
    _locks: Dict[str, Any] = {}
    _lock = None
    
    @classmethod
    def _get_global_lock(cls):
        if cls._lock is None:
            import threading
            cls._lock = threading.RLock()
        return cls._lock
    
    def __init__(self, key: str):
        self.key = key
        self.acquired = False
    
    def acquire(self, timeout: Optional[int] = None) -> bool:
        import threading
        
        global_lock = self._get_global_lock()
        
        if not global_lock.acquire(timeout=timeout if timeout else -1):
            return False
        
        try:
            if self.key not in self._locks:
                self._locks[self.key] = threading.RLock()
            
            local_lock = self._locks[self.key]
            self.acquired = local_lock.acquire(timeout=timeout if timeout else -1)
            return self.acquired
        finally:
            global_lock.release()
    
    def release(self):
        if self.acquired:
            global_lock = self._get_global_lock()
            global_lock.acquire()
            
            try:
                if self.key in self._locks:
                    self._locks[self.key].release()
                self.acquired = False
            finally:
                global_lock.release()
    
    def __enter__(self):
        self.acquire()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()
        return False


def with_distributed_lock(
    key: str,
    expire: int = 30,
    timeout: Optional[int] = None,
    key_generator: Optional[Callable[..., str]] = None
):
    """
    分布式锁装饰器
    :param key: 锁键
    :param expire: 过期时间
    :param timeout: 超时时间
    :param key_generator: 动态生成锁键的函数，参数为被装饰函数的参数
    """
    def decorator(func: Callable):
        def wrapper(*args, **kwargs):
            lock_key = key
            if key_generator:
                lock_key = key_generator(*args, **kwargs)
            
            with DistributedLockManager.lock(lock_key, expire, timeout):
                return func(*args, **kwargs)
        
        return wrapper
    return decorator
