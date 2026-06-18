"""Testes da camada de interface — fluxo HTTP fim-a-fim (DRF)."""
from __future__ import annotations

from django.urls import reverse
from rest_framework.test import APITestCase

from steering.domain import Severity, VibrationPattern
from steering.infrastructure.models import FatigueEvent, SteeringDeviceState


class IngestApiTests(APITestCase):
    def test_evento_alert_aciona_volante(self):
        url = reverse("steering:ingest-event")
        payload = {
            "event": "fatigue_alert", "severity": "alert",
            "ear": 0.14, "mar": 0.7, "consecutive_frames": 35, "frame_index": 99,
        }
        resp = self.client.post(url, payload, format="json")
        self.assertEqual(resp.status_code, 202)
        device = resp.data["device"]
        self.assertTrue(device["vibrating"])
        self.assertEqual(device["pattern"], VibrationPattern.CONTINUOUS)
        self.assertEqual(FatigueEvent.objects.count(), 1)
        self.assertEqual(SteeringDeviceState.load().total_alerts, 1)

    def test_state_endpoint_reflete_efetivo(self):
        self.client.post(
            reverse("steering:device-simulate"),
            {"severity": "warning", "consecutive_frames": 20}, format="json",
        )
        resp = self.client.get(reverse("steering:device-state"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["severity"], Severity.WARNING)
        self.assertTrue(resp.data["vibrating"])

    def test_history_endpoint(self):
        for _ in range(3):
            self.client.post(reverse("steering:device-simulate"), {"severity": "alert"}, format="json")
        resp = self.client.get(reverse("steering:event-history"), {"limit": 2})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 2)

    def test_payload_extra_e_preservado_no_raw(self):
        url = reverse("steering:ingest-event")
        self.client.post(url, {"event": "fatigue_alert", "severity": "alert", "quality_ok": True}, format="json")
        ev = FatigueEvent.objects.first()
        self.assertIn("quality_ok", ev.raw)

    def test_payload_vazio_usa_defaults(self):
        resp = self.client.post(reverse("steering:ingest-event"), {}, format="json")
        self.assertEqual(resp.status_code, 202)

    def test_tipo_invalido_e_rejeitado(self):
        resp = self.client.post(reverse("steering:ingest-event"), {"ear": "abc"}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_reset_endpoint(self):
        self.client.post(reverse("steering:device-simulate"), {"severity": "alert"}, format="json")
        resp = self.client.post(reverse("steering:device-reset"))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.data["device"]["vibrating"])

    def test_dashboard_renderiza(self):
        resp = self.client.get(reverse("steering:dashboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "VOLANTE HÁPTICO")
