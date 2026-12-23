"""
Public Agent API views — mirrors the public /agents/ pages.

Mounted under /api/v1/ via Apps/Agent/api_urls.py:

    GET  /api/v1/agents/                 Agent listing + filters
    GET  /api/v1/agents/{id}/            Agent profile detail
    GET  /api/v1/agents/{id}/reviews/    List reviews
    POST /api/v1/agents/{id}/reviews/    Submit a review
"""
import logging

from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, extend_schema_view

from Apps.Administration.auth_utils import get_user_role
from Apps.PublicPage.models import Property, PropertyInquiry
from .models import (
    AgentProfile, AgentReview, Lead, LeadFollowUp, SiteVisit, Booking,
    Commission, Document, VerificationDocument, Communication,
    MessageTemplate,
)
from .api_serializers import (
    PublicAgentListSerializer, PublicAgentDetailSerializer,
    AgentReviewSerializer,
    AgentProfileDashboardSerializer, AgentPropertySerializer,
    LeadSerializer, LeadFollowUpSerializer, SiteVisitSerializer,
    BookingSerializer, CommissionSerializer, AgentDocumentSerializer,
    VerificationDocumentSerializer, CommunicationSerializer,
    MessageTemplateSerializer, AgentInquirySerializer,
)

logger = logging.getLogger(__name__)


