import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework_simplejwt.tokens import RefreshToken

from apps.common.audit import record_audit
from apps.common.exceptions import DomainError

logger = logging.getLogger(__name__)
User = get_user_model()


def issue_tokens(user) -> dict:
    refresh = RefreshToken.for_user(user)
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


@transaction.atomic
def register_user(*, email, password, first_name="", last_name="", phone=""):
    user = User.objects.create_user(
        email=email, password=password, first_name=first_name, last_name=last_name, phone=phone
    )
    record_audit(user, "user.registered", user)
    return user


@transaction.atomic
def register_supplier(*, email, password, store_name, first_name="", last_name="", phone=""):
    from django.utils.text import slugify

    from apps.catalog.models import Store

    user = register_user(email=email, password=password, first_name=first_name, last_name=last_name, phone=phone)
    store = Store.objects.create(owner=user, name=store_name, slug=slugify(store_name)[:120])
    record_audit(user, "supplier.registered", store)
    return user, store


def request_password_reset(email: str) -> None:
    """No revela si el email existe. El enlace se compone con PASSWORD_RESET_URL_TEMPLATE."""
    user = User.objects.filter(email__iexact=email.strip(), is_active=True).first()
    if user is None:
        return
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = settings.PASSWORD_RESET_URL_TEMPLATE.format(uid=uid, token=token)
    send_mail(
        subject="Restablecer contraseña",
        message=f"Use este enlace para restablecer su contraseña:\n{link}",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
    )
    logger.info("password reset requested", extra={"user_id": user.pk})


@transaction.atomic
def confirm_password_reset(*, uid: str, token: str, new_password: str):
    invalid = DomainError("Enlace inválido o vencido.", code="invalid_reset_token")
    try:
        pk = urlsafe_base64_decode(uid).decode()
        user = User.objects.select_for_update().get(pk=pk, is_active=True)
    except (ValueError, TypeError, OverflowError, UnicodeDecodeError, User.DoesNotExist):
        raise invalid
    if not default_token_generator.check_token(user, token):
        raise invalid
    try:
        validate_password(new_password, user)
    except DjangoValidationError as exc:
        raise DomainError("Contraseña inválida.", code="validation_error", details={"new_password": exc.messages})
    user.set_password(new_password)
    user.save(update_fields=["password"])
    _blacklist_outstanding_tokens(user)
    record_audit(user, "user.password_reset", user)
    return user


def _blacklist_outstanding_tokens(user) -> None:
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)
