"""
URL Configuration — api/urls.py
"""

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from api.views import (
    CompanyViewSet,
    ScoreListView,
    ScoreLeaderboardView,
    SectorSummaryView,
    SectorCompaniesView,
)

router = DefaultRouter()
router.register(r"companies", CompanyViewSet, basename="company")

urlpatterns = [
    # Company CRUD + nested actions (pl, bs, cf, analysis, score, docs, full)
    path("", include(router.urls)),

    # Scores
    path("scores/",             ScoreListView.as_view(),        name="score-list"),
    path("scores/leaderboard/", ScoreLeaderboardView.as_view(), name="score-leaderboard"),

    # Sectors
    path("sectors/",                          SectorSummaryView.as_view(),  name="sector-summary"),
    path("sectors/<str:sector>/companies/",   SectorCompaniesView.as_view(),name="sector-companies"),
]
