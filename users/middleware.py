import json
from django.utils.deprecation import MiddlewareMixin
from django.utils.functional import SimpleLazyObject


class AccessibilityMiddleware(MiddlewareMixin):
    def process_request(self, request):
        accessibility_headers = {
            'X-Content-Type-Options': 'nosniff',
            'X-Frame-Options': 'SAMEORIGIN',
            'X-XSS-Protection': '1; mode=block',
            'Content-Security-Policy': "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; script-src 'self'",
        }
        request.accessibility_headers = accessibility_headers
        
        if request.user.is_authenticated and hasattr(request.user, 'accessibility_preferences'):
            request.user_accessibility = request.user.accessibility_preferences
        else:
            request.user_accessibility = {}
    
    def process_response(self, request, response):
        if hasattr(request, 'accessibility_headers'):
            for header, value in request.accessibility_headers.items():
                response[header] = value
        return response


class MaintenanceMiddleware(MiddlewareMixin):
    MAINTENANCE_MODE = False
    
    def process_request(self, request):
        if self.MAINTENANCE_MODE:
            if request.user.is_authenticated and request.user.is_admin:
                return None
            
            from django.http import HttpResponse
            response = HttpResponse(
                json.dumps({
                    'error': '系统维护中',
                    'message': '系统正在进行维护，请稍后再试。'
                }),
                content_type='application/json',
                status=503
            )
            response['Retry-After'] = '3600'
            return response
        
        return None
