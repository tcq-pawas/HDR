"""
Customer dashboard REST API — mounted under /api/v1/customer/.

    GET  /api/v1/customer/dashboard/            Dashboard summary stats
    GET|PATCH /api/v1/customer/profile/         Customer profile
    CRUD /api/v1/customer/inquiries/            Support inquiries (Inquiry model)
    GET|POST /api/v1/customer/property-inquiries/  Property enquiries (PropertyInquiry)
    CRUD /api/v1/customer/saved-properties/     Saved/wishlist properties
    CRUD /api/v1/customer/feedback/             Customer feedback

All endpoints require authentication + customer role (same as the website
dashboard access rules).
"""
import logging

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, extend_schema_view

from Apps.Administration.auth_utils import get_user_role
from Apps.PublicPage.models import PropertyInquiry
from .models import CustomerProfile, Inquiry, SavedProperty, CustomerFeedback
from .api_serializers import (
    CustomerProfileSerializer, InquirySerializer,
    SavedPropertySerializer, SavedPropertyDetailSerializer,
    CustomerFeedbackSerializer, CreateInquirySerializer,
    CreateSavedPropertySerializer, CreateCustomerFeedbackSerializer,
    PropertyInquirySerializer, CreatePropertyInquirySerializer,
)

logger = logging.getLogger(__name__)

CUSTOMER_DASH_TAG = 'Customer Dashboard'


def _dash_view(*actions):
    return extend_schema_view(
        **{name: extend_schema(tags=[CUSTOMER_DASH_TAG]) for name in actions}
    )


_DASH_CRUD = ('list', 'create', 'retrieve', 'update', 'partial_update',
              'destroy')


