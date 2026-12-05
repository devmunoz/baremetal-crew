import os
import shutil
import sqlite3
import tempfile
import unittest

from tests.helpers import REPO_ROOT, create_installed_sandbox, init_git_repo, run_cmd


class TestBmcLog(unittest.TestCase):
    def setUp(self):
        self.sandbox = create_installed_sandbox()
        self.bmc_log = os.path.join(self.sandbox, ".bmc-stuff", "bin", "bmc-log")
        self.bmc_cfg = os.path.join(self.sandbox, ".bmc-stuff", "bin", "bmc-config")
        self.work_dir = os.path.join(self.sandbox, ".bmc-stuff", "work")
        self.db_path = os.path.join(self.sandbox, ".bmc-stuff", "crew.db")

    def tearDown(self):
        shutil.rmtree(self.sandbox, ignore_errors=True)

    def _write_work(self, filename, content, crlf=False):
        path = os.path.join(self.work_dir, filename)
        data = content.replace("\n", "\r\n") if crlf else content
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(data)
        return path

    def _create_signed_scope(self, slice_id="S01", deps="None", crlf=False):
        return self._write_work(
            f"{slice_id}-SCOPE.md",
            f"# {slice_id} SCOPE\n\n## 1. Meta\n- **Slice ID:** {slice_id}\n- **Status:** Draft\n- **Dependencies / Blockers:** {deps}\n\n## 2. Objective\nTest\n",
            crlf=crlf,
        )

    def _create_blueprint(self, slice_id="S01", deps="None"):
        return self._write_work(
            f"{slice_id}-BLUEPRINT.md",
            f"# {slice_id} BLUEPRINT\n\n## 1. Slice Architecture\n- **Status:** Draft\n- **Dependencies / Blockers:** {deps}\n\n## 2. Atomic Task Backlog\n### Task ID: {slice_id}-01\n",
        )

    def _create_demo(self, slice_id="S01"):
        return self._write_work(f"{slice_id}-DEMO.md", f"# DEMO {slice_id}\n- [ ] Step 1\n")

    def _create_fix(self, slice_id="S01", num="01", task_ids=None, status="Draft"):
        task_ids = task_ids if task_ids is not None else [f"{slice_id}-F01"]
        tasks_md = "\n".join(f"### Task ID: {tid}\n- Fix description" for tid in task_ids)
        return self._write_work(
            f"{slice_id}-FIX-{num}.md",
            f"# {slice_id} FIX {num}\n\n## 1. Meta\n- **Status:** {status}\n\n## 2. Fix Tasks\n{tasks_md}\n",
        )

    def test_full_happy_path_and_wal_mode(self):
        self.assertEqual(run_cmd([self.bmc_log, "next-slice"]).stdout.strip(), "S01")
        scope = self._create_signed_scope("S01", crlf=True)

        r1 = run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self.assertEqual(r1.returncode, 0, r1.stdout)
        with open(scope, "r", encoding="utf-8") as f:
            self.assertIn("- **Status:** Signed", f.read())

        bp = self._create_blueprint("S01")
        r2 = run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self.assertEqual(r2.returncode, 0, r2.stdout)
        with open(bp, "r", encoding="utf-8") as f:
            self.assertIn("- **Status:** Signed", f.read())

        self.assertEqual(run_cmd([self.bmc_log, "task", "s01", "s01-01", "In Development"]).returncode, 0)
        self.assertEqual(run_cmd([self.bmc_log, "task", "S01", "S01-01", "QA Passed"]).returncode, 0)
        self._create_demo("S01")

        r3 = run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Execution", "Phase 4: Validation", "Ready for demo"])
        self.assertEqual(r3.returncode, 0, r3.stdout)

        r4 = run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self.assertEqual(r4.returncode, 0, r4.stdout)

        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "completed", "S01-SCOPE.md")))
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "completed", "S01-BLUEPRINT.md")))
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "completed", "S01-DEMO.md")))
        self.assertEqual(run_cmd([self.bmc_log, "next-slice"]).stdout.strip(), "S02")

        conn = sqlite3.connect(self.db_path)
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        conn.close()
        self.assertEqual(mode.lower(), "wal")

    def test_cbo_sign_cannot_skip_phase_4_from_phase_3(self):
        self._create_signed_scope("S01")
        self.assertEqual(run_cmd([self.bmc_log, "cbo-sign", "S01"]).returncode, 0)
        self._create_blueprint("S01")
        self.assertEqual(run_cmd([self.bmc_log, "cbo-sign", "S01"]).returncode, 0)
        self._create_demo("S01")

        r_skip = run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self.assertEqual(r_skip.returncode, 1)
        self.assertIn("Phase 3: Execution", r_skip.stdout)

    def test_phase_3_to_4_gate_requires_all_tasks_qa_passed_and_demo(self):
        self._create_signed_scope("S01")
        run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self._create_blueprint("S01")
        run_cmd([self.bmc_log, "cbo-sign", "S01"])

        # 0 tasks
        self.assertEqual(
            run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Execution", "Phase 4: Validation", "x"]).returncode,
            1,
        )
        # Task not QA Passed
        run_cmd([self.bmc_log, "task", "S01", "S01-01", "Ready for QA"])
        self._create_demo("S01")
        self.assertEqual(
            run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Execution", "Phase 4: Validation", "x"]).returncode,
            1,
        )
        # Missing DEMO
        os.remove(os.path.join(self.work_dir, "S01-DEMO.md"))
        run_cmd([self.bmc_log, "task", "S01", "S01-01", "QA Passed"])
        self.assertEqual(
            run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Execution", "Phase 4: Validation", "x"]).returncode,
            1,
        )

    def test_dependency_gate_rejects_aborted_and_not_completed(self):
        self._create_signed_scope("S01")
        run_cmd([self.bmc_log, "abort", "S01", "dropped"])
        self.assertEqual(run_cmd([self.bmc_log, "check-dependency", "S01"]).returncode, 1)
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "aborted", "S01-SCOPE.md")))

        # Legacy/bogus "Not Completed" in DB must not resolve
        run_cmd([self.bmc_log, "next-slice"])
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO transitions (slice_id, from_phase, to_phase, details) VALUES ('S02', 'Phase 1: Grill', 'Not Completed', 'legacy')"
        )
        conn.commit()
        conn.close()
        self.assertEqual(run_cmd([self.bmc_log, "check-dependency", "S02"]).returncode, 1)

        # S03 depends on S01 -> blocked at Phase 2 -> 3
        self._create_signed_scope("S03", deps="S01")
        self.assertEqual(run_cmd([self.bmc_log, "cbo-sign", "S03"]).returncode, 0)
        self._create_blueprint("S03", deps="S01")
        r_block = run_cmd([self.bmc_log, "cbo-sign", "S03"])
        self.assertEqual(r_block.returncode, 1)
        self.assertIn("Unresolved dependencies", r_block.stdout)

    def test_abort_from_every_active_phase_and_next_slice_scanning(self):
        # Phase 1 abort
        self._create_signed_scope("S01")
        self.assertEqual(run_cmd([self.bmc_log, "abort", "S01", "p1 abort"]).returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "aborted", "S01-SCOPE.md")))

        # Phase 2 abort
        self._create_signed_scope("S02")
        run_cmd([self.bmc_log, "cbo-sign", "S02"])
        self.assertEqual(run_cmd([self.bmc_log, "abort", "S02", "p2 abort"]).returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "aborted", "S02-SCOPE.md")))

        # Phase 3 abort
        self._create_signed_scope("S03")
        run_cmd([self.bmc_log, "cbo-sign", "S03"])
        self._create_blueprint("S03")
        run_cmd([self.bmc_log, "cbo-sign", "S03"])
        self.assertEqual(run_cmd([self.bmc_log, "abort", "S03", "p3 abort"]).returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "aborted", "S03-BLUEPRINT.md")))

        # Phase 4 abort
        self._create_signed_scope("S04")
        run_cmd([self.bmc_log, "cbo-sign", "S04"])
        self._create_blueprint("S04")
        run_cmd([self.bmc_log, "cbo-sign", "S04"])
        run_cmd([self.bmc_log, "task", "S04", "S04-01", "QA Passed"])
        self._create_demo("S04")
        run_cmd([self.bmc_log, "transition", "S04", "Phase 3: Execution", "Phase 4: Validation", "demo"])
        self.assertEqual(run_cmd([self.bmc_log, "abort", "S04", "p4 abort"]).returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "aborted", "S04-DEMO.md")))

        self.assertEqual(run_cmd([self.bmc_log, "active"]).stdout.strip(), "No active slices found.")
        self.assertEqual(run_cmd([self.bmc_log, "next-slice"]).stdout.strip(), "S05")

    def test_revert_anti_bypass_requires_fix_file_and_pending_tasks(self):
        self._create_signed_scope("S01")
        run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self._create_blueprint("S01")
        run_cmd([self.bmc_log, "cbo-sign", "S01"])
        run_cmd([self.bmc_log, "task", "S01", "S01-01", "QA Passed"])
        self._create_demo("S01")
        run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Execution", "Phase 4: Validation", "demo"])

        # Raw transition Phase 4 -> Phase 3 is blocked
        r_raw = run_cmd([self.bmc_log, "transition", "S01", "Phase 4: Validation", "Phase 3: Execution", "bypass"])
        self.assertEqual(r_raw.returncode, 1)

        # Revert without FIX file fails
        self.assertEqual(run_cmd([self.bmc_log, "revert", "S01"]).returncode, 1)

        # Revert with FIX file lacking S01-F<N> fails
        fix_path = self._create_fix("S01", "01", task_ids=[], status="Draft")
        self.assertEqual(run_cmd([self.bmc_log, "revert", "S01"]).returncode, 1)

        # Valid FIX file signs and inserts Pending S01-F01
        self._create_fix("S01", "01", task_ids=["S01-F01"], status="Draft")
        r_rev = run_cmd([self.bmc_log, "revert", "S01"])
        self.assertEqual(r_rev.returncode, 0, r_rev.stdout)
        with open(fix_path, "r", encoding="utf-8") as f:
            self.assertIn("- **Status:** Signed", f.read())

        # Anti-bypass: cannot immediately return to Phase 4 while S01-F01 is Pending
        r_premature = run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Execution", "Phase 4: Validation", "skip"])
        self.assertEqual(r_premature.returncode, 1)
        self.assertIn("S01-F01 (Pending)", r_premature.stdout)

        # Pass S01-F01, return to Phase 4, and complete (archives FIX file too)
        run_cmd([self.bmc_log, "task", "S01", "S01-F01", "QA Passed"])
        self.assertEqual(
            run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Execution", "Phase 4: Validation", "fixed"]).returncode,
            0,
        )
        self.assertEqual(run_cmd([self.bmc_log, "cbo-sign", "S01"]).returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "completed", "S01-FIX-01.md")))

    def test_reject_ping_pong_auto_blocks_from_config(self):
        self.assertEqual(run_cmd([self.bmc_cfg, "set", "max_ping_pong", "2"]).returncode, 0)
        run_cmd([self.bmc_log, "task", "S01", "S01-01", "Ready for QA"])

        r1 = run_cmd([self.bmc_log, "reject", "S01", "S01-01", "button broken"])
        self.assertEqual(r1.returncode, 0)
        self.assertIn("Pending Correction (Ping-Pong: 1/2)", r1.stdout)

        r2 = run_cmd([self.bmc_log, "reject", "S01", "S01-01", "still broken"])
        self.assertEqual(r2.returncode, 0)
        self.assertIn("Blocked (Ping-Pong: 2/2)", r2.stdout)

        show = run_cmd([self.bmc_log, "show-slice", "S01"]).stdout
        self.assertIn("Blocked", show)

    def test_help_and_audit_error_handling(self):
        r_help = run_cmd([self.bmc_log, "--help"])
        self.assertEqual(r_help.returncode, 0)

        run_cmd([self.bmc_log, "task", "S01", "S01-01", "Pending"])
        r_st_all = run_cmd([self.bmc_log, "status"])
        self.assertEqual(r_st_all.returncode, 0)
        r_st_s01 = run_cmd([self.bmc_log, "status", "S01"])
        self.assertEqual(r_st_s01.returncode, 0)
        self.assertIn("S01-01", r_st_s01.stdout)

        r_bad_audit = run_cmd([self.bmc_log, "audit", "abc"])
        self.assertEqual(r_bad_audit.returncode, 1)
        self.assertNotIn("Database error", r_bad_audit.stdout)

        r_audit = run_cmd([self.bmc_log, "audit"])
        self.assertEqual(r_audit.returncode, 0)
        self.assertNotIn("--help", r_audit.stdout)
        self.assertNotIn("status", r_audit.stdout)
        self.assertIn("abc", r_audit.stdout)

    def test_v1_database_migration_preserves_tasks(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slice_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                module TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL,
                assigned_to TEXT NOT NULL,
                ping_pong_count INTEGER DEFAULT 0,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.execute(
            "INSERT INTO tasks (slice_id, task_id, module, description, status, assigned_to, ping_pong_count) VALUES ('s01', 's01-01', 'TBD', 'TBD', 'QA Passed', 'TBD', 1)"
        )
        conn.commit()
        conn.close()

        res = run_cmd([self.bmc_log, "show-slice", "S01"])
        self.assertEqual(res.returncode, 0)
        self.assertIn("S01-01", res.stdout)
        self.assertIn("QA Passed", res.stdout)

        conn = sqlite3.connect(self.db_path)
        cols = [r[1] for r in conn.execute("PRAGMA table_info(tasks);").fetchall()]
        conn.close()
        self.assertNotIn("module", cols)

    def test_worktree_execution_shares_main_root_and_ignores_unrelated_parent_git(self):
        init_git_repo(self.sandbox)
        with open(os.path.join(self.sandbox, ".gitignore"), "w") as f:
            f.write(".bmc-stuff/crew.db*\n.bmc-stuff/worktrees/\n.bmc-stuff/skills-cache/\n")
        run_cmd(["git", "add", ".gitignore", ".bmc-stuff"], cwd=self.sandbox)
        run_cmd(["git", "commit", "-m", "chore: init"], cwd=self.sandbox)

        wt_dir = os.path.join(self.sandbox, ".bmc-stuff", "worktrees", "S01")
        self.assertEqual(run_cmd(["git", "worktree", "add", wt_dir, "-b", "feature/S01"], cwd=self.sandbox).returncode, 0)

        self._create_signed_scope("S01")
        wt_log = os.path.join(wt_dir, ".bmc-stuff", "bin", "bmc-log")
        r_sign = run_cmd([wt_log, "cbo-sign", "S01"], cwd=wt_dir)
        self.assertEqual(r_sign.returncode, 0, r_sign.stdout)

        self.assertFalse(os.path.exists(os.path.join(wt_dir, ".bmc-stuff", "crew.db")))
        r_main = run_cmd([self.bmc_log, "show-slice", "S01"], cwd=self.sandbox)
        self.assertIn("Phase 2: Breakdown", r_main.stdout)

        # Subdirectory without .bmc-stuff inside a parent git repo must not climb if parent has no .bmc-stuff
        parent_git = tempfile.mkdtemp(prefix="bmc-parent-git-")
        try:
            init_git_repo(parent_git)
            sub = os.path.join(parent_git, "nested", "proj")
            os.makedirs(sub)
            run_cmd([os.path.join(REPO_ROOT, "install.sh"), sub, "-y"])
            sub_log = os.path.join(sub, ".bmc-stuff", "bin", "bmc-log")
            self.assertEqual(run_cmd([sub_log, "next-slice"], cwd=sub).stdout.strip(), "S01")
            self.assertTrue(os.path.isfile(os.path.join(sub, ".bmc-stuff", "crew.db")))
            self.assertFalse(os.path.exists(os.path.join(parent_git, ".bmc-stuff")))
        finally:
            shutil.rmtree(parent_git, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
