import logging
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone

from Apps.Subscriptions.models import PlanPricing, UserSubscription

logger = logging.getLogger(__name__)

# Sentinel so callers can pass subscription=None from .first() without re-fetching
SUBSCRIPTION_UNSET = object()

# Canonical names for the single listing-limit feature. The admin may name it
# "Active Listing" or "Active Listings" — both are accepted.
ACTIVE_LISTING_FEATURE_NAMES = {"active listing", "active listings"}

# feature_value tokens that mean "no cap"
_UNLIMITED_VALUE_TOKENS = {
    "unlimited",
    "unlimited listings",
    "none",
    "all",
    "yes",
    "true",
}


@dataclass(frozen=True)
class PropertyListingCheck:
    """Result of subscription-based property listing eligibility validation."""
    allowed: bool
    message: str = ""
    title: str = ""
    redirect_to_plans: bool = False
    used: Optional[int] = None
    limit: Optional[int] = None      # None = unlimited (or unknown)
    remaining: Optional[int] = None  # None = unlimited (or unknown)
    unlimited: bool = False


@dataclass(frozen=True)
class PlanListingLimit:
    """Resolved listing cap for a subscription plan."""
    limit: Optional[int]       # None when unlimited
    unlimited: bool
    configured: bool        # True when resolved from the Active Listing feature
    source: str             # 'active_listing_feature' | 'property_limit_fallback'


def get_user_subscription(user, subscription=SUBSCRIPTION_UNSET):
    """
    Return the user's UserSubscription, or None if missing.

    Pass ``subscription`` to reuse a prefetched / locked instance.
    Explicit ``None`` (e.g. from ``QuerySet.first()``) is respected and
    will not fall back to another lookup.
    """
    if subscription is not SUBSCRIPTION_UNSET:
        return subscription
    try:
        return user.user_subscription
    except (UserSubscription.DoesNotExist, ObjectDoesNotExist, AttributeError):
        return None


def count_agent_listed_properties(user):
    """
    Count properties that count toward an agent's listing limit.
    Matches existing business rules: all properties owned by the seller.
    """
    # Deferred import avoids circular imports at module load time
    from Apps.PublicPage.models import Property

    return Property.objects.filter(seller=user).count()


def _normalize_feature_name(name):
    return (name or "").strip().lower()


def is_active_listing_feature_name(name):
    """
    Return True when a PlanFeature name refers to the active-listing limit.

    Accepts the canonical "Active Listing"/"Active Listings" names plus close
    variants, while explicitly excluding unrelated listing features such as
    "Featured Listings", "Unlimited Active Listings" and "Property Listing".
    """
    norm = _normalize_feature_name(name)
    if not norm:
        return False
    if norm in ACTIVE_LISTING_FEATURE_NAMES:
        return True
    return (
        "active" in norm
        and "listing" in norm
        and "unlimited" not in norm
        and "featured" not in norm
        and "property" not in norm
    )


def get_plan_active_listing_feature(plan):
    """
    Return the plan's 'Active Listing(s)' SubscriptionPlanFeature row, or None.

    Prefers the canonical feature names; ties are broken by shortest name so
    "Active Listing" wins over longer variants.
    """
    if plan is None:
        return None
    candidates = [
        pf for pf in plan.features.select_related("feature").all()
        if pf.feature_id and is_active_listing_feature_name(pf.feature.name)
    ]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda pf: (
            0 if _normalize_feature_name(pf.feature.name) in ACTIVE_LISTING_FEATURE_NAMES else 1,
            len(_normalize_feature_name(pf.feature.name)),
        ),
    )


def parse_active_listing_value(raw):
    """
    Parse an Active Listing feature_value into ``(limit, unlimited)``.

    Returns None when the value is empty or not a recognizable limit.
    ``0`` and tokens like "Unlimited" mean unlimited listings.
    """
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    lowered = text.lower()
    if lowered in _UNLIMITED_VALUE_TOKENS or lowered.startswith("unlimited"):
        return (None, True)
    if re.fullmatch(r"\d+", text):
        value = int(text)
        return (None, True) if value == 0 else (value, False)
    return None


