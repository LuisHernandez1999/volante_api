"""Testes da camada de aplicação — services (escrita) e selectors (leitura)."""
from __future__ import annotations

from django.test import TestCase, override_settings

from steering.application import selectors, services
from steering.domain import Severity
from steering.infrastructure.models import FatigueEvent, SteeringDeviceState


class ServicesTests(TestCase):
    def test_process_event_alert_aciona_e_conta(self):
        _ev, state = services.process_fatigue_event(
            {"event": "fatigue_alert", "severity": "alert", "consecutive_frames": 35},
        )
        self.assertTrue(state.vibrating)
        self.assertEqual(state.total_alerts, 1)
        self.assertEqual(FatigueEvent.objects.count(), 1)

    def test_recovery_para_o_volante(self):
        services.simulate_event(Severity.ALERT, 40)
        self.assertTrue(SteeringDeviceState.load().vibrating)
        services.process_fatigue_event({"event": "fatigue_recovery", "frame_index": 5})
        state = SteeringDeviceState.load()
        self.assertFalse(state.vibrating)
        self.assertEqual(state.severity, Severity.NORMAL)

    def test_reset_device(self):
        services.simulate_event(Severity.ALERT, 40)
        state = services.reset_device()
        self.assertFalse(state.vibrating)
        self.assertEqual(state.intensity, 0.0)
        self.assertIsNone(state.last_event_at)

    def test_state_heartbeat_atualiza_volante_sem_virar_historico(self):
        # Heartbeats de "state" movem o volante ao vivo mas não viram histórico.
        ev, state = services.process_fatigue_event(
            {"event": "state", "severity": "alert", "consecutive_frames": 30},
        )
        self.assertIsNone(ev)
        self.assertTrue(state.vibrating)
        self.assertEqual(FatigueEvent.objects.count(), 0)
        self.assertEqual(state.total_alerts, 0)  # só ALERT (transição) conta

    def test_payload_lixo_e_saneado_pelos_utils(self):
        # Chamando o service direto (sem o serializer), os utils evitam crash.
        _ev, state = services.process_fatigue_event(
            {"event": "fatigue_alert", "severity": "alert", "ear": "abc", "consecutive_frames": None},
        )
        self.assertEqual(state.last_event.ear, 0.0)
        self.assertEqual(state.last_event.consecutive_frames, 0)


class SelectorsTests(TestCase):
    def test_recent_events_respeita_limite(self):
        for _ in range(5):
            services.simulate_event(Severity.ALERT, 30)
        self.assertEqual(len(selectors.recent_events(3)), 3)
        self.assertEqual(len(selectors.recent_events(999)), 5)

    def test_get_device_state_cria_singleton(self):
        state = selectors.get_device_state()
        self.assertEqual(state.pk, SteeringDeviceState.SINGLETON_ID)


class StaleStateTests(TestCase):
    def test_volante_esfria_sem_eventos(self):
        services.simulate_event(Severity.ALERT, 40)
        with override_settings(STEERING_EVENT_TTL_SECONDS=-1):
            # TTL negativo força a condição de "stale" imediatamente.
            state = SteeringDeviceState.load()
            self.assertTrue(state.is_stale)
            self.assertEqual(state.effective_severity, Severity.NORMAL)
            self.assertEqual(state.effective_intensity, 0.0)
            self.assertEqual(state.effective_severity_display, "Normal")
