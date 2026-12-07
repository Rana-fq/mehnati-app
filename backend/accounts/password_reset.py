"""«Forgot password»: one-time links that let a user choose a new password.

The link opens the web app's /reset-password/<uid>/<token> page. Django's token generator signs it with the
user's current password hash and last login, so it stops working once used (or after the user
signs in again) and expires after PASSWORD_RESET_TIMEOUT.
"""
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode


def reset_url(user):
    # In the path, not the query string: static hosting redirects can drop the query.
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    return f"{settings.FRONTEND_URL}/reset-password/{uid}/{default_token_generator.make_token(user)}"


def valid_for_text():
    hours = max(1, round(settings.PASSWORD_RESET_TIMEOUT / 3600))
    return {1: "ساعة واحدة", 2: "ساعتين"}.get(hours, f"{hours} ساعات")


def send_reset_email(user):
    name = user.full_name.replace("[تجريبي]", "").strip() or user.email
    body = "\n".join([
        f"مرحبًا {name}،",
        "",
        f"طلبتَ تعيين كلمة مرور جديدة لحسابك في مهنتي ({user.email}).",
        f"افتح الرابط التالي واختر كلمة مرور جديدة (صالح لمدة {valid_for_text()} ولمرة واحدة):",
        "",
        reset_url(user),
        "",
        "إذا لم تطلب ذلك فتجاهل هذه الرسالة، وستبقى كلمة مرورك كما هي.",
        "",
        "فريق مهنتي",
    ])
    send_mail("تعيين كلمة مرور جديدة - مهنتي", body, None, [user.email])
