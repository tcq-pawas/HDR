from decimal import Decimal

from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.utils.http import url_has_allowed_host_and_scheme
from Apps.PublicPage.models import Property, PropertyInquiry, LocationData
from Apps.Customer.models import SavedProperty
from .forms import InquiryForm
from Apps.Agent.models import Lead, LeadFollowUp
from django.utils import timezone
from django.views.decorators.http import require_POST

def property_search(request):
    """Browse and search active and approved property listings with map integration"""
    # Show only active, approved properties
    properties = Property.objects.filter(
        is_active=True, 
        status='approved',
        show_to_public=True,
        is_admin_list=False
    ).prefetch_related('images').order_by('-created_at')
    
    # Extract search filters
    query = request.GET.get('q', '')
    location = request.GET.get('location', '')
    price_range = request.GET.get('price_range', '')
    property_type = request.GET.get('property_type', '')
    area_range = request.GET.get('area_range', '')
    area_unit = request.GET.get('area_unit', 'Sq Ft')
    status_filter = request.GET.get('status', '')
    sale_by = request.GET.get('sale_by', '')
    sort_by = request.GET.get('sort_by', '-created_at')
    
    # Apply filters
    if query:
        properties = properties.filter(
            Q(title__icontains=query) | 
            Q(public_description__icontains=query) |
            Q(location__icontains=query)
        )
    
    if location:
        properties = properties.filter(location__icontains=location)
    
    if price_range:
        price_filters = {
            'under_10_lac': (None, Decimal('1000000')),
            '10_50_lac': (Decimal('1000000'), Decimal('5000000')),
            '50_lac_1cr': (Decimal('5000000'), Decimal('10000000')),
            '1cr_10cr': (Decimal('10000000'), Decimal('100000000')),
            'above_10cr': (Decimal('100000000'), None),
        }
        if price_range in price_filters:
            min_p, max_p = price_filters[price_range]
            if min_p is not None:
                properties = properties.filter(price__gte=min_p)
            if max_p is not None:
                properties = properties.filter(price__lt=max_p)
    
    if property_type:
        type_norm = property_type.strip().lower()
        if type_norm in ('farm land', 'farmland'):
            properties = properties.filter(
                Q(category__icontains='farmland') | Q(category__icontains='farm land')
            )
        elif type_norm in ('plot', 'plots'):
            properties = properties.filter(category__icontains='plot')
        elif type_norm == 'residential':
            properties = properties.filter(
                Q(category__icontains='residential') | Q(category__icontains='apartment') | Q(category__icontains='villa') | Q(category__icontains='house')
            )
        else:
            properties = properties.filter(category__icontains=property_type.strip())
    
    if area_range:
        area_bounds = {
            '1-5': (Decimal('1'), Decimal('5')),
            '5-10': (Decimal('5'), Decimal('10')),
            '10-20': (Decimal('10'), Decimal('20')),
            '20-50': (Decimal('20'), Decimal('50')),
            '50+': (Decimal('50'), None),
        }
        if area_range in area_bounds:
            min_a, max_a = area_bounds[area_range]
            area_q = Q()
            if max_a is not None:
                area_q = (
                    Q(total_area__gte=min_a, total_area__lte=max_a) |
                    Q(plot_area__gte=min_a, plot_area__lte=max_a) |
                    Q(area_sqft__gte=min_a, area_sqft__lte=max_a)
                )
            else:
                area_q = (
                    Q(total_area__gte=min_a) |
                    Q(plot_area__gte=min_a) |
                    Q(area_sqft__gte=min_a)
                )
            properties = properties.filter(area_q)
            if area_unit:
                unit_norm = area_unit.strip().lower().replace(' ', '')
                unit_aliases = {
                    'sqft': ['sqft', 'sq ft', 'sq.ft', 'square feet'],
                    'sqyard': ['sqyard', 'sq yard', 'sq.yd', 'square yard'],
                    'acre': ['acre', 'acres'],
                    'bigha': ['bigha'],
                    'hectare': ['hectare', 'hectares'],
                }
                match_values = unit_aliases.get(unit_norm, [area_unit.strip().lower()])
                unit_q = Q()
                for val in match_values:
                    unit_q |= Q(area_unit__iexact=val)
                properties = properties.filter(unit_q)
    
    if status_filter:
        status_norm = status_filter.strip().lower()
        if status_norm == 'sold':
            properties = Property.objects.filter(
                is_active=True,
                show_to_public=True,
                is_admin_list=False,
            ).filter(
                Q(status__iexact='sold') | Q(land_status__iexact='sold') | Q(possession_status__iexact='sold')
            ).prefetch_related('images').order_by('-created_at')
        elif status_norm in ('active', 'available'):
            properties = properties.filter(is_active=True, status='approved')
    
    if sale_by:
        sale_by_norm = sale_by.strip().lower()
        properties = properties.filter(seller__groups__name__iexact=sale_by_norm).distinct()
    
    # Apply sorting
    sort_options = {
        'latest': '-created_at',
        'price_low': 'price',
        'price_high': '-price',
        'area_low': 'area_sqft',
        'area_high': '-area_sqft'
    }
    if sort_by in sort_options:
        properties = properties.order_by(sort_options[sort_by])
    
    # Pagination
    paginator = Paginator(properties, 15)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    pagination_params = request.GET.copy()
    pagination_params.pop('page', None)
    saved_property_ids = set()
    if request.user.is_authenticated:
        saved_property_ids = set(
            SavedProperty.objects.filter(
                customer=request.user,
                property_id__in=page_obj.object_list.values_list('pk', flat=True),
            ).values_list('property_id', flat=True)
        )
    
    import json
    map_properties = []
    for prop in properties.exclude(latitude__isnull=True).exclude(longitude__isnull=True).values(
        'id', 'title', 'price', 'location', 'category', 'latitude', 'longitude'
    ):
        try:
            lat = float(prop['latitude'])
            lng = float(prop['longitude'])
        except (TypeError, ValueError):
            continue
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            continue
        map_properties.append({
            'id': prop['id'],
            'title': prop['title'] or 'Property',
            'price': str(prop['price']) if prop['price'] is not None else '',
            'location': prop['location'] or '',
            'category': prop['category'] or '',
            'lat': lat,
            'lng': lng,
            'url': reverse('buy:property_detail', args=[prop['id']]),
        })

    context = {
        'page_obj': page_obj,
        'properties': page_obj.object_list,
        'map_properties_json': json.dumps(map_properties),
        'saved_property_ids': saved_property_ids,
        'total_results': paginator.count,
        'pagination_query': pagination_params.urlencode(),
        'property_types': ['Agricultural', 'Residential', 'Commercial', 'Farm Land', 'Plot'],
        'price_ranges': [
            ('Under ₹10 Lac', 'under_10_lac'),
            ('₹10 Lac - ₹50 Lac', '10_50_lac'),
            ('₹50 Lac - ₹1 Cr', '50_lac_1cr'),
            ('₹1 Cr - ₹10 Cr', '1cr_10cr'),
            ('Above ₹10 Cr', 'above_10cr'),
        ],
        'area_units': ['Acre', 'Bigha', 'Hectare', 'Guntha', 'Kattha', 'Biswa', 'Kanal', 'Marla', 'Cent', 'Ground', 'Ankana', 'Dam', 'Sq Ft', 'Sq Yard'],
        'filters': {
            'q': query,
            'location': location,
            'price_range': price_range,
            'property_type': property_type,
            'area_range': area_range,
            'area_unit': area_unit,
            'status': status_filter,
            'sale_by': sale_by,
            'sort_by': sort_by,
        }
    }
    
    return render(request, 'buy/property_search.html', context)

