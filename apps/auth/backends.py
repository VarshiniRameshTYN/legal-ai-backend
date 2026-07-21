from django.contrib.auth.backends import ModelBackend
from apps.auth.models import LegalUser

class EmailBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        email = kwargs.get('email', username)
        if email is None or password is None:
            return None
        try:
            user = LegalUser.objects.get(email=email)
        except LegalUser.DoesNotExist:
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None 
