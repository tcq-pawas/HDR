"""
Public REST API views — listing/detail endpoints mirroring the website.

Mounted under /api/v1/ (see Apps/PublicPage/api_urls.py):

    GET  /api/v1/properties/               Property listing + filters
    GET  /api/v1/properties/{id}/          Property detail (pk or slug)
    GET  /api/v1/properties/{id}/images/   Property images
    POST /api/v1/properties/{id}/enquiry/  Property inquiry
    POST /api/v1/contact/                  Website contact enquiry
"""
import logging

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, extend_schema_view

from .models import Property, PropertyInquiry, ContactInquiry
from .api_serializers import (
    PublicPropertyListSerializer, PublicPropertyDetailSerializer,
    PropertyImageSerializer, PropertyInquiryCreateSerializer,
    ContactInquirySerializer,
)

logger = logging.getLogger(__name__)

SORT_OPTIONS = {
    'latest': '-created_at',
    '-created_at': '-created_at',
    'oldest': 'created_at',
    'price_low': 'price',
    'price': 'price',
    'price_high': '-price',
    '-price': '-price',
    'area_low': 'area_sqft',
    'area_sqft': 'area_sqft',
    'area_high': '-area_sqft',
    '-area_sqft': '-area_sqft',
}

PRICE_RANGES = {
    'under_10_lac': (0, 1000000),
    '10_50_lac': (1000000, 5000000),
    '50_lac_1cr': (5000000, 10000000),
    '1cr_10cr': (10000000, 100000000),
    'above_10cr': (100000000, None),
}


def public_property_queryset():
    """Base queryset: active, approved, public, non-admin listings."""
    return Property.objects.filter(
        is_active=True,
        status='approved',
        show_to_public=True,
        is_admin_list=False,
    )


