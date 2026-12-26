from django.urls import path
from . import views
from .dashboard_views import (
    AdminDashboardView, UserManagementView, InquiryManagementView,
    InvestmentManagementView, SystemSettingsView, ReportsView,
    UserProfileView, PropertyReviewCenterView, PropertyReviewDetailPageView, InquiryDetailPageView,
    InquiryBulkActionView, InquiryExportCSVView, InquiryExportExcelView, InquiryDeleteView,
    AdminPropertyListView, AdminFinancialsView, CustomerListView, AgentListView,
    toggle_user_active_status, delete_managed_user, InquiryUnreadCountAPIView,
)
from . import investor_views
from . import communication_views
from Apps.Agent import views as agent_views
from Apps.Agent.views import property_type_select, property_add, property_edit, property_delete


app_name = 'admin_dash'

urlpatterns = [
    # Dashboard (strict admin-only access)
    path('profile/', views.view_profile, name="view_profile"),
    path('profile/update/', views.update_admin_profile, name="update_profile"),
    path('dashboard/', AdminDashboardView.as_view(), name='dashboard'),
    path('customers/', CustomerListView.as_view(), name='customer-list'),
    path('agents/', AgentListView.as_view(), name='agent-list'),
    path('users/', UserManagementView.as_view(), name='user-management-page'),
    path('users/<int:user_id>/', UserProfileView.as_view(), name='user-profile'),
    path('users/<int:user_id>/toggle-status/', toggle_user_active_status, name='user-toggle-status'),
    path('users/<int:user_id>/delete/', delete_managed_user, name='user-delete'),
    path('inquiries/<int:pk>/delete/', InquiryDeleteView.as_view(), name='inquiry-delete'),
    path('financials/', AdminFinancialsView.as_view(), name='financials'),
    
    
    # Investors
    path('investors/', investor_views.InvestorListView.as_view(), name='investor-list'),
    path('investors/create/', investor_views.InvestorCreateView.as_view(), name='investor-create'),
    path('investors/<int:pk>/', investor_views.InvestorDetailView.as_view(), name='investor-detail'),
    path('investors/<int:pk>/edit/', investor_views.InvestorUpdateView.as_view(), name='investor-update'),
    path('investors/<int:pk>/delete/', investor_views.InvestorDeleteView.as_view(), name='investor-delete'),
    path('investors/<int:pk>/toggle-status/', investor_views.InvestorToggleStatusView.as_view(), name='investor-toggle-status'),
    
    path('inquiries/', InquiryManagementView.as_view(), name='inquiry-management-page'),
    path('investments/', InvestmentManagementView.as_view(), name='investment-management-page'),
    path('settings/', SystemSettingsView.as_view(), name='system-settings-page'),
    path('reports/', ReportsView.as_view(), name='reports-page'),
    path('inquiries/<int:pk>/', InquiryDetailPageView.as_view(), name='inquiry-detail-page'),
    path('inquiries/bulk-action/', InquiryBulkActionView.as_view(), name='inquiry-bulk-action'),
    path('inquiries/export/csv/', InquiryExportCSVView.as_view(), name='inquiry-export-csv'),
    path('inquiries/export/excel/', InquiryExportExcelView.as_view(), name='inquiry-export-excel'),
    # Communication
    path('communications/', communication_views.AdminCommunicationListView.as_view(), name='communication-list'),
    path('communications/send/', communication_views.AdminCommunicationSendView.as_view(), name='communication-send'),
      
    # Property Review System
    path('property-review/', PropertyReviewCenterView.as_view(), name='property-review'),
    path('property-review/<int:property_id>/', PropertyReviewDetailPageView.as_view(), name='property-review-detail'),
    path('api/properties/<int:property_id>/approve/', views.approve_property, name='api-property-approve'),
    path('api/properties/<int:property_id>/reject/', views.reject_property, name='api-property-reject'),
    # Admin-managed property list
    path('admin-properties/', AdminPropertyListView.as_view(), name='admin-property-list'),
    path('property/add/', property_type_select, name='property_type_select'),
    path('property/add/<str:property_type>/', property_add, name='property_add'),
    path('property/<int:pk>/edit/', property_edit, name='property_edit'),
    path('property/<int:pk>/delete/', property_delete, name='property_delete'),
    
    # Document Verification / KYC
    path('document-verifications/', views.document_verification_list, name='document_verification_list'),
    path('document-verifications/<int:profile_id>/approve/', views.approve_kyc, name='approve_kyc'),
    path('document-verifications/<int:profile_id>/reject/', views.reject_kyc, name='reject_kyc'),
    path('document-verifications/doc/<int:doc_id>/approve/', views.approve_verification_document, name='approve_verification_document'),
    path('document-verifications/doc/<int:doc_id>/reject/', views.reject_verification_document, name='reject_verification_document'),
    path('api/inquiries/unread-count/', InquiryUnreadCountAPIView.as_view(), name='inquiry-unread-count'),
]
