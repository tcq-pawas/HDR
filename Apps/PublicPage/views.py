from django.contrib.auth.decorators import user_passes_test
from django.shortcuts import render, get_object_or_404, redirect
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from .models import Inquiry, Property, PropertyInquiry, PropertyImage, WebsiteEnquiry, ContactInquiry
from Apps.Agent.models import AgentProfile, Lead
import random
import uuid

# def home(request):
#     featured_properties = Property.objects.filter(is_featured=True).order_by('-created_at')[:6]
#     return render(request, 'public/home.html', {
#         'featured_properties': featured_properties
#     })

    
def home(request):
    # Show latest properties automatically — no manual "featured" toggling needed
    all_properties = Property.objects.filter(is_admin_list=False).order_by('-created_at')
    print("=== HOME VIEW CALLED, COUNT:", all_properties.count(), "===")

    farmland_listings = all_properties[:5]
    verified_properties = all_properties[5:9]

    return render(request, 'public/home.html', {
        'farmland_listings': farmland_listings,
        'verified_properties': verified_properties,
    })


def staff_required(user):
    return user.is_staff
@user_passes_test(staff_required)
def website_enquiry_list(request):
    """
    Shows all website enquiries in a table.
    Only staff / admin users can see this page.
    """
    enquiries = WebsiteEnquiry.objects.select_related('user').order_by('-created_at')
    return render(request, 'public/website_enquiry_list.html', {
        'enquiries': enquiries,
    })

    
def property_list(request):
    query = request.GET.get('q', '')
    properties = Property.objects.filter(is_admin_list=False).order_by('-created_at')
    
    if query:
        properties = properties.filter(
            Q(title__icontains=query) | 
            Q(location__icontains=query)
        )
    
    paginator = Paginator(properties, 9)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    return render(request, 'public/property_list.html', {
        'page_obj': page_obj,
        'query': query
    })

def property_detail(request, slug):
    property_obj = get_object_or_404(Property, slug=slug)
    
    from Apps.Administration.auth_utils import get_user_role
    is_user_admin = False
    if request.user.is_authenticated:
        role = get_user_role(request.user)
        is_user_admin = (role == 'admin' or request.user.is_superuser or request.user.is_staff)
        
    if property_obj.is_admin_list and not is_user_admin:
        from django.http import Http404
        raise Http404("Property not found")
    
    if request.method == 'POST':
        # If logged in, prefer profile data; fallback to submitted form values
        if request.user.is_authenticated:
            name = f"{request.user.first_name} {request.user.last_name}".strip() or request.user.username
            email = request.user.email or request.POST.get('email')
            # Agar CustomerProfile model hai to yahan se lo, warna POST se
            phone_number = getattr(getattr(request.user, 'customer_profile', None), 'phone', None) or request.POST.get('phone_number')
        else:
            name = request.POST.get('name')
            email = request.POST.get('email')
            phone_number = request.POST.get('phone_number')

        message = request.POST.get('message')

        phone_clean = (phone_number or '').strip()
        if not phone_clean.isdigit() or len(phone_clean) != 10:
            from django.contrib import messages
            messages.error(request, 'Please enter a valid 10-digit phone number.')
            return redirect('public:property_detail', slug=slug)
        
        agent_profile = AgentProfile.objects.filter(user=property_obj.seller).first()
        
        PropertyInquiry.objects.create(
            related_property=property_obj,
            agent_profile=agent_profile, 
            name=name,
            email=email,
            phone_number=phone_number,
            message=message,
            customer=request.user if request.user.is_authenticated else None,
        )
        
        if property_obj.seller and phone_number:
            lead, created = Lead.objects.get_or_create(
                agent=property_obj.seller,
                phone=phone_number,
                defaults={
                    'name': name or 'Website Visitor',
                    'email': email,
                    'property': property_obj,
                    'source': 'website',
                    'status': 'new',
                }
            )
            if not created:
                pass

        # Send Email and SMS notification to Agent
        try:
            from Apps.Administration.notification_utils import notify_agent_on_inquiry
            notify_agent_on_inquiry(
                property_obj=property_obj,
                customer_name=name,
                customer_email=email,
                customer_phone=phone_number,
                customer_message=message
            )
        except Exception:
            pass
            
        return redirect('public:property_detail', slug=slug)

    return render(request, 'public/property_detail.html', {
        'property': property_obj
    })



