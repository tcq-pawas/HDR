"""
Agent API URL configuration (mounted at /api/v1/).

Public (no auth):
    GET  /api/v1/agents/                     Agent listing + filters
    GET  /api/v1/agents/{id}/                Agent profile detail

Authenticated agent dashboard (JWT, agent/owner role):
    GET  /api/v1/agent/dashboard/            Dashboard summary stats
    GET|PATCH /api/v1/agent/profile/         Own agent profile
    GET  /api/v1/agent/properties/           Own property listings
    CRUD /api/v1/agent/leads/                Leads + follow-ups
    CRUD /api/v1/agent/site-visits/          Site visit scheduling
    GET  /api/v1/agent/bookings/             Bookings + installments
    CRUD /api/v1/agent/commissions/          Commission tracking
    CRUD /api/v1/agent/documents/            Property/customer documents
    GET  /api/v1/agent/verification-documents/  KYC submission status
    CRUD /api/v1/agent/communications/       Communication log
    CRUD /api/v1/agent/message-templates/    Message templates
    GET  /api/v1/agent/inquiries/            Received property inquiries
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import api_views

app_name = 'agent_api'

router = DefaultRouter()
router.register(r'agents', api_views.PublicAgentViewSet, basename='public-agent')

dashboard_router = DefaultRouter()
dashboard_router.register(r'agent/leads', api_views.AgentLeadViewSet, basename='agent-lead')
dashboard_router.register(r'agent/site-visits', api_views.AgentSiteVisitViewSet, basename='agent-site-visit')
dashboard_router.register(r'agent/bookings', api_views.AgentBookingViewSet, basename='agent-booking')
dashboard_router.register(r'agent/commissions', api_views.AgentCommissionViewSet, basename='agent-commission')
dashboard_router.register(r'agent/documents', api_views.AgentDocumentViewSet, basename='agent-document')
dashboard_router.register(r'agent/verification-documents', api_views.AgentVerificationDocumentViewSet, basename='agent-verification-document')
dashboard_router.register(r'agent/communications', api_views.AgentCommunicationViewSet, basename='agent-communication')
dashboard_router.register(r'agent/message-templates', api_views.AgentMessageTemplateViewSet, basename='agent-message-template')
dashboard_router.register(r'agent/inquiries', api_views.AgentInquiryViewSet, basename='agent-inquiry')

urlpatterns = [
    path('', include(router.urls)),
    path('agent/dashboard/', api_views.AgentDashboardView.as_view(), name='agent-dashboard'),
    path('agent/profile/', api_views.AgentProfileView.as_view(), name='agent-profile'),
    path('agent/properties/', api_views.AgentPropertyListView.as_view(), name='agent-properties'),
    path('', include(dashboard_router.urls)),
]
