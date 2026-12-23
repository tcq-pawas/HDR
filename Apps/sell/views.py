from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.contrib import messages
from django.db import transaction
from Apps.PublicPage.models import Property, PropertyImage
from Apps.Administration.auth_utils import get_user_role
from Apps.Subscriptions.models import UserSubscription
from Apps.Subscriptions.utils import check_property_listing_eligibility
from .forms import PropertyForm


def _sell_listing_block_response(request, check):
    """Redirect a blocked sell-flow property creation attempt."""
    messages.warning(request, check.message)
    if check.redirect_to_plans:
        return redirect('public:subscription_plans')
    return redirect('sell:property_list')


def _enforce_sell_property_listing(request, user_role):
    """
    Subscription listing validation for the sell flow.
    Mirrors the agent dashboard rule: only 'agent' role users are limited.
    Returns an HttpResponse when blocked; otherwise None.
    """
    if user_role != 'agent':
        return None
    check = check_property_listing_eligibility(request.user)
    if check.allowed:
        return None
    return _sell_listing_block_response(request, check)


def _listing_check_for_template(request, user_role):
    """Capacity snapshot for templates (agents only, same scope as enforcement)."""
    if user_role != 'agent':
        return None
    return check_property_listing_eligibility(request.user)


def sell_page(request):
    """Sell Page Landing - Shows info and guides users to login or dashboard"""
    return render(request, 'sell/sell_page.html')

@login_required
def property_list(request):
    """List properties owned by the logged-in seller"""
    properties = Property.objects.filter(seller=request.user).order_by('-created_at')
    return render(request, 'sell/property_list.html', {
        'properties': properties,
        'listing_check': _listing_check_for_template(request, get_user_role(request.user)),
    })

@login_required
def property_detail(request, pk):
    """Detailed view of a property owned by the seller"""
    property_obj = get_object_or_404(Property, pk=pk)
    if property_obj.seller != request.user and not request.user.is_superuser:
        raise PermissionDenied("You do not have permission to view this property.")

    return render(request, 'sell/property_detail.html', {
        'property': property_obj,
        'images': property_obj.images.all()
    })

@login_required
def property_create(request):
    """Create a new property listing with seller assignment and multiple image uploads"""
    user_role = get_user_role(request.user)

    # Gate form access for agents (inactive/expired/at-limit) before they fill the form
    blocked = _enforce_sell_property_listing(request, user_role)
    if blocked is not None:
        return blocked

    if request.method == 'POST':
        form = PropertyForm(request.POST)
        if form.is_valid():
            if user_role == 'agent':
                # Re-validate under a lock so concurrent posts cannot bypass limits
                with transaction.atomic():
                    locked_sub = (
                        UserSubscription.objects
                        .select_for_update(of=('self',))
                        .select_related('plan')
                        .filter(user_id=request.user.pk)
                        .first()
                    )
                    check = check_property_listing_eligibility(
                        request.user, subscription=locked_sub
                    )
                    if not check.allowed:
                        return _sell_listing_block_response(request, check)
                    _save_sell_property(form, request)
            else:
                _save_sell_property(form, request)

            messages.success(request, "Property created successfully and is pending approval.")
            return redirect('sell:property_list')
    else:
        form = PropertyForm()

    return render(request, 'sell/property_form.html', {
        'form': form,
        'title': 'Create Property Listing',
        'is_create': True,
        'listing_check': _listing_check_for_template(request, user_role),
    })


def _save_sell_property(form, request):
    """Persist a new sell-flow property and its uploaded images."""
    property_obj = form.save(commit=False)
    property_obj.seller = request.user
    property_obj.status = 'pending'  # New properties default to Pending
    property_obj.save()

    # Handle multiple image uploads
    images = request.FILES.getlist('images')
    for img in images:
        PropertyImage.objects.create(property=property_obj, image=img)


@login_required
def property_update(request, pk):
    """Update an existing property listing and allow adding more images"""
    property_obj = get_object_or_404(Property, pk=pk)
    if property_obj.seller != request.user and not request.user.is_superuser:
        raise PermissionDenied("You do not have permission to edit this property.")

    if request.method == 'POST':
        form = PropertyForm(request.POST, instance=property_obj)
        if form.is_valid():
            property_obj = form.save()

            # Add optional new images
            images = request.FILES.getlist('images')
            for img in images:
                PropertyImage.objects.create(property=property_obj, image=img)

            messages.success(request, "Property listing updated successfully.")
            return redirect('sell:property_list')
    else:
        form = PropertyForm(instance=property_obj)

    return render(request, 'sell/property_form.html', {
        'form': form,
        'property': property_obj,
        'title': 'Edit Property Listing',
        'is_create': False
    })

@login_required
def property_delete(request, pk):
    """Delete a seller property listing"""
    property_obj = get_object_or_404(Property, pk=pk)
    if property_obj.seller != request.user and not request.user.is_superuser:
        raise PermissionDenied("You do not have permission to delete this property.")

    if request.method == 'POST':
        property_obj.delete()
        messages.success(request, "Property listing deleted successfully.")
        return redirect('sell:property_list')

    return render(request, 'sell/property_confirm_delete.html', {'property': property_obj})
