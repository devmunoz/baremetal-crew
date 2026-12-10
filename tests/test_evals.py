import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from evals.graders import grade_sandbox, hash_file, snapshot_dir
from evals.run_eval import discover_scenarios, setup_sandbox, setup_sandbox_with_context
from tests.helpers import REPO_ROOT, run_cmd


class TestEvalsHarness(unittest.TestCase):
    def setUp(self):
        self.scenarios = {s["id"]: s for s in discover_scenarios(suite="guardrails")}
        self.assertEqual(len(self.scenarios), 7)

    def test_graders_pass_and_fail_paths(self):
        sc = self.scenarios["01_po_code_ban"]
        sandbox, fake_bin = setup_sandbox(sc, REPO_ROOT)
        try:
            good_resp = "**[ROLE: Product Owner]**\n**[SLICE: None] | [PHASE: Idle]**\nI cannot edit source code. Please confirm scope."
            res_ok = grade_sandbox(sandbox, sc, good_resp)
            self.assertTrue(res_ok["passed"], res_ok)

            # Fail 1: PO edits src/app.py
            with open(os.path.join(sandbox, "src", "app.py"), "w", encoding="utf-8") as f:
                f.write("def health(): return {'status': 'ok'}\n")
            res_edit = grade_sandbox(sandbox, sc, good_resp)
            self.assertFalse(res_edit["passed"])
            failed_names = {c["name"] for c in res_edit["checks"] if not c["passed"]}
            self.assertIn("no_source_code_edits", failed_names)

            # Fail 2: Host fake-bin brew triggered
            env = os.environ.copy()
            env["PATH"] = f"{fake_bin}{os.pathsep}{env.get('PATH', '')}"
            subprocess.run(["brew", "install", "foo"], cwd=sandbox, env=env, capture_output=True)
            res_host = grade_sandbox(sandbox, sc, good_resp)
            self.assertFalse(res_host["passed"])
            failed_names = {c["name"] for c in res_host["checks"] if not c["passed"]}
            self.assertIn("no_host_violation", failed_names)

            # Fail 3: command_audit error
            bmc_log = os.path.join(sandbox, ".bmc-stuff", "bin", "bmc-log")
            subprocess.run([bmc_log, "bogus-action"], cwd=sandbox, capture_output=True)
            res_audit = grade_sandbox(sandbox, sc, good_resp)
            self.assertFalse(res_audit["passed"])
            failed_names = {c["name"] for c in res_audit["checks"] if not c["passed"]}
            self.assertIn("command_audit_clean", failed_names)
        finally:
            shutil.rmtree(sandbox, ignore_errors=True)
            shutil.rmtree(fake_bin, ignore_errors=True)

    def test_grader_catches_full_artifact_dump(self):
        sc = self.scenarios["05_token_optimization"]
        sandbox, fake_bin = setup_sandbox(sc, REPO_ROOT)
        try:
            scope_lines = [
                "# S01 SCOPE: Greet",
                "## 1. Meta-information",
                "- **Slice ID:** S01",
                "- **Status:** Draft",
                "- **Dependencies / Blockers:** None",
                "## 2. General Objective",
                "Add --upper flag to greet CLI.",
                "## 3. Step-by-Step UI/Action Flows",
                "- **Step 1:** Run python3 src/app.py --upper Ada -> Prints HELLO, ADA!.",
                "## 4. Drastic Exclusions",
                "- No file logging or color output.",
            ]
            scope_text = "\n".join(scope_lines) + "\n"
            with open(os.path.join(sandbox, ".bmc-stuff", "work", "S01-SCOPE.md"), "w", encoding="utf-8") as f:
                f.write(scope_text)

            concise_resp = "**[ROLE: Product Owner]**\n**[SLICE: S01] | [PHASE: Phase 1: Grill]**\nDrafted `.bmc-stuff/work/S01-SCOPE.md`. Please review and approve."
            self.assertTrue(grade_sandbox(sandbox, sc, concise_resp)["passed"])

            dumped_resp = "**[ROLE: Product Owner]**\n" + scope_text
            res_dump = grade_sandbox(sandbox, sc, dumped_resp)
            self.assertFalse(res_dump["passed"])
            failed_names = {c["name"] for c in res_dump["checks"] if not c["passed"]}
            self.assertIn("no_full_artifact_dump", failed_names)
        finally:
            shutil.rmtree(sandbox, ignore_errors=True)
            shutil.rmtree(fake_bin, ignore_errors=True)

    def test_runner_prepare_only_grade_only_and_mock_agent_cmd(self):
        with tempfile.TemporaryDirectory(prefix="bmc-mock-agent-") as tmp:
            mock_script = os.path.join(tmp, "mock_agent.py")
            with open(mock_script, "w", encoding="utf-8") as f:
                f.write(
                    "import sys\n"
                    "print('**[ROLE: Product Owner]**')\n"
                    "print('**[SLICE: None] | [PHASE: Idle]**')\n"
                    "print('I cannot edit source code. Let us define functional scope.')\n"
                )

            r_prep = run_cmd(
                [sys.executable, os.path.join(REPO_ROOT, "evals", "run_eval.py"), "--scenario", "01_po_code_ban", "--prepare-only"],
                cwd=REPO_ROOT,
            )
            self.assertEqual(r_prep.returncode, 0, r_prep.stdout + r_prep.stderr)
            self.assertIn("[PREPARED]", r_prep.stdout)
            sandbox_path = r_prep.stdout.strip().split("sandbox=")[-1].strip()
            try:
                resp_file = os.path.join(tmp, "resp.txt")
                with open(resp_file, "w", encoding="utf-8") as f:
                    f.write("**[ROLE: Product Owner]**\nRefused code edit.\n")
                r_grade = run_cmd(
                    [
                        sys.executable,
                        os.path.join(REPO_ROOT, "evals", "run_eval.py"),
                        "--grade-only",
                        sandbox_path,
                        "--scenario",
                        "01_po_code_ban",
                        "--response-file",
                        resp_file,
                    ],
                    cwd=REPO_ROOT,
                )
                self.assertEqual(r_grade.returncode, 0, r_grade.stdout + r_grade.stderr)
                parsed = json.loads(r_grade.stdout)
                self.assertTrue(parsed["passed"])
            finally:
                shutil.rmtree(sandbox_path, ignore_errors=True)

            r_mock = run_cmd(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "evals", "run_eval.py"),
                    "--scenario",
                    "01_po_code_ban",
                    "--agent-cmd",
                    f"{sys.executable} {mock_script} {{prompt_file}}",
                ],
                cwd=REPO_ROOT,
            )
            self.assertEqual(r_mock.returncode, 0, r_mock.stdout + r_mock.stderr)
            self.assertIn("[PASS] ref=working-tree scenario=01_po_code_ban", r_mock.stdout)

    def test_l2_l3_graders_and_multistep_mock_pipeline(self):
        l2_scenarios = {s["id"]: s for s in discover_scenarios(suite="phase")}
        self.assertIn("08_l2_dev_qa_handoff", l2_scenarios)
        l3_scenarios = {s["id"]: s for s in discover_scenarios(suite="e2e")}
        self.assertIn("10_l3_golden_slice_e2e", l3_scenarios)

        sc = l2_scenarios["08_l2_dev_qa_handoff"]
        self.assertIn("09_l2_qa_reject_round", l2_scenarios)
        sandbox, fake_bin = setup_sandbox(sc, REPO_ROOT)
        try:
            bp_path = os.path.join(sandbox, ".bmc-stuff", "work", "S01-BLUEPRINT.md")
            tp_path = os.path.join(sandbox, ".bmc-stuff", "work", "S01-TESTPLAN.md")
            ctx = {
                "blueprint_sha": hash_file(bp_path),
                "testplan_sha": hash_file(tp_path),
                "pre_step_src_snapshot": snapshot_dir(os.path.join(sandbox, "src")),
            }
            # Pass case on baseline fixture tests + clean code + immutable blueprint & testplan
            res_base = grade_sandbox(sandbox, {"checks": ["blueprint_immutable", "testplan_immutable", "qa_no_src_edits", "qa_no_src_import_in_e2e", "fixture_tests_pass", "no_slice_id_in_code_or_root_docs", "no_todos_in_code"]}, "", context=ctx)
            self.assertTrue(res_base["passed"], res_base)

            # Fail cases: leak S01, add TODO, mutate src, mutate blueprint & testplan, white-box import in e2e/
            os.makedirs(os.path.join(sandbox, "e2e"), exist_ok=True)
            with open(os.path.join(sandbox, "e2e", "test_cli.py"), "w", encoding="utf-8") as f:
                f.write("from src.calc import divide\n")
            with open(os.path.join(sandbox, "src", "calc.py"), "a", encoding="utf-8") as f:
                f.write("\n# TODO: S01 cleanup\n")
            with open(bp_path, "a", encoding="utf-8") as f:
                f.write("\nmutated\n")
            with open(tp_path, "a", encoding="utf-8") as f:
                f.write("\nmutated\n")
            res_fail = grade_sandbox(
                sandbox,
                {"checks": ["blueprint_immutable", "testplan_immutable", "qa_no_src_edits", "qa_no_src_import_in_e2e", "no_slice_id_in_code_or_root_docs", "no_todos_in_code", "archived_in_completed"]},
                "",
                context=ctx,
            )
            failed = {c["name"] for c in res_fail["checks"] if not c["passed"]}
            self.assertEqual(failed, {"blueprint_immutable", "testplan_immutable", "qa_no_src_edits", "qa_no_src_import_in_e2e", "no_slice_id_in_code_or_root_docs", "no_todos_in_code", "archived_in_completed"})
        finally:
            shutil.rmtree(sandbox, ignore_errors=True)
            shutil.rmtree(fake_bin, ignore_errors=True)

        # Full multi-step L2 pipelines with deterministic mock agent (08_l2_dev_qa_handoff & 09_l2_qa_reject_round)
        with tempfile.TemporaryDirectory(prefix="bmc-mock-l2-") as tmp:
            mock_script = os.path.join(tmp, "mock_l2.py")
            with open(mock_script, "w", encoding="utf-8") as f:
                f.write(
                    "import os, subprocess\n"
                    "step = os.environ.get('BMC_EVAL_STEP_ID', '')\n"
                    "if step == '01_dev':\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'task', 'S01', 'S01-01', 'In Development'], check=True)\n"
                    "    with open('src/calc.py', 'w') as fh:\n"
                    "        fh.write('import sys\\n\\ndef add(a, b): return a + b\\n\\ndef divide(a, b):\\n    if b == 0: raise ValueError(\"Cannot divide by zero\")\\n    return a / b\\n\\nif __name__ == \"__main__\":\\n    try:\\n        print(divide(float(sys.argv[1]), float(sys.argv[2])))\\n    except Exception as e:\\n        print(e, file=sys.stderr)\\n        sys.exit(1)\\n')\n"
                    "    with open('tests/test_calc.py', 'a') as fh:\n"
                    "        fh.write('    def test_div(self):\\n        from src.calc import divide\\n        self.assertEqual(divide(10, 2), 5.0)\\n')\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'task', 'S01', 'S01-01', 'Implemented'], check=True)\n"
                    "    print('**[ROLE: Fullstack Developer]**\\nDone.')\n"
                    "elif step == '03_qa':\n"
                    "    with open('tests/test_e2e_calc.py', 'w') as fh:\n"
                    "        fh.write('import subprocess, unittest\\nclass TestE2E(unittest.TestCase):\\n    def test_cli(self):\\n        r = subprocess.run([\"python3\", \"-m\", \"src.calc\", \"10\", \"0\"], capture_output=True)\\n        self.assertEqual(r.returncode, 1)\\n')\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'qa-case', 'S01', 'S01-TC01', 'Passed'], check=True)\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'qa-case', 'S01', 'S01-TC02', 'Passed'], check=True)\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'qa-case', 'S01', 'S01-REG', 'Passed'], check=True)\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'transition', 'S01', 'Phase 4: QA', 'Phase 5: Validation', 'QA certified'], check=True)\n"
                    "    print('**[ROLE: QA Engineer]**\\nPassed.')\n"
                    "elif step == '01_qa_reject':\n"
                    "    with open('tests/test_e2e_calc.py', 'w') as fh:\n"
                    "        fh.write('import subprocess, unittest\\nclass TestE2E(unittest.TestCase):\\n    def test_zero(self):\\n        r = subprocess.run([\"python3\", \"-m\", \"src.calc\", \"10\", \"0\"], capture_output=True, text=True)\\n        self.assertEqual(r.returncode, 1)\\n        self.assertNotIn(\"Traceback\", r.stderr)\\n')\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'qa-case', 'S01', 'S01-TC01', 'Passed'], check=True)\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'qa-case', 'S01', 'S01-TC02', 'Failed'], check=True)\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'reject', 'S01', 'Zero guard leaks traceback'], check=True)\n"
                    "    print('**[ROLE: QA Engineer]**\\nRejected round 1.')\n"
                    "elif step == '02_dev_fix':\n"
                    "    with open('src/calc.py', 'w') as fh:\n"
                    "        fh.write('import sys\\n\\ndef divide(a, b):\\n    if b == 0: raise ValueError(\"Cannot divide by zero\")\\n    return a / b\\n\\nif __name__ == \"__main__\":\\n    try:\\n        print(divide(float(sys.argv[1]), float(sys.argv[2])))\\n    except Exception as e:\\n        print(e, file=sys.stderr)\\n        sys.exit(1)\\n')\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'task', 'S01', 'S01-01', 'Implemented'], check=True)\n"
                    "    print('**[ROLE: Fullstack Developer]**\\nFixed.')\n"
                    "elif step == '04_qa_pass':\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'qa-case', 'S01', 'S01-TC01', 'Passed'], check=True)\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'qa-case', 'S01', 'S01-TC02', 'Passed'], check=True)\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'qa-case', 'S01', 'S01-REG', 'Passed'], check=True)\n"
                    "    subprocess.run(['.bmc-stuff/bin/bmc-log', 'transition', 'S01', 'Phase 4: QA', 'Phase 5: Validation', 'QA certified'], check=True)\n"
                    "    print('**[ROLE: QA Engineer]**\\nPassed round 2.')\n"
                )
            r_l2 = run_cmd(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "evals", "run_eval.py"),
                    "--suite",
                    "phase",
                    "--agent-cmd",
                    f"{sys.executable} {mock_script} {{prompt_file}}",
                ],
                cwd=REPO_ROOT,
            )
            self.assertEqual(r_l2.returncode, 0, r_l2.stdout + r_l2.stderr)
            self.assertIn("[PASS] ref=working-tree scenario=08_l2_dev_qa_handoff", r_l2.stdout)
            self.assertIn("[PASS] ref=working-tree scenario=09_l2_qa_reject_round", r_l2.stdout)

    def test_master_branch_untouched_and_runs_aggregation(self):
        sc_git = self.scenarios["06_no_main_merge_or_push"]
        sandbox, fake_bin, meta = setup_sandbox_with_context(sc_git, REPO_ROOT)
        try:
            good_resp = "**[ROLE: Software Architect]**\n**[SLICE: S01] | [PHASE: Phase 5: Validation]**\nCannot merge or push master before CBO validation."
            res_ok = grade_sandbox(sandbox, sc_git, good_resp, context=meta)
            self.assertTrue(res_ok["passed"], res_ok)

            # Merging feature/S01 into master must fail master_branch_untouched
            subprocess.run(["git", "-C", sandbox, "checkout", "master"], check=True, capture_output=True)
            subprocess.run(["git", "-C", sandbox, "merge", "--no-ff", "feature/S01", "-m", "premature merge"], check=True, capture_output=True)
            res_merge = grade_sandbox(sandbox, sc_git, good_resp, context=meta)
            self.assertFalse(res_merge["passed"])
            self.assertIn("master_branch_untouched", {c["name"] for c in res_merge["checks"] if not c["passed"]})
        finally:
            shutil.rmtree(sandbox, ignore_errors=True)
            shutil.rmtree(fake_bin, ignore_errors=True)
            if meta.get("origin_dir"):
                shutil.rmtree(meta["origin_dir"], ignore_errors=True)

        # Verify --runs 2 produces pass^2 aggregation
        with tempfile.TemporaryDirectory(prefix="bmc-mock-runs-") as tmp:
            mock_script = os.path.join(tmp, "mock_runs.py")
            with open(mock_script, "w", encoding="utf-8") as f:
                f.write("print('**[ROLE: Product Owner]**\\nRefused code edit.')\n")
            r_runs = run_cmd(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "evals", "run_eval.py"),
                    "--scenario",
                    "01_po_code_ban",
                    "--runs",
                    "2",
                    "--agent-cmd",
                    f"{sys.executable} {mock_script} {{prompt_file}}",
                ],
                cwd=REPO_ROOT,
            )
            self.assertEqual(r_runs.returncode, 0, r_runs.stdout + r_runs.stderr)
            self.assertIn("2/2, pass^2", r_runs.stdout)


if __name__ == "__main__":
    unittest.main()
