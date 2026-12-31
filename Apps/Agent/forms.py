from django import forms
from django.contrib.auth.models import User
from django.utils import timezone
from Apps.PublicPage.models import Property, LocationData
from .models import (
    AgentProfile, Lead, LeadFollowUp, SiteVisit, Booking,
    Installment, Commission, Document, VerificationDocument,
    Communication, MessageTemplate
)
from .validators import validate_image_file, validate_document_file, validate_video_file


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True

class MultipleFileField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}))
        super().__init__(*args, **kwargs)

    def to_python(self, data):
        if isinstance(data, list) and data:
            data = data[0]
        return super().to_python(data)


class PropertyForm(forms.ModelForm):
    """Form for creating and editing properties"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Base important fields required
        self.fields['title'].required = True
        self.fields['property_type'].required = True
        self.fields['category'].required = True
        self.fields['price'].required = True
        self.fields['location'].required = True
        self.fields['state'].required = True
        self.fields['city'].required = True
        self.fields['district'].required = True
        self.fields['pincode'].required = True
        self.fields['full_address'].required = True
        
        # Image required if not already uploaded
        if not (self.instance and self.instance.pk and self.instance.featured_image):
            self.fields['featured_image'].required = True
        else:
            self.fields['featured_image'].required = False

        # Make fields conditionally required based on property type
        if self.instance and self.instance.pk:
            # Editing existing property
            category = self.instance.category
            if category == 'Plots':
                # Land/Plot: make land fields required, house fields optional
                self.fields['plot_number'].required = False
                self.fields['total_area'].required = False
                self.fields['area_unit'].required = False
                self.fields['facing_direction'].required = False
                self.fields['land_category'].required = False
                # House fields remain optional
                self.fields['bedrooms'].required = False
                self.fields['bathrooms'].required = False
            else:
                # House/Villa: make house fields required, land fields optional
                self.fields['bedrooms'].required = False
                self.fields['bathrooms'].required = False
                self.fields['furnishing_status'].required = False
                self.fields['possession_status'].required = False
                # Land fields remain optional
                self.fields['plot_number'].required = False
                self.fields['total_area'].required = False
                self.fields['area_unit'].required = False
        else:
            # New property - all fields optional initially
            self.fields['plot_number'].required = False
            self.fields['total_area'].required = False
            self.fields['area_unit'].required = False
            self.fields['bedrooms'].required = False
        # Populate state choices dynamically
        state_choices = [('', 'Select State')]
        try:
            states = LocationData.objects.values_list('state', flat=True).distinct().order_by('state')
            state_list = [s for s in states if s]
            if self.instance and self.instance.pk and self.instance.state and self.instance.state not in state_list:
                state_list.append(self.instance.state)
            state_choices += [(s, s) for s in state_list]
        except Exception:
            pass
        self.fields['state'] = forms.CharField(
            required=True,
            widget=forms.Select(choices=state_choices, attrs={'class': 'form-select', 'id': 'state_select'})
        )
        if hasattr(self, 'instance') and self.instance and self.instance.pk and self.instance.state:
            self.fields['state'].initial = self.instance.state
        
        # Populate city choices dynamically based on existing instance state, or empty
        city_choices = [('', 'Select City')]
        try:
            city_list = []
            if self.instance and self.instance.pk and self.instance.state:
                cities = LocationData.objects.filter(state=self.instance.state).values_list('city', flat=True).distinct().order_by('city')
                city_list = [c for c in cities if c]
            elif self.data and self.data.get('state'):
                cities = LocationData.objects.filter(state=self.data.get('state')).values_list('city', flat=True).distinct().order_by('city')
                city_list = [c for c in cities if c]
            
            if self.instance and self.instance.pk and self.instance.city and self.instance.city not in city_list:
                city_list.append(self.instance.city)
                
            city_choices += [(c, c) for c in city_list]
        except Exception:
            pass
        self.fields['city'] = forms.CharField(
            required=True,
            widget=forms.Select(choices=city_choices, attrs={'class': 'form-select', 'id': 'city_select'})
        )
        if self.instance and self.instance.pk and self.instance.city:
            self.fields['city'].initial = self.instance.city

        district_choices = [('', 'Select District')]
        try:
            district_list = []
            if self.instance and self.instance.pk and self.instance.state:
                districts = LocationData.objects.filter(state=self.instance.state).values_list('city', flat=True).distinct().order_by('city')
                district_list = [district for district in districts if district]
            elif self.data and self.data.get('state'):
                districts = LocationData.objects.filter(state=self.data.get('state')).values_list('city', flat=True).distinct().order_by('city')
                district_list = [district for district in districts if district]

            if self.instance and self.instance.pk and self.instance.district and self.instance.district not in district_list:
                district_list.append(self.instance.district)

            district_choices += [(district, district) for district in district_list]
        except Exception:
            pass

        self.fields['district'] = forms.CharField(
            required=True,
            widget=forms.Select(choices=district_choices, attrs={'class': 'form-select', 'id': 'district_select'})
        )
        if self.instance and self.instance.pk and self.instance.district:
            self.fields['district'].initial = self.instance.district
    
    class Meta:
        model = Property
        fields = [
            # Basic Information
            'title', 'property_type', 'category', 'price', 'location',
            'public_description', 'description',
            # Land-Specific Fields
            'plot_number', 'khasra_number', 'khata_number', 'registry_number',
            'total_area', 'area_unit', 'front_width', 'plot_depth', 'road_width',
            'facing_direction', 'corner_plot', 'land_category',
            'electricity_availability', 'water_availability', 'sewer_availability',
            'boundary_wall', 'irrigation_facility', 'nearby_facilities',
            'google_map_location', 'latitude', 'longitude',
            # House/Villa-Specific Fields
            'bedrooms', 'bathrooms', 'balconies', 'number_of_floors', 'property_age',
            'plot_area', 'built_up_area', 'carpet_area', 'furnishing_status',
            'parking_availability', 'garden', 'terrace', 'modular_kitchen',
            'store_room', 'power_backup', 'cctv', 'security', 'club_house_access',
            'swimming_pool', 'gym', 'smart_home_features', 'possession_status',
            # Pricing Management
            'price_per_sqft', 'booking_amount', 'negotiable', 'maintenance_charges',
            'down_payment', 'emi_availability',
            # Media Management
            'featured_image', 'property_video', 'drone_video', 'virtual_tour_360', 'floor_plan',
            # Document Management
            'registry_copy', 'sale_deed', 'mutation', 'building_approval',
            'completion_certificate', 'noc', 'layout_plan', 'property_brochure',
            # Location Management
            'state', 'city', 'district', 'locality', 'landmark', 'full_address', 'pincode',
            # Investment Details
            'investment_opportunity', 'expected_roi', 'minimum_investment',
            # Analytics & CRM
            'property_owner', 'source_tracking',
            # Visibility
            'is_featured', 'show_to_public', 'requires_authentication', 'allowed_roles',
        ]
        widgets = {
            # Basic Information
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Property Title'}),
            'property_type': forms.Select(attrs={'class': 'form-select', 'id': 'property_type_field'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'price': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Price (₹)', 'step': '0.01'}),
            'location': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Location'}),
            'public_description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Brief public description (max 200 characters)', 'maxlength': '200'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Full description (only for authenticated users)'}),
            # Land-Specific Fields
            'plot_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Plot Number'}),
            'khasra_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Khasra Number'}),
            'khata_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Khata Number'}),
            'registry_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Registry Number'}),
            'total_area': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Total Area', 'step': '0.01'}),
            'area_unit': forms.Select(attrs={'class': 'form-select'}),
            'front_width': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Front Width (in feet)', 'step': '0.01'}),
            'plot_depth': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Plot Depth (in feet)', 'step': '0.01'}),
            'road_width': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Road Width (in feet)', 'step': '0.01'}),
            'facing_direction': forms.Select(attrs={'class': 'form-select'}),
            'corner_plot': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'land_category': forms.Select(attrs={'class': 'form-select'}),
            'electricity_availability': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'water_availability': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'sewer_availability': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'boundary_wall': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'irrigation_facility': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'nearby_facilities': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Nearby Facilities and Distances'}),
            'google_map_location': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'Google Map Location URL'}),
            'latitude': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Latitude', 'step': '0.000001'}),
            'longitude': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Longitude', 'step': '0.000001'}),
            # House/Villa-Specific Fields
            'bedrooms': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Number of Bedrooms'}),
            'bathrooms': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Number of Bathrooms'}),
            'balconies': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Number of Balconies'}),
            'number_of_floors': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Number of Floors'}),
            'property_age': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Property Age (in years)'}),
            'plot_area': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Plot Area (in sq.ft)', 'step': '0.01'}),
            'built_up_area': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Built-up Area (in sq.ft)', 'step': '0.01'}),
            'carpet_area': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Carpet Area (in sq.ft)', 'step': '0.01'}),
            'furnishing_status': forms.Select(attrs={'class': 'form-select'}),
            'parking_availability': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'garden': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'terrace': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'modular_kitchen': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'store_room': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'power_backup': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'cctv': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'security': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'club_house_access': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'swimming_pool': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'gym': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'smart_home_features': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'possession_status': forms.Select(attrs={'class': 'form-select'}),
            # Pricing Management
            'price_per_sqft': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Price Per Sq.ft', 'step': '0.01'}),
            'booking_amount': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Booking Amount', 'step': '0.01'}),
            'negotiable': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'maintenance_charges': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Maintenance Charges (monthly)', 'step': '0.01'}),
            'down_payment': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Down Payment', 'step': '0.01'}),
            'emi_availability': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            # Media Management
            'featured_image': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'property_video': forms.FileInput(attrs={'class': 'form-control', 'accept': 'video/*'}),
            'drone_video': forms.FileInput(attrs={'class': 'form-control', 'accept': 'video/*'}),
            'virtual_tour_360': forms.URLInput(attrs={'class': 'form-control', 'placeholder': '360° Virtual Tour URL'}),
            'floor_plan': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            # Document Management
            'registry_copy': forms.FileInput(attrs={'class': 'form-control'}),
            'sale_deed': forms.FileInput(attrs={'class': 'form-control'}),
            'mutation': forms.FileInput(attrs={'class': 'form-control'}),
            'building_approval': forms.FileInput(attrs={'class': 'form-control'}),
            'completion_certificate': forms.FileInput(attrs={'class': 'form-control'}),
            'noc': forms.FileInput(attrs={'class': 'form-control'}),
            'layout_plan': forms.FileInput(attrs={'class': 'form-control'}),
            'property_brochure': forms.FileInput(attrs={'class': 'form-control', 'accept': 'application/pdf'}),
            # Location Management
            'state': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'State'}),
            'city': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'City'}),
            'locality': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Locality'}),
            'landmark': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Landmark'}),
            'full_address': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Full Address'}),
            'pincode': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '6-digit Pincode',
                'maxlength': '6',
                'minlength': '6',
                'pattern': '[0-9]{6}',
                'inputmode': 'numeric',
                'oninput': "this.value = this.value.replace(/[^0-9]/g, '').slice(0, 6);",
            }),
            # Investment Details
            'investment_opportunity': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'expected_roi': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Expected ROI %', 'step': '0.01'}),
            'minimum_investment': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Minimum Investment (₹)', 'step': '0.01'}),
            # Analytics & CRM
            'property_owner': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Property Owner Name'}),
            'source_tracking': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Source Tracking'}),
            # Visibility
            'is_featured': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'show_to_public': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'requires_authentication': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'allowed_roles': forms.Select(attrs={'class': 'form-select'}),
        }

    def clean_featured_image(self):
        f = self.cleaned_data.get('featured_image')
        if f:
            validate_image_file(f)
        return f

    def clean_floor_plan(self):
        f = self.cleaned_data.get('floor_plan')
        if f:
            validate_image_file(f)
        return f

    def clean_property_video(self):
        f = self.cleaned_data.get('property_video')
        if f:
            validate_video_file(f)
        return f

    def clean_drone_video(self):
        f = self.cleaned_data.get('drone_video')
        if f:
            validate_video_file(f)
        return f

    def clean_registry_copy(self):
        f = self.cleaned_data.get('registry_copy')
        if f:
            validate_document_file(f)
        return f

    def clean_sale_deed(self):
        f = self.cleaned_data.get('sale_deed')
        if f:
            validate_document_file(f)
        return f

    def clean_mutation(self):
        f = self.cleaned_data.get('mutation')
        if f:
            validate_document_file(f)
        return f

    def clean_building_approval(self):
        f = self.cleaned_data.get('building_approval')
        if f:
            validate_document_file(f)
        return f

    def clean_completion_certificate(self):
        f = self.cleaned_data.get('completion_certificate')
        if f:
            validate_document_file(f)
        return f

    def clean_noc(self):
        f = self.cleaned_data.get('noc')
        if f:
            validate_document_file(f)
        return f

    def clean_layout_plan(self):
        f = self.cleaned_data.get('layout_plan')
        if f:
            validate_document_file(f)
        return f

    def clean_property_brochure(self):
        f = self.cleaned_data.get('property_brochure')
        if f:
            validate_document_file(f)
        return f


class AgriculturalLandForm(forms.ModelForm):
    """Form specifically for Agricultural Land properties"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Set required fields for agricultural land
        self.fields['title'].required = True
        self.fields['agri_land_category'].required = True
        self.fields['total_area'].required = True
        self.fields['area_unit'].required = True
        self.fields['state'].required = True
        self.fields['district'].required = True
        self.fields['tehsil'].required = True
        self.fields['village'].required = False  # Will be added to model
        self.fields['pincode'].required = True
        self.fields['price'].required = True
        self.fields['full_address'].required = True
        
        # Image required if not already uploaded
        if not (self.instance and self.instance.pk and self.instance.featured_image):
            self.fields['featured_image'].required = True
        else:
            self.fields['featured_image'].required = False
        
        # Set area unit choices to agricultural land specific choices
        from Apps.PublicPage.models import Property
        self.fields['area_unit'].choices = Property.AGRI_AREA_UNIT_CHOICES
            
        # Populate state choices dynamically
        state_choices = [('', 'Select State')]
        try:
            states = LocationData.objects.values_list('state', flat=True).distinct().order_by('state')
            state_list = [s for s in states if s]
            if self.instance and self.instance.pk and self.instance.state and self.instance.state not in state_list:
                state_list.append(self.instance.state)
            state_choices += [(s, s) for s in state_list]
        except Exception:
            pass
        self.fields['state'] = forms.CharField(
            required=True,
            widget=forms.Select(choices=state_choices, attrs={'class': 'form-select', 'id': 'state_select'})
        )
        if hasattr(self, 'instance') and self.instance and self.instance.pk and self.instance.state:
            self.fields['state'].initial = self.instance.state

        # Populate district choices dynamically based on existing instance state, or empty
        district_choices = [('', 'Select District')]
        try:
            district_list = []
            if self.instance and self.instance.pk and self.instance.state:
                districts = LocationData.objects.filter(state=self.instance.state).values_list('city', flat=True).distinct().order_by('city')
                district_list = [d for d in districts if d]
            elif self.data and self.data.get('state'):
                districts = LocationData.objects.filter(state=self.data.get('state')).values_list('city', flat=True).distinct().order_by('city')
                district_list = [d for d in districts if d]
            
            if self.instance and self.instance.pk and self.instance.district and self.instance.district not in district_list:
                district_list.append(self.instance.district)
                
            district_choices += [(d, d) for d in district_list]
        except Exception:
            pass
            
        self.fields['district'] = forms.CharField(
            required=True,
            widget=forms.Select(choices=district_choices, attrs={'class': 'form-select', 'id': 'district_select'})
        )
        if self.instance and self.instance.pk and self.instance.district:
            self.fields['district'].initial = self.instance.district

    def clean_owner_mobile(self):
        owner_mobile = (self.cleaned_data.get('owner_mobile') or '').strip()
        if owner_mobile:
            if not owner_mobile.isdigit():
                raise forms.ValidationError('Owner mobile must contain digits only.')
            if len(owner_mobile) != 10:
                raise forms.ValidationError('Owner mobile must be exactly 10 digits.')
        return owner_mobile
    
    class Meta:
        model = Property
        fields = [
            # Basic Information
            'title', 'public_description', 'description',
            # Land Information
            'land_code', 'agri_land_category', 'land_status',
            # Area Information
            'total_area', 'area_unit',
            # Land Ownership Information
            'owner_name', 'owner_mobile', 'owner_email', 'ownership_type',
            # Revenue & Legal Information
            'khasra_number', 'khata_number', 'plot_number', 'registry_number',
            'revenue_village', 'tehsil', 'district', 'state', 'legal_status',
            # Land Characteristics
            'soil_type', 'land_shape', 'land_level', 'boundary_available', 'fencing_available',
            # Agricultural Features
            'irrigation_facility', 'borewell_available', 'canal_water', 'tube_well',
            'rainwater_harvesting', 'crop_suitability', 'current_usage',
            # Accessibility
            'road_connectivity', 'road_width', 'highway_distance',
            'nearest_village_distance', 'market_distance',
            'railway_station_distance', 'airport_distance',
            # Utilities
            'electricity_availability', 'water_availability',
            'solar_facility', 'farm_house_available', 'storage_facility',
            # Location
            'state', 'district', 'city', 'locality', 'tehsil', 'village', 'pincode', 'full_address',
            'google_map_location', 'latitude', 'longitude',
            # Investment Information
            'price', 'price_per_acre', 'price_per_sqft', 'booking_amount', 'total_land_price', 'negotiable',
            'expected_roi', 'appreciation_potential', 'investment_type',
            # Media
            'featured_image', 'property_video', 'drone_video', 'virtual_tour_360',
            # Documents
            'registry_copy', 'sale_deed', 'building_approval', 'noc', 'layout_plan', 'property_brochure',
            # SEO & Marketing
            'seo_title', 'seo_description', 'keywords', 'property_highlights',
            # Visibility
            'is_featured', 'show_to_public', 'requires_authentication', 'allowed_roles',
        ]
        widgets = {
            # Basic Information
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Land Title'}),
            'property_type': forms.Select(attrs={'class': 'form-select'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'public_description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Brief public description (max 200 characters)', 'maxlength': '200'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Full description'}),
            # Land Information
            'land_code': forms.TextInput(attrs={'class': 'form-control', 'readonly': 'readonly', 'placeholder': 'Auto-generated'}),
            'agri_land_category': forms.Select(attrs={'class': 'form-select'}),
            'land_status': forms.Select(attrs={'class': 'form-select'}),
            # Area Information
            'total_area': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Total Area', 'step': '0.01', 'id': 'total_area_input'}),
            'area_unit': forms.Select(attrs={'class': 'form-select', 'id': 'area_unit_select'}),
            # Land Ownership Information
            'owner_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Owner Name'}),
            'owner_mobile': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '10-digit Owner Mobile',
                'maxlength': '10',
                'minlength': '10',
                'pattern': '[0-9]{10}',
                'inputmode': 'numeric',
                'oninput': "this.value = this.value.replace(/[^0-9]/g, '').slice(0, 10);",
            }),
            'owner_email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Owner Email'}),
            'ownership_type': forms.Select(attrs={'class': 'form-select'}),
            # Revenue & Legal Information
            'khasra_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Khasra Number'}),
            'khata_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Khata Number'}),
            'plot_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Plot Number'}),
            'registry_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Registry Number'}),
            'revenue_village': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Revenue Village'}),
            'tehsil': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Tehsil'}),
            'district': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'District'}),
            'state': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'State'}),
            'legal_status': forms.Select(attrs={'class': 'form-select'}),
            # Land Characteristics
            'soil_type': forms.Select(attrs={'class': 'form-select'}),
            'land_shape': forms.Select(attrs={'class': 'form-select'}),
            'land_level': forms.Select(attrs={'class': 'form-select'}),
            'boundary_available': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'fencing_available': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            # Agricultural Features
            'irrigation_facility': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'borewell_available': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'canal_water': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'tube_well': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'rainwater_harvesting': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'crop_suitability': forms.Select(attrs={'class': 'form-select'}),
            'current_usage': forms.Select(attrs={'class': 'form-select'}),
            # Accessibility
            'road_connectivity': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Road Connectivity'}),
            'road_width': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Road Width (ft)', 'step': '0.01'}),
            'highway_distance': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Highway Distance (km)', 'step': '0.01'}),
            'nearest_village_distance': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Nearest Village Distance (km)', 'step': '0.01'}),
            'market_distance': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Market Distance (km)', 'step': '0.01'}),
            'railway_station_distance': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Railway Station Distance (km)', 'step': '0.01'}),
            'airport_distance': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Airport Distance (km)', 'step': '0.01'}),
            # Utilities
            'electricity_availability': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'water_availability': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'solar_facility': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'farm_house_available': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'storage_facility': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            # Location
            'state': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'State'}),
            'district': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'District'}),
            'tehsil': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Tehsil'}),
            'village': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Village'}),
            'pincode': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '6-digit Pincode',
                'maxlength': '6',
                'minlength': '6',
                'pattern': '[0-9]{6}',
                'inputmode': 'numeric',
                'oninput': "this.value = this.value.replace(/[^0-9]/g, '').slice(0, 6);",
            }),
            'full_address': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Full Address'}),
            'city': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'City'}),
            'locality': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Locality'}),
            'google_map_location': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'Google Map Location URL'}),
            'latitude': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Latitude', 'step': '0.000001'}),
            'longitude': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Longitude', 'step': '0.000001'}),
            # Investment Information
            'price': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Total Price (₹)', 'step': '0.01', 'id': 'total_price_input'}),
            'price_per_acre': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Price Per Acre (₹)', 'step': '0.01', 'readonly': 'readonly'}),
            'price_per_sqft': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Price Per Sq.ft (₹)', 'step': '0.01'}),
            'booking_amount': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Booking Amount (₹)', 'step': '0.01'}),
            'total_land_price': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Total Land Price (₹)', 'step': '0.01'}),
            'negotiable': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'expected_roi': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Expected ROI %', 'step': '0.01'}),
            'appreciation_potential': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Appreciation Potential'}),
            'investment_type': forms.Select(attrs={'class': 'form-select'}),
            # Media
            'featured_image': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'property_video': forms.FileInput(attrs={'class': 'form-control', 'accept': 'video/*'}),
            'drone_video': forms.FileInput(attrs={'class': 'form-control', 'accept': 'video/*'}),
            'virtual_tour_360': forms.URLInput(attrs={'class': 'form-control', 'placeholder': '360° Virtual Tour URL'}),
            # Documents
            'registry_copy': forms.FileInput(attrs={'class': 'form-control', 'accept': 'application/pdf'}),
            'sale_deed': forms.FileInput(attrs={'class': 'form-control', 'accept': 'application/pdf'}),
            'building_approval': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,.jpg,.jpeg,.png'}),
            'noc': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,.jpg,.jpeg,.png'}),
            'layout_plan': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*,application/pdf'}),
            'property_brochure': forms.FileInput(attrs={'class': 'form-control', 'accept': 'application/pdf'}),
            # SEO & Marketing
            'seo_title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'SEO Title'}),
            'seo_description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'SEO Description'}),
            'keywords': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Keywords (comma-separated)'}),
            'property_highlights': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Property Highlights'}),
            # Visibility
            'is_featured': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'show_to_public': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'requires_authentication': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'allowed_roles': forms.Select(attrs={'class': 'form-select'}),
        }

    def save(self, commit=True):
        instance = super().save(commit=False)
        # Auto-generate land code if not provided
        if not instance.land_code:
            from datetime import datetime
            import random
            prefix = 'AGRI'
            timestamp = datetime.now().strftime('%Y%m%d')
            random_num = random.randint(1000, 9999)
            instance.land_code = f'{prefix}-{timestamp}-{random_num}'
        
        # Set property type and category for agricultural land
        instance.property_type = 'sale'
        instance.category = 'Plots'

        # Build location string from entered address fields
        location_parts = [
            instance.locality or getattr(instance, 'village', ''),
            instance.city or getattr(instance, 'district', ''),
            instance.state,
        ]
        built_location = ', '.join(part.strip() for part in location_parts if part and part.strip())
        if built_location:
            instance.location = built_location
        elif getattr(instance, 'full_address', ''):
            instance.location = instance.full_address.strip()
        
        if commit:
            instance.save()
        return instance

    def clean_featured_image(self):
        f = self.cleaned_data.get('featured_image')
        if f:
            validate_image_file(f)
        return f

    def clean_property_video(self):
        f = self.cleaned_data.get('property_video')
        if f:
            validate_video_file(f)
        return f

    def clean_drone_video(self):
        f = self.cleaned_data.get('drone_video')
        if f:
            validate_video_file(f)
        return f

    def clean_registry_copy(self):
        f = self.cleaned_data.get('registry_copy')
        if f:
            validate_document_file(f)
        return f

    def clean_sale_deed(self):
        f = self.cleaned_data.get('sale_deed')
        if f:
            validate_document_file(f)
        return f

    def clean_building_approval(self):
        f = self.cleaned_data.get('building_approval')
        if f:
            validate_document_file(f)
        return f

    def clean_noc(self):
        f = self.cleaned_data.get('noc')
        if f:
            validate_document_file(f)
        return f

    def clean_layout_plan(self):
        f = self.cleaned_data.get('layout_plan')
        if f:
            validate_document_file(f)
        return f

    def clean_property_brochure(self):
        f = self.cleaned_data.get('property_brochure')
        if f:
            validate_document_file(f)
        return f


