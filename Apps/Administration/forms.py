from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.models import User
from Apps.Agent.models import AgentProfile
from Apps.Investor.models import InvestorProfile, Investment, InvestmentListing
from Apps.PublicPage.models import Property
from django.core.validators import RegexValidator
from django.core.exceptions import ValidationError
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm, PasswordResetForm


class CustomAuthenticationForm(AuthenticationForm):
    """Login form that accepts username, email, or mobile number."""

    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': (
            "Please enter a correct email, phone number, or username and password. "
            "Note that both fields may be case-sensitive."
        ),
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = 'Email, Phone Number, or Username'
        self.fields['username'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Email, phone number, or username',
            'autocomplete': 'username',
            'autofocus': True,
        })
        self.fields['password'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Password',
            'autocomplete': 'current-password',
        })

    def clean_username(self):
        username = self.cleaned_data.get('username')
        return username.strip() if isinstance(username, str) else username

    def clean(self):
        """Authenticate via custom backend using stripped email/phone/username."""
        from django.contrib.auth import authenticate

        username = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')

        if username is not None and password:
            self.user_cache = authenticate(
                self.request, username=username, password=password
            )
            if self.user_cache is None:
                raise self.get_invalid_login_error()
            self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data


class CustomPasswordResetForm(PasswordResetForm):
    """
    Password reset form that validates the email address and displays an explicit
    error if the user is not found in the database or is inactive.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Enter your registered email address',
            'autocomplete': 'email',
            'autofocus': True,
        })

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if not email:
            raise forms.ValidationError("Please enter your email address.")

        email = email.strip()
        UserModel = get_user_model()
        matching_users = UserModel.objects.filter(email__iexact=email)

        if not matching_users.exists():
            raise forms.ValidationError("This user does not exist. Please check the email address or register.")

        if not matching_users.filter(is_active=True).exists():
            raise forms.ValidationError("This account is currently inactive. Please contact support.")

        return email


class PartnerRegistrationForm(UserCreationForm):
    ROLE_CHOICES = [
        ('agent', 'Real Estate Agent'),
        ('owner', 'Property Owner'),
    ]
    
    first_name = forms.CharField(max_length=30, required=True, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'First Name'}))
    last_name = forms.CharField(max_length=30, required=True, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Last Name'}))
    email = forms.EmailField(required=True, widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email Address'}))
    username = forms.CharField(max_length=150, required=False, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Username (Optional)'}))
    
    phone_regex = RegexValidator(regex=r'^\d{10}$', message="Phone number must be exactly 10 digits.")
    phone = forms.CharField(validators=[phone_regex], max_length=10, min_length=10, required=True, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '10-digit Phone Number', 'pattern': '[0-9]{10}', 'title': 'Please enter exactly 10 digits'}))
    
    role = forms.ChoiceField(choices=ROLE_CHOICES, required=True, widget=forms.Select(attrs={'class': 'form-select'}))

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields:
            if 'class' not in self.fields[field].widget.attrs:
                self.fields[field].widget.attrs['class'] = 'form-control'
            self.fields[field].help_text = ''

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("This email is already registered.")
        return email

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if username and User.objects.filter(username=username).exists():
            raise forms.ValidationError("This username is already taken.")
        return username

    def clean_phone(self):
        phone = self.cleaned_data.get('phone')
        username = self.cleaned_data.get('username')
        
        if phone:
            from Apps.Administration.models import UserVerification
            # Global uniqueness check across the entire platform
            if UserVerification.objects.filter(phone_number=phone).exists():
                raise forms.ValidationError("This phone number is already registered across the platform.")
                
            # If no username is provided, phone will be used as username
            if not username and User.objects.filter(username=phone).exists():
                raise forms.ValidationError("An account with this phone number already exists.")
                
            # Legacy check for existing phone in old profiles (just to be absolutely safe)
            if AgentProfile.objects.filter(phone=phone).exists() or InvestorProfile.objects.filter(phone=phone).exists():
                raise forms.ValidationError("This phone number is already registered to another account.")
            
        return phone

    def save(self, commit=True):
        user = super().save(commit=False)
        
        # Use phone as username if username is not provided
        if not self.cleaned_data.get('username'):
            user.username = self.cleaned_data['phone']
        else:
            user.username = self.cleaned_data['username']
            
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        user.is_active = True # Immediately active, no admin approval needed
        
        if commit:
            user.save()
            
            role = self.cleaned_data['role']
            phone = self.cleaned_data['phone']
            
            # Create the respective profile based on role
            if role in ['agent', 'owner']:
                AgentProfile.objects.create(user=user, phone=phone, is_verified=False)
            elif role == 'investor':
                InvestorProfile.objects.create(user=user, phone=phone, verified=False)
                
            from Apps.Administration.auth_utils import assign_user_group
            assign_user_group(user, role)
            
            # Create the UserVerification record for global authentication/OTP
            from Apps.Administration.models import UserVerification
            UserVerification.objects.create(user=user, phone_number=phone if phone else None)
                
        return user


class InvestmentForm(forms.ModelForm):
    """Form for creating investments by admin"""
    
    investor = forms.ModelChoiceField(
        queryset=User.objects.filter(groups__name='investor'),
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='Select Investor'
    )
    
    property = forms.ModelChoiceField(
        queryset=Property.objects.filter(status='approved'),
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='Select Property',
        help_text='Only approved properties with an active investment listing are available. Create a listing first if the dropdown is empty.'
    )
    
    amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Enter investment amount'}),
        label='Investment Amount'
    )
    
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Optional notes'}),
        label='Notes'
    )
    
    class Meta:
        model = Investment
        fields = ['amount', 'notes']
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Filter investors to only those with investor profiles
        self.fields['investor'].queryset = User.objects.filter(
            groups__name='investor',
            investor_profile__isnull=False
        ).select_related('investor_profile')
        
        # Filter properties to only approved ones with investment listings
        self.fields['property'].queryset = Property.objects.filter(
            status='approved',
            investment_listings__status='active'
        ).distinct().prefetch_related('investment_listings')
    
    def clean(self):
        cleaned_data = super().clean()
        investor = cleaned_data.get('investor')
        property_obj = cleaned_data.get('property')
        amount = cleaned_data.get('amount')
        
        if investor and property_obj and amount:
            # Check if investor already has an investment in this property
            existing_investment = Investment.objects.filter(
                investor=investor,
                listing__property_obj=property_obj
            ).exists()
            
            if existing_investment:
                raise forms.ValidationError(
                    f"{investor.username} already has an investment in this property."
                )
            
            # Check if there's an active investment listing for this property
            try:
                listing = InvestmentListing.objects.get(
                    property_obj=property_obj,
                    status='active'
                )
                
                # Check if amount meets minimum investment
                if amount < listing.minimum_investment:
                    raise forms.ValidationError(
                        f"Minimum investment for this property is ${listing.minimum_investment}"
                    )
                
                # Check if investment would exceed total needed
                total_invested = listing.total_invested_amount
                if total_invested + amount > listing.total_investment_needed:
                    raise forms.ValidationError(
                        f"Investment amount exceeds remaining available funds. "
                        f"Available: ${listing.total_investment_needed - total_invested}"
                    )
                
                # Store the listing for use in save
                cleaned_data['listing'] = listing
                
            except InvestmentListing.DoesNotExist:
                raise forms.ValidationError(
                    "No active investment listing found for this property."
                )
        
        return cleaned_data
    
    def save(self, commit=True):
        investment = super().save(commit=False)
        investment.investor = self.cleaned_data['investor']
        investment.listing = self.cleaned_data['listing']
        investment.status = 'confirmed'
        
        if commit:
            investment.save()
        
        return investment


class InvestmentListingForm(forms.ModelForm):
    """Create an active investment listing for an approved property."""

    class Meta:
        model = InvestmentListing
        fields = [
            'property_obj', 'title', 'description', 'investment_type',
            'total_investment_needed', 'minimum_investment',
            'expected_roi_percentage', 'investment_term_months',
        ]
        widgets = {
            'property_obj': forms.Select(attrs={'class': 'form-select'}),
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'investment_type': forms.Select(attrs={'class': 'form-select'}),
            'total_investment_needed': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0.01'}),
            'minimum_investment': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0.01'}),
            'expected_roi_percentage': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'investment_term_months': forms.NumberInput(attrs={'class': 'form-control', 'min': '1'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['property_obj'].queryset = Property.objects.filter(status='approved').order_by('title')
        self.fields['property_obj'].label = 'Select Approved Property'

    def clean(self):
        cleaned_data = super().clean()
        total = cleaned_data.get('total_investment_needed')
        minimum = cleaned_data.get('minimum_investment')
        property_obj = cleaned_data.get('property_obj')
        if property_obj and InvestmentListing.objects.filter(property_obj=property_obj, status='active').exists():
            self.add_error('property_obj', 'This property already has an active investment listing.')
        if total is not None and minimum is not None and minimum > total:
            self.add_error('minimum_investment', 'Minimum investment cannot exceed the total investment needed.')
        return cleaned_data

from Apps.Agent.models import Communication

class AdminCommunicationForm(forms.ModelForm):
    """Form for sending communications from Admin"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Admin can use both email and whatsapp
        self.fields['communication_type'].choices = [
            ('email', 'Email'),
            ('whatsapp', 'WhatsApp')
        ]

    def clean_recipient(self):
        recipient = self.cleaned_data['recipient'].strip()
        communication_type = self.cleaned_data.get('communication_type')

        if communication_type == 'email':
            try:
                recipient = forms.EmailField().clean(recipient)
            except ValidationError:
                raise ValidationError('Enter a valid email address for email communication.')
        elif communication_type == 'whatsapp':
            if not recipient.isdigit() or len(recipient) != 10:
                raise ValidationError('Enter a valid 10-digit phone number for WhatsApp.')

        return recipient

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('communication_type') == 'email' and not cleaned_data.get('subject', '').strip():
            self.add_error('subject', 'Subject is required for email communication.')
        return cleaned_data
        
    class Meta:
        model = Communication
        fields = ['communication_type', 'recipient', 'subject', 'message']
        widgets = {
            'communication_type': forms.Select(attrs={'class': 'form-select'}),
            'recipient': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Recipient (Phone or Email)',
                'autocomplete': 'email',
            }),
            'subject': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Subject (Optional for WhatsApp)'}),
            'message': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Message'}),
        }
