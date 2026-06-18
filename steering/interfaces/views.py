"""Views — API REST (DRF) + a página do dashboard.

Controllers finos: autenticam (opcionalmente via X-API-Key), validam com os
serializers e delegam toda a regra para a camada de aplicação
(``steering.application``).
"""
from __future__ import annotations

from django.conf import settings
from django.views.generic import TemplateView
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from steering.application import selectors, services
from steering.interfaces.serializers import (
    FatigueEventSerializer,
    IncomingEventSerializer,
    SimulateSerializer,
    SteeringDeviceStateSerializer,
)
from steering.shared.utils import coerce_int


class ApiKeyMixin:
    """Exige header ``X-API-Key`` quando ``STEERING_API_KEY`` está configurada.

    Compatível com o esquema de chave do detector de fadiga. Se a chave não
    estiver setada (default em dev), a API fica aberta.
    """

    def _check_api_key(self, request) -> Response | None:
        expected = settings.STEERING_API_KEY
        if not expected:
            return None
        provided = request.headers.get("X-API-Key")
        if provided != expected:
            return Response(
                {"detail": "X-API-Key ausente ou inválida."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        return None


class IngestEventView(ApiKeyMixin, APIView):
    """POST /api/events — recebe um evento do detector e aciona o volante.

    Espelha o contrato do ``HttpWebhookSink``: aceita exatamente o JSON que o
    detector já posta. Basta apontar ``--dashboard http://host:porta`` (ou
    ``http_webhook.url``) para cá.
    """

    def post(self, request):
        denied = self._check_api_key(request)
        if denied is not None:
            return denied
        serializer = IncomingEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _event, state = services.process_fatigue_event(serializer.validated_data)
        body = SteeringDeviceStateSerializer(state).data
        return Response({"status": "accepted", "device": body}, status=status.HTTP_202_ACCEPTED)


class DeviceStateView(APIView):
    """GET /api/device/state — estado atual do volante (alvo do polling)."""

    def get(self, request):
        state = selectors.get_device_state()
        return Response(SteeringDeviceStateSerializer(state).data)


class EventHistoryView(ListAPIView):
    """GET /api/events/history — últimos eventos recebidos."""

    serializer_class = FatigueEventSerializer

    def get_queryset(self):
        limit = coerce_int(self.request.query_params.get("limit"), selectors.DEFAULT_HISTORY_LIMIT)
        return selectors.recent_events(limit)


class SimulateView(ApiKeyMixin, APIView):
    """POST /api/device/simulate — gera um evento sintético (botões do dashboard)."""

    def post(self, request):
        denied = self._check_api_key(request)
        if denied is not None:
            return denied
        serializer = SimulateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _event, state = services.simulate_event(
            severity=serializer.validated_data["severity"],
            consecutive_frames=serializer.validated_data["consecutive_frames"],
        )
        return Response(
            {"status": "simulated", "device": SteeringDeviceStateSerializer(state).data},
            status=status.HTTP_202_ACCEPTED,
        )


class ResetView(ApiKeyMixin, APIView):
    """POST /api/device/reset — força o volante para repouso."""

    def post(self, request):
        denied = self._check_api_key(request)
        if denied is not None:
            return denied
        state = services.reset_device()
        return Response({"status": "reset", "device": SteeringDeviceStateSerializer(state).data})


class HealthView(APIView):
    """GET /api/health — liveness simples."""

    def get(self, request):
        state = selectors.get_device_state()
        return Response({
            "ok": True,
            "vibrating": state.effective_vibrating,
            "severity": state.effective_severity,
            "auth_required": settings.STEERING_API_KEY is not None,
        })


class DashboardView(TemplateView):
    """GET / — cockpit do volante (frontend)."""

    template_name = "steering/dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["auth_required"] = settings.STEERING_API_KEY is not None
        return ctx