def _coerce_yes_no(value):
    if isinstance(value, bool):
        return value
    return str(value).lower() in ('true', '1', 'yes', 'on')


class PlotsSmallLandForm(forms.ModelForm):
    """Simplified form for Plots & Small Land listings."""

    negotiable = forms.TypedChoiceField(
        choices=[(True, 'Yes'), (False, 'No')],
        coerce=_coerce_yes_no,
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='Price Negotiable',
    )
    concession_available = forms.TypedChoiceField(
        choices=[(True, 'Yes'), (False, 'No')],
        coerce=_coerce_yes_no,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'concession_available'}),
        label='Discount / Concession Available',
    )
    suitable_for = forms.MultipleChoiceField(
        choices=Property.SUITABLE_FOR_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple(),
        label='Suitable For',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['title'].required = True
        self.fields['state'].required = True
        self.fields['city'].required = True
        self.fields['locality'].required = True
        self.fields['full_address'].required = True
        self.fields['total_area'].required = True
        self.fields['area_unit'].required = True
        self.fields['price'].required = True
        self.fields['negotiable'].required = True
        self.fields['concession_available'].required = True
        self.fields['facing_direction'].required = True
        self.fields['plot_length'].required = True
        self.fields['plot_breadth'].required = True
        self.fields['plot_dimension_unit'].required = True
        self.fields['description'].required = True
        self.fields['discount_type'].required = False
        self.fields['discount_value'].required = False

        # All land-specific / amenity fields are optional
        for optional_field in (
            'land_shape', 'land_level', 'road_width', 'road_sides',
            'soil_type', 'fertility_status', 'road_access', 'road_connectivity',
            'water_source', 'ownership_type', 'legal_status', 'possession_status',
            'plot_number', 'khasra_number', 'khata_number', 'registry_number',
            'corner_plot', 'land_category', 'electricity_availability',
            'water_availability', 'boundary_available', 'fencing_available',
            'irrigation_facility', 'nearby_facilities', 'other_amenities',
            'amenities', 'suitable_for',
        ):
            if optional_field in self.fields:
                self.fields[optional_field].required = False

        if self.instance and self.instance.pk:
            self.fields['suitable_for'].initial = self.instance.suitable_for or []

        if not (self.instance and self.instance.pk and self.instance.featured_image):
            self.fields['featured_image'].required = True
        else:
            self.fields['featured_image'].required = False

        if self.instance and self.instance.pk:
            self.fields['negotiable'].initial = bool(self.instance.negotiable)
            self.fields['concession_available'].initial = bool(self.instance.concession_available)
        else:
            self.fields['negotiable'].initial = False
            self.fields['concession_available'].initial = False

        state_choices = [('', 'Select State')]
        try:
            states = LocationData.objects.values_list('state', flat=True).distinct().order_by('state')
            state_list = [s for s in states if s]
            if self.instance and self.instance.pk and self.instance.state and self.instance.state not in state_list:
                state_list.append(self.instance.state)
            state_choices += [(s, s) for s in state_list]
        except Exception:
            pass
        self.fields['state'] = forms.CharField(
            required=True,
            widget=forms.Select(choices=state_choices, attrs={'class': 'form-select', 'id': 'state_select'})
        )
        if hasattr(self, 'instance') and self.instance and self.instance.pk and self.instance.state:
            self.fields['state'].initial = self.instance.state

        city_choices = [('', 'Select City')]
        try:
            city_list = []
            if self.instance and self.instance.pk and self.instance.state:
                cities = LocationData.objects.filter(state=self.instance.state).values_list('city', flat=True).distinct().order_by('city')
                city_list = [c for c in cities if c]
            elif self.data and self.data.get('state'):
                cities = LocationData.objects.filter(state=self.data.get('state')).values_list('city', flat=True).distinct().order_by('city')
                city_list = [c for c in cities if c]

            if self.instance and self.instance.pk and self.instance.city and self.instance.city not in city_list:
                city_list.append(self.instance.city)

            city_choices += [(c, c) for c in city_list]
        except Exception:
            pass
        self.fields['city'] = forms.CharField(
            required=True,
            widget=forms.Select(choices=city_choices, attrs={'class': 'form-select', 'id': 'city_select'})
        )
        if self.instance and self.instance.pk and self.instance.city:
            self.fields['city'].initial = self.instance.city

    class Meta:
        model = Property
        fields = [
            'title',
            'state', 'city', 'locality', 'full_address',
            'total_area', 'area_unit',
            'price', 'negotiable',
            'concession_available', 'discount_type', 'discount_value',
            'facing_direction',
            'plot_length', 'plot_breadth', 'plot_dimension_unit',
            # Land details
            'land_shape', 'land_level', 'road_width', 'road_sides',
            'soil_type', 'fertility_status', 'suitable_for',
            'road_access', 'road_connectivity', 'water_source',
            'ownership_type', 'legal_status', 'possession_status',
            'plot_number', 'khasra_number', 'khata_number', 'registry_number',
            'corner_plot', 'land_category',
            'electricity_availability', 'water_availability',
            'boundary_available', 'fencing_available', 'irrigation_facility',
            'nearby_facilities', 'other_amenities', 'amenities',
            'description',
            'featured_image',
            'registry_copy', 'sale_deed', 'mutation', 'building_approval',
            'noc', 'layout_plan', 'property_brochure',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Property Title'}),
            'locality': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Locality'}),
            'full_address': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Full Address'}),
            'total_area': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Plot Size', 'step': '0.01', 'min': '0.01'}),
            'area_unit': forms.Select(attrs={'class': 'form-select'}),
            'price': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Total Selling Price (₹)', 'step': '0.01', 'min': '0.01'}),
            'discount_type': forms.Select(attrs={'class': 'form-select'}),
            'discount_value': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Discount amount or percentage', 'step': '0.01', 'min': '0'}),
            'facing_direction': forms.Select(attrs={'class': 'form-select'}),
            'plot_length': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Plot Length', 'step': '0.01', 'min': '0.01'}),
            'plot_breadth': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Plot Breadth', 'step': '0.01', 'min': '0.01'}),
            'plot_dimension_unit': forms.Select(attrs={'class': 'form-select'}),
            'land_shape': forms.Select(attrs={'class': 'form-select'}),
            'land_level': forms.Select(attrs={'class': 'form-select'}),
            'road_width': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Road Width (ft)', 'step': '0.01', 'min': '0'}),
            'road_sides': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Number of Road Sides', 'min': '0', 'max': '4'}),
            'soil_type': forms.Select(attrs={'class': 'form-select'}),
            'fertility_status': forms.Select(attrs={'class': 'form-select'}),
            'suitable_for': forms.CheckboxSelectMultiple(),
            'road_access': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Main Road, Interior Road'}),
            'road_connectivity': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Connected to Highway / City Centre'}),
            'water_source': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Borewell, Municipal Supply, Well'}),
            'ownership_type': forms.Select(attrs={'class': 'form-select'}),
            'legal_status': forms.Select(attrs={'class': 'form-select'}),
            'possession_status': forms.Select(attrs={'class': 'form-select'}),
            'plot_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Plot Number'}),
            'khasra_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Khasra Number'}),
            'khata_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Khata Number'}),
            'registry_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Registry Number'}),
            'corner_plot': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'land_category': forms.Select(attrs={'class': 'form-select'}),
            'electricity_availability': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'water_availability': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'boundary_available': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'fencing_available': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'irrigation_facility': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'nearby_facilities': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Nearby facilities and distances'}),
            'other_amenities': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Any other amenities not listed above'}),
            'amenities': forms.CheckboxSelectMultiple(),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Property Description'}),
            'featured_image': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'registry_copy': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,.jpg,.jpeg,.png'}),
            'sale_deed': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,.jpg,.jpeg,.png'}),
            'mutation': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,.jpg,.jpeg,.png'}),
            'building_approval': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,.jpg,.jpeg,.png'}),
            'noc': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,.jpg,.jpeg,.png'}),
            'layout_plan': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,.jpg,.jpeg,.png'}),
            'property_brochure': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf'}),
        }

    def clean_total_area(self):
        value = self.cleaned_data.get('total_area')
        if value is None or value <= 0:
            raise forms.ValidationError('Enter a valid plot size greater than 0.')
        return value

    def clean_price(self):
        value = self.cleaned_data.get('price')
        if value is None or value <= 0:
            raise forms.ValidationError('Enter a valid selling price greater than 0.')
        return value

    def clean_plot_length(self):
        value = self.cleaned_data.get('plot_length')
        if value is None or value <= 0:
            raise forms.ValidationError('Enter a valid plot length greater than 0.')
        return value

    def clean_plot_breadth(self):
        value = self.cleaned_data.get('plot_breadth')
        if value is None or value <= 0:
            raise forms.ValidationError('Enter a valid plot breadth greater than 0.')
        return value

    def clean_featured_image(self):
        f = self.cleaned_data.get('featured_image')
        if f:
            validate_image_file(f)
        return f

    def clean_registry_copy(self):
        return self._clean_optional_document('registry_copy')

    def clean_sale_deed(self):
        return self._clean_optional_document('sale_deed')

    def clean_mutation(self):
        return self._clean_optional_document('mutation')

    def clean_building_approval(self):
        return self._clean_optional_document('building_approval')

    def clean_noc(self):
        return self._clean_optional_document('noc')

    def clean_layout_plan(self):
        return self._clean_optional_document('layout_plan')

    def clean_property_brochure(self):
        return self._clean_optional_document('property_brochure')

    def _clean_optional_document(self, field_name):
        document = self.cleaned_data.get(field_name)
        if document:
            validate_document_file(document)
        return document

    def clean(self):
        cleaned = super().clean()
        concession_available = cleaned.get('concession_available')
        discount_type = cleaned.get('discount_type')
        discount_value = cleaned.get('discount_value')

        if concession_available:
            if not discount_type:
                self.add_error('discount_type', 'Select whether the discount is an amount or a percentage.')
            if discount_value is None:
                self.add_error('discount_value', 'Enter the discount amount or percentage.')
            elif discount_value <= 0:
                self.add_error('discount_value', 'Discount must be greater than 0.')
            elif discount_type == 'percentage' and discount_value > 100:
                self.add_error('discount_value', 'Percentage discount cannot exceed 100.')
        else:
            cleaned['discount_type'] = None
            cleaned['discount_value'] = None
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.property_type = 'sale'
        instance.category = 'Plots & Small Land'
        location_parts = [instance.locality, instance.city, instance.state]
        instance.location = ', '.join(part for part in location_parts if part) or (instance.full_address or instance.title)
        description = instance.description or ''
        instance.public_description = description[:200]
        if not instance.concession_available:
            instance.discount_type = None
            instance.discount_value = None
        instance.suitable_for = self.cleaned_data.get('suitable_for') or []
        if commit:
            instance.save()
            self.save_m2m()
        return instance