class CustomerRoleMixin:
    """Restrict dashboard APIs to the customer role (website parity)."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if get_user_role(request.user) != 'customer':
            raise PermissionDenied(
                'Access denied. This API is only for customers.'
            )


@_dash_view('get')
class CustomerDashboardStatsView(CustomerRoleMixin, APIView):
    """GET /api/v1/customer/dashboard/ — customer dashboard summary."""

    def get(self, request):
        user = request.user
        profile, _ = CustomerProfile.objects.get_or_create(user=user)

        property_inquiries = PropertyInquiry.objects.filter(customer=user)
        support_inquiries = Inquiry.objects.filter(customer=user)
        saved = SavedProperty.objects.filter(customer=user)

        stats = {
            'total_property_inquiries': property_inquiries.count(),
            'pending_property_inquiries': property_inquiries.filter(
                status='new'
            ).count(),
            'total_inquiries': support_inquiries.count(),
            'pending_inquiries': support_inquiries.filter(
                status='pending'
            ).count(),
            'saved_properties': saved.count(),
            'total_feedback': CustomerFeedback.objects.filter(
                customer=user
            ).count(),
        }

        # Preference analysis — same inputs as the website dashboard
        saved_props = saved.select_related('property')
        stats['interests'] = {
            'property_types': list(
                saved_props.values('property__property_type')
                .annotate(count=Count('id'))
                .order_by('-count')
            ),
            'preferred_locations': list(
                saved_props.values('property__location')
                .annotate(count=Count('id'))
                .order_by('-count')[:5]
            ),
        }

        return Response({
            'profile': CustomerProfileSerializer(profile).data,
            'stats': stats,
        })


@_dash_view('get', 'patch', 'put')
class CustomerProfileAPI(CustomerRoleMixin, generics.RetrieveUpdateAPIView):
    """GET/PATCH /api/v1/customer/profile/ — own customer profile."""
    serializer_class = CustomerProfileSerializer

    def get_object(self):
        profile, _ = CustomerProfile.objects.get_or_create(
            user=self.request.user
        )
        return profile


@_dash_view(*_DASH_CRUD)
class CustomerInquiryViewSet(CustomerRoleMixin, viewsets.ModelViewSet):
    """/api/v1/customer/inquiries/ — support inquiries (Inquiry model)."""

    def get_serializer_class(self):
        if self.action == 'create':
            return CreateInquirySerializer
        return InquirySerializer

    def get_queryset(self):
        return Inquiry.objects.filter(
            customer=self.request.user
        ).select_related('property').order_by('-created_at')

    def perform_create(self, serializer):
        serializer.save(customer=self.request.user)


@_dash_view('get', 'post')
class CustomerPropertyInquiryViewSet(
    CustomerRoleMixin, viewsets.GenericViewSet
):
    """/api/v1/customer/property-inquiries/ — property enquiries."""

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return CreatePropertyInquirySerializer
        return PropertyInquirySerializer

    def get_queryset(self):
        return PropertyInquiry.objects.filter(
            customer=self.request.user
        ).select_related('related_property').order_by('-created_at')

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = request.user
        inquiry = PropertyInquiry.objects.create(
            related_property=data['related_property'],
            customer=user,
            name=data.get('name') or user.get_full_name() or user.username,
            email=data.get('email') or user.email or '',
            phone_number=data['phone_number'],
            message=data.get('message') or '',
        )
        try:
            from Apps.Administration.notification_utils import notify_customer_on_property_inquiry
            notify_customer_on_property_inquiry(inquiry, event='submitted')
        except Exception:
            pass
        # Notify the agent — same business logic as the website inquiry flow
        try:
            prop = inquiry.related_property
            agent_user = prop.assigned_agent or prop.seller
            if agent_user:
                from Apps.Agent.models import Lead
                profile = getattr(agent_user, 'agent_profile', None)
                PropertyInquiry.objects.filter(pk=inquiry.pk).update(
                    agent_profile=profile
                )
                Lead.objects.get_or_create(
                    agent=agent_user,
                    phone=data['phone_number'],
                    defaults={
                        'name': inquiry.name,
                        'email': inquiry.email or '',
                        'property': prop,
                        'source': 'website',
                        'status': 'new',
                    },
                )
        except Exception:
            logger.exception("Failed to create lead for customer inquiry")

        return Response(
            PropertyInquirySerializer(inquiry).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(tags=[CUSTOMER_DASH_TAG])
    @action(detail=False, methods=['get'], url_path='check-saved')
    def check_saved(self, request):
        """GET /customer/property-inquiries/check-saved/?property={id}
        — whether the given property already has an enquiry."""
        prop_id = request.query_params.get('property')
        exists = PropertyInquiry.objects.filter(
            customer=request.user, related_property_id=prop_id
        ).exists()
        return Response({'property': prop_id, 'has_inquiry': exists})


@_dash_view(*_DASH_CRUD)
class CustomerSavedPropertyViewSet(CustomerRoleMixin, viewsets.ModelViewSet):
    """/api/v1/customer/saved-properties/ — wishlist management."""

    def get_serializer_class(self):
        if self.action == 'create':
            return CreateSavedPropertySerializer
        if self.action in ('retrieve', 'list'):
            return SavedPropertyDetailSerializer
        return SavedPropertySerializer

    def get_queryset(self):
        return SavedProperty.objects.filter(
            customer=self.request.user
        ).select_related('property').order_by('-saved_at')

    def perform_create(self, serializer):
        serializer.save(customer=self.request.user)

    @extend_schema(tags=[CUSTOMER_DASH_TAG])
    @action(detail=False, methods=['post'], url_path='save/(?P<property_id>\\d+)')
    def save_property(self, request, property_id=None):
        """POST /saved-properties/save/{property_id}/ — idempotent save."""
        from Apps.PublicPage.models import Property
        prop = get_object_or_404(Property, pk=property_id)
        saved, created = SavedProperty.objects.get_or_create(
            customer=request.user,
            property=prop,
            defaults={'notes': request.data.get('notes', '')},
        )
        return Response(
            SavedPropertyDetailSerializer(saved).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @extend_schema(tags=[CUSTOMER_DASH_TAG])
    @action(detail=False, methods=['delete'], url_path='unsave/(?P<property_id>\\d+)')
    def unsave_property(self, request, property_id=None):
        """DELETE /saved-properties/unsave/{property_id}/"""
        deleted, _ = SavedProperty.objects.filter(
            customer=request.user, property_id=property_id
        ).delete()
        if not deleted:
            return Response(
                {'error': 'Property not in saved list.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({'message': 'Property removed from saved list.'})


@_dash_view(*_DASH_CRUD)
class CustomerFeedbackViewSet(CustomerRoleMixin, viewsets.ModelViewSet):
    """/api/v1/customer/feedback/ — ratings & comments."""

    def get_serializer_class(self):
        if self.action == 'create':
            return CreateCustomerFeedbackSerializer
        return CustomerFeedbackSerializer

    def get_queryset(self):
        return CustomerFeedback.objects.filter(
            customer=self.request.user
        ).select_related('property').order_by('-created_at')

    def perform_create(self, serializer):
        serializer.save(customer=self.request.user)
