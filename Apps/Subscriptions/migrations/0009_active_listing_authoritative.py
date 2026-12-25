"""
Make the 'Active Listing(s)' plan feature the single source of truth for
property listing limits.

- Deletes legacy 'Property Listing' style PlanFeature rows (and their
  per-plan SubscriptionPlanFeature rows via CASCADE) so they can no longer
  influence listing access.
- Ensures an 'Active Listings' master feature exists.
- Ensures every plan has an Active Listing feature row, backfilling empty
  values from the legacy ``property_limit`` column so existing subscriptions
  keep the same effective limit.
"""
from django.db import migrations


def _norm(name):
    return (name or "").strip().lower()


def _is_property_listing_feature(name):
    """Match legacy 'Property Listing' features, never 'Active Listing(s)'."""
    norm = _norm(name)
    return (
        "property" in norm
        and "listing" in norm
        and "active" not in norm
    )


def _is_active_listing_feature(name):
    norm = _norm(name)
    if norm in {"active listing", "active listings"}:
        return True
    return (
        "active" in norm
        and "listing" in norm
        and "unlimited" not in norm
        and "featured" not in norm
        and "property" not in norm
    )


def forwards(apps, schema_editor):
    PlanFeature = apps.get_model("Subscriptions", "PlanFeature")
    SubscriptionPlanFeature = apps.get_model(
        "Subscriptions", "SubscriptionPlanFeature"
    )
    SubscriptionPlan = apps.get_model("Subscriptions", "SubscriptionPlan")

    # 1. Remove legacy "Property Listing" features entirely.
    for feature in PlanFeature.objects.all():
        if _is_property_listing_feature(feature.name):
            feature.delete()

    # 2. Pick the canonical Active Listing master feature — reuse any existing
    #    variant ("Active Listing"/"Active Listings") before creating one.
    canonical = next(
        (f for f in PlanFeature.objects.all() if _is_active_listing_feature(f.name)),
        None,
    )
    if canonical is None:
        canonical, _ = PlanFeature.objects.get_or_create(
            name="Active Listings",
            defaults={"is_active": True, "display_order": 1},
        )
    if not canonical.is_active:
        canonical.is_active = True
        canonical.save(update_fields=["is_active"])

    # 3. Backfill every plan's Active Listing row from property_limit.
    for plan in SubscriptionPlan.objects.all():
        rows = (
            SubscriptionPlanFeature.objects
            .filter(plan=plan)
            .select_related("feature")
        )
        match = next(
            (row for row in rows if row.feature and _is_active_listing_feature(row.feature.name)),
            None,
        )
        fallback_value = "Unlimited" if plan.property_limit == 0 else str(plan.property_limit)
        if match is None:
            SubscriptionPlanFeature.objects.create(
                plan=plan,
                feature=canonical,
                feature_value=fallback_value,
                is_available=True,
                display_order=1,
            )
        elif not (match.feature_value or "").strip():
            match.feature_value = fallback_value
            match.save(update_fields=["feature_value"])


def backwards(apps, schema_editor):
    # Data cleanup is intentionally not reversible — deleted 'Property
    # Listing' feature rows cannot be reconstructed safely.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("Subscriptions", "0008_remove_planpricing_stripe_price_id_and_more"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