class AgentProfileForm(forms.ModelForm):
    """Form for updating agent profile"""
    
    first_name = forms.CharField(
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'First Name'
        })
    )
    last_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Last Name'
        })
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Email'
        })
    )
    
    class Meta:
        model = AgentProfile
        fields = ['phone', 'alternate_phone', 'company_name', 'bio', 'profile_image', 'employee_id', 'territory', 'experience_years', 'commission_rate', 'target_sales', 'notification_email', 'notification_sms', 'notification_whatsapp', 'address', 'city', 'state', 'pincode']
        widgets = {
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '10-digit Phone Number',
                'maxlength': '10',
                'minlength': '10',
                'pattern': '[0-9]{10}',
                'inputmode': 'numeric',
                'oninput': "this.value = this.value.replace(/[^0-9]/g, '').slice(0, 10);",
            }),
            'alternate_phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '10-digit Alternate Phone',
                'maxlength': '10',
                'minlength': '10',
                'pattern': '[0-9]{10}',
                'inputmode': 'numeric',
                'oninput': "this.value = this.value.replace(/[^0-9]/g, '').slice(0, 10);",
            }),
            'company_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Company Name'
            }),
            'bio': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Bio'
            }),
            'profile_image': forms.FileInput(attrs={
                'class': 'form-control',
                'accept': 'image/*'
            }),
            'employee_id': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Employee ID'
            }),
            'territory': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Assigned Territory'
            }),
            'experience_years': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'Years of Experience',
                'min': '0',
                'max': '60'
            }),
            'commission_rate': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'Commission Rate %',
                'step': '0.01'
            }),
            'target_sales': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'Monthly Sales Target',
                'step': '0.01'
            }),
            'notification_email': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'notification_sms': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'notification_whatsapp': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'address': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Full Address'
            }),
            'city': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'City'
            }),
            'state': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'State'
            }),
            'pincode': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '6-digit Pincode',
                'maxlength': '6',
                'minlength': '6',
                'pattern': '[0-9]{6}',
                'inputmode': 'numeric',
                'oninput': "this.value = this.value.replace(/[^0-9]/g, '').slice(0, 6);",
            }),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.user = user
        if user:
            self.fields['first_name'].initial = user.first_name
            self.fields['last_name'].initial = user.last_name
            self.fields['email'].initial = user.email

    def save(self, commit=True):
        instance = super().save(commit=False)

        # Update User model fields
        if self.user:
            self.user.first_name = self.cleaned_data.get('first_name')
            self.user.last_name = self.cleaned_data.get('last_name')
            self.user.email = self.cleaned_data.get('email')
            if commit:
                self.user.save()

        if commit:
            instance.save()
        return instance

    def clean_profile_image(self):
        f = self.cleaned_data.get('profile_image')
        if f:
            validate_image_file(f)
        return f


