"""
Customer dashboard API URL configuration (mounted at /api/v1/customer/).

    GET  /api/v1/customer/dashboard/                  Dashboard stats
    GET|PATCH /api/v1/customer/profile/               Customer profile
    CRUD /api/v1/customer/inquiries/                  Support inquiries
    GET|POST /api/v1/customer/property-inquiries/     Property enquiries
    CRUD /api/v1/customer/saved-properties/           Saved properties
    CRUD /api/v1/customer/feedback/                   Feedback
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import api_views

app_name = 'customer_api'

router = DefaultRouter()
router.register(r'inquiries', api_views.CustomerInquiryViewSet, basename='customer-inquiry')
router.register(r'property-inquiries', api_views.CustomerPropertyInquiryViewSet, basename='customer-property-inquiry')
router.register(r'saved-properties', api_views.CustomerSavedPropertyViewSet, basename='customer-saved-property')
router.register(r'feedback', api_views.CustomerFeedbackViewSet, basename='customer-feedback')

urlpatterns = [
    path('dashboard/', api_views.CustomerDashboardStatsView.as_view(), name='dashboard'),
    path('profile/', api_views.CustomerProfileAPI.as_view(), name='profile'),
    path('', include(router.urls)),
]
