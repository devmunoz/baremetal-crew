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

    def _create_scope(self, slice_id="S01", deps="None", crlf=False):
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

    def _create_testplan(self, slice_id="S01", cases=None, deps="None", status="Draft", extra_prose=""):
        cases = [f"{slice_id}-TC01"] if cases is None else cases
        cases_md = "\n".join(f"### Case ID: {cid} - Scenario\n- Steps\n" for cid in cases)
        return self._write_work(
            f"{slice_id}-TESTPLAN.md",
            f"# {slice_id} TEST PLAN\n\n## 1. Meta\n- **Slice ID:** {slice_id}\n- **Status:** {status}\n- **Dependencies / Blockers:** {deps}\n\n## 2. Coverage\n{extra_prose}\n## 4. E2E Test Cases\n{cases_md}\n## 5. Regression Gate\n- {slice_id}-REG\n",
        )

    def _create_demo(self, slice_id="S01"):
        return self._write_work(f"{slice_id}-DEMO.md", f"# DEMO {slice_id}\n- [ ] Step 1\n")

    def _create_fix(self, slice_id="S01", num="01", task_ids=None, ftc_ids=None, status="Draft"):
        task_ids = task_ids if task_ids is not None else [f"{slice_id}-F01"]
        ftc_ids = ftc_ids if ftc_ids is not None else []
        tasks_md = "\n".join(f"### Task ID: {tid}\n- Fix description" for tid in task_ids)
        ftcs_md = "\n".join(f"### Case ID: {cid} - Regression\n- Steps" for cid in ftc_ids)
        return self._write_work(
            f"{slice_id}-FIX-{num}.md",
            f"# {slice_id} FIX {num}\n\n## 1. Meta\n- **Status:** {status}\n\n## 2. Fix Tasks\n{tasks_md}\n\n## 3. QA Regression Cases\n{ftcs_md}\n",
        )

    def _advance_to_phase_3(self, slice_id="S01", cases=None, deps="None"):
        self._create_scope(slice_id, deps=deps)
        self.assertEqual(run_cmd([self.bmc_log, "cbo-sign", slice_id]).returncode, 0)
        self._create_blueprint(slice_id, deps=deps)
        self._create_testplan(slice_id, cases=cases, deps=deps)
        res = run_cmd([self.bmc_log, "cbo-sign", slice_id])
        self.assertEqual(res.returncode, 0, res.stdout)

    def test_full_5_phase_happy_path_and_wal_observer_events(self):
        self.assertEqual(run_cmd([self.bmc_log, "next-slice"]).stdout.strip(), "S01")
        scope = self._create_scope("S01", crlf=True)

        r1 = run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self.assertEqual(r1.returncode, 0, r1.stdout)
        with open(scope, "r", encoding="utf-8") as f:
            self.assertIn("- **Status:** Signed", f.read())

        # Verify backtick-wrapped Case ID header parses cleanly while prose does not
        bp = self._create_blueprint("S01")
        tp = self._write_work(
            "S01-TESTPLAN.md",
            "# S01 TEST PLAN\n\n## 1. Meta\n- **Slice ID:** S01\n- **Status:** Draft\n- **Dependencies / Blockers:** None\n\n"
            "## 2. Coverage\nExample reference to S01-TC99 in prose must not be parsed.\n\n"
            "## 4. E2E Test Cases\n### Case ID: `S01-TC01` - First\n- Steps\n### Case ID: [S01-TC02] - Second\n- Steps\n\n"
            "## 5. Regression Gate\n- S01-REG\n",
        )
        r2 = run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self.assertEqual(r2.returncode, 0, r2.stdout)
        with open(bp, "r", encoding="utf-8") as f:
            self.assertIn("- **Status:** Signed", f.read())
        with open(tp, "r", encoding="utf-8") as f:
            self.assertIn("- **Status:** Signed", f.read())

        # Verify strict header parsing seeded TC01, TC02, REG (not TC99)
        show_p3 = run_cmd([self.bmc_log, "show-slice", "S01"]).stdout
        self.assertIn("S01-TC01", show_p3)
        self.assertIn("S01-TC02", show_p3)
        self.assertIn("S01-REG", show_p3)
        self.assertNotIn("S01-TC99", show_p3)

        # Retired task statuses rejected cleanly
        r_ret = run_cmd([self.bmc_log, "task", "S01", "S01-01", "Ready for QA"])
        self.assertEqual(r_ret.returncode, 1)
        self.assertIn("retired in BMC v3", r_ret.stdout)

        self.assertEqual(run_cmd([self.bmc_log, "task", "s01", "s01-01", "In Development"]).returncode, 0)
        self.assertEqual(run_cmd([self.bmc_log, "task", "S01", "S01-01", "Implemented"]).returncode, 0)

        r_p4 = run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Build", "Phase 4: QA", "Build ready"])
        self.assertEqual(r_p4.returncode, 0, r_p4.stdout)

        # Cannot enter Phase 5 while cases are Pending
        r_prem = run_cmd([self.bmc_log, "transition", "S01", "Phase 4: QA", "Phase 5: Validation", "skip"])
        self.assertEqual(r_prem.returncode, 1)

        self.assertEqual(run_cmd([self.bmc_log, "qa-case", "S01", "S01-TC01", "Passed"]).returncode, 0)
        self.assertEqual(run_cmd([self.bmc_log, "qa-case", "S01", "S01-TC02", "Passed"]).returncode, 0)
        self.assertEqual(run_cmd([self.bmc_log, "qa-case", "S01", "S01-REG", "Passed"]).returncode, 0)

        # P4 -> P5 does not require DEMO.md yet
        r_p5 = run_cmd([self.bmc_log, "transition", "S01", "Phase 4: QA", "Phase 5: Validation", "QA certified"])
        self.assertEqual(r_p5.returncode, 0, r_p5.stdout)

        # CBO sign-off in Phase 5 requires DEMO.md
        self.assertEqual(run_cmd([self.bmc_log, "cbo-sign", "S01"]).returncode, 1)
        self._create_demo("S01")
        r_done = run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self.assertEqual(r_done.returncode, 0, r_done.stdout)

        for fn in ("S01-SCOPE.md", "S01-BLUEPRINT.md", "S01-TESTPLAN.md", "S01-DEMO.md"):
            self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "completed", fn)), f"Missing archived {fn}")
        self.assertEqual(run_cmd([self.bmc_log, "next-slice"]).stdout.strip(), "S02")

        # Terminal slice protection: task & qa-case rejected after Completed
        self.assertEqual(run_cmd([self.bmc_log, "task", "S01", "S01-01", "Pending"]).returncode, 1)
        self.assertEqual(run_cmd([self.bmc_log, "qa-case", "S01", "S01-REG", "Failed"]).returncode, 1)

        # Passive WAL read-only observer check
        ro_conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        mode = ro_conn.execute("PRAGMA journal_mode;").fetchone()[0]
        self.assertEqual(mode.lower(), "wal")
        ev_rows = ro_conn.execute(
            "SELECT agent_role, event_type, entity_id FROM events WHERE slice_id = 'S01' ORDER BY id ASC"
        ).fetchall()
        ro_conn.close()

        self.assertIn(("CBO", "SIGN_SCOPE", "S01"), ev_rows)
        self.assertIn(("CBO", "SIGN_DESIGN", "S01"), ev_rows)
        self.assertIn(("Dev", "TASK_IMPLEMENTED", "S01-01"), ev_rows)
        self.assertIn(("QA", "QA_CASE_PASSED", "S01-TC01"), ev_rows)
        self.assertIn(("QA", "REGRESSION_PASSED", "S01-REG"), ev_rows)
        self.assertIn(("QA", "QA_CERTIFIED", "S01"), ev_rows)
        self.assertIn(("CBO", "SIGN_VALIDATION", "S01"), ev_rows)

    def test_atomic_phase_2_cbo_sign_requires_testplan_without_mutating_blueprint(self):
        self._create_scope("S01")
        run_cmd([self.bmc_log, "cbo-sign", "S01"])
        bp = self._create_blueprint("S01")

        # Missing TESTPLAN.md -> fails and leaves BLUEPRINT.md in Draft
        r_fail = run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self.assertEqual(r_fail.returncode, 1)
        self.assertIn("TESTPLAN.md", r_fail.stdout)
        with open(bp, "r", encoding="utf-8") as f:
            self.assertIn("- **Status:** Draft", f.read())

        # Invalid TESTPLAN status -> fails and leaves BLUEPRINT.md in Draft
        self._create_testplan("S01", status="Bogus")
        r_bad = run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self.assertEqual(r_bad.returncode, 1)
        with open(bp, "r", encoding="utf-8") as f:
            self.assertIn("- **Status:** Draft", f.read())

    def test_zero_tc_pure_refactor_still_requires_regression_gate(self):
        self._advance_to_phase_3("S01", cases=[])
        run_cmd([self.bmc_log, "task", "S01", "S01-01", "Implemented"])
        self.assertEqual(
            run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Build", "Phase 4: QA", "refactor done"]).returncode,
            0,
        )
        # S01-REG is Pending -> cannot enter Phase 5
        r_block = run_cmd([self.bmc_log, "transition", "S01", "Phase 4: QA", "Phase 5: Validation", "skip reg"])
        self.assertEqual(r_block.returncode, 1)
        self.assertIn("S01-REG (Pending)", r_block.stdout)

        run_cmd([self.bmc_log, "qa-case", "S01", "S01-REG", "Passed"])
        self.assertEqual(
            run_cmd([self.bmc_log, "transition", "S01", "Phase 4: QA", "Phase 5: Validation", "reg passed"]).returncode,
            0,
        )

    def test_round_based_ping_pong_reject_awaiting_fix_and_unblock(self):
        self.assertEqual(run_cmd([self.bmc_cfg, "set", "max_ping_pong", "2"]).returncode, 0)
        self._advance_to_phase_3("S01", cases=["S01-TC01", "S01-TC02", "S01-TC03"])
        run_cmd([self.bmc_log, "task", "S01", "S01-01", "Implemented"])
        run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Build", "Phase 4: QA", "ready"])

        # Fail all 3 TCs in one QA pass, then reject once -> Round 1/2 (NOT blocked)
        for cid in ("S01-TC01", "S01-TC02", "S01-TC03"):
            self.assertEqual(run_cmd([self.bmc_log, "qa-case", "S01", cid, "Failed"]).returncode, 0)

        r1 = run_cmd([self.bmc_log, "reject", "S01", "Auth cookie missing"])
        self.assertEqual(r1.returncode, 0, r1.stdout)
        self.assertIn("Returned to Phase 3: Build (Round 1/2)", r1.stdout)

        # Cannot re-enter Phase 4 without Dev marking a task Implemented
        r_no_fix = run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Build", "Phase 4: QA", "retry without fix"])
        self.assertEqual(r_no_fix.returncode, 1)
        self.assertIn("awaiting Dev fix", r_no_fix.stdout)

        # Dev fixes and marks Implemented -> re-entering Phase 4 resets Failed TCs + REG to Pending and emits WAL events
        run_cmd([self.bmc_log, "task", "S01", "S01-01", "Pending Correction", "--role", "SA"])
        run_cmd([self.bmc_log, "task", "S01", "S01-01", "Implemented"])
        r_reenter = run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Build", "Phase 4: QA", "retest"])
        self.assertEqual(r_reenter.returncode, 0, r_reenter.stdout)

        conn = sqlite3.connect(self.db_path)
        qa_statuses = [r[0] for r in conn.execute("SELECT status FROM qa_cases WHERE slice_id = 'S01'").fetchall()]
        reset_events = conn.execute(
            "SELECT agent_role, event_type, entity_id FROM events WHERE slice_id = 'S01' AND event_type = 'QA_CASE_PENDING'"
        ).fetchall()
        conn.close()
        self.assertEqual(set(qa_statuses), {"Pending"})
        self.assertEqual({e[2] for e in reset_events}, {"S01-TC01", "S01-TC02", "S01-TC03"})

        # Round 2/2 -> QA Blocked (mark REG Passed first, then fail TC01 to verify unblock re-entry resets REG too)
        run_cmd([self.bmc_log, "qa-case", "S01", "S01-REG", "Passed"])
        run_cmd([self.bmc_log, "qa-case", "S01", "S01-TC01", "Failed"])
        r2 = run_cmd([self.bmc_log, "reject", "S01", "Still failing"])
        self.assertEqual(r2.returncode, 0, r2.stdout)
        self.assertIn("QA Blocked (Round 2/2)", r2.stdout)

        # Cannot transition to Phase 5 while QA Blocked
        self.assertEqual(
            run_cmd([self.bmc_log, "transition", "S01", "Phase 4: QA", "Phase 5: Validation", "bypass"]).returncode,
            1,
        )

        # CBO unblock resets rounds and returns to Phase 3: Build
        r_unblock = run_cmd([self.bmc_log, "unblock", "S01", "CBO reviewed root cause"])
        self.assertEqual(r_unblock.returncode, 0, r_unblock.stdout)
        self.assertIn("unblocked by CBO", r_unblock.stdout)

        run_cmd([self.bmc_log, "task", "S01", "S01-01", "Implemented"])
        self.assertEqual(run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Build", "Phase 4: QA", "retest 3"]).returncode, 0)
        conn = sqlite3.connect(self.db_path)
        reg_status = conn.execute("SELECT status FROM qa_cases WHERE slice_id = 'S01' AND case_id = 'S01-REG'").fetchone()[0]
        reg_reset_ev = conn.execute(
            "SELECT event_type, entity_id FROM events WHERE slice_id = 'S01' AND event_type = 'REGRESSION_PENDING'"
        ).fetchall()
        conn.close()
        self.assertEqual(reg_status, "Pending")
        self.assertTrue(len(reg_reset_ev) >= 1)
        for cid in ("S01-TC01", "S01-TC02", "S01-TC03", "S01-REG"):
            run_cmd([self.bmc_log, "qa-case", "S01", cid, "Passed"])
        self.assertEqual(run_cmd([self.bmc_log, "transition", "S01", "Phase 4: QA", "Phase 5: Validation", "ok"]).returncode, 0)

    def test_dependency_gate_rejects_aborted_and_not_completed(self):
        self._create_scope("S01")
        run_cmd([self.bmc_log, "abort", "S01", "dropped"])
        self.assertEqual(run_cmd([self.bmc_log, "check-dependency", "S01"]).returncode, 1)
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "aborted", "S01-SCOPE.md")))

        run_cmd([self.bmc_log, "next-slice"])
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO transitions (slice_id, from_phase, to_phase, details) VALUES ('S02', 'Phase 1: Grill', 'Not Completed', 'legacy')"
        )
        conn.commit()
        conn.close()
        self.assertEqual(run_cmd([self.bmc_log, "check-dependency", "S02"]).returncode, 1)

        self._create_scope("S03", deps="S01")
        self.assertEqual(run_cmd([self.bmc_log, "cbo-sign", "S03"]).returncode, 0)
        self._create_blueprint("S03", deps="S01")
        self._create_testplan("S03", deps="S01")
        r_block = run_cmd([self.bmc_log, "cbo-sign", "S03"])
        self.assertEqual(r_block.returncode, 1)
        self.assertIn("Unresolved dependencies", r_block.stdout)

    def test_dependency_parser_ignores_prose_when_none_or_parenthetical(self):
        self._create_scope("S01", deps="None (filters and counters deferred to S02)")
        self.assertEqual(run_cmd([self.bmc_log, "cbo-sign", "S01"]).returncode, 0)
        self._create_blueprint("S01", deps="None — S02 will extend later")
        self._create_testplan("S01", deps="N/A (see S02)")
        r_sign = run_cmd([self.bmc_log, "cbo-sign", "S01"])
        self.assertEqual(r_sign.returncode, 0, msg=r_sign.stdout)

        # Real dep outside parens is still enforced while prose inside parens is ignored
        self._create_scope("S03", deps="S01 (blocks S04 later)")
        self.assertEqual(run_cmd([self.bmc_log, "cbo-sign", "S03"]).returncode, 0)
        self._create_blueprint("S03", deps="S01 (blocks S04 later)")
        self._create_testplan("S03", deps="S01 (blocks S04 later)")
        r_block = run_cmd([self.bmc_log, "cbo-sign", "S03"])
        self.assertEqual(r_block.returncode, 1)
        self.assertIn("S01", r_block.stdout)
        self.assertNotIn("S04", r_block.stdout)

    def test_abort_from_every_active_phase_and_next_slice_scanning(self):
        # Phase 1 abort
        self._create_scope("S01")
        self.assertEqual(run_cmd([self.bmc_log, "abort", "S01", "p1 abort"]).returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "aborted", "S01-SCOPE.md")))

        # Phase 2 abort
        self._create_scope("S02")
        run_cmd([self.bmc_log, "cbo-sign", "S02"])
        self.assertEqual(run_cmd([self.bmc_log, "abort", "S02", "p2 abort"]).returncode, 0)

        # Phase 3 abort
        self._advance_to_phase_3("S03")
        self.assertEqual(run_cmd([self.bmc_log, "abort", "S03", "p3 abort"]).returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "aborted", "S03-TESTPLAN.md")))

        # Phase 4 abort
        self._advance_to_phase_3("S04")
        run_cmd([self.bmc_log, "task", "S04", "S04-01", "Implemented"])
        run_cmd([self.bmc_log, "transition", "S04", "Phase 3: Build", "Phase 4: QA", "qa"])
        self.assertEqual(run_cmd([self.bmc_log, "abort", "S04", "p4 abort"]).returncode, 0)

        # Phase 5 abort
        self._advance_to_phase_3("S05")
        run_cmd([self.bmc_log, "task", "S05", "S05-01", "Implemented"])
        run_cmd([self.bmc_log, "transition", "S05", "Phase 3: Build", "Phase 4: QA", "qa"])
        run_cmd([self.bmc_log, "qa-case", "S05", "S05-TC01", "Passed"])
        run_cmd([self.bmc_log, "qa-case", "S05", "S05-REG", "Passed"])
        run_cmd([self.bmc_log, "transition", "S05", "Phase 4: QA", "Phase 5: Validation", "val"])
        self._create_demo("S05")
        self.assertEqual(run_cmd([self.bmc_log, "abort", "S05", "p5 abort"]).returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "aborted", "S05-DEMO.md")))

        self.assertEqual(run_cmd([self.bmc_log, "active"]).stdout.strip(), "No active slices found.")
        self.assertEqual(run_cmd([self.bmc_log, "next-slice"]).stdout.strip(), "S06")

    def test_revert_supports_optional_and_explicit_ftc_and_resets_regression(self):
        self._advance_to_phase_3("S01", cases=["S01-TC01"])
        run_cmd([self.bmc_log, "task", "S01", "S01-01", "Implemented"])
        run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Build", "Phase 4: QA", "qa"])
        run_cmd([self.bmc_log, "qa-case", "S01", "S01-TC01", "Passed"])
        run_cmd([self.bmc_log, "qa-case", "S01", "S01-REG", "Passed"])
        run_cmd([self.bmc_log, "transition", "S01", "Phase 4: QA", "Phase 5: Validation", "val"])
        self._create_demo("S01")

        # Raw P5 -> P3 transition blocked
        self.assertEqual(
            run_cmd([self.bmc_log, "transition", "S01", "Phase 5: Validation", "Phase 3: Build", "bypass"]).returncode,
            1,
        )

        # FIX-01 with S01-F01 and S01-FTC01
        fix1 = self._create_fix("S01", "01", task_ids=["S01-F01"], ftc_ids=["S01-FTC01"], status="Draft")
        r_rev1 = run_cmd([self.bmc_log, "revert", "S01"])
        self.assertEqual(r_rev1.returncode, 0, r_rev1.stdout)
        with open(fix1, "r", encoding="utf-8") as f:
            self.assertIn("- **Status:** Signed", f.read())

        run_cmd([self.bmc_log, "task", "S01", "S01-F01", "Implemented"])
        run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Build", "Phase 4: QA", "retest"])

        # S01-REG was reset to Pending -> cannot skip to Phase 5
        self.assertEqual(
            run_cmd([self.bmc_log, "transition", "S01", "Phase 4: QA", "Phase 5: Validation", "skip"]).returncode,
            1,
        )
        run_cmd([self.bmc_log, "qa-case", "S01", "S01-FTC01", "Passed"])
        run_cmd([self.bmc_log, "qa-case", "S01", "S01-REG", "Passed"])
        run_cmd([self.bmc_log, "transition", "S01", "Phase 4: QA", "Phase 5: Validation", "ok"])

        # FIX-02 with 0 FTCs (cosmetic fix; optional FTC)
        self._create_fix("S01", "02", task_ids=["S01-F02"], ftc_ids=[], status="Draft")
        self.assertEqual(run_cmd([self.bmc_log, "revert", "S01"]).returncode, 0)
        run_cmd([self.bmc_log, "task", "S01", "S01-F02", "Implemented"])
        run_cmd([self.bmc_log, "transition", "S01", "Phase 3: Build", "Phase 4: QA", "cosmetic"])
        run_cmd([self.bmc_log, "qa-case", "S01", "S01-REG", "Passed"])
        run_cmd([self.bmc_log, "transition", "S01", "Phase 4: QA", "Phase 5: Validation", "ok2"])
        self.assertEqual(run_cmd([self.bmc_log, "cbo-sign", "S01"]).returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "completed", "S01-FIX-01.md")))
        self.assertTrue(os.path.isfile(os.path.join(self.work_dir, "completed", "S01-FIX-02.md")))

    def test_v2_database_migration_blocks_active_slices_and_migrates_clean_db(self):
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE transitions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slice_id TEXT NOT NULL,
                from_phase TEXT NOT NULL,
                to_phase TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                details TEXT
            );
            CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slice_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                status TEXT NOT NULL,
                ping_pong_count INTEGER DEFAULT 0,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slice_id TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                agent_role TEXT NOT NULL,
                event_type TEXT NOT NULL,
                message TEXT NOT NULL
            );
            CREATE TABLE command_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                raw_command TEXT NOT NULL,
                action TEXT NOT NULL,
                error_reason TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO transitions (slice_id, from_phase, to_phase, details) VALUES
                ('S01', 'Phase 4: Validation', 'Completed', 'done'),
                ('S02', 'Phase 2: Breakdown', 'Phase 3: Execution', 'exec');
            INSERT INTO tasks (slice_id, task_id, status) VALUES
                ('S01', 'S01-01', 'QA Passed'),
                ('S02', 'S02-01', 'Ready for QA');
        """)
        conn.commit()
        conn.close()

        # Active slice S02 blocks DB migration and leaves user_version at 0
        res_block = run_cmd([self.bmc_log, "active"])
        self.assertEqual(res_block.returncode, 1)
        self.assertIn("S02 (Phase 3: Execution)", res_block.stdout)
        conn = sqlite3.connect(self.db_path)
        self.assertEqual(conn.execute("PRAGMA user_version;").fetchone()[0], 0)
        # Close S02 on v2 -> clean DB migration succeeds
        conn.execute(
            "INSERT INTO transitions (slice_id, from_phase, to_phase, details) VALUES ('S02', 'Phase 3: Execution', 'Aborted', 'closed before v3')"
        )
        conn.commit()
        conn.close()

        res_ok = run_cmd([self.bmc_log, "active"])
        self.assertEqual(res_ok.returncode, 0, res_ok.stdout)
        self.assertEqual(res_ok.stdout.strip(), "No active slices found.")

        conn = sqlite3.connect(self.db_path)
        self.assertEqual(conn.execute("PRAGMA user_version;").fetchone()[0], 3)
        s01_st = conn.execute("SELECT status FROM tasks WHERE task_id = 'S01-01'").fetchone()[0]
        self.assertEqual(s01_st, "QA Passed")
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()}
        self.assertTrue({"qa_cases", "slice_meta"}.issubset(tables))
        conn.close()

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

    def test_help_and_audit_error_handling(self):
        r_help = run_cmd([self.bmc_log, "--help"])
        self.assertEqual(r_help.returncode, 0)
        self.assertIn("qa-case", r_help.stdout)
        self.assertIn("unblock", r_help.stdout)

        for subcmd in ("event", "qa-case", "reject"):
            r_sub = run_cmd([self.bmc_log, subcmd, "--help"])
            self.assertEqual(r_sub.returncode, 0, msg=f"{subcmd} --help failed: {r_sub.stdout}")
            self.assertIn(f"bmc-log {subcmd}", r_sub.stdout)
        r_audit_clean = run_cmd([self.bmc_log, "audit"])
        self.assertEqual(r_audit_clean.returncode, 0)
        self.assertIn("No command errors recorded", r_audit_clean.stdout)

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
        self.assertIn("abc", r_audit.stdout)

    def test_worktree_execution_shares_main_root_and_ignores_unrelated_parent_git(self):
        init_git_repo(self.sandbox)
        with open(os.path.join(self.sandbox, ".gitignore"), "w") as f:
            f.write(".bmc-stuff/crew.db*\n.bmc-stuff/worktrees/\n.bmc-stuff/skills-cache/\n")
        run_cmd(["git", "add", ".gitignore", ".bmc-stuff"], cwd=self.sandbox)
        run_cmd(["git", "commit", "-m", "chore: init"], cwd=self.sandbox)

        wt_dir = os.path.join(self.sandbox, ".bmc-stuff", "worktrees", "S01")
        self.assertEqual(run_cmd(["git", "worktree", "add", wt_dir, "-b", "feature/S01"], cwd=self.sandbox).returncode, 0)

        self._create_scope("S01")
        wt_log = os.path.join(wt_dir, ".bmc-stuff", "bin", "bmc-log")
        r_sign = run_cmd([wt_log, "cbo-sign", "S01"], cwd=wt_dir)
        self.assertEqual(r_sign.returncode, 0, r_sign.stdout)

        self.assertFalse(os.path.exists(os.path.join(wt_dir, ".bmc-stuff", "crew.db")))
        r_main = run_cmd([self.bmc_log, "show-slice", "S01"], cwd=self.sandbox)
        self.assertIn("Phase 2: Design", r_main.stdout)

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
