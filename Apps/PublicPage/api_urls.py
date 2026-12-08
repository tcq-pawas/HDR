"""
Public API URL configuration (mounted at /api/v1/).

    GET  /api/v1/properties/                Property listing + filters
    GET  /api/v1/properties/{id}/           Property detail (pk or slug)
    GET  /api/v1/properties/{id}/images/    Property images
    POST /api/v1/properties/{id}/enquiry/   Property inquiry
    POST /api/v1/contact/                   Contact enquiry
"""
from django.urls import path
from rest_framework.permissions import IsAuthenticated
from . import api_views

app_name = 'public_api'

property_viewset = api_views.PublicPropertyViewSet.as_view

urlpatterns = [
    # Properties
    path('properties/', property_viewset({'get': 'list'}), name='property-list'),
    path('properties/<int:pk>/', property_viewset({'get': 'retrieve'}), name='property-detail'),
    path('properties/<slug:slug>/', property_viewset({'get': 'retrieve'}), name='property-detail-slug'),
    path('properties/<int:pk>/images/', property_viewset(
        {'get': 'images'}, permission_classes=[IsAuthenticated]
    ), name='property-images'),
    path('properties/<slug:slug>/images/', property_viewset(
        {'get': 'images'}, permission_classes=[IsAuthenticated]
    ), name='property-images-slug'),
    path('properties/<int:pk>/enquiry/', property_viewset(
        {'post': 'enquiry'}, permission_classes=[IsAuthenticated]
    ), name='property-enquiry'),
    path('properties/<slug:slug>/enquiry/', property_viewset(
        {'post': 'enquiry'}, permission_classes=[IsAuthenticated]
    ), name='property-enquiry-slug'),

    # Contact
    path('contact/', api_views.ContactInquiryCreateView.as_view(), name='contact-inquiry'),
]
