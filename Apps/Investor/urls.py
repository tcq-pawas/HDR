from django.urls import path
from . import views
from .dashboard_views import (
    InvestorDashboardView, InvestorProfileView, InvestorInvestmentsView,
    InvestorROIDataView, InvestorDocumentsView,
    InvestmentDetailView, InvestmentROIView
)

app_name = 'investor'

urlpatterns = [
    # Dashboard
    path('dashboard/', InvestorDashboardView.as_view(), name='dashboard'),
    path('profile/', InvestorProfileView.as_view(), name='profile-page'),
    path('investments/', InvestorInvestmentsView.as_view(), name='investments-page'),
    path('investments/<int:investment_id>/', InvestmentDetailView.as_view(), name='investment-detail'),
    path('investments/<int:investment_id>/roi/', InvestmentROIView.as_view(), name='investment-roi'),
    path('roi-data/', InvestorROIDataView.as_view(), name='roi-data-page'),
    path('documents/', InvestorDocumentsView.as_view(), name='documents-page'),
]
