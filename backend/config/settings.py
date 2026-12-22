import os
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'local-only-sahago-dev-key-not-for-production')
DEBUG = True  # únicamente desarrollo local
ALLOWED_HOSTS = ['localhost', '127.0.0.1']
INSTALLED_APPS = ['config.admin_apps.SuperAdminConfig','django.contrib.auth','django.contrib.contenttypes','django.contrib.sessions','django.contrib.messages','django.contrib.staticfiles','rest_framework','rest_framework.authtoken','market']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware','django.contrib.sessions.middleware.SessionMiddleware','django.middleware.common.CommonMiddleware','django.middleware.csrf.CsrfViewMiddleware','django.contrib.auth.middleware.AuthenticationMiddleware','django.contrib.messages.middleware.MessageMiddleware','django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF = 'config.urls'
TEMPLATES = [{'BACKEND':'django.template.backends.django.DjangoTemplates','APP_DIRS':True,'OPTIONS':{'context_processors':['django.template.context_processors.request','django.contrib.auth.context_processors.auth','django.contrib.messages.context_processors.messages']}}]
DATABASES = {'default': {'ENGINE':'django.db.backends.sqlite3','NAME':BASE_DIR/'db.sqlite3'}}
AUTH_PASSWORD_VALIDATORS = [{'NAME':'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},{'NAME':'django.contrib.auth.password_validation.MinimumLengthValidator'},{'NAME':'django.contrib.auth.password_validation.CommonPasswordValidator'},{'NAME':'django.contrib.auth.password_validation.NumericPasswordValidator'}]
LANGUAGE_CODE='es-co'
TIME_ZONE='America/Bogota'
USE_TZ=True
STATIC_URL='static/'
DEFAULT_AUTO_FIELD='django.db.models.BigAutoField'
REST_FRAMEWORK={'DEFAULT_AUTHENTICATION_CLASSES':['rest_framework.authentication.TokenAuthentication'],'DEFAULT_PERMISSION_CLASSES':['rest_framework.permissions.IsAuthenticated'],'DEFAULT_THROTTLE_CLASSES':['rest_framework.throttling.AnonRateThrottle','rest_framework.throttling.UserRateThrottle'],'DEFAULT_THROTTLE_RATES':{'anon':'60/min','user':'180/min'}}

# Tarifa única provisional de domicilio en COP, configurable por entorno.
DELIVERY_FEE_COP = int(os.environ.get("DELIVERY_FEE_COP", "4000"))
if not 0 <= DELIVERY_FEE_COP <= 100000000:
    raise ValueError("DELIVERY_FEE_COP fuera del rango permitido")

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
MIDDLEWARE.insert(0,'market.diagnostics.ApiDiagnostics')
INSTALLED_APPS.append('platform_admin.apps.PlatformAdminConfig')

# 0.9.5: safe production settings are explicit; local SQLite remains the default.
from .env import flag,required,csv
PRODUCTION=flag(os.environ,'SAHAGO_PRODUCTION',False)
DEBUG=flag(os.environ,'DJANGO_DEBUG',not PRODUCTION)
if PRODUCTION and DEBUG: raise ValueError('DEBUG no puede estar activo en producción')
ALLOWED_HOSTS=csv(os.environ,'DJANGO_ALLOWED_HOSTS','localhost,127.0.0.1,[::1]')
CSRF_TRUSTED_ORIGINS=csv(os.environ,'DJANGO_CSRF_TRUSTED_ORIGINS')
if PRODUCTION:
    SECRET_KEY=required(os.environ,'DJANGO_SECRET_KEY',50)
    ALLOWED_HOSTS=csv(os.environ,'DJANGO_ALLOWED_HOSTS')
    if not ALLOWED_HOSTS or '*' in ALLOWED_HOSTS: raise ValueError('Configura hosts de producción concretos')
    if not CSRF_TRUSTED_ORIGINS or any(not x.startswith('https://') for x in CSRF_TRUSTED_ORIGINS): raise ValueError('Configura orígenes CSRF HTTPS')
    SECURE_SSL_REDIRECT=True
    SESSION_COOKIE_SECURE=True
    CSRF_COOKIE_SECURE=True
    SECURE_HSTS_SECONDS=int(os.environ.get('DJANGO_HSTS_SECONDS','3600'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS=False
    SECURE_REFERRER_POLICY='strict-origin-when-cross-origin'
    SECURE_CONTENT_TYPE_NOSNIFF=True
    SECURE_CROSS_ORIGIN_OPENER_POLICY='same-origin'
    X_FRAME_OPTIONS='DENY'
    SESSION_COOKIE_HTTPONLY=True
    CSRF_COOKIE_HTTPONLY=True
    if flag(os.environ,'DJANGO_TRUST_PROXY',False): SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO','https')
DB_ENGINE=os.environ.get('SAHAGO_DB','postgres' if PRODUCTION else 'sqlite')
if DB_ENGINE=='postgres':
    DATABASES={'default':{'ENGINE':'django.db.backends.postgresql','NAME':required(os.environ,'POSTGRES_DB'),'USER':required(os.environ,'POSTGRES_USER'),'PASSWORD':required(os.environ,'POSTGRES_PASSWORD',12 if PRODUCTION else 1),'HOST':os.environ.get('POSTGRES_HOST','127.0.0.1'),'PORT':os.environ.get('POSTGRES_PORT','5432'),'CONN_MAX_AGE':0,'OPTIONS':{'sslmode':os.environ.get('POSTGRES_SSLMODE','prefer')}}}
elif DB_ENGINE!='sqlite' or PRODUCTION: raise ValueError('Producción requiere PostgreSQL; en local usa sqlite o postgres')
REALTIME_ENABLED=flag(os.environ,'SAHAGO_REALTIME',PRODUCTION)
# Compliance switches remain explicit: publish reviewed legal texts before requiring consent.
REQUIRE_LEGAL_CONSENT=flag(os.environ,'SAHAGO_REQUIRE_LEGAL_CONSENT',PRODUCTION)
REQUIRE_COURIER_COMPLIANCE=flag(os.environ,'SAHAGO_REQUIRE_COURIER_COMPLIANCE',PRODUCTION)
ADMIN_MFA_REQUIRED=flag(os.environ,'SAHAGO_ADMIN_MFA_REQUIRED',PRODUCTION)
REDIS_URL=os.environ.get('REDIS_URL','')
CHANNEL_REDIS_URL=os.environ.get('CHANNEL_REDIS_URL',REDIS_URL)
if PRODUCTION and (not REDIS_URL or not CHANNEL_REDIS_URL): raise ValueError('Configura Redis para producción')
if REDIS_URL:
    CACHES={'default':{'BACKEND':'django.core.cache.backends.redis.RedisCache','LOCATION':REDIS_URL,'KEY_PREFIX':'sahago'}}
if REALTIME_ENABLED:
    INSTALLED_APPS.insert(0,'daphne')
    ASGI_APPLICATION='config.asgi.application'
    CHANNEL_LAYERS={'default':{'BACKEND':'channels_redis.core.RedisChannelLayer','CONFIG':{'hosts':[CHANNEL_REDIS_URL],'prefix':'sahago-ws'}}} if CHANNEL_REDIS_URL else {'default':{'BACKEND':'channels.layers.InMemoryChannelLayer'}}
STATIC_URL='/static/'
STATIC_ROOT=Path(os.environ.get('STATIC_ROOT',BASE_DIR/'staticfiles'))
MEDIA_ROOT=Path(os.environ.get('MEDIA_ROOT',BASE_DIR/'media'))
PRIVATE_CHAT_ROOT=Path(os.environ.get('PRIVATE_CHAT_ROOT',BASE_DIR/'private_chat_media'))
STORAGES={'default':{'BACKEND':'django.core.files.storage.FileSystemStorage'},'staticfiles':{'BACKEND':'django.contrib.staticfiles.storage.StaticFilesStorage'}}
# Optional S3-compatible storage, separate private bucket for chat (never a public ACL).
if flag(os.environ,'SAHAGO_S3',False):
    common={'access_key':required(os.environ,'S3_ACCESS_KEY'),'secret_key':required(os.environ,'S3_SECRET_KEY'),'endpoint_url':required(os.environ,'S3_ENDPOINT_URL'),'region_name':os.environ.get('S3_REGION','auto'),'default_acl':None,'file_overwrite':False,'querystring_auth':True}
    public_bucket=required(os.environ,'S3_MEDIA_BUCKET');private_bucket=required(os.environ,'S3_PRIVATE_BUCKET')
    if public_bucket==private_bucket:raise ValueError('Se requieren buckets separados para medios y chat privado')
    STORAGES['default']={'BACKEND':'storages.backends.s3.S3Storage','OPTIONS':{**common,'bucket_name':public_bucket}}
    STORAGES['chat']={'BACKEND':'storages.backends.s3.S3Storage','OPTIONS':{**common,'bucket_name':private_bucket}}
DATA_UPLOAD_MAX_MEMORY_SIZE=2*1024*1024
FILE_UPLOAD_MAX_MEMORY_SIZE=1024*1024
TOKEN_MAX_AGE_SECONDS=int(os.environ.get('TOKEN_MAX_AGE_SECONDS','2592000' if PRODUCTION else '0'))
if PRODUCTION and TOKEN_MAX_AGE_SECONDS<=0:raise ValueError('Configura vencimiento de tokens en producción')
REST_FRAMEWORK['DEFAULT_AUTHENTICATION_CLASSES']=['market.security.ExpiringTokenAuthentication']
REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'].update({'auth':'12/min','checkout':'20/min'})
# Logs use the correlation reference; no request payload is explicitly logged.
LOGGING={'version':1,'disable_existing_loggers':False,'handlers':{'console':{'class':'logging.StreamHandler'}},'loggers':{'sahago.api':{'handlers':['console'],'level':'ERROR','propagate':False},'sahago.realtime':{'handlers':['console'],'level':'WARNING','propagate':False}}}