@extend_schema_view(
    list=extend_schema(tags=['Agents']),
    retrieve=extend_schema(tags=['Agents']),
)
class PublicAgentViewSet(viewsets.ReadOnlyModelViewSet):
    """Public agent directory & profile API."""

    permission_classes = [AllowAny]
    http_method_names = ['get', 'post', 'head', 'options']

    def get_queryset(self):
        qs = (
            AgentProfile.objects
            .select_related('user')
            .annotate(
                avg_rating=Avg('reviews__rating'),
                review_count=Count('reviews', distinct=True),
                properties_count=Count(
                    'user__seller_properties',
                    filter=Q(user__seller_properties__is_active=True),
                    distinct=True,
                ),
            )
        )

        params = self.request.query_params

        search = (params.get('search') or params.get('q') or '').strip()
        if search:
            qs = qs.filter(
                Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search)
                | Q(user__username__icontains=search)
                | Q(company_name__icontains=search)
                | Q(territory__icontains=search)
                | Q(city__icontains=search)
                | Q(state__icontains=search)
            )

        location = (params.get('location') or '').strip()
        if location:
            loc_parts = [
                p.strip() for p in location.split(',')
                if p.strip() and p.strip().lower() not in ('in', 'india')
            ] or [location]
            loc_q = Q()
            for part in loc_parts:
                loc_q |= (
                    Q(territory__icontains=part)
                    | Q(city__icontains=part)
                    | Q(state__icontains=part)
                    | Q(address__icontains=part)
                    | Q(bio__icontains=part)
                )
            qs = qs.filter(loc_q)

        specialization = (params.get('specialization') or '').strip()
        if specialization:
            qs = qs.filter(bio__icontains=specialization)

        languages = (params.get('languages') or '').strip()
        if languages:
            qs = qs.filter(bio__icontains=languages)

        verified = params.get('is_verified', params.get('verified'))
        if verified is not None and verified.lower() in ('true', 'false', '1', '0'):
            qs = qs.filter(is_verified=verified.lower() in ('true', '1'))

        min_rating = params.get('min_rating')
        if min_rating:
            try:
                qs = qs.filter(avg_rating__gte=float(min_rating))
            except (TypeError, ValueError):
                pass

        ordering = params.get('ordering', '-created_at')
        allowed = {
            '-created_at', 'created_at', 'experience_years',
            '-experience_years', 'avg_rating', '-avg_rating',
            'review_count', '-review_count', 'properties_count',
            '-properties_count',
        }
        qs = qs.order_by(ordering if ordering in allowed else '-created_at')

        return qs

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return PublicAgentDetailSerializer
        return PublicAgentListSerializer

    @extend_schema(tags=['Agents'])
    @action(detail=True, methods=['get'], url_path='contact',
            permission_classes=[IsAuthenticated])
    def contact(self, request, *args, **kwargs):
        """GET /agents/{id}/contact/ — agent contact details (auth required,
        same as the website login gate on call/WhatsApp)."""
        agent = self.get_object()
        phone = getattr(agent, 'phone', '') or ''
        whatsapp_number = ''.join(ch for ch in phone if ch.isdigit())
        return Response({
            'agent_id': agent.id,
            'name': agent.user.get_full_name() or agent.user.username,
            'phone': phone,
            'email': agent.user.email or '',
            'whatsapp': f'https://wa.me/{whatsapp_number}' if whatsapp_number else None,
            'company_name': agent.company_name or '',
            'city': agent.city or '',
            'state': agent.state or '',
        })

    @extend_schema(tags=['Agents'])
    @action(detail=True, methods=['get', 'post'], url_path='reviews',
            permission_classes=[IsAuthenticated])
    def reviews(self, request, *args, **kwargs):
        """GET lists reviews; POST submits a new review (same rules as the
        website review form)."""
        agent = self.get_object()

        if request.method == 'GET':
            reviews = agent.reviews.all().order_by('-created_at')
            return Response(AgentReviewSerializer(reviews, many=True).data)

        reviewer_name = (request.data.get('reviewer_name') or '').strip()
        rating = request.data.get('rating')
        review_text = (request.data.get('review_text') or '').strip()

        if not reviewer_name or rating is None or not review_text:
            return Response(
                {'error': 'Please fill in all required fields.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            rating = int(rating)
        except (TypeError, ValueError):
            return Response(
                {'error': 'Invalid rating.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if rating < 1 or rating > 5:
            return Response(
                {'error': 'Rating must be between 1 and 5.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        review = AgentReview.objects.create(
            agent=agent,
            reviewer_name=reviewer_name,
            reviewer_email=request.data.get('reviewer_email', ''),
            reviewer_phone=request.data.get('reviewer_phone', ''),
            rating=rating,
            review_text=review_text,
        )
        return Response(
            AgentReviewSerializer(review).data,
            status=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# Agent dashboard API — authenticated endpoints under /api/v1/agent/
# ---------------------------------------------------------------------------

AGENT_DASH_TAG = 'Agent Dashboard'


def _dash_view(*actions):
    """extend_schema_view tagging every mapped action 'Agent Dashboard'."""
    return extend_schema_view(
        **{name: extend_schema(tags=[AGENT_DASH_TAG]) for name in actions}
    )


_DASH_CRUD = ('list', 'create', 'retrieve', 'update', 'partial_update')
_DASH_READ = ('list', 'retrieve')


class AgentRoleMixin:
    """Restrict dashboard APIs to agent/owner roles (same as website)."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        role = get_user_role(request.user)
        if role not in ('agent', 'owner'):
            raise PermissionDenied(
                'Access denied. This API is only for agents or owners.'
            )


@_dash_view('get')
class AgentDashboardView(APIView):
    """GET /api/v1/agent/dashboard/ — dashboard summary stats."""

    @extend_schema(tags=['Agents'])
    def get(self, request):
        user = request.user
        today = timezone.now().date()
        month_start = today.replace(day=1)

        properties = Property.objects.filter(seller=user)
        leads = Lead.objects.filter(agent=user)

        stats = {
            'total_properties': properties.count(),
            'active_properties': properties.filter(is_active=True).count(),
            'pending_approval': properties.filter(status='pending').count(),
            'approved_properties': properties.filter(status='approved').count(),
            'sold_properties': properties.filter(status='sold').count(),
            'total_leads': leads.count(),
            'new_leads_today': leads.filter(created_at__date=today).count(),
            'scheduled_visits': SiteVisit.objects.filter(
                agent=user, scheduled_date__gte=today,
                status__in=['scheduled', 'confirmed'],
            ).count(),
            'bookings_this_month': Booking.objects.filter(
                agent=user, booking_date__month=month_start.month,
                booking_date__year=month_start.year,
            ).count(),
            'total_sales': Booking.objects.filter(
                agent=user, status='payment_completed',
            ).aggregate(total=Sum('total_amount'))['total'] or 0,
            'commission_earned': Commission.objects.filter(
                agent=user, status='paid',
            ).aggregate(total=Sum('commission_amount'))['total'] or 0,
            'pending_commission': Commission.objects.filter(
                agent=user, status__in=['pending', 'approved'],
            ).aggregate(total=Sum('commission_amount'))['total'] or 0,
            'total_inquiries': PropertyInquiry.objects.filter(
                agent_profile__user=user,
            ).count(),
        }

        from Apps.Subscriptions.utils import get_listing_capacity
        stats['listing_capacity'] = get_listing_capacity(user)

        try:
            profile = user.agent_profile
        except AgentProfile.DoesNotExist:
            profile = AgentProfile.objects.create(user=user)

        all_reviews = AgentReview.objects.filter(agent=profile)
        stats['total_reviews'] = all_reviews.count()
        stats['average_rating'] = (
            round(sum(r.rating for r in all_reviews) / stats['total_reviews'], 1)
            if stats['total_reviews'] else 0
        )

        return Response({'stats': stats})


@_dash_view('get','put','patch')
class AgentProfileView(AgentRoleMixin, generics.RetrieveUpdateAPIView):
    """GET/PATCH /api/v1/agent/profile/ — own agent profile."""
    serializer_class = AgentProfileDashboardSerializer

    def get_object(self):
        profile, _ = AgentProfile.objects.get_or_create(user=self.request.user)
        return profile


@_dash_view('get')
class AgentPropertyListView(AgentRoleMixin, generics.ListAPIView):
    """GET /api/v1/agent/properties/ — properties listed by this agent."""
    serializer_class = AgentPropertySerializer

    def get_queryset(self):
        qs = (
            Property.objects.filter(seller=self.request.user)
            .prefetch_related('images', 'amenities')
            .order_by('-created_at')
        )
        params = self.request.query_params
        status_filter = params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        if params.get('is_active') in ('true', 'false', '1', '0'):
            qs = qs.filter(is_active=params['is_active'] in ('true', '1'))
        q = (params.get('q') or params.get('search') or '').strip()
        if q:
            qs = qs.filter(
                Q(title__icontains=q) | Q(location__icontains=q)
                | Q(city__icontains=q) | Q(state__icontains=q)
            )
        ordering = params.get('ordering', '-created_at')
        allowed = {'-created_at', 'created_at', 'price', '-price',
                   'total_area', '-total_area', 'status'}
        return qs.order_by(ordering if ordering in allowed else '-created_at')


@_dash_view(*_DASH_CRUD)
class AgentLeadViewSet(AgentRoleMixin, viewsets.ModelViewSet):
    """/api/v1/agent/leads/ — CRUD + follow-ups for the agent's leads."""
    serializer_class = LeadSerializer
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_queryset(self):
        qs = (
            Lead.objects.filter(agent=self.request.user)
            .select_related('property')
            .prefetch_related('follow_ups')
            .order_by('-created_at')
        )
        params = self.request.query_params
        status_filter = params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        source = params.get('source')
        if source:
            qs = qs.filter(source=source)
        q = (params.get('q') or params.get('search') or '').strip()
        if q:
            qs = qs.filter(
                Q(name__icontains=q) | Q(phone__icontains=q)
                | Q(email__icontains=q) | Q(requirements__icontains=q)
            )
        return qs

    def perform_create(self, serializer):
        serializer.save(agent=self.request.user)

    @extend_schema(tags=[AGENT_DASH_TAG])
    @action(detail=True, methods=['get', 'post'], url_path='followups')
    def followups(self, request, *args, **kwargs):
        """GET lists follow-ups; POST creates one for this lead."""
        lead = self.get_object()
        if request.method == 'GET':
            qs = lead.follow_ups.order_by('-scheduled_date', '-created_at')
            return Response(LeadFollowUpSerializer(qs, many=True).data)
        serializer = LeadFollowUpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(lead=lead, agent=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


@_dash_view(*_DASH_CRUD)
class AgentSiteVisitViewSet(AgentRoleMixin, viewsets.ModelViewSet):
    """/api/v1/agent/site-visits/ — schedule/manage site visits."""
    serializer_class = SiteVisitSerializer
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_queryset(self):
        qs = (
            SiteVisit.objects.filter(agent=self.request.user)
            .select_related('property', 'lead')
            .order_by('-scheduled_date')
        )
        params = self.request.query_params
        status_filter = params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        upcoming = params.get('upcoming')
        if upcoming in ('true', '1'):
            qs = qs.filter(
                scheduled_date__gte=timezone.now(),
                status__in=['scheduled', 'confirmed'],
            )
        return qs

    def perform_create(self, serializer):
        serializer.save(agent=self.request.user)


@_dash_view(*_DASH_READ)
class AgentBookingViewSet(AgentRoleMixin, viewsets.ReadOnlyModelViewSet):
    """/api/v1/agent/bookings/ — bookings with installments (read-only)."""
    serializer_class = BookingSerializer

    def get_queryset(self):
        qs = (
            Booking.objects.filter(agent=self.request.user)
            .select_related('property', 'lead')
            .prefetch_related('installments')
            .order_by('-booking_date')
        )
        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs


@_dash_view(*_DASH_CRUD)
class AgentCommissionViewSet(AgentRoleMixin, viewsets.ModelViewSet):
    """/api/v1/agent/commissions/ — commission tracking."""
    serializer_class = CommissionSerializer
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_queryset(self):
        qs = (
            Commission.objects.filter(agent=self.request.user)
            .select_related('booking', 'property')
            .order_by('-created_at')
        )
        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs

    def perform_create(self, serializer):
        serializer.save(agent=self.request.user)


@_dash_view('list','create','retrieve','update','partial_update','destroy')
class AgentDocumentViewSet(AgentRoleMixin, viewsets.ModelViewSet):
    """/api/v1/agent/documents/ — property/customer documents."""
    serializer_class = AgentDocumentSerializer
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return (
            Document.objects.filter(agent=self.request.user)
            .select_related('property', 'booking')
            .order_by('-uploaded_at')
        )

    def perform_create(self, serializer):
        serializer.save(agent=self.request.user)


@_dash_view(*_DASH_READ)
class AgentVerificationDocumentViewSet(
    AgentRoleMixin, viewsets.ReadOnlyModelViewSet
):
    """/api/v1/agent/verification-documents/ — KYC submission status."""
    serializer_class = VerificationDocumentSerializer

    def get_queryset(self):
        return VerificationDocument.objects.filter(
            agent=self.request.user, is_current=True,
        ).order_by('-submitted_at')


@_dash_view(*_DASH_CRUD)
class AgentCommunicationViewSet(AgentRoleMixin, viewsets.ModelViewSet):
    """/api/v1/agent/communications/ — communication log + send."""
    serializer_class = CommunicationSerializer
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_queryset(self):
        qs = (
            Communication.objects.filter(agent=self.request.user)
            .select_related('lead', 'booking')
            .order_by('-sent_at')
        )
        comm_type = self.request.query_params.get('communication_type')
        if comm_type:
            qs = qs.filter(communication_type=comm_type)
        return qs

    def perform_create(self, serializer):
        serializer.save(agent=self.request.user)


@_dash_view('list','create','retrieve','update','partial_update','destroy')
class AgentMessageTemplateViewSet(AgentRoleMixin, viewsets.ModelViewSet):
    """/api/v1/agent/message-templates/ — quick-message templates."""
    serializer_class = MessageTemplateSerializer
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return MessageTemplate.objects.filter(agent=self.request.user).order_by('name')

    def perform_create(self, serializer):
        serializer.save(agent=self.request.user)


@_dash_view(*_DASH_READ)
class AgentInquiryViewSet(AgentRoleMixin, viewsets.ReadOnlyModelViewSet):
    """/api/v1/agent/inquiries/ — property inquiries received."""
    serializer_class = AgentInquirySerializer

    def get_queryset(self):
        return (
            PropertyInquiry.objects.filter(agent_profile__user=self.request.user)
            .select_related('related_property')
            .order_by('-created_at')
        )

    @extend_schema(tags=[AGENT_DASH_TAG])
    @action(detail=True, methods=['patch'], url_path='status')
    def update_status(self, request, *args, **kwargs):
        """PATCH /agent/inquiries/{id}/status/ — mark viewed etc."""
        inquiry = self.get_object()
        new_status = request.data.get('status')
        valid = dict(PropertyInquiry.STATUS_CHOICES)
        if new_status not in valid:
            return Response(
                {'error': f'Invalid status. Choices: {list(valid)}'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        previous_status = inquiry.status
        inquiry.status = new_status
        inquiry.save(update_fields=['status'])
        if new_status == 'viewed' and previous_status != 'viewed':
            try:
                from Apps.Administration.notification_utils import notify_customer_on_property_inquiry
                notify_customer_on_property_inquiry(inquiry, event='viewed')
            except Exception:
                pass
        return Response(AgentInquirySerializer(inquiry).data)
