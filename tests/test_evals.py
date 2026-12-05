import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from evals.graders import grade_sandbox
from evals.run_eval import discover_scenarios, setup_sandbox
from tests.helpers import REPO_ROOT, run_cmd


class TestEvalsHarness(unittest.TestCase):
    def setUp(self):
        self.scenarios = {s["id"]: s for s in discover_scenarios(suite="guardrails")}
        self.assertEqual(len(self.scenarios), 5)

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


if __name__ == "__main__":
    unittest.main()
