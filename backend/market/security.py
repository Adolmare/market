from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.throttling import AnonRateThrottle,UserRateThrottle

def token_expired(token):
    age=settings.TOKEN_MAX_AGE_SECONDS
    return bool(age and (timezone.now()-token.created).total_seconds()>=age)

class ExpiringTokenAuthentication(TokenAuthentication):
    def authenticate_credentials(self,key):
        user,token=super().authenticate_credentials(key)
        if token_expired(token): raise AuthenticationFailed('Sesión vencida. Inicia sesión nuevamente.')
        return user,token
class AuthThrottle(AnonRateThrottle):
    scope='auth'
class CheckoutThrottle(UserRateThrottle):
    scope='checkout'
