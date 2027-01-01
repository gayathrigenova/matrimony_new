import calendar

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import serializers

from .models import ContactCreditBalance, Membership, RazorpayOrder


User = get_user_model()

GOLD_PLAN_AMOUNT = 149900
GOLD_PLAN_CONTACTS = 20
GOLD_PLAN_MONTHS = 3

DIAMOND_PLAN_AMOUNT = 299900
DIAMOND_PLAN_CONTACTS = 50
DIAMOND_PLAN_MONTHS = 6

PLAN_CONFIG = {
    "gold": {
        "name": "Gold Plan",
        "amount": GOLD_PLAN_AMOUNT,
        "currency": "INR",
        "contacts": GOLD_PLAN_CONTACTS,
        "duration_months": GOLD_PLAN_MONTHS,
        "period_label": "3 Months",
        "label": "gold_contacts_20",
        "features": {
            "unlimited_messaging": True,
            "highlight_profile": True,
            "priority_search": True,
            "dedicated_manager": False,
            "top_priority_placement": False,
            "premium_badge": False,
            "horoscope_access": True,
        },
        "benefits": [
            "View up to 20 Contact Numbers",
            "Highlight Profile",
            "Priority Search",
            "Horoscope Viewing Access",
        ],
    },
    "diamond": {
        "name": "Diamond Plan",
        "amount": DIAMOND_PLAN_AMOUNT,
        "currency": "INR",
        "contacts": DIAMOND_PLAN_CONTACTS,
        "duration_months": DIAMOND_PLAN_MONTHS,
        "period_label": "6 Months",
        "label": "diamond_contacts_50",
        "features": {
            "unlimited_messaging": True,
            "highlight_profile": True,
            "priority_search": True,
            "dedicated_manager": False,
            "top_priority_placement": True,
            "premium_badge": True,
            "horoscope_access": True,
        },
        "benefits": [
            "View up to 50 Contact Numbers",
            "Highlight Profile",
            "Priority Search",
            "Top Priority Placement",
            "Premium Membership Badge",
            "Horoscope Viewing Access",
        ],
    },
}

DEFAULT_FEATURES = {
    "unlimited_messaging": False,
    "highlight_profile": False,
    "priority_search": False,
    "dedicated_manager": False,
    "top_priority_placement": False,
    "premium_badge": False,
    "horoscope_access": False,
}


def resolve_plan(plan_key=None, amount=None):
    normalized = (plan_key or "").strip().lower()
    if normalized in PLAN_CONFIG:
        return normalized, PLAN_CONFIG[normalized]
    for key, plan in PLAN_CONFIG.items():
        if plan["amount"] == amount:
            return key, plan
    return "gold", PLAN_CONFIG["gold"]


def add_months(dt, months):
    total_months = (dt.month - 1) + months
    year = dt.year + total_months // 12
    month = (total_months % 12) + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


def get_or_create_balance(user):
    User.objects.select_for_update().get(pk=user.pk)
    ContactCreditBalance.objects.get_or_create(user=user)
    return ContactCreditBalance.objects.select_for_update().get(user=user)


def expire_overdue_memberships(user=None, now=None):
    current_time = now or timezone.now()
    queryset = Membership.objects.filter(
        status=Membership.Status.ACTIVE,
        expires_at__lte=current_time,
    )
    if user is not None:
        queryset = queryset.filter(user=user)

    updated = queryset.update(status=Membership.Status.EXPIRED, updated_at=current_time)
    if user is not None and updated:
        has_active = Membership.objects.filter(
            user=user,
            status=Membership.Status.ACTIVE,
            expires_at__gt=current_time,
        ).exists()
        if not has_active:
            ContactCreditBalance.objects.filter(user=user).update(
                remaining_contacts=0,
                updated_at=current_time,
            )
    return updated


def get_active_membership(user, lock=False):
    if not user or not getattr(user, "is_authenticated", False):
        return None
    if getattr(user, "role", None) != "CLIENT":
        return None

    now = timezone.now()
    expire_overdue_memberships(user=user, now=now)
    queryset = Membership.objects.filter(
        user=user,
        status=Membership.Status.ACTIVE,
        activated_at__lte=now,
        expires_at__gt=now,
        order__user_id=user.pk,
        order__status=RazorpayOrder.Status.PAID,
        order__plan=F("plan"),
        order__payment_id=F("payment_id"),
    ).exclude(
        payment_id="",
    ).exclude(
        order__payment_id__isnull=True,
    ).order_by("-activated_at", "-created_at")
    if lock:
        queryset = queryset.select_for_update()
    return queryset.first()


def user_has_feature(user, feature_name):
    active = get_active_membership(user)
    return bool(active and getattr(active, feature_name, False))


def user_can_send_messages(user):
    """Return True only for a paid, active Gold or Diamond membership."""
    active = get_active_membership(user)
    return bool(
        active
        and active.plan in (Membership.Plan.GOLD, Membership.Plan.DIAMOND)
        and active.status == Membership.Status.ACTIVE
    )


def get_remaining_contacts(user):
    if not user or not getattr(user, "is_authenticated", False):
        return 0
    active = get_active_membership(user)
    if active is not None:
        return active.remaining_contacts
    if Membership.objects.filter(user=user).exists():
        return 0
    balance = ContactCreditBalance.objects.filter(user=user).first()
    return balance.remaining_contacts if balance else 0


