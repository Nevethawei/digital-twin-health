import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx

from . import bot, report_analyzer
from .api_client import ApiClient


class TelegramTwinFormattingTests(unittest.TestCase):
    def test_assignment_parser_accepts_supported_values_and_rejects_invalid_numbers(self):
        parsed = bot._parse_assignments(
            ["glucose=130", "exercise=active", "family_history=true"],
            set(bot.WHATIF_FLOAT_LIMITS)
            | set(bot.WHATIF_INTEGER_LIMITS)
            | set(bot.WHATIF_OPTIONS)
            | {"gender", "family_history"},
            bot.WHATIF_FLOAT_LIMITS,
            bot.WHATIF_INTEGER_LIMITS,
        )
        self.assertEqual(parsed, {"glucose": 130.0, "exercise": "active", "family_history": True})
        with self.assertRaisesRegex(ValueError, "finite"):
            bot._parse_assignments(["glucose=nan"], set(bot.VITAL_LIMITS), bot.VITAL_LIMITS)

    def test_risk_summary_includes_drivers_and_threshold_alert(self):
        summary = report_analyzer.format_risk_summary(
            {
                "diabetes_risk": 0.72,
                "heart_disease_risk": 0.31,
                "stroke_risk": 0.12,
                "overall_risk_band": "elevated",
                "feature_explanations": {
                    "diabetes": [{"feature": "Glucose", "impact": 0.08}],
                },
            }
        )
        self.assertIn("Glucose (+8.0 percentage points)", summary)
        self.assertIn("High model-estimated risk threshold", summary)

    def test_simulation_summary_marks_scenario_hypothetical_and_formats_driver_changes(self):
        risk = {"diabetes_risk": 0.3, "heart_disease_risk": 0.4, "stroke_risk": 0.2}
        result = {
            "before": {**risk, "risk_levels": {"diabetes": "moderate", "heart_disease": "moderate", "stroke": "moderate"}},
            "after": {
                "diabetes_risk": 0.4,
                "heart_disease_risk": 0.4,
                "stroke_risk": 0.2,
                "risk_levels": {"diabetes": "moderate", "heart_disease": "moderate", "stroke": "moderate"},
            },
            "probability_changes": {
                "diabetes_risk": 0.1,
                "heart_disease_risk": 0.0,
                "stroke_risk": 0.0,
            },
            "feature_impact_changes": {
                "diabetes": [{"feature": "Glucose", "impact_change": 0.03}],
            },
        }
        summary = report_analyzer.format_simulation_result(result)
        self.assertIn("saved patient state was not changed", summary)
        self.assertIn("Glucose (+3.0 pp)", summary)
        self.assertIn("5 percentage points or more", summary)


class TelegramTwinApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_simulation_uses_simulation_endpoint_without_state_update(self):
        requests = []

        def responder(request):
            requests.append(request)
            return httpx.Response(200, json={"id": 4}, request=request)

        client = ApiClient(
            base_url="http://healthsync.test",
            transport=httpx.MockTransport(responder),
        )
        try:
            response = await client.simulate_twin(7, {"glucose": 110})
        finally:
            await client.close()

        self.assertEqual(response, {"id": 4})
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].method, "POST")
        self.assertEqual(requests[0].url.path, "/api/patients/7/twin-simulations")
        self.assertEqual(
            json.loads(requests[0].content),
            {"overrides": {"glucose": 110}, "horizon_label": "what-if"},
        )


class TelegramTwinCommandTests(unittest.IsolatedAsyncioTestCase):
    def _context(self, client, args):
        return SimpleNamespace(
            args=args,
            application=SimpleNamespace(bot_data={"api_client": client}),
        )

    def _update(self):
        message = SimpleNamespace(reply_text=AsyncMock())
        return SimpleNamespace(
            effective_chat=SimpleNamespace(id=33),
            effective_message=message,
        )

    async def test_vitals_saves_clinical_and_twin_state_updates(self):
        risk = {
            "diabetes_risk": 0.2,
            "heart_disease_risk": 0.3,
            "stroke_risk": 0.1,
            "overall_risk_band": "moderate",
            "feature_explanations": {},
        }
        updated_risk = {**risk, "diabetes_risk": 0.3}
        client = SimpleNamespace(
            get_risk=AsyncMock(side_effect=[risk, updated_risk]),
            get_digital_twin=AsyncMock(return_value={
                "latest_record": {
                    "glucose": 100,
                    "blood_pressure_sys": 120,
                    "blood_pressure_dia": 80,
                    "cholesterol": 190,
                    "bmi": 24,
                    "insulin": 80,
                },
            }),
            get_wearable_history=AsyncMock(return_value=[]),
            add_health_record=AsyncMock(),
            add_wearable=AsyncMock(),
            update_twin_state=AsyncMock(),
        )
        update = self._update()
        context = self._context(client, ["glucose=130", "heart_rate=75"])

        with patch("telegram_bot.bot._require_patient", new=AsyncMock(return_value=7)):
            await bot.cmd_vitals(update, context)

        client.add_health_record.assert_awaited_once()
        client.add_wearable.assert_awaited_once()
        client.update_twin_state.assert_awaited_once_with(
            7,
            {"glucose": 130.0, "heart_rate": 75.0},
        )
        self.assertIn("Saved readings", update.effective_message.reply_text.await_args.args[0])
        self.assertIn("Notable change after the latest readings", update.effective_message.reply_text.await_args.args[0])

    async def test_whatif_command_calls_simulation_without_state_update(self):
        simulation = {
            "before": {
                "diabetes_risk": 0.2,
                "heart_disease_risk": 0.3,
                "stroke_risk": 0.1,
                "risk_levels": {"diabetes": "moderate", "heart_disease": "moderate", "stroke": "low"},
            },
            "after": {
                "diabetes_risk": 0.25,
                "heart_disease_risk": 0.3,
                "stroke_risk": 0.1,
                "risk_levels": {"diabetes": "moderate", "heart_disease": "moderate", "stroke": "low"},
            },
            "probability_changes": {
                "diabetes_risk": 0.05,
                "heart_disease_risk": 0.0,
                "stroke_risk": 0.0,
            },
            "feature_impact_changes": {},
        }
        client = SimpleNamespace(simulate_twin=AsyncMock(return_value=simulation))
        update = self._update()
        context = self._context(client, ["glucose=110"])

        with patch("telegram_bot.bot._require_patient", new=AsyncMock(return_value=7)):
            await bot.cmd_whatif(update, context)

        client.simulate_twin.assert_awaited_once_with(7, {"glucose": 110.0})
        self.assertIn("saved patient state was not changed", update.effective_message.reply_text.await_args.args[0])
