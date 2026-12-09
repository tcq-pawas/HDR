"""
Serializers for the public Agent API — mirrors the /agents/ pages.
"""
from rest_framework import serializers
from django.db.models import Avg

from .models import (
    AgentProfile, AgentReview, Lead, LeadFollowUp, SiteVisit, Booking,
    Installment, Commission, Document, VerificationDocument,
    Communication, MessageTemplate,
)
from Apps.PublicPage.api_serializers import PublicPropertyListSerializer
from Apps.PublicPage.models import Property, PropertyInquiry


class AgentSubscriptionSerializer(serializers.Serializer):
    status = serializers.CharField()
    plan_name = serializers.CharField(source='plan.name', default=None, allow_null=True)
    badge_image = serializers.SerializerMethodField()

    def get_badge_image(self, obj):
        try:
            badge = obj.plan.badge_image
            return badge.url if badge else None
        except Exception:
            return None


class AgentReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentReview
        fields = [
            'id', 'reviewer_name', 'reviewer_email', 'reviewer_phone',
            'rating', 'review_text', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class PublicAgentListSerializer(serializers.ModelSerializer):
    """Agent card for the public agents listing."""
    agent_id = serializers.IntegerField(source='id')
    name = serializers.SerializerMethodField()
    username = serializers.CharField(source='user.username')
    first_name = serializers.CharField(source='user.first_name')
    last_name = serializers.CharField(source='user.last_name')
    email = serializers.EmailField(source='user.email')
    profile_image = serializers.SerializerMethodField()
    subscription = serializers.SerializerMethodField()
    avg_rating = serializers.SerializerMethodField()
    review_count = serializers.SerializerMethodField()
    properties_count = serializers.SerializerMethodField()
    url = serializers.SerializerMethodField()

    class Meta:
        model = AgentProfile
        fields = [
            'agent_id', 'name', 'username', 'first_name', 'last_name',
            'email', 'phone', 'alternate_phone',
            'company_name', 'bio', 'profile_image',
            'is_verified', 'verification_status',
            'territory', 'experience_years',
            'address', 'city', 'state', 'pincode',
            'subscription', 'avg_rating', 'review_count',
            'properties_count', 'created_at', 'url',
        ]

    def get_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    def get_profile_image(self, obj):
        if obj.profile_image:
            return obj.profile_image.url
        return None

    def get_subscription(self, obj):
        try:
            sub = obj.user.user_subscription
        except Exception:
            return None
        return AgentSubscriptionSerializer(sub).data

    def _annotation(self, obj, name):
        return getattr(obj, name, None)

    def get_avg_rating(self, obj):
        value = self._annotation(obj, 'avg_rating')
        if value is None:
            agg = obj.reviews.aggregate(avg=Avg('rating'))
            value = agg['avg']
        return round(float(value), 1) if value is not None else 0.0

    def get_review_count(self, obj):
        value = self._annotation(obj, 'review_count')
        if value is None:
            value = obj.reviews.count()
        return value or 0

    def get_properties_count(self, obj):
        value = self._annotation(obj, 'properties_count')
        if value is None:
            value = obj.user.seller_properties.filter(is_active=True).count()
        return value or 0

    def get_url(self, obj):
        return f"/api/v1/agents/{obj.id}/"


class PublicAgentDetailSerializer(PublicAgentListSerializer):
    """Agent profile detail — same data as the public agent profile page."""
    reviews = AgentReviewSerializer(many=True, read_only=True)
    stats = serializers.SerializerMethodField()
    properties = serializers.SerializerMethodField()

    class Meta(PublicAgentListSerializer.Meta):
        fields = PublicAgentListSerializer.Meta.fields + [
            'reviews', 'stats', 'properties',
        ]

    def get_stats(self, obj):
        reviews = list(obj.reviews.all())
        total = len(reviews)
        rating = round(sum(r.rating for r in reviews) / total, 1) if total else 0

        distribution = {5: 0, 4: 0, 3: 0, 2: 0, 1: 0}
        for review in reviews:
            if review.rating in distribution:
                distribution[review.rating] += 1

        return {
            'rating': rating,
            'review_count': total,
            'rating_distribution': distribution,
            'rating_percentages': {
                star: (count / total * 100) if total else 0
                for star, count in distribution.items()
            },
            'response_rate': 95,
            'active_listings': obj.user.seller_properties.filter(
                is_active=True, status='approved', show_to_public=True,
                is_admin_list=False,
            ).count(),
            'properties_sold': obj.user.bookings.count(),
            'years_experience': obj.experience_years or 0,
        }

    def get_properties(self, obj):
        from Apps.PublicPage.api_views import public_property_queryset
        properties = (
            public_property_queryset()
            .filter(seller=obj.user)
            .prefetch_related('images', 'videos')
            .order_by('-created_at')
        )
        return PublicPropertyListSerializer(
            properties, many=True, context=self.context
        ).data


# ---------------------------------------------------------------------------
# Agent dashboard serializers (authenticated, scoped to request.user)
# ---------------------------------------------------------------------------

class AgentProfileDashboardSerializer(serializers.ModelSerializer):
    """Full profile for the logged-in agent — includes fields hidden publicly."""
    name = serializers.SerializerMethodField()
    username = serializers.CharField(source='user.username')
    email = serializers.EmailField(source='user.email')
    first_name = serializers.CharField(source='user.first_name')
    last_name = serializers.CharField(source='user.last_name')
    profile_image = serializers.SerializerMethodField()
    masked_phone = serializers.SerializerMethodField()
    masked_email = serializers.SerializerMethodField()

    class Meta:
        model = AgentProfile
        fields = [
            'id', 'name', 'username', 'email', 'first_name', 'last_name',
            'phone', 'alternate_phone', 'masked_phone', 'masked_email',
            'company_name', 'bio', 'profile_image', 'employee_id',
            'territory', 'experience_years', 'commission_rate',
            'target_sales', 'is_verified', 'verification_status',
            'verification_remarks', 'notification_email',
            'notification_sms', 'notification_whatsapp',
            'address', 'city', 'state', 'pincode',
            'id_proof_document', 'address_proof_document',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'name', 'username', 'email', 'is_verified',
            'verification_status', 'verification_remarks',
            'created_at', 'updated_at',
        ]

    def get_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    def get_profile_image(self, obj):
        if obj.profile_image:
            return obj.profile_image.url
        return None

    def get_masked_phone(self, obj):
        return obj.masked_phone()

    def get_masked_email(self, obj):
        return obj.masked_email()


class AgentPropertySerializer(serializers.ModelSerializer):
    """Agent's own property row (includes non-public statuses)."""
    featured_image = serializers.SerializerMethodField()
    images_count = serializers.SerializerMethodField()
    url = serializers.SerializerMethodField()
    amenities = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = [
            'id', 'title', 'slug', 'property_type', 'category', 'status',
            'is_active', 'show_to_public', 'is_admin_list', 'is_featured',
            'price', 'total_area', 'area_sqft', 'area_unit',
            'city', 'district', 'state', 'location', 'featured_image',
            'images_count', 'property_views_count', 'created_at',
            'updated_at', 'url',
            # Land / plot details
            'land_shape', 'land_level', 'road_width', 'road_sides',
            'soil_type', 'fertility_status', 'suitable_for',
            'road_access', 'road_connectivity', 'water_source',
            'ownership_type', 'legal_status', 'possession_status',
            'land_category', 'corner_plot',
            'electricity_availability', 'water_availability',
            'boundary_available', 'fencing_available', 'irrigation_facility',
            'other_amenities', 'amenities',
        ]

    def get_amenities(self, obj):
        return [a.name for a in obj.amenities.all()]

    def get_featured_image(self, obj):
        image = obj.images.first()
        return image.url if image else None

    def get_images_count(self, obj):
        return obj.images.count()

    def get_url(self, obj):
        return f"/api/v1/properties/{obj.id}/"


class LeadFollowUpSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeadFollowUp
        fields = [
            'id', 'follow_up_type', 'notes', 'scheduled_date',
            'completed', 'completed_at', 'created_at',
        ]
        read_only_fields = ['id', 'completed_at', 'created_at']


class LeadSerializer(serializers.ModelSerializer):
    property_title = serializers.CharField(
        source='property.title', read_only=True, default=None
    )
    property_id = serializers.IntegerField(
        source='property.id', read_only=True, default=None
    )
    follow_ups = LeadFollowUpSerializer(many=True, read_only=True)

    class Meta:
        model = Lead
        fields = [
            'id', 'name', 'email', 'phone', 'status', 'source',
            'budget', 'requirements', 'notes', 'priority',
            'expected_close_date', 'property', 'property_id',
            'property_title', 'follow_ups', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class SiteVisitSerializer(serializers.ModelSerializer):
    property_title = serializers.CharField(
        source='property.title', read_only=True
    )
    property_id = serializers.IntegerField(
        source='property.id', read_only=True
    )
    lead_name = serializers.CharField(
        source='lead.name', read_only=True, default=None
    )

    class Meta:
        model = SiteVisit
        fields = [
            'id', 'property', 'property_id', 'property_title',
            'lead', 'lead_name', 'customer_name', 'customer_phone',
            'customer_email', 'scheduled_date', 'status', 'notes',
            'feedback', 'reminder_sent', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'reminder_sent', 'created_at', 'updated_at',
        ]


class InstallmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Installment
        fields = [
            'id', 'installment_number', 'amount', 'due_date',
            'paid_date', 'status', 'payment_method', 'receipt_number',
            'notes', 'created_at',
        ]
        read_only_fields = ['id', 'created_at']


class BookingSerializer(serializers.ModelSerializer):
    property_title = serializers.CharField(
        source='property.title', read_only=True
    )
    property_id = serializers.IntegerField(
        source='property.id', read_only=True
    )
    installments = InstallmentSerializer(many=True, read_only=True)

    class Meta:
        model = Booking
        fields = [
            'id', 'property', 'property_id', 'property_title',
            'lead', 'customer_name', 'customer_phone', 'customer_email',
            'booking_date', 'status', 'total_amount', 'token_amount',
            'token_paid_date', 'agreement_signed_date',
            'completion_date', 'notes', 'installments',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'booking_date', 'created_at', 'updated_at',
        ]


class CommissionSerializer(serializers.ModelSerializer):
    booking_id = serializers.IntegerField(source='booking.id', read_only=True)
    property_title = serializers.CharField(
        source='property.title', read_only=True
    )
    customer_name = serializers.CharField(
        source='booking.customer_name', read_only=True
    )

    class Meta:
        model = Commission
        fields = [
            'id', 'booking', 'booking_id', 'property', 'property_title',
            'customer_name', 'commission_amount', 'commission_rate',
            'sale_amount', 'status', 'due_date', 'paid_date',
            'payment_method', 'notes', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class AgentDocumentSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            'id', 'document_type', 'category', 'title', 'file', 'file_url',
            'file_size', 'description', 'property', 'booking',
            'is_public', 'uploaded_at',
        ]
        read_only_fields = ['id', 'uploaded_at']

    def get_file_url(self, obj):
        try:
            return obj.file.url if obj.file else None
        except Exception:
            return None


class VerificationDocumentSerializer(serializers.ModelSerializer):
    document_type_display = serializers.CharField(
        source='get_document_type_display', read_only=True
    )
    status_display = serializers.CharField(
        source='get_status_display', read_only=True
    )
    display_name = serializers.CharField(read_only=True)
    is_required_type = serializers.BooleanField(read_only=True)
    can_reupload = serializers.BooleanField(read_only=True)
    front_file_url = serializers.SerializerMethodField()
    back_file_url = serializers.SerializerMethodField()

    class Meta:
        model = VerificationDocument
        fields = [
            'id', 'document_type', 'document_type_display',
            'document_name', 'display_name', 'front_file', 'front_file_url',
            'back_file', 'back_file_url', 'has_back_side', 'status',
            'status_display', 'rejection_reason', 'is_current',
            'is_required_type', 'can_reupload', 'submitted_at',
            'updated_at',
        ]
        read_only_fields = [
            'id', 'status', 'rejection_reason', 'is_current',
            'submitted_at', 'updated_at',
        ]

    def get_front_file_url(self, obj):
        try:
            return obj.front_file.url if obj.front_file else None
        except Exception:
            return None

    def get_back_file_url(self, obj):
        try:
            return obj.back_file.url if obj.back_file else None
        except Exception:
            return None


class CommunicationSerializer(serializers.ModelSerializer):
    lead_name = serializers.CharField(
        source='lead.name', read_only=True, default=None
    )

    class Meta:
        model = Communication
        fields = [
            'id', 'communication_type', 'recipient', 'subject', 'message',
            'status', 'lead', 'lead_name', 'booking', 'template_used',
            'notes', 'sent_at',
        ]
        read_only_fields = ['id', 'status', 'sent_at']


class MessageTemplateSerializer(serializers.ModelSerializer):
    template_type_display = serializers.CharField(
        source='get_template_type_display', read_only=True
    )
    purpose_display = serializers.CharField(
        source='get_purpose_display', read_only=True
    )

    class Meta:
        model = MessageTemplate
        fields = [
            'id', 'template_type', 'template_type_display', 'purpose',
            'purpose_display', 'name', 'subject', 'content', 'variables',
            'is_active', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class AgentInquirySerializer(serializers.ModelSerializer):
    """Property inquiries received by the agent (dashboard inquiries tab)."""
    property_title = serializers.CharField(
        source='related_property.title', read_only=True, default=None
    )
    property_id = serializers.IntegerField(
        source='related_property.id', read_only=True, default=None
    )

    class Meta:
        model = PropertyInquiry
        fields = [
            'id', 'enquiry_id', 'name', 'email', 'phone_number',
            'message', 'status', 'property_id', 'property_title',
            'created_at',
        ]
