"""Testes da camada de domínio — regras puras, sem banco (SimpleTestCase)."""
from __future__ import annotations

from django.test import SimpleTestCase

from steering.domain import Severity, VibrationPattern, vibration


class DomainVibrationTests(SimpleTestCase):
    def test_normal_nao_vibra(self):
        prof = vibration.build_profile(Severity.NORMAL, 0)
        self.assertEqual(prof.intensity, 0.0)
        self.assertFalse(prof.vibrating)
        self.assertEqual(prof.pattern, VibrationPattern.OFF)

    def test_alert_satura_intensidade(self):
        baixo = vibration.intensity_for(Severity.ALERT, 0)
        alto = vibration.intensity_for(Severity.ALERT, 100)
        self.assertGreater(alto, baixo)
        self.assertAlmostEqual(alto, 1.0, places=2)

    def test_warning_e_pulsado(self):
        self.assertEqual(vibration.pattern_for(Severity.WARNING), VibrationPattern.PULSE)

    def test_frequencia_proporcional(self):
        self.assertEqual(vibration.frequency_for(0.0), 0.0)
        self.assertGreater(vibration.frequency_for(1.0), vibration.frequency_for(0.3))

    def test_severidade_invalida_vira_normal(self):
        self.assertEqual(vibration.normalize_severity("xpto"), Severity.NORMAL)

    def test_cooled_down(self):
        self.assertFalse(vibration.cooled_down(vibrating=False, seconds_since_event=99, ttl_seconds=6))
        self.assertFalse(vibration.cooled_down(vibrating=True, seconds_since_event=None, ttl_seconds=6))
        self.assertFalse(vibration.cooled_down(vibrating=True, seconds_since_event=3, ttl_seconds=6))
        self.assertTrue(vibration.cooled_down(vibrating=True, seconds_since_event=9, ttl_seconds=6))