def location_autocomplete(request):
    """Return location suggestions from LocationData when query has at least 3 letters."""
    query = request.GET.get('q', '').strip()
    alpha_count = sum(1 for c in query if c.isalpha())
    if alpha_count < 3:
        return JsonResponse({'results': []})

    locations = (
        LocationData.objects
        .filter(display_name__icontains=query)
        .values_list('display_name', flat=True)
        .distinct()[:15]
    )
    return JsonResponse({'results': list(locations)})

def property_detail(request, pk):
    """View details of a property listing and allow submitting an inquiry"""
    from Apps.Administration.auth_utils import get_user_role
    is_user_admin = False
    if request.user.is_authenticated:
        role = get_user_role(request.user)
        is_user_admin = (role == 'admin' or request.user.is_superuser or request.user.is_staff)
        
    kwargs = {'pk': pk, 'is_active': True, 'status': 'approved'}
    if not is_user_admin:
        kwargs['is_admin_list'] = False
        
    property_obj = get_object_or_404(
        Property.objects.prefetch_related('images', 'videos', 'amenities'), **kwargs)
    form = InquiryForm()
    
    # Check if this property is saved by current user
    is_saved = False
    if request.user.is_authenticated:
        is_saved = SavedProperty.objects.filter(customer=request.user, property=property_obj).exists()
    
    # Get similar properties (same category, excluding current property)
    similar_properties = Property.objects.filter(
        is_active=True,
        status='approved',
        show_to_public=True,
        is_admin_list=False,
        category=property_obj.category
    ).exclude(pk=pk).prefetch_related('images')[:6]

    location_parts = list(dict.fromkeys(
        value.strip()
        for value in (
            property_obj.location,
            property_obj.full_address,
            property_obj.locality,
            property_obj.village,
            property_obj.city,
            property_obj.district,
            property_obj.state,
            property_obj.pincode,
        )
        if value and value.strip()
    ))
    map_query = (
        f'{property_obj.latitude},{property_obj.longitude}'
        if property_obj.latitude is not None and property_obj.longitude is not None
        else ', '.join(location_parts)
    )
    location_display = (
        property_obj.location.strip()
        if property_obj.location and property_obj.location.strip()
        else property_obj.full_address.strip()
        if property_obj.full_address and property_obj.full_address.strip()
        else ', '.join(location_parts)
    )
    map_link = property_obj.google_map_location or property_obj.google_map_link
    selected_amenities = set(property_obj.amenities.values_list('name', flat=True))

    return render(request, 'buy/property_detail.html', {
        'property': property_obj,
        'selected_amenities': selected_amenities,
        'images': property_obj.images.all(),
        'videos': property_obj.videos.all(),
        'form': form,
        'is_saved': is_saved,
        'similar_properties': similar_properties,
        'map_query': map_query,
        'map_link': map_link,
        'location_display': location_display,
    })

