from django.urls import path
from . import views
from .dashboard_views import (
    CustomerDashboardView, CustomerProfileView, CustomerEditProfileView,
    CustomerInquiriesView,
    CustomerSavedPropertiesView,
    update_profile, change_password, CustomerInquiryDetailView,
    CustomerPropertyDetailView
)

app_name = 'customer'

urlpatterns = [
    # Dashboard
    path('dashboard/', CustomerDashboardView.as_view(), name='dashboard'),
    path('profile/', CustomerProfileView.as_view(), name='profile-page'),
    path('profile/edit/', CustomerEditProfileView.as_view(), name='edit-profile-page'),
    path('inquiries/', CustomerInquiriesView.as_view(), name='inquiries-page'),
    path('saved-properties/', CustomerSavedPropertiesView.as_view(), name='saved-properties-page'),
    path("create-inquiry/", views.create_inquiry, name="create_inquiry"),
    path("api/advisor-properties/<int:agent_profile_id>/", views.get_advisor_properties, name="advisor-properties"),
    path("inquiries/view/<int:pk>/",CustomerInquiryDetailView.as_view(),name="inquiry-detail-page"),
    # Form submission endpoints
    path('update-profile/', update_profile, name='update-profile'),
    path('change-password/', change_password, name='change-password'),
    path('property/<int:pk>/', CustomerPropertyDetailView.as_view(), name='property-detail-page'),
]
