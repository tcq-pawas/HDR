"""
Subscriptions API URL configuration (mounted at /api/v1/subscriptions/).

    GET /api/v1/subscriptions/              Current user's subscription details
    GET /api/v1/subscriptions/transactions/ Payment transactions
    GET /api/v1/subscriptions/ledger/       Ledger entries
    GET /api/v1/subscriptions/plans/        Active subscription plans
"""
from django.urls import path
from . import api_views

app_name = 'subscription_api'

urlpatterns = [
    path('', api_views.CurrentSubscriptionView.as_view(), name='current-subscription'),
    path('transactions/', api_views.SubscriptionTransactionListView.as_view(), name='transactions'),
    path('ledger/', api_views.SubscriptionLedgerListView.as_view(), name='ledger'),
    path('plans/', api_views.SubscriptionPlanListView.as_view(), name='plans'),
]
