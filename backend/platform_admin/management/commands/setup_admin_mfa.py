from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from platform_admin.models import AdminTOTPDevice
from platform_admin.mfa import new_secret,encrypt_secret,provisioning_uri

class Command(BaseCommand):
    help='Configura MFA TOTP para una cuenta superadministradora. El secreto se muestra una sola vez.'
    def add_arguments(self,parser):
        parser.add_argument('--username',required=True)
        parser.add_argument('--rotate',action='store_true',help='Rota un dispositivo ya existente.')
    @transaction.atomic
    def handle(self,*args,**opts):
        user=get_user_model().objects.select_for_update().filter(username=opts['username'],is_superuser=True,is_active=True).first()
        if not user: raise CommandError('No existe un superusuario activo con ese nombre.')
        old=AdminTOTPDevice.objects.filter(user=user).first()
        if old and not opts['rotate']: raise CommandError('Ya existe MFA. Usa --rotate solo si vas a reemplazar el dispositivo.')
        secret=new_secret();device=old or AdminTOTPDevice(user=user)
        device.secret_encrypted=encrypt_secret(secret);device.enabled=True;device.last_counter=-1;device.save()
        self.stdout.write(self.style.SUCCESS('MFA TOTP configurado. Guarda el secreto en un autenticador y no lo compartas.'))
        self.stdout.write('Secreto (mostrar solo ahora): '+secret)
        self.stdout.write('URI: '+provisioning_uri(secret,user.username))