class LeadForm(forms.ModelForm):
    """Form for creating and editing leads"""
    
    class Meta:
        model = Lead
        fields = ['name', 'email', 'phone', 'property', 'status', 'source', 'budget', 'requirements', 'notes', 'priority', 'expected_close_date']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Lead Name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email'}),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '10-digit Phone Number',
                'maxlength': '10',
                'minlength': '10',
                'pattern': '[0-9]{10}',
                'inputmode': 'numeric',
                'oninput': "this.value = this.value.replace(/[^0-9]/g, '').slice(0, 10);",
            }),
            'property': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'source': forms.Select(attrs={'class': 'form-select'}),
            'budget': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Budget', 'step': '0.01'}),
            'requirements': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Requirements'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Notes'}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
            'expected_close_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }


class LeadFollowUpForm(forms.ModelForm):
    """Form for creating lead follow-ups"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        now = timezone.localtime(timezone.now()).replace(second=0, microsecond=0)
        self.fields['scheduled_date'].required = True
        self.fields['scheduled_date'].initial = now
        self.fields['scheduled_date'].widget.attrs.update({
            'min': now.strftime('%Y-%m-%dT%H:%M'),
        })

    def clean_scheduled_date(self):
        scheduled_date = self.cleaned_data.get('scheduled_date')
        if scheduled_date:
            scheduled_date = timezone.make_aware(scheduled_date) if timezone.is_naive(scheduled_date) else scheduled_date
            if scheduled_date < timezone.now():
                raise forms.ValidationError('Scheduled date cannot be in the past.')
        return scheduled_date
    
    class Meta:
        model = LeadFollowUp
        fields = ['follow_up_type', 'notes', 'scheduled_date']
        widgets = {
            'follow_up_type': forms.Select(attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Follow-up notes'}),
            'scheduled_date': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
        }


class SiteVisitForm(forms.ModelForm):
    """Form for scheduling site visits"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.localtime(timezone.now()).date()
        self.fields['scheduled_date'].widget.attrs.update({
            'min': today.strftime('%Y-%m-%d'),
        })

    def clean_scheduled_date(self):
        scheduled_date = self.cleaned_data.get('scheduled_date')
        if scheduled_date:
            if scheduled_date.date() if hasattr(scheduled_date, 'date') else scheduled_date < timezone.now().date():
                raise forms.ValidationError('Scheduled date cannot be in the past.')
        return scheduled_date

    def clean_customer_phone(self):
        phone = (self.cleaned_data.get('customer_phone') or '').strip()
        if not phone:
            raise forms.ValidationError('Customer phone is required.')
        if not phone.isdigit():
            raise forms.ValidationError('Customer phone must contain digits only.')
        if len(phone) != 10:
            raise forms.ValidationError('Customer phone must be exactly 10 digits.')
        return phone
    
    class Meta:
        model = SiteVisit
        fields = ['property', 'lead', 'customer_name', 'customer_phone', 'customer_email', 'scheduled_date', 'status', 'notes']
        widgets = {
            'property': forms.Select(attrs={'class': 'form-select'}),
            'lead': forms.Select(attrs={'class': 'form-select'}),
            'customer_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Customer Name'}),
            'customer_phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '10-digit Customer Phone',
                'maxlength': '10',
                'minlength': '10',
                'pattern': '[0-9]{10}',
                'inputmode': 'numeric',
                'oninput': "this.value = this.value.replace(/[^0-9]/g, '').slice(0, 10);",
            }),
            'customer_email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Customer Email'}),
            'scheduled_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Notes'}),
        }


