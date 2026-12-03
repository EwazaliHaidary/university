from django.conf import settings
from django.db import models
import uuid
from unicodedata import normalize


class VerifiedEmail(models.Model):
    """An address verified out of band by an administrator, not an email claim."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="verified_email",
    )
    email = models.EmailField()
    canonical = models.CharField(
        max_length=254, unique=True, null=True, blank=True, editable=False
    )
    verified_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        self.canonical = normalize("NFKC", self.email).casefold()
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"canonical"}
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user}: {self.email}"


class AuthRateBucket(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    count = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)


class PendingEmail(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    email = models.EmailField()
    nonce = models.UUIDField(default=uuid.uuid4)
