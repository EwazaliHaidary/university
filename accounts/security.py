import hashlib
import hmac
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone

from .models import AuthRateBucket


class AuthThrottleMiddleware:
    """Fixed-window limits persisted in the DB, shared across application workers.

    REMOTE_ADDR is deliberately used, never client-supplied forwarding headers.
    Deployments behind a proxy must configure the server to supply a trusted client IP.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        paths = {
            "/": "login",
            "/admin/login/": "login",
            "/password-reset/": "reset",
            "/account/email/": "verify",
        }
        kind = paths.get(request.path_info)
        if request.method != "POST" or not kind:
            return self.get_response(request)
        identifier = (
            (
                str(request.user.pk)
                if kind == "verify" and request.user.is_authenticated
                else request.POST.get("email" if kind == "reset" else "username", "")
            )
            .strip()
            .casefold()[:254]
        )
        client = request.META.get("REMOTE_ADDR", "")[:128]
        now = timezone.now()
        duration = settings.AUTH_THROTTLE_SECONDS
        pairs = [
            ("account", identifier, settings.AUTH_THROTTLE_ACCOUNT_LIMIT),
            ("client", client, settings.AUTH_THROTTLE_CLIENT_LIMIT),
        ]
        with transaction.atomic():
            buckets = []
            for scope, value, limit in pairs:
                key = hmac.new(
                    settings.SECRET_KEY.encode(),
                    f"{kind}:{scope}:{value}".encode(),
                    hashlib.sha256,
                ).hexdigest()
                bucket, _ = AuthRateBucket.objects.get_or_create(
                    key=key, defaults={"expires_at": now + timedelta(seconds=duration)}
                )
                bucket = AuthRateBucket.objects.select_for_update().get(pk=key)
                if bucket.expires_at <= now:
                    bucket.count = 0
                    bucket.expires_at = now + timedelta(seconds=duration)
                buckets.append((bucket, limit))
            blocked = any(bucket.count >= limit for bucket, limit in buckets)
            if not blocked:
                for bucket, _ in buckets:
                    bucket.count += 1
                    bucket.save(update_fields=["count", "expires_at"])
        if blocked:
            return HttpResponse(
                "تلاش‌های بیش از حد؛ لطفاً بعداً دوباره کوشش کنید.",
                status=429,
                content_type="text/plain; charset=utf-8",
            )
        response = self.get_response(request)
        if (
            kind == "login"
            and response.status_code == 302
            and request.user.is_authenticated
        ):
            AuthRateBucket.objects.filter(pk=buckets[0][0].pk).delete()
        return response