def get_membership_status_payload(user):
    if not user or not getattr(user, "is_authenticated", False):
        return {
            "has_active_membership": False,
            "plan": "free",
            "plan_name": "Free Plan",
            "status": "FREE",
            "payment_id": None,
            "activated_at": None,
            "expires_at": None,
            "contact_limit": 0,
            "contacts_used": 0,
            "contacts_remaining": 0,
            "contacts_purchased": 0,
            "horoscope_access": False,
            "features": dict(DEFAULT_FEATURES),
            "benefits": [],
        }

    active = get_active_membership(user)
    balance = ContactCreditBalance.objects.filter(user=user).first()

    if active is not None:
        plan_info = PLAN_CONFIG.get(active.plan, PLAN_CONFIG["gold"])
        features = {
            "unlimited_messaging": active.unlimited_messaging,
            "highlight_profile": active.highlight_profile,
            "priority_search": active.priority_search,
            "top_priority_placement": active.top_priority_placement,
            "premium_badge": active.premium_badge,
            "horoscope_access": active.horoscope_access,
        }
        return {
            "has_active_membership": True,
            "plan": active.plan,
            "plan_name": plan_info["name"],
            "status": active.status,
            "payment_id": active.payment_id or None,
            "activated_at": active.activated_at.isoformat(),
            "expires_at": active.expires_at.isoformat(),
            "contact_limit": active.contact_limit,
            "contacts_used": active.contacts_used,
            "contacts_remaining": active.remaining_contacts,
            "contacts_purchased": (
                balance.total_contacts_purchased if balance else active.contact_limit
            ),
            "horoscope_access": active.horoscope_access,
            "features": features,
            "benefits": list(plan_info["benefits"]),
        }

    latest = Membership.objects.filter(user=user).order_by("-activated_at", "-created_at").first()
    if latest is not None:
        plan_info = PLAN_CONFIG.get(latest.plan, PLAN_CONFIG["gold"])
        return {
            "has_active_membership": False,
            "plan": latest.plan,
            "plan_name": plan_info["name"],
            "status": Membership.Status.EXPIRED,
            "payment_id": latest.payment_id or None,
            "activated_at": latest.activated_at.isoformat(),
            "expires_at": latest.expires_at.isoformat(),
            "contact_limit": latest.contact_limit,
            "contacts_used": latest.contacts_used,
            "contacts_remaining": 0,
            "contacts_purchased": (
                balance.total_contacts_purchased if balance else latest.contact_limit
            ),
            "horoscope_access": False,
            "features": dict(DEFAULT_FEATURES),
            "benefits": [],
        }

    return {
        "has_active_membership": False,
        "plan": "free",
        "plan_name": "Free Plan",
        "status": "FREE",
        "payment_id": None,
        "activated_at": None,
        "expires_at": None,
        "contact_limit": 0,
        "contacts_used": 0,
        "contacts_remaining": balance.remaining_contacts if balance else 0,
        "contacts_purchased": balance.total_contacts_purchased if balance else 0,
        "horoscope_access": False,
        "features": dict(DEFAULT_FEATURES),
        "benefits": [],
    }


def mark_order_paid(order, payment_id):
    with transaction.atomic():
        order = RazorpayOrder.objects.select_for_update().get(pk=order.pk)
        if order.status == RazorpayOrder.Status.PAID:
            if order.payment_id != payment_id:
                raise serializers.ValidationError(
                    {"detail": "This order has already been confirmed with another payment."}
                )
            balance = get_or_create_balance(order.user)
            return balance, getattr(order, "membership", None)

        now = timezone.now()
        plan_key, plan = resolve_plan(order.plan, order.amount)

        order.status = RazorpayOrder.Status.PAID
        order.payment_id = payment_id
        order.paid_at = now
        if order.plan != plan_key:
            order.plan = plan_key
            order.save(update_fields=["status", "payment_id", "paid_at", "plan"])
        else:
            order.save(update_fields=["status", "payment_id", "paid_at"])

        # Deactivate any prior active memberships before activating the new one.
        User.objects.select_for_update().get(pk=order.user_id)
        Membership.objects.filter(
            user=order.user,
            status=Membership.Status.ACTIVE,
        ).update(status=Membership.Status.EXPIRED, updated_at=now)

        expires_at = add_months(now, plan["duration_months"])
        features = plan["features"]
        membership = Membership.objects.create(
            user=order.user,
            order=order,
            plan=plan_key,
            payment_id=payment_id,
            status=Membership.Status.ACTIVE,
            activated_at=now,
            expires_at=expires_at,
            contact_limit=plan["contacts"],
            contacts_used=0,
            **features,
        )

        contacts = plan["contacts"]
        balance = get_or_create_balance(order.user)
        balance.remaining_contacts = contacts
        balance.total_contacts_purchased += contacts
        balance.save(update_fields=[
            "remaining_contacts",
            "total_contacts_purchased",
            "updated_at",
        ])
        transaction.on_commit(
            lambda membership_id=membership.pk: _send_membership_payment_notification(
                membership_id
            ),
            robust=True,
        )
        return balance, membership


def _send_membership_payment_notification(membership_id):
    # Import lazily so registrations can continue using membership services
    # without introducing a module import cycle.
    from registrations.sms_notifications import send_membership_payment_sms

    send_membership_payment_sms(membership_id)