@login_required
def saved_properties(request):
    """Display properties saved by the logged-in customer"""
    saved_items = SavedProperty.objects.filter(customer=request.user).select_related('property').order_by('-saved_at')
    return render(request, 'buy/saved_properties.html', {'saved_items': saved_items})

@login_required
@require_POST
def save_property(request, pk):
    """Save a property to the user's saved properties list"""
    from Apps.Administration.auth_utils import get_user_role
    is_user_admin = False
    if request.user.is_authenticated:
        role = get_user_role(request.user)
        is_user_admin = (role == 'admin' or request.user.is_superuser or request.user.is_staff)
        
    kwargs = {'pk': pk, 'is_active': True, 'status': 'approved'}
    if not is_user_admin:
        kwargs['is_admin_list'] = False
        
    property_obj = get_object_or_404(Property, **kwargs)
    SavedProperty.objects.get_or_create(customer=request.user, property=property_obj)
    messages.success(request, f'"{property_obj.title}" has been saved to your list.')
    next_url = request.POST.get('next')
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('buy:property_detail', pk=pk)

@login_required
@require_POST
def remove_saved_property(request, pk):
    """Remove a property from the user's saved properties list"""
    property_obj = get_object_or_404(Property, pk=pk)
    SavedProperty.objects.filter(customer=request.user, property=property_obj).delete()
    messages.success(request, f'"{property_obj.title}" was removed from your saved properties.')
    
    # Redirect back to referring page or saved properties dashboard
    next_url = request.POST.get('next') or request.GET.get('next')
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('buy:saved_properties')

def send_inquiry(request, pk):
    """Handle inquiry submission for a specific property listing"""
    from Apps.Administration.auth_utils import get_user_role
    is_user_admin = False
    if request.user.is_authenticated:
        role = get_user_role(request.user)
        is_user_admin = (role == 'admin' or request.user.is_superuser or request.user.is_staff)
        
    kwargs = {'pk': pk, 'is_active': True, 'status': 'approved'}
    if not is_user_admin:
        kwargs['is_admin_list'] = False
        
    property_obj = get_object_or_404(Property, **kwargs)
    if request.method == 'POST':
        form = InquiryForm(request.POST)
        if form.is_valid():
            inquiry = form.save(commit=False)
            inquiry.related_property = property_obj
            phone_value = form.cleaned_data['phone']
            inquiry.phone_number = phone_value
            if property_obj.seller:
                agent_profile = getattr(property_obj.seller, 'agent_profile', None)
                inquiry.agent_profile = agent_profile
            inquiry.save()
            
            #Lead create + follow up note
            message_value = getattr(inquiry, 'message', None) or request.POST.get('message')
            
            if property_obj.seller and phone_value:
                lead, created = Lead.objects.get_or_create(
                    agent=property_obj.seller,
                    phone=phone_value,
                    defaults={
                        'name': getattr(inquiry, 'name', None) or 'Website Visitor',
                        'email': getattr(inquiry, 'email', None) or '',
                        'property': property_obj,
                        'source': 'website',
                        'status': 'new',
                    }                   
                )
                
                if not created:
                    lead.property = property_obj
                    lead.save(update_fields=['property'])

                # Add message
                if message_value:
                    LeadFollowUp.objects.create(
                        lead=lead,
                        agent=property_obj.seller,
                        notes=f"Inquiry for '{property_obj.title}': {message_value}",
                        scheduled_date=timezone.now(),
                    )

            # Send Email and SMS notification to Agent
            try:
                from Apps.Administration.notification_utils import notify_agent_on_inquiry
                notify_agent_on_inquiry(
                    property_obj=property_obj,
                    customer_name=getattr(inquiry, 'name', None) or request.POST.get('name'),
                    customer_email=getattr(inquiry, 'email', None) or request.POST.get('email'),
                    customer_phone=phone_value,
                    customer_message=message_value
                )
            except Exception:
                pass

            messages.success(request, "Your inquiry has been sent to the seller successfully!")
            return redirect('buy:property_detail', pk=pk)

        error_list = [
            f"{field.replace('_', ' ').title()}: {err}"
            for field, errs in form.errors.items()
            for err in errs
        ]
        messages.error(
            request,
            " ".join(error_list) if error_list else "Failed to submit inquiry. Please check the form fields."
        )
        return redirect('buy:property_detail', pk=pk)

    return redirect('buy:property_detail', pk=pk)
