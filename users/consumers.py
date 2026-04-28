import json
import asyncio
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.utils import timezone
from datetime import timedelta
import logging

logger = logging.getLogger(__name__)


class SeatStatusConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.showtime_id = self.scope['url_route']['kwargs']['showtime_id']
        self.room_group_name = f'seat_status_{self.showtime_id}'
        
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        
        await self.accept()
        
        await self.send_current_seat_status()
        
        logger.info(f"WebSocket连接建立: showtime_id={self.showtime_id}")
    
    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )
        
        logger.info(f"WebSocket连接断开: showtime_id={self.showtime_id}, close_code={close_code}")
    
    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
            message_type = data.get('type')
            
            if message_type == 'ping':
                await self.send(text_data=json.dumps({
                    'type': 'pong',
                    'timestamp': timezone.now().isoformat()
                }))
            
            elif message_type == 'refresh':
                await self.send_current_seat_status()
        
        except json.JSONDecodeError:
            logger.error(f"WebSocket消息解析失败: {text_data}")
    
    async def send_current_seat_status(self):
        from cinemas.models import Showtime, SeatLock, Seat
        
        showtime = await self.get_showtime(self.showtime_id)
        if not showtime:
            await self.send(text_data=json.dumps({
                'type': 'error',
                'message': '场次不存在'
            }))
            return
        
        now = timezone.now()
        locked_seats = await self.get_locked_seats(self.showtime_id, now)
        
        seats = await self.get_seats(showtime.auditorium.id)
        
        seat_status = []
        for seat in seats:
            is_locked = any(lock['seat_id'] == str(seat.id) for lock in locked_seats)
            seat_status.append({
                'id': str(seat.id),
                'row': seat.row,
                'col': seat.col,
                'seat_number': seat.seat_number,
                'seat_type': seat.seat_type,
                'status': seat.status,
                'is_locked': is_locked,
                'price': float(showtime.get_price_for_seat_type(seat.seat_type))
            })
        
        await self.send(text_data=json.dumps({
            'type': 'seat_status',
            'showtime_id': self.showtime_id,
            'timestamp': now.isoformat(),
            'seats': seat_status
        }))
    
    @database_sync_to_async
    def get_showtime(self, showtime_id):
        from cinemas.models import Showtime
        try:
            return Showtime.objects.select_related('auditorium').get(id=showtime_id)
        except Showtime.DoesNotExist:
            return None
    
    @database_sync_to_async
    def get_locked_seats(self, showtime_id, now):
        from cinemas.models import SeatLock
        return list(SeatLock.objects.filter(
            showtime_id=showtime_id,
            is_released=False,
            expire_time__gt=now
        ).values('seat_id', 'user_id', 'expire_time'))
    
    @database_sync_to_async
    def get_seats(self, auditorium_id):
        from cinemas.models import Seat
        return list(Seat.objects.filter(auditorium_id=auditorium_id).order_by('row', 'col'))
    
    async def seat_locked(self, event):
        await self.send(text_data=json.dumps({
            'type': 'seat_locked',
            'seat_id': event['seat_id'],
            'user_id': event['user_id'],
            'expire_time': event['expire_time']
        }))
    
    async def seat_released(self, event):
        await self.send(text_data=json.dumps({
            'type': 'seat_released',
            'seat_id': event['seat_id']
        }))
    
    async def seat_sold(self, event):
        await self.send(text_data=json.dumps({
            'type': 'seat_sold',
            'seat_id': event['seat_id'],
            'order_id': event['order_id']
        }))


class OrderStatusConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.order_id = self.scope['url_route']['kwargs']['order_id']
        self.room_group_name = f'order_status_{self.order_id}'
        
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        
        await self.accept()
        
        await self.send_current_order_status()
        
        logger.info(f"订单WebSocket连接建立: order_id={self.order_id}")
    
    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )
        
        logger.info(f"订单WebSocket连接断开: order_id={self.order_id}, close_code={close_code}")
    
    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
            message_type = data.get('type')
            
            if message_type == 'ping':
                await self.send(text_data=json.dumps({
                    'type': 'pong',
                    'timestamp': timezone.now().isoformat()
                }))
        
        except json.JSONDecodeError:
            logger.error(f"订单WebSocket消息解析失败: {text_data}")
    
    async def send_current_order_status(self):
        from bookings.models import Order
        
        order = await self.get_order(self.order_id)
        if not order:
            await self.send(text_data=json.dumps({
                'type': 'error',
                'message': '订单不存在'
            }))
            return
        
        await self.send(text_data=json.dumps({
            'type': 'order_status',
            'order_id': self.order_id,
            'order_number': order.order_number,
            'status': order.status,
            'status_display': order.get_status_display(),
            'timestamp': timezone.now().isoformat()
        }))
    
    @database_sync_to_async
    def get_order(self, order_id):
        from bookings.models import Order
        try:
            return Order.objects.get(id=order_id)
        except Order.DoesNotExist:
            return None
    
    async def order_updated(self, event):
        await self.send(text_data=json.dumps({
            'type': 'order_updated',
            'order_id': event['order_id'],
            'status': event['status'],
            'status_display': event['status_display'],
            'message': event.get('message'),
            'timestamp': event['timestamp']
        }))
    
    async def payment_success(self, event):
        await self.send(text_data=json.dumps({
            'type': 'payment_success',
            'order_id': event['order_id'],
            'transaction_id': event['transaction_id'],
            'paid_time': event['paid_time'],
            'message': '支付成功'
        }))


class NotificationConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope.get('user')
        
        if not self.user or not self.user.is_authenticated:
            await self.close(code=401)
            return
        
        self.user_id = str(self.user.id)
        self.room_group_name = f'notifications_{self.user_id}'
        
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        
        await self.accept()
        
        await self.send_unread_count()
        
        logger.info(f"通知WebSocket连接建立: user_id={self.user_id}")
    
    async def disconnect(self, close_code):
        if hasattr(self, 'room_group_name'):
            await self.channel_layer.group_discard(
                self.room_group_name,
                self.channel_name
            )
        
        logger.info(f"通知WebSocket连接断开: user_id={getattr(self, 'user_id', 'unknown')}, close_code={close_code}")
    
    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
            message_type = data.get('type')
            
            if message_type == 'ping':
                await self.send(text_data=json.dumps({
                    'type': 'pong',
                    'timestamp': timezone.now().isoformat()
                }))
            elif message_type == 'get_unread_count':
                await self.send_unread_count()
        
        except json.JSONDecodeError:
            logger.error(f"通知WebSocket消息解析失败: {text_data}")
    
    async def send_unread_count(self):
        from marketing.models import UserNotification
        
        unread_count = await self.get_unread_count(self.user_id)
        
        await self.send(text_data=json.dumps({
            'type': 'unread_count',
            'count': unread_count,
            'timestamp': timezone.now().isoformat()
        }))
    
    @database_sync_to_async
    def get_unread_count(self, user_id):
        from marketing.models import UserNotification
        return UserNotification.objects.filter(
            user_id=user_id,
            is_read=False,
            is_deleted=False
        ).count()
    
    async def new_notification(self, event):
        await self.send(text_data=json.dumps({
            'type': 'new_notification',
            'notification_id': event['notification_id'],
            'title': event['title'],
            'content': event['content'],
            'notification_type': event['notification_type'],
            'action_url': event.get('action_url'),
            'timestamp': event['timestamp']
        }))
        
        await self.send_unread_count()
    
    async def notification_read(self, event):
        await self.send(text_data=json.dumps({
            'type': 'notification_read',
            'notification_id': event['notification_id'],
            'timestamp': event['timestamp']
        }))
        
        await self.send_unread_count()
