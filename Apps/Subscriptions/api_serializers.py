"""
Serializers for the Subscriptions REST API (/api/v1/subscriptions/).
"""
from rest_framework import serializers

from .models import (
    SubscriptionPlan, PlanPricing, SubscriptionPlanFeature,
    UserSubscription, PaymentTransaction, LedgerEntry,
)


class PlanPricingSerializer(serializers.ModelSerializer):
    billing_cycle_display = serializers.CharField(
        source='get_billing_cycle_display', read_only=True
    )

    class Meta:
        model = PlanPricing
        fields = [
            'id', 'billing_cycle', 'billing_cycle_display',
            'price', 'original_price', 'save_percentage',
            'is_default',
        ]


class PlanFeatureItemSerializer(serializers.ModelSerializer):
    feature_name = serializers.CharField(source='feature.name', read_only=True)

    class Meta:
        model = SubscriptionPlanFeature
        fields = [
            'feature_name', 'feature_value', 'is_available', 'display_order',
        ]


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    badge_image = serializers.SerializerMethodField()
    pricing_options = PlanPricingSerializer(many=True, read_only=True)
    features = serializers.SerializerMethodField()

    class Meta:
        model = SubscriptionPlan
        fields = [
            'id', 'name', 'slug', 'short_description', 'badge_text',
            'badge_image', 'button_text', 'property_limit',
            'is_active', 'display_order',
            'pricing_options', 'features',
        ]

    def get_badge_image(self, obj):
        try:
            return obj.badge_image.url if obj.badge_image else None
        except Exception:
            return None

    def get_features(self, obj):
        items = (
            obj.features
            .select_related('feature')
            .order_by('display_order')
        )
        return PlanFeatureItemSerializer(items, many=True).data


class UserSubscriptionSerializer(serializers.ModelSerializer):
    plan = SubscriptionPlanSerializer(read_only=True)
    pricing = PlanPricingSerializer(read_only=True)
    status_display = serializers.CharField(
        source='get_status_display', read_only=True
    )
    is_expired = serializers.BooleanField(read_only=True)
    is_currently_active = serializers.BooleanField(read_only=True)
    days_remaining = serializers.SerializerMethodField()
    listing_capacity = serializers.SerializerMethodField()

    class Meta:
        model = UserSubscription
        fields = [
            'id', 'plan', 'pricing', 'status', 'status_display',
            'start_date', 'end_date', 'auto_renew',
            'is_expired', 'is_currently_active', 'days_remaining',
            'listing_capacity',
            'created_at', 'updated_at',
        ]

    def get_days_remaining(self, obj):
        from django.utils import timezone
        if obj.end_date and obj.end_date > timezone.now():
            return (obj.end_date - timezone.now()).days
        return 0

    def get_listing_capacity(self, obj):
        """Active Listing capacity derived from the plan's Active Listing feature."""
        from .utils import check_property_listing_eligibility
        check = check_property_listing_eligibility(obj.user, subscription=obj)
        return {
            'allowed': check.allowed,
            'used': check.used,
            'limit': check.limit,
            'remaining': check.remaining,
            'unlimited': check.unlimited,
            'message': check.message,
        }


class PaymentTransactionSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(
        source='get_status_display', read_only=True
    )

    class Meta:
        model = PaymentTransaction
        fields = [
            'id', 'order_id', 'cashfree_payment_id',
            'amount', 'status', 'status_display', 'created_at',
        ]


class LedgerEntrySerializer(serializers.ModelSerializer):
    transaction_type_display = serializers.CharField(
        source='get_transaction_type_display', read_only=True
    )

    class Meta:
        model = LedgerEntry
        fields = [
            'id', 'transaction_type', 'transaction_type_display',
            'amount', 'balance_after_transaction', 'description',
            'created_at',
        ]
