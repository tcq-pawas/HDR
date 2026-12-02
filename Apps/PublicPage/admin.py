from django.contrib import admin
from import_export.admin import ImportExportModelAdmin
from .models import Property, PropertyImage, PropertyInquiry, PropertyVideo
from .models import ContactInquiry, Inquiry
from .models import WebsiteEnquiry, LocationData
from .resources import LocationDataResource


class PropertyImageInline(admin.TabularInline):
    model = PropertyImage
    extra = 1


@admin.register(PropertyImage)
class PropertyImageAdmin(admin.ModelAdmin):
    list_display = ('property', 'category', 'image')
    list_filter = ('category',)
    search_fields = ('property__title',)
    autocomplete_fields = ('property',)


@admin.register(PropertyVideo)
class PropertyVideoAdmin(admin.ModelAdmin):
    list_display = ('property', 'video', 'uploaded_at')
    search_fields = ('property__title',)
    readonly_fields = ('uploaded_at',)
    date_hierarchy = 'uploaded_at'
    autocomplete_fields = ('property',)


@admin.register(ContactInquiry)
class ContactInquiryAdmin(admin.ModelAdmin):
    list_display = ('enquiry_id', 'full_name', 'phone', 'email', 'status', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('full_name', 'phone', 'email', 'enquiry_id')
    readonly_fields = ('enquiry_id', 'created_at')
    date_hierarchy = 'created_at'


@admin.register(Inquiry)
class PublicInquiryAdmin(admin.ModelAdmin):
    list_display = ('enquiry_id', 'full_name', 'email', 'phone_number', 'status', 'source', 'created_at')
    list_filter = ('status', 'source', 'created_at')
    search_fields = ('enquiry_id', 'full_name', 'email', 'phone_number', 'message', 'admin_notes')
    readonly_fields = ('enquiry_id', 'created_at', 'updated_at')
    date_hierarchy = 'created_at'

@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    # list_display = ('title', 'price', 'location', 'property_type', 'is_featured', 'status', 'seller')
    list_display = ('title', 'location', 'category', 'price', 'project_size_acre', 'is_featured', 'status', 'is_admin_list')
    list_filter = ('status', 'property_type', 'is_featured', 'is_admin_list', 'created_at')
    search_fields = ('title', 'location', 'seller__username')
    inlines = [PropertyImageInline]
    prepopulated_fields = {'slug': ('title',)}
    actions = ['approve_properties', 'reject_properties']

    def save_model(self, request, obj, form, change):
        if not change:  # New property being created
            if not obj.seller:
                obj.seller = request.user
            from Apps.Administration.auth_utils import get_user_role
            user_role = get_user_role(request.user)
            if user_role == 'admin' or request.user.is_superuser or request.user.is_staff:
                obj.is_admin_list = True
        super().save_model(request, obj, form, change)

    @admin.action(description="Approve selected properties")
    def approve_properties(self, request, queryset):
        queryset.update(status='approved')

    @admin.action(description="Reject selected properties")
    def reject_properties(self, request, queryset):
        queryset.update(status='rejected')

@admin.register(PropertyInquiry)
class PropertyInquiryAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'related_property', 'created_at')
    search_fields = ('name', 'email', 'message')


@admin.register(WebsiteEnquiry)
class WebsiteEnquiryAdmin(admin.ModelAdmin):
    list_display = ('enquiry_id', 'full_name', 'email', 'status', 'created_at')
    search_fields = ('full_name', 'email', 'enquiry_id')


@admin.register(LocationData)
class LocationDataAdmin(ImportExportModelAdmin):
    resource_classes = [LocationDataResource]
    list_display = ('geo_name_id', 'city', 'state', 'country', 'sort_order', 'display_name')
    list_filter = ('state', 'country')
    search_fields = ('city', 'state', 'display_name')
    ordering = ('sort_order', 'city')