def about(request):
    return render(request, 'public/about.html')


def get_client_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0]
    return request.META.get('REMOTE_ADDR')


def send_admin_email_notification(enquiry):
    from django.core.mail import send_mail
    from django.conf import settings
    from django.contrib.auth.models import User
    # pyrefly: ignore [missing-import]
    from Apps.Administration.models import SystemSettings
    from django.db.models import Q
    
    try:
        # Check if notification is enabled in system settings
        enabled_setting = SystemSettings.objects.filter(setting_key='ADMIN_ENQUIRY_NOTIFICATIONS_ENABLED').first()
        is_enabled = getattr(enabled_setting, 'setting_value', 'true').lower() == 'true'
        
        if not is_enabled:
            return
            
        # Get recipient email(s) from SystemSettings or fallback to admin users
        email_setting = SystemSettings.objects.filter(setting_key='ADMIN_NOTIFICATION_EMAIL').first()
        if email_setting and email_setting.setting_value:
            recipients = [email_setting.setting_value.strip()]
        else:
            # Get all active admin/superuser emails
            recipients = list(User.objects.filter(
                Q(is_superuser=True) | Q(groups__name='admin'),
                is_active=True
            ).exclude(email='').values_list('email', flat=True).distinct())
            
        if not recipients:
            recipients = [settings.DEFAULT_FROM_EMAIL or 'admin@hhectare.com']
            
        subject = f"New Website Enquiry #{enquiry.enquiry_id} - {enquiry.full_name}"
        message = f"""
Dear Admin,

You have received a new website enquiry from the contact form.

Enquiry Details:
----------------------------------------
ID: #{enquiry.enquiry_id}
Name: {enquiry.full_name}
Phone: {enquiry.phone_number or 'N/A'}
Email: {enquiry.email or 'N/A'}
Investment Budget: {enquiry.investment_budget or 'N/A'}

Message:
{enquiry.message}

----------------------------------------
To view and manage this enquiry, please log in to the Admin Dashboard:
http://localhost:8000/admin-dashboard/inquiries/{enquiry.id}/

Best regards,
HHectare System
"""
        html_message = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 6px rgba(0,0,0,0.05);">
            <div style="background-color: #0F766E; padding: 20px; text-align: center; color: white;">
                <h2 style="margin: 0; font-family: 'Poppins', sans-serif;">New Website Enquiry</h2>
            </div>
            <div style="padding: 24px; color: #1f2937; line-height: 1.6;">
                <p>Hello Admin,</p>
                <p>A new customer enquiry has been submitted on the website.</p>
                <h3 style="border-bottom: 2px solid #e2e8f0; padding-bottom: 8px; color: #0F766E;">Enquiry Details</h3>
                <table style="width: 100%; border-collapse: collapse; margin-bottom: 20px;">
                    <tr>
                        <td style="padding: 8px 0; font-weight: bold; width: 150px; color: #4b5563;">Enquiry ID:</td>
                        <td style="padding: 8px 0;">#{enquiry.enquiry_id}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; font-weight: bold; color: #4b5563;">Name:</td>
                        <td style="padding: 8px 0;">{enquiry.full_name}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; font-weight: bold; color: #4b5563;">Phone Number:</td>
                        <td style="padding: 8px 0;">{enquiry.phone_number or '-'}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; font-weight: bold; color: #4b5563;">Email Address:</td>
                        <td style="padding: 8px 0;"><a href="mailto:{enquiry.email}" style="color: #0F766E;">{enquiry.email}</a></td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; font-weight: bold; color: #4b5563;">Investment Budget:</td>
                        <td style="padding: 8px 0;">{enquiry.investment_budget or '-'}</td>
                    </tr>
                </table>
                
                <h3 style="border-bottom: 2px solid #e2e8f0; padding-bottom: 8px; color: #0F766E;">Message</h3>
                <div style="background-color: #f8fafc; padding: 16px; border-radius: 6px; border: 1px solid #e2e8f0; white-space: pre-wrap; margin-bottom: 24px; color: #374151;">
                    {enquiry.message}
                </div>
                
                <div style="text-align: center; margin-top: 30px;">
                    <a href="http://localhost:8000/admin-dashboard/inquiries/{enquiry.id}/" style="background-color: #10B981; color: white; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-weight: bold; display: inline-block;">View in Admin Dashboard</a>
                </div>
            </div>
            <div style="background-color: #f8fafc; padding: 15px; text-align: center; font-size: 12px; color: #9ca3af; border-top: 1px solid #e2e8f0;">
                This is an automated notification from HHectare.
            </div>
        </div>
        """
        
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=recipients,
            html_message=html_message,
            fail_silently=True
        )
    except Exception as e:
        pass


def contact(request):
    from django.contrib import messages
    if request.method == 'POST':
        full_name = (request.POST.get('full_name') or '').strip()
        phone = (request.POST.get('phone_number') or '').strip()
        email = (request.POST.get('email') or '').strip()
        budget = request.POST.get('budget')
        message = (request.POST.get('message') or '').strip()

        if not phone.isdigit() or len(phone) != 10:
            messages.error(request, 'Please enter a valid 10-digit phone number.')
            return redirect('public:contact')

        # Clean budget choice placeholder
        budget = request.POST.get('budget') or '-'
        if budget == 'Select Budget Range':
            budget = '-'
            
        while True:
            enquiry_id = f"#{random.randint(10000, 99999)}"
            if not ContactInquiry.objects.filter(enquiry_id=enquiry_id).exists():
                break

        enquiry = ContactInquiry.objects.create(
            # enquiry_id=enquiry_id,
            full_name=full_name,
            phone=phone,
            email=email,
            budget=budget,
            message=message,
            # ip_address=get_client_ip(request),
            # user_agent=request.META.get('HTTP_USER_AGENT', ''),
        )
        
        # Trigger email notification
        send_admin_email_notification(enquiry)
        
        messages.success(request, 'Thank you! Your enquiry has been submitted. Our team will get back to you shortly.')
        return redirect('public:contact')
        
    return render(request, 'public/contact.html')

def career(request):
    return render(request, 'public/career.html')

@never_cache
def agents(request):
    """
    Public agents listing page with search filters
    """
    # Get all agents with profiles and real review aggregates
    from django.db.models import Avg, Count
    agents_list = AgentProfile.objects.select_related('user').annotate(
        avg_rating=Avg('reviews__rating'),
        review_count=Count('reviews', distinct=True),
    )
    
    # Search filters
    search_query = request.GET.get('search', '')
    location = request.GET.get('location', '')
    specialization = request.GET.get('specialization', '')
    languages = request.GET.get('languages', '')
    sort_by = request.GET.get('sort_by', 'relevance')
    
    # Apply filters
    if search_query:
        agents_list = agents_list.filter(user__username__icontains=search_query)
    
    if location:
        loc_parts = [p.strip() for p in location.split(',') if p.strip() and p.strip().lower() not in ('in', 'india')]
        if not loc_parts:
            loc_parts = [location.strip()]
        loc_q = Q()
        for part in loc_parts:
            loc_q |= (
                Q(territory__icontains=part) |
                Q(city__icontains=part) |
                Q(state__icontains=part) |
                Q(address__icontains=part) |
                Q(bio__icontains=part)
            )
        agents_list = agents_list.filter(loc_q)
    
    if specialization:
        agents_list = agents_list.filter(bio__icontains=specialization)
    
    if languages:
        agents_list = agents_list.filter(bio__icontains=languages)

    sort_options = {
        'relevance': ('-created_at',),
        'rating_high': ('-avg_rating', '-created_at'),
        'rating_low': ('avg_rating', '-created_at'),
        'experience_high': ('-experience_years', '-created_at'),
    }
    if sort_by not in sort_options:
        sort_by = 'relevance'
    agents_list = agents_list.order_by(*sort_options[sort_by])
    
    # Pagination
    paginator = Paginator(agents_list, 9)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Popular searches
    popular_searches = [
        'Bangalore', 'Chennai', 'Hyderabad', 'Mumbai', 'Pune',
        'Farmland', 'Agricultural Land', 'Plantation', 'Investment'
    ]
    
    return render(request, 'public/agents.html', {
        'page_obj': page_obj,
        'search_query': search_query,
        'location': location,
        'specialization': specialization,
        'languages': languages,
        'sort_by': sort_by,
        'popular_searches': popular_searches,
    })

def nri(request):
    return render(request, 'public/nri.html')

def subscription_plans(request):
    """
    Subscription plans page for agents.
    Displays pricing tiers and billing options.
    """
    from Apps.Subscriptions.models import SubscriptionPlan
    
    plans = SubscriptionPlan.objects.prefetch_related('features', 'pricing_options').filter(is_active=True).order_by('display_order')
    
    # 1. Prepare Compare Features Matrix
    CATEGORIES = {
        'Listings & Content': ['Active Listings', 'Featured Listings', 'Images per Property', 'Videos', 'Brochure Upload'],
        'Visibility & Growth': ['Search Priority', 'Agent Badge', 'Property Analytics'],
        'Lead Management': ['Buyer Inquiries', 'WhatsApp Leads', 'Lead Management'],
        'Team & Support': ['Team Members', 'Support']
    }
    
    all_feature_names = []
    for plan in plans:
        for f in plan.features.all():
            if f.feature.name not in all_feature_names:
                all_feature_names.append(f.feature.name)
                
    categorized_matrix = {cat: [] for cat in CATEGORIES.keys()}
    categorized_matrix['Other Features'] = []
    
    for f_name in all_feature_names:
        row = {'name': f_name, 'values': []}
        for plan in plans:
            pf = next((f for f in plan.features.all() if f.feature.name == f_name), None)
            if pf:
                row['values'].append({'is_available': pf.is_available, 'value': pf.feature_value})
            else:
                row['values'].append({'is_available': False, 'value': None})
                
        found_cat = 'Other Features'
        for cat, features in CATEGORIES.items():
            if any(f.lower() in f_name.lower() for f in features):
                found_cat = cat
                break
        categorized_matrix[found_cat].append(row)
        
    categorized_matrix = {k: v for k, v in categorized_matrix.items() if v}
        
    # 2. Prepare Billing Comparison Matrix
    billing_cycles = [
        ('1M', '1 Month'),
        ('3M', '3 Months(Save 10%)'),
        ('6M', '6 Months(Save 15%)'),
        ('12M', '12 Months(Save 20%)'),
    ]
    
    billing_matrix = []
    for plan in plans:
        row = {'plan_name': plan.name, 'prices': []}
        for code, label in billing_cycles:
            pricing = next((p for p in plan.pricing_options.all() if p.billing_cycle == code), None)
            row['prices'].append(pricing)
        billing_matrix.append(row)
    
    return render(request, 'public/subscription/subscription.html', {
        'plans': plans,
        'categorized_matrix': categorized_matrix,
        'billing_cycles': billing_cycles,
        'billing_matrix': billing_matrix,
    })

def property_management(request):
    return render(request, 'public/subscription/property_management.html')

def agent_profile(request, agent_id=None):
    """
    Public agent profile page with detailed information,
    listed properties, and reviews.
    """
    from django.shortcuts import get_object_or_404
    from Apps.Agent.models import AgentReview
    from django.utils import timezone
    import datetime

    # Get agent profile
    agent = get_object_or_404(AgentProfile, id=agent_id)

    # Get agent's listed properties (active and approved)
    agent_properties = Property.objects.filter(
        seller=agent.user,
        is_active=True,
        status='approved',
        show_to_public=True,
        is_admin_list=False
    ).prefetch_related('images').order_by('-created_at')

    # Calculate statistics
    active_listings = agent_properties.count()
    properties_sold = agent.user.bookings.count() if hasattr(agent.user, 'bookings') else 0
    years_experience = agent.experience_years or 0

    # Get all reviews (no status filtering)
    reviews = agent.reviews.all().order_by('-created_at')

    # Calculate average rating
    reviews_list = list(reviews)
    if reviews_list:
        avg_rating = sum(review.rating for review in reviews_list) / len(reviews_list)
        rating = round(avg_rating, 1)
    else:
        rating = 0

    # Calculate rating distribution
    rating_distribution = {5: 0, 4: 0, 3: 0, 2: 0, 1: 0}
    for review in reviews_list:
        if review.rating in rating_distribution:
            rating_distribution[review.rating] += 1

    # Calculate percentages for distribution
    total_reviews_count = len(reviews_list)
    rating_percentages = {}
    for star in [5, 4, 3, 2, 1]:
        if total_reviews_count > 0:
            rating_percentages[star] = (rating_distribution[star] / total_reviews_count) * 100
        else:
            rating_percentages[star] = 0

    response_rate = 95  # Default response rate

    context = {
        'agent': agent,
        'agent_properties': agent_properties,
        'active_listings': active_listings,
        'properties_sold': properties_sold,
        'years_experience': years_experience,
        'rating': rating,
        'response_rate': response_rate,
        'reviews': reviews,
        'rating_distribution': rating_distribution,
        'rating_percentages': rating_percentages,
        'review_submission_token': uuid.uuid4(),
    }

    return render(request, 'public/agent_profile.html', context)


def submit_agent_review(request, agent_id):
    """
    Handle review submission for an agent
    """
    from django.shortcuts import get_object_or_404, redirect
    from Apps.Agent.models import AgentReview
    from django.contrib import messages

    agent = get_object_or_404(AgentProfile, id=agent_id)

    if request.method == 'POST':
        reviewer_name = (request.POST.get('reviewer_name') or '').strip()
        reviewer_email = (request.POST.get('reviewer_email') or '').strip()
        reviewer_phone = (request.POST.get('reviewer_phone') or '').strip()
        rating = request.POST.get('rating')
        review_text = (request.POST.get('review_text') or '').strip()

        # Validate required fields
        if not reviewer_name or not rating or not review_text:
            messages.error(request, 'Please fill in all required fields.')
            return redirect('public:agent_profile', agent_id=agent.id)

        try:
            rating = int(rating)
            if rating < 1 or rating > 5:
                messages.error(request, 'Rating must be between 1 and 5.')
                return redirect('public:agent_profile', agent_id=agent.id)
        except ValueError:
            messages.error(request, 'Invalid rating.')
            return redirect('public:agent_profile', agent_id=agent.id)

        review_data = {
            'agent': agent,
            'reviewer_name': reviewer_name,
            'reviewer_email': reviewer_email,
            'reviewer_phone': reviewer_phone,
            'rating': rating,
            'review_text': review_text,
        }
        submission_token = request.POST.get('submission_token')
        parsed_submission_token = None
        if submission_token:
            try:
                parsed_submission_token = uuid.UUID(submission_token)
            except ValueError:
                messages.error(request, 'Invalid review submission. Please try again.')
                return redirect('public:agent_profile', agent_id=agent.id)
        review_fingerprint = AgentReview.make_review_fingerprint(
            agent.pk,
            reviewer_name,
            reviewer_email,
            reviewer_phone,
            rating,
            review_text,
        )
        _, created = AgentReview.objects.get_or_create(
            review_fingerprint=review_fingerprint,
            defaults={
                **review_data,
                'submission_token': parsed_submission_token,
            },
        )

        if created:
            messages.success(request, 'Thank you for your review!')
        else:
            messages.info(request, 'This review has already been submitted.')
        return redirect('public:agent_profile', agent_id=agent.id)

    return redirect('public:agent_profile', agent_id=agent.id)


def robots_txt(request):
    """
    Dynamic robots.txt for HHectare with sitemap URL and private-area exclusions.
    """
    # Build the sitemap URL dynamically based on the current request
    scheme = 'https' if request.is_secure() else 'http'
    host = request.get_host()
    sitemap_url = f"{scheme}://{host}/sitemap.xml"

    robots_content = f"""# HHectare robots.txt
