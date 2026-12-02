import unittest
from datetime import datetime

import agent


class DayPlanHelpersTests(unittest.TestCase):
    def test_time_format_requires_real_24_hour_time(self):
        self.assertTrue(agent.valid_hhmm("00:00"))
        self.assertTrue(agent.valid_hhmm("23:59"))
        self.assertFalse(agent.valid_hhmm("24:00"))
        self.assertFalse(agent.valid_hhmm("8pm"))

    def test_plan_window_checks_selected_day_and_time(self):
        plan = {"enabled": True, "days": [1], "start_time": "18:00", "end_time": "22:00"}
        self.assertTrue(agent.plan_window_open(plan, datetime(2026, 12, 1, 19, 0)))
        self.assertFalse(agent.plan_window_open(plan, datetime(2026, 12, 1, 17, 59)))
        self.assertFalse(agent.plan_window_open(plan, datetime(2026, 12, 2, 19, 0)))

    def test_next_run_uses_selected_local_schedule(self):
        plan = {"enabled": True, "days": [1], "start_time": "18:00"}
        self.assertEqual(
            agent.next_plan_time(plan, datetime(2026, 12, 1, 17, 0)),
            "2026-12-01T18:00:00",
        )
        self.assertEqual(
            agent.next_plan_time(plan, datetime(2026, 12, 1, 19, 0)),
            "2026-12-08T18:00:00",
        )

    def test_readiness_blocks_when_cpu_ram_disk_or_power_is_outside_plan(self):
        plan = {"max_cpu_pct": 75, "min_ram_gb": 1.5, "min_disk_gb": 2.0, "require_ac": True}
        ready_status = {
            "cpu_usage": 30,
            "ram": {"available_gb": 4.0},
            "disk_available_gb": 10.0,
            "battery": {"charging": True},
        }
        self.assertTrue(agent.local_plan_readiness(plan, ready_status)[0])

        cases = [
            ({"cpu_usage": 90}, "CPU"),
            ({"ram": {"available_gb": 0.5}}, "RAM"),
            ({"disk_available_gb": 0.2}, "drive"),
            ({"battery": {"charging": False}}, "plugged"),
        ]
        for change, expected in cases:
            status = {**ready_status, **change}
            ready, reason = agent.local_plan_readiness(plan, status)
            self.assertFalse(ready)
            self.assertIn(expected.lower(), reason.lower())


if __name__ == "__main__":
    unittest.main()
