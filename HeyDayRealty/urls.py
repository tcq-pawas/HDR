"""
URL configuration for HeyDayRealty project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView
from django.http import JsonResponse, HttpResponse
import os
from Apps.PublicPage.sitemaps import PropertySitemap, StaticViewSitemap, AgentProfileSitemap
from Apps.Organization.views import create_account as create_account_from_invitation
from Apps.Administration.api_auth_views import JWTLoginView, JWTRefreshView, CredCheckExistenceView

# Django Admin branding
admin.site.site_header = "HHectare Administration"
admin.site.site_title = "HHectare Admin Portal"
admin.site.index_title = "Welcome to HHectare Dashboard"


def service_worker(request):
    sw_path = os.path.join(settings.BASE_DIR, 'static', 'sw.js')
    with open(sw_path, 'r') as f:
        return HttpResponse(f.read(), content_type='application/javascript')

def health_check(request):
    """Health check endpoint for Docker healthcheck"""
    return JsonResponse({'status': 'healthy'}, status=200)

# Sitemap configuration
sitemaps = {
    'properties': PropertySitemap,
    'agents': AgentProfileSitemap,
    'static': StaticViewSitemap,
}

urlpatterns = [
    # Health check endpoint for Docker healthcheck
    path('health/', health_check),
    path('sw.js', service_worker, name='service-worker'),
    
    # Sitemap
    path('sitemap.xml', sitemap, {'sitemaps': sitemaps}, name='django.contrib.sitemaps.views.sitemap'),
    
    # Smart dashboard entry point (must be first) - role-aware universal entry point
    path('dashboard/', include('Apps.Administration.smart_dashboard_urls')),
    
    # Authentication (must be first)
    path('auth/', include(('Apps.Administration.auth_urls', 'auth'), namespace='auth')),

    # Agent invitation onboarding (public)
    path(
        'create-account/<str:token>/',
        create_account_from_invitation,
        name='create-account',
    ),
    
    # Admin interface (Django admin)
    path('django-admin/', admin.site.urls),

    # API Documentation (Swagger/ReDoc)
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),

    # Public REST API — properties, agents, contact, enquiries
    path('api/v1/', include(('Apps.PublicPage.api_urls', 'public_api'), namespace='public_api')),
    path('api/v1/', include(('Apps.Agent.api_urls', 'agent_api'), namespace='agent_api')),
    path('api/v1/subscriptions/', include(('Apps.Subscriptions.api_urls', 'subscription_api'), namespace='subscription_api')),
    path('api/v1/customer/', include(('Apps.Customer.api_urls', 'customer_api'), namespace='customer_api')),

    # Credentials API — JWT access/refresh tokens (tagged "Cred" in Swagger)
    path('api/cred/token/', JWTLoginView.as_view(), name='cred-token'),
    path('api/cred/token/refresh/', JWTRefreshView.as_view(), name='cred-token-refresh'),
    path('api/cred/check-existence/', CredCheckExistenceView.as_view(), name='cred-check-existence'),
    
    # Public-facing pages (view-only)
    path('', include(('Apps.PublicPage.urls', 'public'), namespace='public')),
    
    # Buy and Sell modules
    path('buy/', include(('Apps.buy.urls', 'buy'), namespace='buy')),
    path('sell/', include(('Apps.sell.urls', 'sell'), namespace='sell')),
    
    # Agent Dashboard
    path('agent/', include(('Apps.Agent.urls', 'agent'), namespace='agent')),
    
    # Role-based dashboards (with unique prefixes and strict access control)
    path('customer/', include(('Apps.Customer.urls', 'customer'), namespace='customer')),
    path('investor/', include(('Apps.Investor.urls', 'investor'), namespace='investor')),
    path('admin-dashboard/', include(('Apps.Administration.urls', 'admin_dash'), namespace='admin_dash')),
    path('subscriptions/', include(('Apps.Subscriptions.urls', 'subscriptions'), namespace='subscriptions')),
    path('organization/', include(('Apps.Organization.urls', 'organization'), namespace='organization')),
    
    path('admin-dashboard/subscriptions/', include('Apps.Subscriptions.urls')),
]

# Custom error handlers for unauthorized access
handler403 = 'Apps.Administration.auth_views.unauthorized_access'

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)