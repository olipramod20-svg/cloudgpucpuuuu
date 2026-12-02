import tempfile
import unittest
from pathlib import Path
from unittest import mock

import agent


class SavedJobApprovalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.approval_file = Path(self.temp.name) / "job-approvals.json"
        self.project = Path(self.temp.name) / "project"
        self.project.mkdir()
        self.record = {"id": "build", "kind": "node", "command": "npm run build"}

    def test_approval_is_scoped_to_project_task_command_and_destination(self):
        with mock.patch.object(agent, "JOB_APPROVALS_FILE", self.approval_file):
            scope = agent.job_approval_scope(self.project, self.record, "local")
            agent.remember_job_approval(scope)
            self.assertTrue(agent.has_job_approval(scope))
            self.assertFalse(agent.has_job_approval(
                agent.job_approval_scope(self.project, self.record, "github-actions", "owner/repo", "main")))
            changed = dict(self.record, command="npm run test")
            self.assertFalse(agent.has_job_approval(agent.job_approval_scope(self.project, changed, "local")))
            self.assertFalse(agent.has_job_approval(agent.job_approval_scope(self.project.parent, self.record, "local")))

    def test_changed_task_configuration_invalidates_saved_approval(self):
        package = self.project / "package.json"
        package.write_text('{"scripts":{"build":"webpack"}}', encoding="utf-8")
        with mock.patch.object(agent, "JOB_APPROVALS_FILE", self.approval_file):
            scope = agent.job_approval_scope(self.project, self.record, "local")
            agent.remember_job_approval(scope)
            package.write_text('{"scripts":{"build":"webpack --mode production"}}', encoding="utf-8")
            changed = agent.job_approval_scope(self.project, self.record, "local")
            self.assertNotEqual(scope, changed)
            self.assertFalse(agent.has_job_approval(changed))

    def test_cloud_approval_is_bound_to_repository_and_branch(self):
        with mock.patch.object(agent, "JOB_APPROVALS_FILE", self.approval_file):
            approved = agent.job_approval_scope(self.project, self.record, "github-actions", "owner/repo", "main")
            agent.remember_job_approval(approved)
            self.assertTrue(agent.has_job_approval(approved))
            self.assertFalse(agent.has_job_approval(
                agent.job_approval_scope(self.project, self.record, "github-actions", "owner/repo", "other")))
            self.assertFalse(agent.has_job_approval(
                agent.job_approval_scope(self.project, self.record, "github-actions", "other/repo", "main")))

    def test_changed_scope_revokes_the_old_saved_approval(self):
        package = self.project / "package.json"
        package.write_text('{"scripts":{"build":"webpack"}}', encoding="utf-8")
        with mock.patch.object(agent, "JOB_APPROVALS_FILE", self.approval_file):
            old_scope = agent.job_approval_scope(self.project, self.record, "local")
            agent.remember_job_approval(old_scope)
            package.write_text('{"scripts":{"build":"webpack --mode production"}}', encoding="utf-8")
            new_scope = agent.job_approval_scope(self.project, self.record, "local")
            agent.reconcile_job_approval_scope(new_scope)
            self.assertFalse(agent.has_job_approval(old_scope))
            self.assertFalse(agent.has_job_approval(new_scope))

    def test_forget_removes_only_the_selected_project_task_approvals(self):
        with mock.patch.object(agent, "JOB_APPROVALS_FILE", self.approval_file):
            local = agent.job_approval_scope(self.project, self.record, "local")
            cloud = agent.job_approval_scope(self.project, self.record, "github-actions", "owner/repo", "main")
            other_task = agent.job_approval_scope(
                self.project, {"id": "test", "kind": "node", "command": "npm test"}, "local")
            agent.remember_job_approval(local)
            agent.remember_job_approval(cloud)
            agent.remember_job_approval(other_task)
            self.assertEqual(agent.forget_job_approvals(self.project, "build"), 2)
            self.assertFalse(agent.has_job_approval(local))
            self.assertFalse(agent.has_job_approval(cloud))
            self.assertTrue(agent.has_job_approval(other_task))


if __name__ == "__main__":
    unittest.main()
