"""
Serializers for the Customer dashboard REST API (/api/v1/customer/).
"""
from rest_framework import serializers

from Apps.PublicPage.models import Property, PropertyInquiry
from .models import CustomerProfile, Inquiry, SavedProperty, CustomerFeedback
from .serializers import (
    CustomerProfileSerializer, InquirySerializer, SavedPropertySerializer,
    CustomerFeedbackSerializer, CreateInquirySerializer,
    CreateSavedPropertySerializer, CreateCustomerFeedbackSerializer,
)

__all__ = [
    'CustomerProfileSerializer', 'InquirySerializer',
    'SavedPropertySerializer', 'CustomerFeedbackSerializer',
    'CreateInquirySerializer', 'CreateSavedPropertySerializer',
    'CreateCustomerFeedbackSerializer',
    'PropertyInquirySerializer', 'CreatePropertyInquirySerializer',
    'CustomerPropertyMiniSerializer',
]


class CustomerPropertyMiniSerializer(serializers.ModelSerializer):
    """Compact property card for customer dashboard responses."""
    featured_image = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = [
            'id', 'title', 'slug', 'property_type', 'category', 'status',
            'price', 'total_area', 'area_sqft', 'area_unit',
            'city', 'district', 'state', 'location', 'is_featured',
            'featured_image', 'created_at',
        ]

    def get_featured_image(self, obj):
        image = obj.images.first()
        if image:
            return image.url
        if obj.featured_image:
            return obj.featured_image.url
        return None


class SavedPropertyDetailSerializer(SavedPropertySerializer):
    """Saved property with the full mini property payload."""
    property = CustomerPropertyMiniSerializer(read_only=True)

    class Meta(SavedPropertySerializer.Meta):
        fields = SavedPropertySerializer.Meta.fields


class PropertyInquirySerializer(serializers.ModelSerializer):
    """Property enquiry submitted by the customer (read side)."""
    property_title = serializers.CharField(
        source='related_property.title', read_only=True, default=None
    )
    property_id = serializers.IntegerField(
        source='related_property.id', read_only=True, default=None
    )
    status_display = serializers.CharField(
        source='get_status_display', read_only=True
    )

    class Meta:
        model = PropertyInquiry
        fields = [
            'id', 'enquiry_id', 'name', 'email', 'phone_number',
            'message', 'status', 'status_display', 'property_id',
            'property_title', 'created_at',
        ]
        read_only_fields = fields


class CreatePropertyInquirySerializer(serializers.ModelSerializer):
    """Customer-submitted property enquiry (authenticated)."""
    property_id = serializers.IntegerField(
        source='related_property', write_only=True
    )

    class Meta:
        model = PropertyInquiry
        fields = ['property_id', 'name', 'email', 'phone_number', 'message']
        extra_kwargs = {
            'name': {'required': False, 'allow_blank': True},
            'email': {'required': False, 'allow_blank': True},
            'message': {'required': False, 'allow_blank': True},
        }

    def validate_property_id(self, value):
        try:
            return Property.objects.get(pk=value)
        except Property.DoesNotExist:
            raise serializers.ValidationError('Property not found.')

    def validate_phone_number(self, value):
        phone = (value or '').strip()
        if not phone.isdigit() or len(phone) != 10:
            raise serializers.ValidationError(
                'Enter a valid 10-digit phone number.'
            )
        return phone
