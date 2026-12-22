import base64,hashlib,hmac,struct,time,secrets
from cryptography.fernet import Fernet,InvalidToken
from django.conf import settings

def _fernet():
    key=base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode('utf-8')).digest())
    return Fernet(key)

def encrypt_secret(secret:str)->str:
    return _fernet().encrypt(secret.encode('ascii')).decode('ascii')

def decrypt_secret(token:str)->str:
    try:return _fernet().decrypt(token.encode('ascii')).decode('ascii')
    except (InvalidToken,ValueError,UnicodeError) as exc: raise ValueError('No fue posible descifrar el secreto MFA; verifica DJANGO_SECRET_KEY.') from exc

def new_secret()->str:
    return base64.b32encode(secrets.token_bytes(20)).decode('ascii').rstrip('=')

def totp_at(secret:str,counter:int)->str:
    padded=secret.upper()+'='*((8-len(secret)%8)%8)
    key=base64.b32decode(padded,casefold=True)
    digest=hmac.new(key,struct.pack('>Q',counter),hashlib.sha1).digest()
    offset=digest[-1]&0x0f
    value=struct.unpack('>I',digest[offset:offset+4])[0]&0x7fffffff
    return f'{value%1000000:06d}'

def verify_totp(secret:str,code:str,now=None,last_counter=-1,window=1):
    if not isinstance(code,str) or len(code)!=6 or not code.isascii() or not code.isdecimal():return None
    counter=int((time.time() if now is None else now)//30)
    for candidate in range(counter-window,counter+window+1):
        if candidate>last_counter and hmac.compare_digest(totp_at(secret,candidate),code):return candidate
    return None

def provisioning_uri(secret:str,username:str,issuer='SahaGo Admin')->str:
    from urllib.parse import quote
    label=quote(f'{issuer}:{username}')
    return f'otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30'
