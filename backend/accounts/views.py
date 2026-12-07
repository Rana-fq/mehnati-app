import logging
from urllib.parse import quote

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from core.audit import audit
from core.models import City, ContactMessage
from core.permissions import IsPlatformAdmin

from .models import Address, User
from .password_reset import reset_url, send_reset_email, valid_for_text
from .serializers import (
    AddressSerializer,
    AdminUserSerializer,
    ChangePasswordSerializer,
    CitySerializer,
    LoginSerializer,
    MeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
)

logger = logging.getLogger(__name__)


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = ser.save()
        refresh = RefreshToken.for_user(user)
        return Response(
            {"user": MeSerializer(user).data, "access": str(refresh.access_token), "refresh": str(refresh)},
            status=status.HTTP_201_CREATED,
        )


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        token = request.data.get("refresh")
        if token:
            try:
                RefreshToken(token).blacklist()
            except Exception:
                pass
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = MeSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class ChangePasswordView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        ser = ChangePasswordSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        return Response({"detail": "تم تغيير كلمة المرور."})


class PasswordResetRequestView(APIView):
    """«Forgot password». The answer is the same whether or not the email has an account.

    With email configured, the account owner gets a reset link by email. Otherwise the request is
    saved for the administrator (contact messages) and handed to the admin's WhatsApp; the admin
    then sends the link created from the dashboard.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        ser = PasswordResetRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        email = ser.validated_data["email"]
        user = User.objects.filter(email__iexact=email, is_active=True).first()

        if settings.EMAIL_ENABLED:
            if user:
                try:
                    send_reset_email(user)
                except Exception:
                    logger.exception("Could not send the password reset email")
            return Response({
                "channel": "email",
                "detail": "إذا كان البريد مسجّلًا لدينا فستصلك خلال دقائق رسالة فيها رابط لتعيين كلمة مرور جديدة. "
                          "تفقّد مجلد الرسائل غير المرغوب فيها (Spam) أيضًا.",
            })

        msg = ContactMessage.objects.create(
            user=user, name=email[:120], kind=ContactMessage.Kind.PASSWORD,
            message=f"طلب رابط لاستعادة كلمة المرور للحساب: {email}",
        )
        # Same text whether or not the account exists (the admin sees that in the dashboard).
        text = "\n".join([
            "🔑 طلب استعادة كلمة المرور من تطبيق مهنتي",
            f"رقم الطلب: #{msg.pk}",
            f"البريد: {email}",
            "",
            "أرجو إرسال رابط لتعيين كلمة مرور جديدة.",
        ])
        return Response({
            "channel": "whatsapp",
            "id": msg.pk,
            "detail": f"تم تسجيل طلبك رقم #{msg.pk}. أرسله للإدارة عبر واتساب، وسيصلك منهم رابط لتعيين كلمة مرور جديدة.",
            "whatsapp_url": f"https://wa.me/{settings.ADMIN_WHATSAPP}?text={quote(text)}",
        })


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        ser = PasswordResetConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = ser.validated_data["user"]
        user.set_password(ser.validated_data["new_password"])
        user.save(update_fields=["password"])
        # Sign out every device that was signed in with the old password.
        for token in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=token)
        ContactMessage.objects.filter(user=user, kind=ContactMessage.Kind.PASSWORD, status=ContactMessage.Status.OPEN).update(
            status=ContactMessage.Status.RESOLVED, resolved_at=timezone.now(),
            admin_note="عيّن المستخدم كلمة مرور جديدة عبر رابط الاستعادة.",
        )
        return Response({"detail": "تم تعيين كلمة المرور الجديدة. سجّل الدخول بها الآن."})


class AddressViewSet(viewsets.ModelViewSet):
    serializer_class = AddressSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        return Address.objects.filter(user=self.request.user).select_related("city", "area")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class CityListView(generics.ListAPIView):
    serializer_class = CitySerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None
    queryset = City.objects.filter(is_active=True).prefetch_related("areas")


class AdminUserViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AdminUserSerializer
    permission_classes = [IsPlatformAdmin]

    def get_queryset(self):
        qs = User.objects.all().order_by("-date_joined")
        q = self.request.query_params.get("q")
        if q:
            qs = qs.filter(Q(email__icontains=q) | Q(full_name__icontains=q))
        return qs

    @action(detail=True, methods=["post"])
    def set_active(self, request, pk=None):
        user = self.get_object()
        if user.pk == request.user.pk:
            return Response({"detail": "لا يمكنك إيقاف حسابك."}, status=400)
        active = bool(request.data.get("is_active"))
        user.is_active = active
        user.save(update_fields=["is_active"])
        audit(request.user, "activate_user" if active else "suspend_user", user, reason=request.data.get("reason", ""))
        return Response(AdminUserSerializer(user).data)

    @action(detail=True, methods=["post"])
    def reset_link(self, request, pk=None):
        """A one-time link the admin sends to the user (e.g. on WhatsApp) to choose a new password."""
        user = self.get_object()
        if not user.is_active:
            return Response({"detail": "الحساب موقوف. فعّله أولًا ثم أنشئ الرابط."}, status=400)
        audit(request.user, "password_reset_link", user)
        return Response({
            "url": reset_url(user), "valid_for": valid_for_text(),
            "email": user.email, "full_name": user.full_name, "phone": user.phone,
        })
