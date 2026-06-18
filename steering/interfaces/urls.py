"""Rotas do app steering (camada de interface)."""
from __future__ import annotations

from django.urls import path

from steering.interfaces import views

app_name = "steering"

urlpatterns = [
    # Frontend
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("api/events", views.IngestEventView.as_view(), name="ingest-event"),
    path("api/events/history", views.EventHistoryView.as_view(), name="event-history"),
    path("api/device/state", views.DeviceStateView.as_view(), name="device-state"),
    path("api/device/simulate", views.SimulateView.as_view(), name="device-simulate"),
    path("api/device/reset", views.ResetView.as_view(), name="device-reset"),
    path("api/health", views.HealthView.as_view(), name="health"),
]