User-agent: *
Allow: /

Disallow: /admin/
Disallow: /accounts/
Disallow: /dashboard/
Disallow: /api/
Disallow: /auth/
Disallow: /customer/
Disallow: /investor/
Disallow: /agent/
Disallow: /admin-dashboard/
Disallow: /subscriptions/
Disallow: /django-admin/

Sitemap: {sitemap_url}
"""

    return HttpResponse(robots_content, content_type='text/plain')


@user_passes_test(staff_required)
def import_location_data_view(request):
    """Read Apps/Administration/location_data_without_id.csv and upsert rows into LocationData."""
    from import_location_data import import_location_data

    result = import_location_data()
    status = 200 if result['success'] else 400
    return JsonResponse(result, status=status)


def blogs_page(request):
    """
    Renders the Blogs page.
    RESTRICTED: Only fetches from the configured company's RSS feed in settings.py.
    """
    import xml.etree.ElementTree as ET
    import urllib.request
    from urllib.parse import urlparse
    from django.conf import settings

    cms_base = getattr(settings, 'INSIGHT_CMS_BASE_URL', 'http://127.0.0.1:8000').rstrip('/')
    company_slug = getattr(settings, 'INSIGHT_CMS_COMPANY_SLUG', 'hd-reality')
    company_rss_url = f"{cms_base}/company/{company_slug}/rss/"

    # Allowed domains whitelist
    ALLOWED_RSS_DOMAINS = [
        '127.0.0.1',
        'localhost',
        'heydayrealty.com',
        'www.heydayrealty.com',
    ]

    rss_url = company_rss_url
    blogs = []
    feed_title = "Blogs & News"
    error_message = None

    parsed = urlparse(rss_url)
    hostname = parsed.hostname or ''
    if hostname not in ALLOWED_RSS_DOMAINS:
        error_message = "Access denied: Only authorized company blogs are allowed."
    else:
        try:
            req = urllib.request.Request(
                rss_url,
                headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
            )
            with urllib.request.urlopen(req, timeout=5) as response:
                xml_data = response.read()
                root = ET.fromstring(xml_data)

                channel = root.find('channel')
                if channel is not None:
                    title_elem = channel.find('title')
                    if title_elem is not None and title_elem.text:
                        feed_title = title_elem.text

                    for item in channel.findall('item'):
                        title = item.findtext('title', 'No Title')
                        link = item.findtext('link', '#')
                        pub_date = item.findtext('pubDate', '')
                        description = item.findtext('description', '')

                        image_url = ''
                        enclosure = item.find('enclosure')
                        if enclosure is not None and enclosure.get('type', '').startswith('image'):
                            image_url = enclosure.get('url', '')

                        blogs.append({
                            'title': title,
                            'link': link,
                            'pub_date': pub_date,
                            'description': description,
                            'image_url': image_url or 'https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=800&q=80'
                        })
        except Exception as e:
            error_message = f"Could not load blogs: {str(e)}"

    return render(request, 'public/blogs.html', {
        'blogs': blogs,
        'feed_title': feed_title,
        'rss_url': rss_url,
        'company_slug': company_slug,
        'cms_base_url': cms_base,
        'error_message': error_message
    })


def blog_detail_page(request, slug):
    """
    Renders individual Blog details on HeyDay Realty (Port 8001)
    dynamically loaded from InsightCMS using settings configuration.
    Includes live Comment section and submission support.
    """
    import xml.etree.ElementTree as ET
    import urllib.request
    import json
    import re
    from django.conf import settings
    from django.contrib import messages

    cms_base = getattr(settings, 'INSIGHT_CMS_BASE_URL', 'http://127.0.0.1:8000').rstrip('/')
    company_slug = getattr(settings, 'INSIGHT_CMS_COMPANY_SLUG', 'hd-reality')
    cms_blog_url = f"{cms_base}/blog/{slug}/"
    rss_url = f"{cms_base}/company/{company_slug}/rss/"
    comments_api_url = f"{cms_base}/blogs/{slug}/comments/api/"
    comments_submit_url = f"{cms_base}/blogs/{slug}/comments/submit/"

    # Handle Comment Submission / Deletion from HeyDay
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'delete':
            comment_id = request.POST.get('comment_id')
            if comment_id:
                try:
                    payload = json.dumps({
                        'action': 'delete',
                        'comment_id': comment_id,
                    }).encode('utf-8')
                    req_del = urllib.request.Request(
                        comments_submit_url,
                        data=payload,
                        headers={'Content-Type': 'application/json', 'User-Agent': 'HeyDay-Client/1.0'}
                    )
                    with urllib.request.urlopen(req_del, timeout=5) as resp:
                        resp_data = json.loads(resp.read().decode('utf-8'))
                        if resp_data.get('success'):
                            messages.success(request, 'Comment deleted successfully.')
                        else:
                            messages.error(request, resp_data.get('error', 'Could not delete comment.'))
                except Exception as e:
                    messages.error(request, f'Failed to delete comment: {str(e)}')
            return redirect(request.path + '#comments')

        author_name = request.POST.get('author_name', '').strip()
        author_email = request.POST.get('author_email', '').strip()
        content = request.POST.get('content', '').strip()
        parent_id = request.POST.get('parent_id')

        # Auto-detect if user is logged in, else use form input
        if not author_name:
            if request.user.is_authenticated:
                author_name = (request.user.get_full_name() or request.user.first_name or request.user.username).strip()
                if not author_email:
                    author_email = (request.user.email or '').strip()
            else:
                author_name = 'Reader'

        if content:
            try:
                payload = json.dumps({
                    'author_name': author_name,
                    'author_email': author_email,
                    'content': content,
                    'parent_id': parent_id if parent_id else None,
                }).encode('utf-8')
                req_post = urllib.request.Request(
                    comments_submit_url,
                    data=payload,
                    headers={'Content-Type': 'application/json', 'User-Agent': 'HeyDay-Client/1.0'}
                )
                with urllib.request.urlopen(req_post, timeout=5) as resp:
                    resp_data = json.loads(resp.read().decode('utf-8'))
                    if resp_data.get('success'):
                        messages.success(request, resp_data.get('message', 'Your comment has been submitted and is awaiting approval.'))
                    else:
                        messages.error(request, resp_data.get('error', 'Could not post comment.'))
            except Exception as e:
                messages.error(request, f'Failed to post comment: {str(e)}')
        else:
            messages.error(request, 'Please fill in both Name and Comment.')
        return redirect(request.path + '#comments')

    blog = {
        'title': slug.replace('-', ' ').title(),
        'slug': slug,
        'author': 'Sham Sr',
        'pub_date': '',
        'description': '',
        'image_url': '',
        'body_html': '',
    }

    # 1. Fetch live full rich HTML body from the CMS page
    try:
        req = urllib.request.Request(
            cms_blog_url,
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        )
        with urllib.request.urlopen(req, timeout=4) as response:
            html = response.read().decode('utf-8')

            title_m = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', html)
            if title_m:
                blog['title'] = title_m.group(1).strip()

            desc_m = re.search(r'<p class="text-secondary mb-0 border-start[^>]*>([\s\S]*?)</p>', html)
            if desc_m:
                blog['description'] = desc_m.group(1).strip()

            img_m = re.search(r'<div class="bp-detail-image-box[^\"]*">(?:[\s\S]*?)<img[^>]+src=[\"\']([^\"\']+)[\"\']', html)
            if img_m:
                img_url = img_m.group(1)
                if img_url.startswith('/'):
                    img_url = cms_base + img_url
                blog['image_url'] = img_url

            author_m = re.search(r'By <strong>([\s\S]*?)</strong>', html)
            if author_m:
                blog['author'] = author_m.group(1).strip()

            date_m = re.search(r'Published on\s*([A-Za-z0-9, ]+)', html)
            if date_m:
                blog['pub_date'] = date_m.group(1).strip()

            body_start = html.find('class="blog-content')
            if body_start != -1:
                content_open = html.find('>', body_start) + 1
                content_close = html.find('<!-- Tags', content_open)
                if content_close == -1:
                    content_close = html.find('<!-- ─── Comments', content_open)
                if content_close == -1:
                    content_close = html.find('</main>', content_open)

                body_chunk = html[content_open:content_close].strip()
                if body_chunk.endswith('</div>'):
                    body_chunk = body_chunk[:-6].strip()

                # Fix relative media and static URLs
                body_chunk = body_chunk.replace('src="/media/', f'src="{cms_base}/media/')
                body_chunk = body_chunk.replace('src="/static/', f'src="{cms_base}/static/')
                blog['body_html'] = body_chunk

    except Exception as e:
        print(f"Direct CMS fetch fallback to RSS: {e}")

    # 2. Fallback to RSS metadata if needed
    if not blog['body_html'] or not blog['image_url']:
        try:
            req_rss = urllib.request.Request(
                rss_url,
                headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
            )
            with urllib.request.urlopen(req_rss, timeout=4) as response:
                xml_data = response.read()
                root = ET.fromstring(xml_data)
                channel = root.find('channel')
                if channel is not None:
                    for item in channel.findall('item'):
                        link = item.findtext('link', '')
                        item_slug = link.strip('/').split('/')[-1] if link else ''
                        if item_slug == slug or slug in link:
                            if not blog['title'] or blog['title'] == slug.replace('-', ' ').title():
                                blog['title'] = item.findtext('title', blog['title'])
                            if not blog['pub_date']:
                                blog['pub_date'] = item.findtext('pubDate', '')
                            if not blog['description']:
                                blog['description'] = item.findtext('description', '')
                            if not blog['image_url']:
                                enclosure = item.find('enclosure')
                                if enclosure is not None:
                                    blog['image_url'] = enclosure.get('url', '')
                            break
        except Exception as e:
            print(f"RSS fallback error: {e}")

    # 3. Fetch Live Approved Comments from CMS
    comments = []
    comments_count = 0
    allow_comments = True
    try:
        req_comments = urllib.request.Request(
            comments_api_url,
            headers={'User-Agent': 'HeyDay-Client/1.0'}
        )
        with urllib.request.urlopen(req_comments, timeout=4) as resp:
            comments_data = json.loads(resp.read().decode('utf-8'))
            if comments_data.get('success'):
                allow_comments = comments_data.get('allow_comments', True)
                comments = comments_data.get('comments', [])
                comments_count = comments_data.get('count', 0)
    except Exception as e:
        print(f"Failed to fetch live comments: {e}")

    blog['allow_comments'] = allow_comments

    return render(request, 'public/blog_detail.html', {
        'blog': blog,
        'comments': comments,
        'comments_count': comments_count,
        'allow_comments': allow_comments,
        'cms_base_url': cms_base,
    })
