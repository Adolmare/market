from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from .models import AdminTOTPDevice
from .mfa import decrypt_secret,verify_totp

class SuperuserOTPAuthenticationForm(AuthenticationForm):
    otp_code=forms.CharField(label='Código de autenticación (6 dígitos)',required=False,max_length=6,min_length=6,widget=forms.PasswordInput(attrs={'autocomplete':'one-time-code','inputmode':'numeric'}))
    def confirm_login_allowed(self,user):
        super().confirm_login_allowed(user)
        if not user.is_superuser: raise ValidationError('El panel global está reservado al superadministrador.',code='not_superuser')
    def clean(self):
        cleaned=super().clean()
        user=self.get_user()
        if user and user.is_superuser and getattr(settings,'ADMIN_MFA_REQUIRED',False):
            device=AdminTOTPDevice.objects.filter(user=user,enabled=True).first()
            if not device: raise ValidationError('MFA no configurado. Ejecuta setup_admin_mfa desde la terminal del servidor.')
            try: secret=decrypt_secret(device.secret_encrypted)
            except ValueError as exc: raise ValidationError(str(exc))
            counter=verify_totp(secret,cleaned.get('otp_code',''),last_counter=device.last_counter)
            if counter is None: raise ValidationError('Código MFA incorrecto, vencido o ya utilizado.')
            device.last_counter=counter;device.save(update_fields=['last_counter','updated_at'])
        return cleaned
