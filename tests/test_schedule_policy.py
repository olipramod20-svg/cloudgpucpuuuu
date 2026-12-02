import unittest
from pathlib import Path

import agent


class PlanPolicyTests(unittest.TestCase):
    def test_queue_priority_orders_waiting_jobs_without_preemption(self):
        queued = ["normal", "low"]
        self.assertEqual(agent.priority_insertion_index("high", queued), 0)
        self.assertEqual(agent.priority_insertion_index("normal", queued), 1)
        self.assertEqual(agent.priority_insertion_index("low", queued), 2)
        self.assertEqual(agent.priority_insertion_index("normal", ["high", "low"]), 1)

    def test_approval_scope_changes_with_project_task_or_provider(self):
        root = str(Path.cwd())
        original = agent.plan_approval_scope(root, "npm-test", "local")
        self.assertEqual(original, agent.plan_approval_scope(root, "npm-test", "local"))
        self.assertNotEqual(original, agent.plan_approval_scope(root, "npm-build", "local"))
        self.assertNotEqual(original, agent.plan_approval_scope(str(Path(root) / "other"), "npm-test", "local"))
        self.assertNotEqual(original, agent.plan_approval_scope(root, "npm-test", "github-actions", "owner/repo", "main"))

    def test_local_wait_and_skip_share_the_same_execution_provider(self):
        self.assertEqual(agent.plan_provider("wait"), "local")
        self.assertEqual(agent.plan_provider("skip"), "local")
        self.assertEqual(agent.plan_provider("github-actions"), "github-actions")


if __name__ == "__main__":
    unittest.main()