def get_plan_listing_limit(plan):
    """
    Resolve how many properties a plan allows.

    The 'Active Listing(s)' plan feature is the single source of truth: its
    numeric ``feature_value`` is the cap (0 / "Unlimited" = unlimited).

    When a plan has no usable Active Listing value, fall back to the legacy
    ``property_limit`` column so existing plans/subscriptions keep working.
    """
    pf = get_plan_active_listing_feature(plan)
    parsed = parse_active_listing_value(pf.feature_value) if pf else None
    if parsed is not None:
        limit, unlimited = parsed
        return PlanListingLimit(
            limit=limit,
            unlimited=unlimited,
            configured=True,
            source="active_listing_feature",
        )

    legacy = plan.property_limit if plan is not None else 0
    if legacy == 0:
        return PlanListingLimit(
            limit=None, unlimited=True, configured=False,
            source="property_limit_fallback",
        )
    return PlanListingLimit(
        limit=legacy, unlimited=False, configured=False,
        source="property_limit_fallback",
    )


def get_listing_capacity(user, subscription=SUBSCRIPTION_UNSET):
    """
    Listing-capacity snapshot for UI display.

    Same rules as :func:`check_property_listing_eligibility`; exposed as a
    plain dict so templates/serializers can render "X of Y listings used".
    """
    check = check_property_listing_eligibility(user, subscription=subscription)
    return {
        "allowed": check.allowed,
        "used": check.used,
        "limit": check.limit,
        "remaining": check.remaining,
        "unlimited": check.unlimited,
        "message": check.message,
        "title": check.title,
        "redirect_to_plans": check.redirect_to_plans,
    }


def check_property_listing_eligibility(user, subscription=SUBSCRIPTION_UNSET):
    """
    Determine whether ``user`` may add another property listing.

    Checks:
    - Active (non-expired) subscription exists
    - Plan is present and eligible for listings
    - The plan's 'Active Listing(s)' feature value (single source of truth)
      has remaining capacity — 0 / "Unlimited" means unlimited listings.
      Falls back to the legacy ``property_limit`` column only when the plan
      has no usable Active Listing value.
    """
    subscription = get_user_subscription(user, subscription=subscription)
    used = (
        count_agent_listed_properties(user)
        if getattr(user, "is_authenticated", False)
        else None
    )

    if subscription is None:
        return PropertyListingCheck(
            allowed=False,
            redirect_to_plans=True,
            title="Subscription Required",
            message="You must select a subscription plan before adding properties.",
            used=used,
        )

    if not subscription.is_currently_active:
        if subscription.is_expired:
            return PropertyListingCheck(
                allowed=False,
                redirect_to_plans=True,
                title="Subscription Expired",
                message=(
                    "Your subscription has expired. Please renew or upgrade your plan "
                    "to continue listing properties."
                ),
                used=used,
            )
        return PropertyListingCheck(
            allowed=False,
            redirect_to_plans=True,
            title="Subscription Inactive",
            message=(
                "You don't have an active subscription. Please choose a plan "
                "to list properties."
            ),
            used=used,
        )

    plan = subscription.plan
    if plan is None or not plan.is_active:
        return PropertyListingCheck(
            allowed=False,
            redirect_to_plans=True,
            title="Subscription Required",
            message=(
                "Your current subscription plan is unavailable. "
                "Please choose an active plan before adding properties."
            ),
            used=used,
        )

    plan_limit = get_plan_listing_limit(plan)
    if plan_limit.unlimited:
        return PropertyListingCheck(
            allowed=True, used=used, unlimited=True,
        )

    limit = plan_limit.limit
    remaining = max(limit - used, 0)
    if used >= limit:
        return PropertyListingCheck(
            allowed=False,
            used=used,
            limit=limit,
            remaining=0,
            title="Active Listing Limit Reached",
            message=(
                "You have reached your active listing limit. "
                "Please upgrade your plan to add more properties."
            ),
        )

    return PropertyListingCheck(
        allowed=True, used=used, limit=limit, remaining=remaining,
    )


def auto_assign_free_plan(user):
    """
    Automatically assigns the free subscription plan to an agent
    if they don't already have an active subscription.
    """
    try:
        existing = get_user_subscription(user)
        if existing is not None and (
            existing.is_currently_active or existing.status == 'pending'
        ):
            return False

        # Find the Free plan (assuming it's a plan with price=0)
        free_pricing = PlanPricing.objects.filter(price=0).first()

        if free_pricing:
            end_date = timezone.now() + timedelta(days=365)

            UserSubscription.objects.update_or_create(
                user=user,
                defaults={
                    'plan': free_pricing.plan,
                    'pricing': free_pricing,
                    'start_date': timezone.now(),
                    'end_date': end_date,
                    'status': 'active',
                    'auto_renew': False,
                },
            )
            return True

        logger.warning(
            "Failed to auto-assign free plan to %s: No 0-price PlanPricing found.",
            user.username,
        )
        return False

    except Exception as e:
        logger.error("Error assigning free plan to %s: %s", user.username, str(e))
        return False
