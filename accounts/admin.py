from django.contrib import admin
from .models import VerifiedEmail


@admin.register(VerifiedEmail)
class VerifiedEmailAdmin(admin.ModelAdmin):
    list_display = ('user', 'email', 'verified_at')
