from django.urls import path
from core.views import HomeView, CompanyListView, CompanyDetailView, SectorView

urlpatterns = [
    path("",                       HomeView.as_view(),         name="home"),
    path("companies/",             CompanyListView.as_view(),  name="company-list"),
    path("companies/<str:symbol>/",CompanyDetailView.as_view(),name="company-detail"),
    path("sectors/",               SectorView.as_view(),       name="sectors"),
]
