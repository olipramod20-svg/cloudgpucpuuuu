import unittest
from unittest import mock

import agent


class GPUDetectionTests(unittest.TestCase):
    def test_parse_windows_adapter_names_json_string(self):
        self.assertEqual(agent.parse_windows_gpu_names('"NVIDIA GeForce RTX 4060"'),
                         ["NVIDIA GeForce RTX 4060"])

    def test_parse_windows_adapter_names_json_list_and_deduplicate(self):
        names = agent.parse_windows_gpu_names(
            '["Intel(R) UHD Graphics", "NVIDIA GeForce RTX 4060", "Intel(R) UHD Graphics"]'
        )
        self.assertEqual(names, ["Intel(R) UHD Graphics", "NVIDIA GeForce RTX 4060"])

    def test_invalid_windows_adapter_output_is_empty(self):
        self.assertEqual(agent.parse_windows_gpu_names("null"), [])
        self.assertEqual(agent.parse_windows_gpu_names(""), [])

    def test_windows_adapter_fallback_does_not_invent_telemetry(self):
        with mock.patch.object(agent.shutil, "which", side_effect=lambda name: None if name == "nvidia-smi" else "powershell.exe"), \
             mock.patch.object(agent, "windows_gpu_names", return_value=["Intel Graphics"]):
            result = agent.gpu_info()
        self.assertTrue(result["available"])
        self.assertEqual(result["devices"], [{"name": "Intel Graphics"}])
        self.assertNotIn("memory_free_mb", result["devices"][0])
        self.assertNotIn("utilization_percent", result["devices"][0])
        self.assertIn("unavailable", result["note"])


if __name__ == "__main__":
    unittest.main()
