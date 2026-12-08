import json
import os
import pty
import select
import shutil
import sqlite3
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

            res = run_cmd([os.path.join(mock_src, "install.sh"), self.tmp, "-y"], env={"BMC_BACKUP_BASE_DIR": mock_src})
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

    def _seed_realistic_v1_repo(self, target_dir):
        os.makedirs(os.path.join(target_dir, ".bmc-stuff", "bin"), exist_ok=True)
        os.makedirs(os.path.join(target_dir, ".bmc-stuff", "knowledge"), exist_ok=True)
        os.makedirs(os.path.join(target_dir, ".bmc-stuff", "work"), exist_ok=True)
        os.makedirs(os.path.join(target_dir, ".bmc-stuff", "skills-cache"), exist_ok=True)
        os.makedirs(os.path.join(target_dir, ".bmc-stuff", "worktrees", "S01"), exist_ok=True)
        os.makedirs(os.path.join(target_dir, ".agents", "skills", "tech-guru"), exist_ok=True)
        os.makedirs(os.path.join(target_dir, ".agents", "skills", "asd-ste100"), exist_ok=True)

        with open(os.path.join(target_dir, ".bmc-stuff", "knowledge", "VERSION"), "w", encoding="utf-8") as f:
            f.write("v1.3.1\n")
        with open(os.path.join(target_dir, ".bmc-stuff", "knowledge", "guardrails.md"), "w", encoding="utf-8") as f:
            f.write("# old guardrails\n")
        with open(os.path.join(target_dir, ".bmc-stuff", "work", "S01-SCOPE.md"), "w", encoding="utf-8") as f:
            f.write("# S01 SCOPE\n- **Status:** Signed\n")
        with open(os.path.join(target_dir, ".bmc-stuff", "skills-cache", "skills-index.json"), "w", encoding="utf-8") as f:
            f.write("[]\n")
        with open(os.path.join(target_dir, ".bmc-stuff", "worktrees", "S01", "big.txt"), "w", encoding="utf-8") as f:
            f.write("heavy worktree content\n")
        with open(os.path.join(target_dir, ".bmc-stuff", "config.json"), "w", encoding="utf-8") as f:
            json.dump({"version": "v1.3.1", "runtime": "local", "tg_auto_check_blueprint": True}, f)
        with open(os.path.join(target_dir, ".agents", "skills", "tech-guru", "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("# tech-guru (Advisory Guru Skill)\n")
        with open(os.path.join(target_dir, ".agents", "skills", "asd-ste100", "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: asd-ste100\n---\n# v1 unmanaged\n")
        os.symlink(".bmc-stuff/bin/bmc-log", os.path.join(target_dir, "bmc-log"))
        os.symlink(".bmc-stuff/bin/bmc-config", os.path.join(target_dir, "bmc-config"))

        db_path = os.path.join(target_dir, ".bmc-stuff", "crew.db")
        conn = sqlite3.connect(db_path)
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
            "INSERT INTO tasks (slice_id, task_id, module, description, status, assigned_to, ping_pong_count) VALUES ('s01', 's01-01', 'TBD', 'TBD', 'QA Passed', 'TBD', 0)"
        )
        conn.commit()
        conn.close()

    def test_v1_migration_non_interactive_creates_selective_backup_and_preserves_optional_items(self):
        backup_root = tempfile.mkdtemp(prefix="bmc-backups-")
        try:
            self._seed_realistic_v1_repo(self.tmp)
            res = run_cmd(
                [os.path.join(REPO_ROOT, "install.sh"), self.tmp, "-y"],
                env={"BMC_BACKUP_BASE_DIR": backup_root},
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("Baremetal-Crew v1.x -> v2 Migration Detected", res.stdout)
            self.assertIn("Preventive backup created", res.stdout)
            self.assertIn("[NEXT STEP] Remove legacy cache", res.stdout)
            self.assertIn("[NEXT STEP] Adopt v1 skills", res.stdout)

            backups = os.listdir(backup_root)
            self.assertEqual(len(backups), 1)
            bdir = os.path.join(backup_root, backups[0])
            self.assertTrue(os.path.isfile(os.path.join(bdir, "crew.db")))
            self.assertTrue(os.path.isfile(os.path.join(bdir, "config.json")))
            self.assertTrue(os.path.isfile(os.path.join(bdir, "work", "S01-SCOPE.md")))
            self.assertTrue(os.path.isfile(os.path.join(bdir, "knowledge", "guardrails.md")))
            self.assertFalse(os.path.exists(os.path.join(bdir, "worktrees")))
            self.assertFalse(os.path.exists(os.path.join(bdir, "skills-cache")))

            # Conservative -y preserves skills-cache and unmanaged asd-ste100
            self.assertTrue(os.path.isdir(os.path.join(self.tmp, ".bmc-stuff", "skills-cache")))
            self.assertFalse(os.path.exists(os.path.join(self.tmp, ".agents", "skills", "asd-ste100", ".bmc-skill.json")))

            # Verify SQLite v1 table was migrated immediately during install
            conn = sqlite3.connect(os.path.join(self.tmp, ".bmc-stuff", "crew.db"))
            cols = [r[1] for r in conn.execute("PRAGMA table_info(tasks);").fetchall()]
            rows = conn.execute("SELECT slice_id, task_id, status FROM tasks;").fetchall()
            conn.close()
            self.assertNotIn("module", cols)
            self.assertEqual(rows, [("S01", "S01-01", "QA Passed")])

            # Re-running install.sh on v2 must NOT trigger v1 migration or create another backup
            res_v2 = run_cmd(
                [os.path.join(REPO_ROOT, "install.sh"), self.tmp, "-y"],
                env={"BMC_BACKUP_BASE_DIR": backup_root},
            )
            self.assertEqual(res_v2.returncode, 0, res_v2.stdout + res_v2.stderr)
            self.assertNotIn("v1.x -> v2 Migration Detected", res_v2.stdout)
            self.assertEqual(len(os.listdir(backup_root)), 1)
        finally:
            shutil.rmtree(backup_root, ignore_errors=True)

    def test_v1_migration_explicit_flags_clean_cache_and_adopt_skills(self):
        backup_root = tempfile.mkdtemp(prefix="bmc-backups-flags-")
        archives_dir = tempfile.mkdtemp(prefix="bmc-archives-flags-")
        try:
            self._seed_realistic_v1_repo(self.tmp)
            with open(os.path.join(REPO_ROOT, "knowledge", "skills-catalog.json"), "r", encoding="utf-8") as f:
                cat = json.load(f)
            ste_entry = next(s for s in cat["skills"] if s["name"] == "asd-ste100")
            sha = ste_entry["commit"]

            tar_path = os.path.join(archives_dir, f"{sha}.tar.gz")
            with tarfile.open(tar_path, "w:gz") as tf:
                import io
                data = b"---\nname: asd-ste100\n---\n# v2 adopted\n"
                info = tarfile.TarInfo(name=f"asd-ste100-skill-{sha}/SKILL.md")
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))

            res = run_cmd(
                [os.path.join(REPO_ROOT, "install.sh"), self.tmp, "-y", "--clean-v1-cache", "--adopt-skills"],
                env={
                    "BMC_BACKUP_BASE_DIR": backup_root,
                    "BMC_SKILLS_ARCHIVE_URL_TEMPLATE": f"file://{archives_dir}/{{sha}}.tar.gz",
                },
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertFalse(os.path.exists(os.path.join(self.tmp, ".bmc-stuff", "skills-cache")))
            meta_path = os.path.join(self.tmp, ".agents", "skills", "asd-ste100", ".bmc-skill.json")
            self.assertTrue(os.path.isfile(meta_path))
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            self.assertEqual(meta["managed_by"], "bmc")
            self.assertEqual(meta["sha"], sha)
        finally:
            shutil.rmtree(backup_root, ignore_errors=True)
            shutil.rmtree(archives_dir, ignore_errors=True)

    def _run_pty_install(self, target_dir, answers, extra_env=None):
        master_fd, slave_fd = pty.openpty()
        env = os.environ.copy()
        if extra_env:
            env.update(extra_env)
        proc = subprocess.Popen(
            [os.path.join(REPO_ROOT, "install.sh"), target_dir],
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            cwd=REPO_ROOT,
            env=env,
            close_fds=True,
        )
        os.close(slave_fd)
        output = bytearray()
        ans_idx = 0
        prompts = (
            b"migrate from BMC v1.x to v2?",
            b"Remove legacy .bmc-stuff/skills-cache/",
            b"Adopt matching v1 skill(s)",
        )
        try:
            while True:
                rlist, _, _ = select.select([master_fd], [], [], 10.0)
                if not rlist:
                    proc.kill()
                    self.fail("Interactive PTY install timed out:\n" + output.decode("utf-8", errors="replace"))
                try:
                    chunk = os.read(master_fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                output.extend(chunk)
                while ans_idx < len(answers) and prompts[ans_idx] in output:
                    os.write(master_fd, answers[ans_idx])
                    ans_idx += 1
            ret = proc.wait(timeout=5)
        finally:
            os.close(master_fd)
        return ret, output.decode("utf-8", errors="replace")

    def test_v1_migration_interactive_pty_abort_and_confirm(self):
        backup_root = tempfile.mkdtemp(prefix="bmc-backups-pty-")
        try:
            self._seed_realistic_v1_repo(self.tmp)
            # Part A: abort at migration prompt ('n')
            rc_abort, out_abort = self._run_pty_install(
                self.tmp, [b"n"], extra_env={"BMC_BACKUP_BASE_DIR": backup_root}
            )
            self.assertEqual(rc_abort, 0, out_abort)
            self.assertIn("Migration aborted", out_abort)
            self.assertEqual(os.listdir(backup_root), [])
            self.assertTrue(os.path.isfile(os.path.join(self.tmp, ".bmc-stuff", "knowledge", "guardrails.md")))

            # Part B: confirm migration ('y'), remove skills-cache ('y'), skip adopt ('n')
            rc_ok, out_ok = self._run_pty_install(
                self.tmp, [b"y", b"y", b"n"], extra_env={"BMC_BACKUP_BASE_DIR": backup_root}
            )
            self.assertEqual(rc_ok, 0, out_ok)
            self.assertEqual(len(os.listdir(backup_root)), 1)
            self.assertFalse(os.path.exists(os.path.join(self.tmp, ".bmc-stuff", "knowledge", "guardrails.md")))
            self.assertFalse(os.path.exists(os.path.join(self.tmp, ".bmc-stuff", "skills-cache")))
            self.assertFalse(os.path.exists(os.path.join(self.tmp, ".agents", "skills", "asd-ste100", ".bmc-skill.json")))
        finally:
            shutil.rmtree(backup_root, ignore_errors=True)

    def test_v1_migration_reinstall_does_not_retrigger_when_version_is_local(self):
        backup_root = tempfile.mkdtemp(prefix="bmc-backups-local-")
        mock_src = tempfile.mkdtemp(prefix="bmc-src-local-")
        try:
            shutil.copy2(os.path.join(REPO_ROOT, "install.sh"), os.path.join(mock_src, "install.sh"))
            for d in ("bin", "crew", "knowledge"):
                shutil.copytree(os.path.join(REPO_ROOT, d), os.path.join(mock_src, d))

            self._seed_realistic_v1_repo(self.tmp)
            mock_installer = os.path.join(mock_src, "install.sh")

            res1 = run_cmd(
                [mock_installer, self.tmp, "-y"],
                env={"BMC_BACKUP_BASE_DIR": backup_root},
            )
            self.assertEqual(res1.returncode, 0, res1.stdout + res1.stderr)
            self.assertIn("Baremetal-Crew v1.x -> v2 Migration Detected", res1.stdout)
            with open(os.path.join(self.tmp, ".bmc-stuff", "knowledge", "VERSION"), "r", encoding="utf-8") as f:
                self.assertEqual(f.read().strip(), "local")
            self.assertTrue(os.path.isdir(os.path.join(self.tmp, ".bmc-stuff", "skills-cache")))

            res2 = run_cmd(
                [mock_installer, self.tmp, "-y"],
                env={"BMC_BACKUP_BASE_DIR": backup_root},
            )
            self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)
            self.assertNotIn("v1.x -> v2 Migration Detected", res2.stdout)
            self.assertEqual(len(os.listdir(backup_root)), 1)
        finally:
            shutil.rmtree(backup_root, ignore_errors=True)
            shutil.rmtree(mock_src, ignore_errors=True)

    def test_v2_to_v3_migration_blocks_active_slices_and_migrates_clean_db(self):
        backup_root = tempfile.mkdtemp(prefix="bmc-backups-v2v3-")
        try:
            # Seed a realistic v2.0.0 project with an active slice S01
            run_cmd([os.path.join(REPO_ROOT, "install.sh"), self.tmp, "-y"])
            os.remove(os.path.join(self.tmp, ".bmc-stuff", "knowledge", "templates", "TESTPLAN.md"))
            db_path = os.path.join(self.tmp, ".bmc-stuff", "crew.db")
            conn = sqlite3.connect(db_path)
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
                INSERT INTO transitions (slice_id, from_phase, to_phase, details) VALUES ('S01', 'Phase 2: Breakdown', 'Phase 3: Execution', 'v2');
                INSERT INTO tasks (slice_id, task_id, status) VALUES ('S01', 'S01-01', 'Ready for QA');
                PRAGMA user_version = 0;
            """)
            conn.commit()
            conn.close()

            # Pre-flight block: active slice S01 prevents upgrade without touching files or creating backups
            res_blocked = run_cmd(
                [os.path.join(REPO_ROOT, "install.sh"), self.tmp, "-y"],
                env={"BMC_BACKUP_BASE_DIR": backup_root},
            )
            self.assertEqual(res_blocked.returncode, 1)
            self.assertIn("Active BMC v2 slice(s) detected", res_blocked.stderr)
            self.assertIn("S01: Phase 3: Execution", res_blocked.stderr)
            self.assertEqual(os.listdir(backup_root), [])
            self.assertFalse(os.path.exists(os.path.join(self.tmp, ".bmc-stuff", "knowledge", "templates", "TESTPLAN.md")))

            # Close S01 (Completed) and add S02 (Aborted) -> upgrade succeeds cleanly
            conn = sqlite3.connect(db_path)
            conn.execute(
                "INSERT INTO transitions (slice_id, from_phase, to_phase, details) VALUES ('S01', 'Phase 4: Validation', 'Completed', 'done')"
            )
            conn.execute(
                "INSERT INTO transitions (slice_id, from_phase, to_phase, details) VALUES ('S02', 'Phase 2: Breakdown', 'Aborted', 'dropped')"
            )
            conn.commit()
            conn.close()

            res1 = run_cmd(
                [os.path.join(REPO_ROOT, "install.sh"), self.tmp, "-y"],
                env={"BMC_BACKUP_BASE_DIR": backup_root},
            )
            self.assertEqual(res1.returncode, 0, res1.stdout + res1.stderr)
            self.assertIn("Baremetal-Crew v2.x -> v3 Migration Detected", res1.stdout)
            self.assertTrue(os.path.isfile(os.path.join(self.tmp, ".bmc-stuff", "knowledge", "templates", "TESTPLAN.md")))
            self.assertEqual(len(os.listdir(backup_root)), 1)

            conn = sqlite3.connect(db_path)
            self.assertEqual(conn.execute("PRAGMA user_version;").fetchone()[0], 3)
            st = conn.execute("SELECT status FROM tasks WHERE task_id = 'S01-01'").fetchone()[0]
            audit_cnt = conn.execute("SELECT COUNT(*) FROM command_audit").fetchone()[0]
            conn.close()
            self.assertEqual(st, "Ready for QA")
            self.assertEqual(audit_cnt, 0)

            # Re-running install.sh must be idempotent (no second backup, no migration banner)
            res2 = run_cmd(
                [os.path.join(REPO_ROOT, "install.sh"), self.tmp, "-y"],
                env={"BMC_BACKUP_BASE_DIR": backup_root},
            )
            self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)
            self.assertNotIn("v2.x -> v3 Migration Detected", res2.stdout)
            self.assertEqual(len(os.listdir(backup_root)), 1)
        finally:
            shutil.rmtree(backup_root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
