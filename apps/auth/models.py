from django.contrib.auth.models import AbstractUser
from django.db import models

class LegalUser(AbstractUser):
    # Minimal fields required by LACCIS identity service
    enterprise_id = models.IntegerField(null=True, blank=True)
    startup_id = models.IntegerField(null=True, blank=True)
    
    class Meta:
        db_table = 'auth_legaluser'
