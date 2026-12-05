"""
Subscriptions REST API — mounted under /api/v1/subscriptions/.

    GET /api/v1/subscriptions/           Current user's subscription details
    GET /api/v1/subscriptions/transactions/  Payment transactions
    GET /api/v1/subscriptions/ledger/    Ledger entries (credit/debit history)
    GET /api/v1/subscriptions/plans/     Active subscription plans

All endpoints require authentication (JWT).
"""
import logging

from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, extend_schema_view

from .models import SubscriptionPlan, UserSubscription
from .api_serializers import (
    SubscriptionPlanSerializer, UserSubscriptionSerializer,
    PaymentTransactionSerializer, LedgerEntrySerializer,
)

logger = logging.getLogger(__name__)


class CurrentSubscriptionView(APIView):
    """GET /api/v1/subscriptions/ — the authenticated user's subscription."""

    @extend_schema(tags=['Subscriptions'], responses={200: UserSubscriptionSerializer})
    def get(self, request):
        subscription = (
            UserSubscription.objects
            .select_related('plan', 'pricing')
            .prefetch_related('plan__pricing_options', 'plan__features__feature')
            .filter(user=request.user)
            .first()
        )
        if not subscription:
            return Response(
                {'detail': 'No subscription found for this user.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(UserSubscriptionSerializer(subscription).data)


@extend_schema_view(get=extend_schema(tags=['Subscriptions']))
class SubscriptionTransactionListView(generics.ListAPIView):
    """GET /api/v1/subscriptions/transactions/ — payment history."""
    serializer_class = PaymentTransactionSerializer

    def get_queryset(self):
        return self.request.user.payment_transactions.order_by('-created_at')


@extend_schema_view(get=extend_schema(tags=['Subscriptions']))
class SubscriptionLedgerListView(generics.ListAPIView):
    """GET /api/v1/subscriptions/ledger/ — credit/debit ledger history."""
    serializer_class = LedgerEntrySerializer

    def get_queryset(self):
        return self.request.user.ledger_entries.order_by('-created_at')


@extend_schema_view(get=extend_schema(tags=['Subscriptions']))
class SubscriptionPlanListView(generics.ListAPIView):
    """GET /api/v1/subscriptions/plans/ — active plans with pricing & features."""
    serializer_class = SubscriptionPlanSerializer

    def get_queryset(self):
        return (
            SubscriptionPlan.objects
            .filter(is_active=True)
            .prefetch_related('pricing_options', 'features__feature')
            .order_by('display_order', 'name')
        )
