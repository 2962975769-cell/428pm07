from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r'ws/seat-status/(?P<showtime_id>[^/]+)/$', consumers.SeatStatusConsumer.as_asgi()),
    re_path(r'ws/order-status/(?P<order_id>[^/]+)/$', consumers.OrderStatusConsumer.as_asgi()),
    re_path(r'ws/notifications/$', consumers.NotificationConsumer.as_asgi()),
]
