"""
Serializers for the public (unauthenticated) REST API.

Mirrors the data the public website exposes on its listing/detail pages.
"""
from rest_framework import serializers
from django.db.models import ObjectDoesNotExist

from .models import (
    Property, PropertyImage, PropertyVideo, PropertyInquiry, ContactInquiry,
)
from Apps.Agent.models import AgentProfile
from Apps.Administration.auth_utils import get_user_role


# ---------------------------------------------------------------------------
# Agent (embedded inside property payloads)
# ---------------------------------------------------------------------------

class AgentSubscriptionMiniSerializer(serializers.Serializer):
    status = serializers.CharField()
    plan_name = serializers.CharField(source='plan.name', default=None, allow_null=True)
    badge_image = serializers.SerializerMethodField()

    def get_badge_image(self, obj):
        try:
            badge = obj.plan.badge_image
            return badge.url if badge else None
        except Exception:
            return None


class PublicAgentMiniSerializer(serializers.ModelSerializer):
    """Compact agent object embedded in property responses."""
    agent_id = serializers.IntegerField(source='id')
    name = serializers.SerializerMethodField()
    username = serializers.CharField(source='user.username')
    email = serializers.EmailField(source='user.email')
    profile_image = serializers.SerializerMethodField()
    subscription = serializers.SerializerMethodField()
    url = serializers.SerializerMethodField()

    class Meta:
        model = AgentProfile
        fields = [
            'agent_id', 'name', 'username', 'email',
            'phone', 'company_name', 'profile_image',
            'is_verified', 'verification_status',
            'territory', 'city', 'state', 'experience_years',
            'subscription', 'url',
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
        except ObjectDoesNotExist:
            return None
        return AgentSubscriptionMiniSerializer(sub).data

    def get_url(self, obj):
        return f"/api/v1/agents/{obj.id}/"


# ---------------------------------------------------------------------------
# Property media
# ---------------------------------------------------------------------------

class PropertyImageSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PropertyImage
        fields = ['id', 'url', 'image', 'category']

    def get_url(self, obj):
        return obj.image.url if obj.image else None


class PropertyVideoSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PropertyVideo
        fields = ['id', 'url', 'video', 'uploaded_at']

    def get_url(self, obj):
        return obj.video.url if obj.video else None


# ---------------------------------------------------------------------------
# Property list / detail
# ---------------------------------------------------------------------------

class PublicPropertyListSerializer(serializers.ModelSerializer):
    """Full public listing payload (same scalar data for list & detail)."""

    property_type_display = serializers.CharField(source='get_property_type_display', read_only=True)
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    area_unit_display = serializers.CharField(source='get_area_unit_display', read_only=True)
    featured_image = serializers.SerializerMethodField()
    images = PropertyImageSerializer(many=True, read_only=True)
    videos = PropertyVideoSerializer(many=True, read_only=True)
    agent = serializers.SerializerMethodField()
    url = serializers.SerializerMethodField()
    website_url = serializers.SerializerMethodField()
    investment_details = serializers.SerializerMethodField()
    amenities = serializers.SlugRelatedField(many=True, read_only=True, slug_field='name')
    amenity_details = serializers.SerializerMethodField()
    suitable_for_display = serializers.SerializerMethodField()

    class Meta:
        model = Property
        exclude = [
            # Internal / sensitive fields never exposed publicly
            'owner_name', 'owner_mobile', 'owner_email',
            'registry_copy', 'sale_deed', 'mutation', 'building_approval',
            'completion_certificate', 'noc', 'layout_plan',
            'assigned_agent', 'seller', 'last_updated_by', 'created_by',
            'source_tracking', 'property_owner',
            'property_views_count', 'inquiry_count', 'lead_count',
            'allowed_roles', 'is_admin_list', 'requires_authentication',
            'show_to_public', 'is_active',
            # Investor-only fields — exposed via gated `investment_details`
            'expected_roi', 'minimum_investment',
        ]

    def get_featured_image(self, obj):
        if obj.featured_image:
            return obj.featured_image.url
        images = list(obj.images.all())
        primary = next((i for i in images if i.category == 'General'), None) \
            or (images[0] if images else None)
        return primary.image.url if primary and primary.image else None

    def get_agent(self, obj):
        agent_user = obj.assigned_agent or obj.seller
        if not agent_user:
            return None
        profile = AgentProfile.objects.filter(user=agent_user).first()
        if not profile:
            return None
        return PublicAgentMiniSerializer(profile, context=self.context).data

    def get_url(self, obj):
        return f"/api/v1/properties/{obj.slug}/"

    def get_website_url(self, obj):
        return obj.get_absolute_url()

    def get_investment_details(self, obj):
        """ROI fields only for authenticated investor-role users,
        mirroring the website's business rule."""
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            if get_user_role(request.user) == 'investor' and obj.investment_opportunity:
                return {
                    'expected_roi': obj.expected_roi,
                    'minimum_investment': obj.minimum_investment,
                }
        return None

    def get_amenity_details(self, obj):
        return [
            {'name': a.name, 'label': a.get_name_display(), 'icon': a.icon}
            for a in obj.amenities.all()
        ]

    def get_suitable_for_display(self, obj):
        return obj.get_suitable_for_display()


class PublicPropertyDetailSerializer(PublicPropertyListSerializer):
    """Detail payload = list payload + similar properties."""
    similar_properties = serializers.SerializerMethodField()

    def get_similar_properties(self, obj):
        similar = (
            Property.objects
            .filter(
                is_active=True, status='approved', show_to_public=True,
                is_admin_list=False, category=obj.category,
            )
            .exclude(pk=obj.pk)
            .prefetch_related('images', 'videos', 'amenities')[:6]
        )
        return PublicPropertyListSerializer(
            similar, many=True, context=self.context
        ).data


# ---------------------------------------------------------------------------
# Inquiries / contact
# ---------------------------------------------------------------------------

class PropertyInquiryCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = PropertyInquiry
        fields = ['name', 'email', 'phone_number', 'message']
        extra_kwargs = {
            'name': {'required': False, 'allow_blank': True},
            'email': {'required': False, 'allow_blank': True},
        }

    def validate_phone_number(self, value):
        phone = (value or '').strip()
        if not phone.isdigit() or len(phone) != 10:
            raise serializers.ValidationError(
                "Phone number must be exactly 10 digits."
            )
        return phone


class ContactInquirySerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactInquiry
        fields = ['full_name', 'phone', 'email', 'budget', 'message']

    def validate_phone(self, value):
        phone = (value or '').strip()
        if phone and (not phone.isdigit() or len(phone) != 10):
            raise serializers.ValidationError(
                "Phone number must be exactly 10 digits."
            )
        return phone
