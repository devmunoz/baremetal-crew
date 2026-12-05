import json
import os
import pty
import select
import shutil
import subprocess
import tarfile
import tempfile
import unittest

from tests.helpers import REPO_ROOT, init_git_repo, run_cmd


class TestInstallSh(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bmc-inst-test-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_yes_flag_does_not_hang_in_real_pty(self):
        master_fd, slave_fd = pty.openpty()
        proc = subprocess.Popen(
            [os.path.join(REPO_ROOT, "install.sh"), self.tmp, "-y"],
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            cwd=REPO_ROOT,
            close_fds=True,
        )
        os.close(slave_fd)
        output = bytearray()
        try:
            while True:
                rlist, _, _ = select.select([master_fd], [], [], 10.0)
                if not rlist:
                    proc.kill()
                    self.fail("install.sh -y hung waiting for interactive input in PTY")
                try:
                    chunk = os.read(master_fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                output.extend(chunk)
            ret = proc.wait(timeout=5)
        finally:
            os.close(master_fd)

        self.assertEqual(ret, 0, output.decode("utf-8", errors="replace"))
        self.assertFalse(os.path.lexists(os.path.join(self.tmp, "bmc-log")))
        self.assertFalse(os.path.lexists(os.path.join(self.tmp, "bmc-config")))

    def test_missing_flag_value_exits_cleanly(self):
        res = run_cmd([os.path.join(REPO_ROOT, "install.sh"), self.tmp, "-y", "--runtime"])
        self.assertEqual(res.returncode, 1)
        self.assertIn("requires a value", res.stderr)
        self.assertNotIn("unbound variable", res.stderr)

    def test_upgrade_v1_to_v2_cleans_symlinks_stale_docs_and_retired_crew(self):
        # Create a mock v2 source directory without crew/tech-guru
        mock_src = tempfile.mkdtemp(prefix="bmc-src-v2-")
        try:
            for sub in ("bin", "knowledge", "crew"):
                shutil.copytree(os.path.join(REPO_ROOT, sub), os.path.join(mock_src, sub))
            shutil.copy2(os.path.join(REPO_ROOT, "install.sh"), os.path.join(mock_src, "install.sh"))
            if os.path.exists(os.path.join(mock_src, "crew", "tech-guru")):
                shutil.rmtree(os.path.join(mock_src, "crew", "tech-guru"))
            if os.path.exists(os.path.join(mock_src, "knowledge", "guardrails.md")):
                os.remove(os.path.join(mock_src, "knowledge", "guardrails.md"))

            # Simulate an existing v1.x installation in self.tmp
            os.makedirs(os.path.join(self.tmp, ".bmc-stuff", "bin"))
            os.makedirs(os.path.join(self.tmp, ".bmc-stuff", "knowledge"))
            os.makedirs(os.path.join(self.tmp, ".bmc-stuff", "work"))
            os.makedirs(os.path.join(self.tmp, ".agents", "skills", "tech-guru"))
            os.makedirs(os.path.join(self.tmp, ".agents", "skills", "my-custom-skill"))

            with open(os.path.join(self.tmp, ".bmc-stuff", "knowledge", "guardrails.md"), "w") as f:
                f.write("# old v1 guardrails\n")
            with open(os.path.join(self.tmp, ".bmc-stuff", "work", "S01-SCOPE.md"), "w") as f:
                f.write("# S01 SCOPE\n")
            with open(os.path.join(self.tmp, ".bmc-stuff", "crew.db"), "w") as f:
                f.write("existing-db-placeholder")
            with open(os.path.join(self.tmp, ".bmc-stuff", "config.json"), "w") as f:
                json.dump({"version": "1.3.1", "runtime": "local", "tg_auto_check_blueprint": True}, f)
            with open(os.path.join(self.tmp, ".agents", "skills", "tech-guru", "SKILL.md"), "w") as f:
                f.write("# tech-guru (Advisory Guru Skill)\n")
            with open(os.path.join(self.tmp, ".agents", "skills", "my-custom-skill", "SKILL.md"), "w") as f:
                f.write("# custom\n")

            # Legacy v1 symlink + unrelated regular file / foreign symlink
            os.symlink(".bmc-stuff/bin/bmc-log", os.path.join(self.tmp, "bmc-log"))
            with open(os.path.join(self.tmp, "bmc-config"), "w") as f:
                f.write("regular user file must survive\n")

            res = run_cmd([os.path.join(mock_src, "install.sh"), self.tmp, "-y"])
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            # Legacy symlink removed, regular file preserved
            self.assertFalse(os.path.lexists(os.path.join(self.tmp, "bmc-log")))
            self.assertTrue(os.path.isfile(os.path.join(self.tmp, "bmc-config")))

            # Stale knowledge doc & retired tech-guru removed
            self.assertFalse(os.path.exists(os.path.join(self.tmp, ".bmc-stuff", "knowledge", "guardrails.md")))
            self.assertFalse(os.path.exists(os.path.join(self.tmp, ".agents", "skills", "tech-guru")))

            # User custom skill, work/, crew.db, and runtime setting preserved
            self.assertTrue(os.path.isfile(os.path.join(self.tmp, ".agents", "skills", "my-custom-skill", "SKILL.md")))
            self.assertTrue(os.path.isfile(os.path.join(self.tmp, ".bmc-stuff", "work", "S01-SCOPE.md")))
            with open(os.path.join(self.tmp, ".bmc-stuff", "crew.db"), "r") as f:
                self.assertEqual(f.read(), "existing-db-placeholder")
            with open(os.path.join(self.tmp, ".bmc-stuff", "config.json"), "r") as f:
                cfg = json.load(f)
            self.assertEqual(cfg["runtime"], "local")
            self.assertNotIn("tg_auto_check_blueprint", cfg)
        finally:
            shutil.rmtree(mock_src, ignore_errors=True)

    def test_gitignore_warning_only_without_mutation(self):
        init_git_repo(self.tmp)
        gitignore = os.path.join(self.tmp, ".gitignore")
        with open(gitignore, "w") as f:
            f.write("node_modules/\n")

        res1 = run_cmd([os.path.join(REPO_ROOT, "install.sh"), self.tmp, "-y"])
        self.assertEqual(res1.returncode, 0)
        self.assertIn("[WARNING]", res1.stdout)
        self.assertIn(".bmc-stuff/crew.db", res1.stdout)
        with open(gitignore, "r") as f:
            self.assertEqual(f.read(), "node_modules/\n")

        with open(gitignore, "a") as f:
            f.write(".bmc-stuff/crew.db*\n.bmc-stuff/worktrees/\n.bmc-stuff/skills-cache/\n")
        res2 = run_cmd([os.path.join(REPO_ROOT, "install.sh"), self.tmp, "-y"])
        self.assertEqual(res2.returncode, 0)
        self.assertNotIn("[WARNING]", res2.stdout)

    def test_standalone_pipe_forces_remote_download_even_inside_repo(self):
        pkg_dir = tempfile.mkdtemp(prefix="bmc-pkg-test-")
        try:
            for sub in ("bin", "knowledge", "crew"):
                shutil.copytree(os.path.join(REPO_ROOT, sub), os.path.join(pkg_dir, sub))
            with open(os.path.join(pkg_dir, "knowledge", "VERSION"), "w", encoding="utf-8") as f:
                f.write("v2.0.99-standalone-test\n")

            tar_path = os.path.join(pkg_dir, "baremetal-crew.tar.gz")
            with tarfile.open(tar_path, "w:gz") as tf:
                for sub in ("bin", "knowledge", "crew"):
                    tf.add(os.path.join(pkg_dir, sub), arcname=sub)

            with open(os.path.join(REPO_ROOT, "install.sh"), "r", encoding="utf-8") as f:
                script_text = f.read()

            env = os.environ.copy()
            env["BMC_RELEASE_URL"] = f"file://{tar_path}"
            res = subprocess.run(
                ["bash", "-s", "--", self.tmp, "-y"],
                cwd=REPO_ROOT,
                env=env,
                input=script_text,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("Standalone installation detected", res.stdout)

            cfg_bin = os.path.join(self.tmp, ".bmc-stuff", "bin", "bmc-config")
            r_ver = run_cmd([cfg_bin, "get", "version"])
            self.assertEqual(r_ver.returncode, 0, r_ver.stdout + r_ver.stderr)
            self.assertEqual(r_ver.stdout.strip(), "v2.0.99-standalone-test")
        finally:
            shutil.rmtree(pkg_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
