import unittest

import agent


class GPUQuotaTests(unittest.TestCase):
    def test_parse_hugging_face_zero_gpu_quota(self):
        parsed = agent.parse_hf_zero_gpu_quota(
            'Notice\\n{"base":300,"remaining":185,"resets_at":"2026-12-02T12:30:00Z","overquota_used":0}\\n'
        )
        self.assertEqual(parsed["base_seconds"], 300)
        self.assertEqual(parsed["remaining_seconds"], 185)
        self.assertEqual(parsed["resets_at"], "2026-12-02T12:30:00Z")

    def test_invalid_quota_output_is_not_reported_as_zero(self):
        self.assertIsNone(agent.parse_hf_zero_gpu_quota("not signed in"))
        self.assertIsNone(agent.parse_hf_zero_gpu_quota('{"base":0,"remaining":0}'))

    def test_daily_kaggle_average_is_only_a_weekly_planning_average(self):
        providers = agent.published_gpu_capacity({
            "status": "needs_setup",
            "label": "Quota check not connected.",
        })
        kaggle = next(item for item in providers if item["id"] == "kaggle")
        hf = next(item for item in providers if item["id"] == "huggingface")
        self.assertEqual(kaggle["average_daily_gpu_hours"], 4.29)
        self.assertIsNone(kaggle["remaining_gpu_hours"])
        self.assertEqual(hf["published_daily_gpu_minutes"], 5)


if __name__ == "__main__":
    unittest.main()
