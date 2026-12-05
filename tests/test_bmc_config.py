import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests.helpers import REPO_ROOT, create_installed_sandbox, init_git_repo, run_cmd


class TestBmcConfig(unittest.TestCase):
    def setUp(self):
        self.sandbox = create_installed_sandbox()
        self.bmc_cfg = os.path.join(self.sandbox, ".bmc-stuff", "bin", "bmc-config")

    def tearDown(self):
        shutil.rmtree(self.sandbox, ignore_errors=True)

    def test_init_defaults_and_show(self):
        res = run_cmd([self.bmc_cfg, "show"])
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["runtime"], "docker")
        self.assertEqual(data["worktrees"], False)
        self.assertEqual(data["max_ping_pong"], 3)
        self.assertEqual(data["communication_mode"], "direct")
        self.assertEqual(data["pr_demo_mode"], "embed")
        self.assertNotIn("tg_auto_check_blueprint", data)

    def test_alias_parity_get_and_set(self):
        pairs = [
            ("ver", "v", "2.0.0-rc1"),
            ("worktree", "worktrees", "true"),
            ("pingpong", "ping_pong", "5"),
            ("comms", "communication", "caveman"),
            ("pr_demo", "pr-demo-mode", "minimal"),
        ]
        for set_alias, get_alias, val in pairs:
            r_set = run_cmd([self.bmc_cfg, "set", set_alias, val])
            self.assertEqual(r_set.returncode, 0, r_set.stdout + r_set.stderr)
            r_get = run_cmd([self.bmc_cfg, "get", get_alias])
            self.assertEqual(r_get.returncode, 0, r_get.stdout + r_get.stderr)
            self.assertEqual(r_get.stdout.strip(), val)

    def test_rejects_unknown_and_typo_keys(self):
        for bad_key in ("worktres", "MyCustom", "tg_auto_check_blueprint"):
            res = run_cmd([self.bmc_cfg, "set", bad_key, "true"])
            self.assertEqual(res.returncode, 1)
            self.assertIn("Unknown configuration key", res.stdout)

    def test_help_exits_zero(self):
        for flag in ("-h", "--help", "help"):
            res = run_cmd([self.bmc_cfg, flag])
            self.assertEqual(res.returncode, 0)
            self.assertIn("Usage:", res.stdout)

    def test_does_not_leak_client_git_tag_when_version_missing(self):
        tmp = tempfile.mkdtemp(prefix="bmc-notag-")
        try:
            run_cmd([os.path.join(REPO_ROOT, "install.sh"), tmp, "-y"])
            init_git_repo(tmp)
            with open(os.path.join(tmp, "app.txt"), "w") as f:
                f.write("hello\n")
            run_cmd(["git", "add", "app.txt"], cwd=tmp)
            run_cmd(["git", "commit", "-m", "init"], cwd=tmp)
            run_cmd(["git", "tag", "v99.88.77"], cwd=tmp)

            os.remove(os.path.join(tmp, ".bmc-stuff", "knowledge", "VERSION"))
            os.remove(os.path.join(tmp, ".bmc-stuff", "config.json"))
            cfg_bin = os.path.join(tmp, ".bmc-stuff", "bin", "bmc-config")
            res = run_cmd([cfg_bin, "get", "version"])
            self.assertEqual(res.returncode, 0)
            self.assertEqual(res.stdout.strip(), "unknown")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_strips_retired_keys_from_v1_config(self):
        cfg_path = os.path.join(self.sandbox, ".bmc-stuff", "config.json")
        with open(cfg_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["tg_auto_check_blueprint"] = True
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(data, f)

        res = run_cmd([self.bmc_cfg, "set", "runtime", "local"])
        self.assertEqual(res.returncode, 0)
        with open(cfg_path, "r", encoding="utf-8") as f:
            updated = json.load(f)
        self.assertNotIn("tg_auto_check_blueprint", updated)
        self.assertEqual(updated["runtime"], "local")

    def test_worktree_aware_resolution(self):
        init_git_repo(self.sandbox)
        with open(os.path.join(self.sandbox, ".gitignore"), "w") as f:
            f.write(".bmc-stuff/crew.db*\n.bmc-stuff/worktrees/\n.bmc-stuff/skills-cache/\n")
        run_cmd(["git", "add", ".gitignore", ".bmc-stuff"], cwd=self.sandbox)
        run_cmd(["git", "commit", "-m", "chore: init"], cwd=self.sandbox)

        wt_dir = os.path.join(self.sandbox, ".bmc-stuff", "worktrees", "S01")
        r_wt = run_cmd(["git", "worktree", "add", wt_dir, "-b", "feature/S01"], cwd=self.sandbox)
        self.assertEqual(r_wt.returncode, 0, r_wt.stderr)

        wt_cfg = os.path.join(wt_dir, ".bmc-stuff", "bin", "bmc-config")
        r_set = run_cmd([wt_cfg, "set", "max_ping_pong", "7"], cwd=wt_dir)
        self.assertEqual(r_set.returncode, 0, r_set.stdout + r_set.stderr)

        r_main = run_cmd([self.bmc_cfg, "get", "max_ping_pong"], cwd=self.sandbox)
        self.assertEqual(r_main.stdout.strip(), "7")


if __name__ == "__main__":
    unittest.main()