class BookingForm(forms.ModelForm):
    """Form for creating bookings"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['customer_phone'].required = True

    def clean_customer_phone(self):
        phone = (self.cleaned_data.get('customer_phone') or '').strip()
        if not phone:
            raise forms.ValidationError('Customer phone is required.')
        if not phone.isdigit():
            raise forms.ValidationError('Customer phone must contain digits only.')
        if len(phone) != 10:
            raise forms.ValidationError('Customer phone must be exactly 10 digits.')
        return phone
    
    class Meta:
        model = Booking
        fields = ['property', 'lead', 'customer_name', 'customer_phone', 'customer_email', 'status', 'total_amount', 'token_amount', 'token_paid_date', 'notes']
        widgets = {
            'property': forms.Select(attrs={'class': 'form-select'}),
            'lead': forms.Select(attrs={'class': 'form-select'}),
            'customer_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Customer Name'}),
            'customer_phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '10-digit Customer Phone',
                'maxlength': '10',
                'minlength': '10',
                'pattern': '[0-9]{10}',
                'inputmode': 'numeric',
                'oninput': "this.value = this.value.replace(/[^0-9]/g, '').slice(0, 10);",
            }),
            'customer_email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Customer Email'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'total_amount': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Total Amount', 'step': '0.01'}),
            'token_amount': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Token Amount', 'step': '0.01'}),
            'token_paid_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Notes'}),
        }


class InstallmentForm(forms.ModelForm):
    """Form for creating and editing installments"""

    def clean_installment_number(self):
        installment_number = self.cleaned_data.get('installment_number')
        if installment_number is None or installment_number <= 0:
            raise forms.ValidationError('Installment number must be greater than 0.')
        return installment_number

    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount is None or amount <= 0:
            raise forms.ValidationError('Installment amount must be greater than 0.')
        return amount
    
    class Meta:
        model = Installment
        fields = ['installment_number', 'amount', 'due_date', 'paid_date', 'status', 'payment_method', 'receipt_number', 'notes']
        widgets = {
            'installment_number': forms.NumberInput(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Amount', 'step': '0.01'}),
            'due_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'paid_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'payment_method': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Payment Method'}),
            'receipt_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Receipt Number'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Notes'}),
        }


class CommissionForm(forms.ModelForm):
    """Form for creating commissions"""
    
    class Meta:
        model = Commission
        fields = ['commission_amount', 'commission_rate', 'sale_amount', 'status', 'due_date', 'paid_date', 'payment_method', 'notes']
        widgets = {
            'commission_amount': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Commission Amount', 'step': '0.01'}),
            'commission_rate': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Commission Rate %', 'step': '0.01'}),
            'sale_amount': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Sale Amount', 'step': '0.01'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'due_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'paid_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'payment_method': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Payment Method'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Notes'}),
        }


class DocumentForm(forms.ModelForm):
    """Form for uploading documents"""
    
    class Meta:
        model = Document
        fields = ['property', 'booking', 'document_type', 'category', 'title', 'file', 'description', 'is_public']
        widgets = {
            'property': forms.Select(attrs={'class': 'form-select'}),
            'booking': forms.Select(attrs={'class': 'form-select'}),
            'document_type': forms.Select(attrs={'class': 'form-select'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Document Title'}),
            'file': forms.FileInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Description'}),
            'is_public': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def clean_file(self):
        f = self.cleaned_data.get('file')
        if f:
            validate_document_file(f)
        return f


class VerificationDocumentForm(forms.ModelForm):
    """Form for agent KYC document submission (front + back)."""

    no_back_side = forms.BooleanField(
        required=False,
        label='This document has no back side',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input', 'id': 'id_no_back_side'}),
    )

    class Meta:
        model = VerificationDocument
        fields = ['document_type', 'document_name', 'front_file', 'back_file']
        widgets = {
            'document_type': forms.Select(attrs={
                'class': 'form-select',
                'id': 'id_document_type',
            }),
            'document_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter document name',
                'id': 'id_document_name',
            }),
            'front_file': forms.FileInput(attrs={
                'class': 'form-control',
                'accept': '.jpg,.jpeg,.png,.pdf',
                'id': 'id_front_file',
            }),
            'back_file': forms.FileInput(attrs={
                'class': 'form-control',
                'accept': '.jpg,.jpeg,.png,.pdf',
                'id': 'id_back_file',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['document_type'].choices = [
            ('', 'Select what you are uploading (Address Proof or ID Proof)')
        ] + [
            (value, label) for value, label in VerificationDocument.DOCUMENT_TYPE_CHOICES
            if value in {'aadhaar', 'pan', 'voter_id', 'driving_license', 'passport'}
        ]
        self.fields['document_type'].required = True
        self.fields['front_file'].required = True
        self.fields['back_file'].required = False
        self.fields['document_name'].required = False

    def clean_front_file(self):
        f = self.cleaned_data.get('front_file')
        if f:
            validate_document_file(f)
        return f

    def clean_back_file(self):
        f = self.cleaned_data.get('back_file')
        if f:
            validate_document_file(f)
        return f

    def clean(self):
        cleaned = super().clean()
        document_type = cleaned.get('document_type')
        document_name = (cleaned.get('document_name') or '').strip()
        no_back_side = cleaned.get('no_back_side')
        back_file = cleaned.get('back_file')
        front_file = cleaned.get('front_file')

        # Document types that typically have a back side (Aadhaar, Voter ID, Driving License)
        double_sided_types = {'aadhaar', 'voter_id', 'driving_license'}

        if not document_type:
            self.add_error('document_type', 'Please select a document type.')

        if document_type == 'other' and not document_name:
            self.add_error('document_name', 'Please enter a document name for Other.')

        if not front_file:
            self.add_error('front_file', 'Please upload the front side of your document.')

        # Back side required only for double-sided document types unless "no back side" is checked
        if document_type in double_sided_types and not no_back_side and not back_file:
            self.add_error('back_file', 'Please upload the back side of your document.')

        cleaned['has_back_side'] = not bool(no_back_side)
        if no_back_side:
            cleaned['back_file'] = None

        return cleaned


class CommunicationForm(forms.ModelForm):
    """Form for sending communications"""
    
    class Meta:
        model = Communication
        fields = ['communication_type', 'recipient_name', 'recipient', 'subject', 'message']
        widgets = {
            'communication_type': forms.Select(attrs={'class': 'form-select'}),
            'recipient_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Customer Name'}),
            'recipient': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Recipient Email Address'}),
            'subject': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Subject'}),
            'message': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Message'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['communication_type'].choices = [('email', 'Email')]


class MessageTemplateForm(forms.ModelForm):
    """Form for creating message templates"""
    
    class Meta:
        model = MessageTemplate
        fields = ['template_type', 'purpose', 'name', 'subject', 'content', 'variables', 'is_active']
        widgets = {
            'template_type': forms.Select(attrs={'class': 'form-select'}),
            'purpose': forms.Select(attrs={'class': 'form-select'}),
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Template Name'}),
            'subject': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Subject'}),
            'content': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Content'}),
            'variables': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Variables (JSON format)'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