@extend_schema_view(
    list=extend_schema(tags=['Properties']),
    retrieve=extend_schema(tags=['Properties']),
)
class PublicPropertyViewSet(viewsets.ReadOnlyModelViewSet):
    """Public property listing & detail API."""

    permission_classes = [AllowAny]
    http_method_names = ['get', 'post', 'head', 'options']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return PublicPropertyDetailSerializer
        return PublicPropertyListSerializer

    def get_queryset(self):
        qs = public_property_queryset().select_related(
            'seller', 'assigned_agent'
        ).prefetch_related('images', 'videos', 'amenities')

        params = self.request.query_params

        q = (params.get('q') or params.get('search') or '').strip()
        if q:
            qs = qs.filter(
                Q(title__icontains=q)
                | Q(public_description__icontains=q)
                | Q(description__icontains=q)
                | Q(location__icontains=q)
                | Q(full_address__icontains=q)
                | Q(locality__icontains=q)
                | Q(village__icontains=q)
                | Q(city__icontains=q)
                | Q(district__icontains=q)
                | Q(state__icontains=q)
            )

        location = (params.get('location') or '').strip()
        if location:
            qs = qs.filter(
                Q(location__icontains=location)
                | Q(full_address__icontains=location)
                | Q(locality__icontains=location)
                | Q(village__icontains=location)
                | Q(city__icontains=location)
                | Q(district__icontains=location)
                | Q(state__icontains=location)
                | Q(pincode__icontains=location)
            )

        property_type = params.get('property_type')
        if property_type in ('sale', 'rent'):
            qs = qs.filter(property_type=property_type)

        category = params.get('category')
        if category:
            qs = qs.filter(category__iexact=category)

        price_min = params.get('price_min')
        price_max = params.get('price_max')
        price_range = params.get('price_range')
        if price_range and price_range in PRICE_RANGES:
            lo, hi = PRICE_RANGES[price_range]
            qs = qs.filter(price__gte=lo)
            if hi is not None:
                qs = qs.filter(price__lte=hi)
        else:
            if price_min:
                qs = qs.filter(price__gte=price_min)
            if price_max:
                qs = qs.filter(price__lte=price_max)

        area_min = params.get('area_min')
        area_max = params.get('area_max')
        if area_min:
            qs = qs.filter(total_area__gte=area_min)
        if area_max:
            qs = qs.filter(total_area__lte=area_max)

        for field in ('bedrooms', 'bathrooms'):
            value = params.get(field)
            if value:
                try:
                    qs = qs.filter(**{field: int(value)})
                except (TypeError, ValueError):
                    pass

        for field in (
            'agri_land_category', 'land_status', 'land_category',
            'furnishing_status', 'possession_status', 'current_usage',
            'investment_type', 'crop_suitability', 'ownership_type',
        ):
            value = params.get(field)
            if value:
                qs = qs.filter(**{f'{field}__iexact': value})

        bool_fields = [
            'farmhouse_available', 'farm_house_available', 'corner_plot',
            'electricity_availability', 'water_availability',
            'sewer_availability', 'boundary_wall', 'irrigation_facility',
            'borewell_available', 'canal_water', 'tube_well',
            'rainwater_harvesting', 'solar_facility', 'storage_facility',
            'parking_availability', 'garden', 'terrace', 'modular_kitchen',
            'store_room', 'power_backup', 'cctv', 'security',
            'club_house_access', 'swimming_pool', 'gym', 'smart_home_features',
            'negotiable', 'emi_availability', 'concession_available',
            'investment_opportunity', 'boundary_available', 'fencing_available',
        ]
        for field in bool_fields:
            value = params.get(field)
            if value is not None and value.lower() in ('true', 'false', '1', '0'):
                qs = qs.filter(**{field: value.lower() in ('true', '1')})

        if params.get('is_featured', '').lower() in ('true', '1'):
            qs = qs.filter(is_featured=True)

        sort_by = params.get('sort_by') or '-created_at'
        qs = qs.order_by(SORT_OPTIONS.get(sort_by, '-created_at'))

        return qs

    def get_object(self):
        """Allow lookup by slug (website canonical) or numeric pk."""
        qs = self.filter_queryset(self.get_queryset())
        slug = self.kwargs.get('slug')
        pk = self.kwargs.get('pk')
        if slug is not None:
            obj = get_object_or_404(qs, slug=slug)
        else:
            obj = get_object_or_404(qs, pk=pk)
        self.check_object_permissions(self.request, obj)
        return obj

    @extend_schema(tags=['Properties'])
    @action(detail=True, methods=['get'], url_path='images')
    def images(self, request, *args, **kwargs):
        """GET /properties/{id}/images/ — all categorized images."""
        prop = self.get_object()
        return Response(
            PropertyImageSerializer(prop.images.all(), many=True).data
        )

    @extend_schema(tags=['Properties'])
    @action(detail=True, methods=['post'], url_path='enquiry',
            permission_classes=[IsAuthenticated])
    def enquiry(self, request, *args, **kwargs):
        """POST /properties/{id}/enquiry/ — authenticated property inquiry.

        Mirrors the website: creates PropertyInquiry + Lead for the seller's
        agent and notifies the agent (email/SMS) on a best-effort basis.
        """
        prop = self.get_object()
        serializer = PropertyInquiryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        name = request.user.get_full_name() or request.user.username
        email = request.user.email or data.get('email')
        customer = request.user

        agent_user = prop.assigned_agent or prop.seller
        agent_profile = getattr(agent_user, 'agent_profile', None) if agent_user else None

        inquiry = PropertyInquiry.objects.create(
            related_property=prop,
            agent_profile=agent_profile,
            customer=customer,
            name=name,
            email=email,
            phone_number=data['phone_number'],
            message=data['message'],
        )

        try:
            from Apps.Administration.notification_utils import notify_customer_on_property_inquiry
            notify_customer_on_property_inquiry(inquiry, event='submitted')
        except Exception:
            pass

        # Lead creation — same business logic as the website
        if agent_user and data['phone_number']:
            from Apps.Agent.models import Lead, LeadFollowUp
            lead, created = Lead.objects.get_or_create(
                agent=agent_user,
                phone=data['phone_number'],
                defaults={
                    'name': name,
                    'email': email or '',
                    'property': prop,
                    'source': 'website',
                    'status': 'new',
                },
            )
            if not created:
                lead.property = prop
                lead.save(update_fields=['property'])
            if data.get('message'):
                LeadFollowUp.objects.create(
                    lead=lead,
                    agent=agent_user,
                    notes=f"Inquiry for '{prop.title}': {data['message']}",
                    scheduled_date=timezone.now(),
                )

        # Agent notification (email/SMS) — best effort, never block the API
        try:
            from Apps.Administration.notification_utils import notify_agent_on_inquiry
            notify_agent_on_inquiry(
                property_obj=prop,
                customer_name=name,
                customer_email=email,
                customer_phone=data['phone_number'],
                customer_message=data.get('message'),
            )
        except Exception:
            logger.exception("Failed to send agent inquiry notification")

        return Response(
            {
                'enquiry_id': inquiry.enquiry_id,
                'message': 'Your inquiry has been submitted successfully.',
            },
            status=status.HTTP_201_CREATED,
        )


class ContactInquiryCreateView(APIView):
    """POST /api/v1/contact/ — website contact form (auth required)."""
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=['Contact'])
    def post(self, request):
        serializer = ContactInquirySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        budget = data.get('budget') or '-'
        if budget == 'Select Budget Range':
            budget = '-'

        enquiry = ContactInquiry.objects.create(
            full_name=data.get('full_name') or 'Website Visitor',
            phone=data['phone'],
            email=data.get('email') or '',
            budget=budget,
            message=data.get('message') or '',
        )

        # Admin email notification — best effort
        try:
            from .views import send_admin_email_notification
            send_admin_email_notification(enquiry)
        except Exception:
            logger.exception("Failed to send admin contact notification")

        return Response(
            {
                'enquiry_id': enquiry.enquiry_id,
                'message': 'Thank you! Your enquiry has been submitted.',
            },
            status=status.HTTP_201_CREATED,
        )
