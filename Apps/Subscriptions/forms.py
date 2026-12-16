from django import forms
from django.forms import inlineformset_factory
from django.forms.models import BaseInlineFormSet
from .models import SubscriptionPlan, PlanPricing, PlanFeature, SubscriptionPlanFeature


class SubscriptionPlanForm(forms.ModelForm):
    class Meta:
        model = SubscriptionPlan
        fields = [
            "name", "slug", "short_description", "badge_text", "badge_image",
            "button_text", "button_url", "is_active", "display_order", "property_limit",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Harvest"}),
            "slug": forms.TextInput(attrs={"class": "form-control", "placeholder": "auto-generated if left blank"}),
            "short_description": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Forever Free"}),
            "badge_text": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Most Popular"}),
            "badge_image": forms.FileInput(attrs={"class": "form-control"}),
            "button_text": forms.TextInput(attrs={"class": "form-control"}),
            "button_url": forms.TextInput(attrs={"class": "form-control", "placeholder": "/checkout"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "display_order": forms.NumberInput(attrs={"class": "form-control"}),
            "property_limit": forms.NumberInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in (
            "short_description",
            "button_text",
            "display_order",
            "property_limit",
        ):
            self.fields[field_name].required = True
        self.fields["display_order"].widget.attrs["min"] = "1"
        self.fields["property_limit"].widget.attrs["min"] = "0"

    def clean_slug(self):
        slug = self.cleaned_data.get("slug")
        if slug:
            qs = SubscriptionPlan.objects.filter(slug=slug)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError("This slug is already in use. Please choose another.")
        return slug


class PlanPricingForm(forms.ModelForm):
    class Meta:
        model = PlanPricing
        fields = ["billing_cycle", "price", "original_price", "save_percentage",
                   "is_default", "cashfree_plan_id"]
        widgets = {
            "billing_cycle": forms.Select(attrs={"class": "form-control", "required": True}),
            "price": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0", "required": True}),
            "original_price": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0"}),
            "save_percentage": forms.NumberInput(attrs={"class": "form-control", "min": "0", "max": "100"}),
            "is_default": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "cashfree_plan_id": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. HARVEST_1M"}),
        }

    def clean(self):
        cleaned_data = super().clean()
        price = cleaned_data.get("price")
        original_price = cleaned_data.get("original_price")
        save_percentage = cleaned_data.get("save_percentage")

        if price is not None and price < 0:
            self.add_error("price", "Price cannot be negative.")
        if original_price is not None and original_price < 0:
            self.add_error("original_price", "Original price cannot be negative.")
        if price is not None and original_price is not None and original_price < price:
            self.add_error("original_price", "Original price must be at least the selling price.")
        if save_percentage is not None and not 0 <= save_percentage <= 100:
            self.add_error("save_percentage", "Discount must be between 0 and 100%.")
        return cleaned_data


class PlanPricingInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return

        active_forms = [
            form for form in self.forms
            if form.cleaned_data and not form.cleaned_data.get("DELETE", False)
            and form.cleaned_data.get("billing_cycle")
        ]
        if not active_forms:
            raise forms.ValidationError("Add at least one pricing option with a billing cycle and price.")

        if sum(bool(form.cleaned_data.get("is_default")) for form in active_forms) > 1:
            raise forms.ValidationError("Only one pricing option can be marked as default.")


class MasterPlanFeatureForm(forms.ModelForm):
    """Form for adding/editing Master Features in the Master Table"""
    class Meta:
        model = PlanFeature
        fields = ["name", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Active Listings"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            # "display_order": forms.NumberInput(attrs={"class": "form-control"}),
        }


class SubscriptionPlanFeatureForm(forms.ModelForm):
    """Form for mapping plan to feature with value and availability"""
    class Meta:
        model = SubscriptionPlanFeature
        fields = ["feature", "feature_value", "is_available"]
        widgets = {
            "feature": forms.Select(attrs={"class": "form-control"}),
            "feature_value": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. 50 / Unlimited / Yes"}),
            "is_available": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            # "display_order": forms.NumberInput(attrs={"class": "form-control"}),
        }


class SubscriptionPlanFeatureInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()


# Formsets
PlanPricingFormSet = inlineformset_factory(
    SubscriptionPlan, PlanPricing,
    form=PlanPricingForm,
    formset=PlanPricingInlineFormSet,
    extra=0,
    can_delete=True,
    min_num=1,
    validate_min=True,
)

SubscriptionPlanFeatureFormSet = inlineformset_factory(
    SubscriptionPlan, SubscriptionPlanFeature,
    form=SubscriptionPlanFeatureForm,
    formset=SubscriptionPlanFeatureInlineFormSet,
    extra=0,
    can_delete=True,
)
