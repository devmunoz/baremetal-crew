import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import ssl
import tarfile
import tempfile
import unittest
import urllib.error
from unittest import mock

from tests.helpers import REPO_ROOT, create_installed_sandbox, run_cmd

SHA_V1 = "1111111111111111111111111111111111111111"
SHA_V2 = "2222222222222222222222222222222222222222"


def make_skill_tarball(tar_path, top_dir, skill_rel_path, files_dict):
    with tarfile.open(tar_path, "w:gz") as tf:
        for rel_file, content in files_dict.items():
            arcname = f"{top_dir}/{skill_rel_path}/{rel_file}"
            data = content.encode("utf-8")
            info = tarfile.TarInfo(name=arcname)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))


class TestBmcIndexSkills(unittest.TestCase):
    def setUp(self):
        self.base_tmp = tempfile.mkdtemp(prefix="bmc-skills-test ")
        self.project = os.path.join(self.base_tmp, "my project dir")
        os.makedirs(self.project)
        r = run_cmd([os.path.join(REPO_ROOT, "install.sh"), self.project, "-y"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.cli = os.path.join(self.project, ".bmc-stuff", "bin", "bmc-index-skills")
        self.catalog_path = os.path.join(self.project, ".bmc-stuff", "knowledge", "skills-catalog.json")
        self.archives_dir = os.path.join(self.base_tmp, "archives")
        os.makedirs(self.archives_dir)

        self._write_catalog([
            {
                "name": "sample-skill",
                "description": "Sample skill",
                "when_to_use": "Testing",
                "repo": "owner/repo",
                "path": "skills/sample-skill",
                "commit": SHA_V1,
            },
            {
                "name": "claude-helper",
                "description": "Tests no claude filename filter",
                "when_to_use": "Testing",
                "repo": "owner/repo",
                "path": "skills/claude-helper",
                "commit": SHA_V1,
            },
        ])
        make_skill_tarball(
            os.path.join(self.archives_dir, f"{SHA_V1}.tar.gz"),
            f"repo-{SHA_V1}",
            "skills/sample-skill",
            {"SKILL.md": "---\nname: sample-skill\n---\n# v1\n", "notes.md": "v1 notes\n"},
        )
        make_skill_tarball(
            os.path.join(self.archives_dir, f"{SHA_V2}.tar.gz"),
            f"repo-{SHA_V2}",
            "skills/sample-skill",
            {"SKILL.md": "---\nname: sample-skill\n---\n# v2\n"},
        )

    def tearDown(self):
        shutil.rmtree(self.base_tmp, ignore_errors=True)

    def _write_catalog(self, skills):
        with open(self.catalog_path, "w", encoding="utf-8") as f:
            json.dump({"version": 2, "skills": skills}, f, indent=2)

    def _env_archive(self):
        return {"BMC_SKILLS_ARCHIVE_URL_TEMPLATE": f"file://{self.archives_dir}/{{sha}}.tar.gz"}

    def test_list_install_with_spaces_check_readonly_and_sync(self):
        r_list = run_cmd([self.cli, "list", "--target", self.project, "--json"])
        self.assertEqual(r_list.returncode, 0, r_list.stdout + r_list.stderr)
        items = json.loads(r_list.stdout)
        self.assertEqual(items[0]["status"], "not-installed")

        r_inst = run_cmd([self.cli, "install", "sample-skill", "--target", self.project], env=self._env_archive())
        self.assertEqual(r_inst.returncode, 0, r_inst.stdout + r_inst.stderr)

        skill_dir = os.path.join(self.project, ".agents", "skills", "sample-skill")
        meta_path = os.path.join(skill_dir, ".bmc-skill.json")
        self.assertTrue(os.path.isfile(os.path.join(skill_dir, "SKILL.md")))
        self.assertTrue(os.path.isfile(meta_path))
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        self.assertEqual(meta["sha"], SHA_V1)
        self.assertEqual(meta["managed_by"], "bmc")

        # Update catalog to SHA_V2 and run read-only check
        self._write_catalog([
            {
                "name": "sample-skill",
                "description": "Sample skill",
                "when_to_use": "Testing",
                "repo": "owner/repo",
                "path": "skills/sample-skill",
                "commit": SHA_V2,
            }
        ])
        r_check = run_cmd([self.cli, "check", "--target", self.project])
        self.assertEqual(r_check.returncode, 0)
        self.assertIn("update-available", r_check.stdout)
        # Verify check did NOT touch disk
        with open(os.path.join(skill_dir, "SKILL.md"), "r", encoding="utf-8") as f:
            self.assertIn("# v1", f.read())

        # Sync updates to SHA_V2
        r_sync = run_cmd([self.cli, "sync", "--target", self.project], env=self._env_archive())
        self.assertEqual(r_sync.returncode, 0, r_sync.stdout + r_sync.stderr)
        with open(os.path.join(skill_dir, "SKILL.md"), "r", encoding="utf-8") as f:
            self.assertIn("# v2", f.read())

    def test_failed_download_preserves_existing_skill(self):
        run_cmd([self.cli, "install", "sample-skill", "--target", self.project], env=self._env_archive())
        self._write_catalog([
            {
                "name": "sample-skill",
                "description": "Sample skill",
                "when_to_use": "Testing",
                "repo": "owner/repo",
                "path": "skills/sample-skill",
                "commit": "deadbeef" * 5,
            }
        ])
        r_fail = run_cmd([self.cli, "sync", "--target", self.project], env=self._env_archive())
        self.assertEqual(r_fail.returncode, 1)
        skill_md = os.path.join(self.project, ".agents", "skills", "sample-skill", "SKILL.md")
        self.assertTrue(os.path.isfile(skill_md))

    def test_refuses_to_overwrite_crew_and_unmanaged_without_force(self):
        self._write_catalog([
            {
                "name": "product-owner",
                "description": "Collision",
                "when_to_use": "Never",
                "repo": "owner/repo",
                "path": "skills/sample-skill",
                "commit": SHA_V1,
            },
            {
                "name": "custom-local",
                "description": "Custom",
                "when_to_use": "Test",
                "repo": "owner/repo",
                "path": "skills/sample-skill",
                "commit": SHA_V1,
            },
        ])
        r_crew = run_cmd([self.cli, "install", "product-owner", "--target", self.project, "--force"], env=self._env_archive())
        self.assertEqual(r_crew.returncode, 1)
        self.assertIn("Primary Crew Skill", r_crew.stdout)

        custom_dir = os.path.join(self.project, ".agents", "skills", "custom-local")
        os.makedirs(custom_dir)
        with open(os.path.join(custom_dir, "SKILL.md"), "w") as f:
            f.write("# user custom\n")

        r_unmanaged = run_cmd([self.cli, "install", "custom-local", "--target", self.project], env=self._env_archive())
        self.assertEqual(r_unmanaged.returncode, 1)
        self.assertIn("not managed by BMC", r_unmanaged.stdout)

        r_forced = run_cmd([self.cli, "install", "custom-local", "--target", self.project, "--force"], env=self._env_archive())
        self.assertEqual(r_forced.returncode, 0, r_forced.stdout)

    def test_rejects_path_traversal_tarball_and_legacy_v1_catalog(self):
        bad_tar = os.path.join(self.archives_dir, f"{SHA_V1}.tar.gz")
        with tarfile.open(bad_tar, "w:gz") as tf:
            info = tarfile.TarInfo(name="../../evil.txt")
            data = b"pwned"
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))

        r_bad = run_cmd([self.cli, "install", "sample-skill", "--target", self.project], env=self._env_archive())
        self.assertEqual(r_bad.returncode, 1)
        self.assertIn("Path traversal", r_bad.stdout)

        with open(self.catalog_path, "w", encoding="utf-8") as f:
            json.dump({"repositories": []}, f)
        r_v1 = run_cmd([self.cli, "list", "--target", self.project])
        self.assertEqual(r_v1.returncode, 1)
        self.assertIn("Legacy v1", r_v1.stdout)

    def test_install_root_path_dot_filters_hidden_repo_files(self):
        self._write_catalog([
            {
                "name": "asd-ste100",
                "description": "Root-level skill",
                "when_to_use": "Testing dot path",
                "repo": "owner/asd-ste100-skill",
                "path": ".",
                "commit": SHA_V1,
            }
        ])
        tar_path = os.path.join(self.archives_dir, f"{SHA_V1}.tar.gz")
        with tarfile.open(tar_path, "w:gz") as tf:
            for rel, content in (
                ("SKILL.md", "---\nname: asd-ste100\n---\n# STE\n"),
                ("scripts/ste-lint.py", "print('ok')\n"),
                (".github/workflows/ci.yml", "name: ci\n"),
                (".gitignore", "*.pyc\n"),
                (".DS_Store", "junk"),
            ):
                info = tarfile.TarInfo(name=f"asd-ste100-skill-{SHA_V1}/{rel}")
                data = content.encode("utf-8")
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))

        r = run_cmd([self.cli, "install", "asd-ste100", "--target", self.project], env=self._env_archive())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        dest = os.path.join(self.project, ".agents", "skills", "asd-ste100")
        self.assertTrue(os.path.isfile(os.path.join(dest, "SKILL.md")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "scripts", "ste-lint.py")))
        self.assertTrue(os.path.isfile(os.path.join(dest, ".bmc-skill.json")))
        self.assertFalse(os.path.exists(os.path.join(dest, ".github")))
        self.assertFalse(os.path.exists(os.path.join(dest, ".gitignore")))
        self.assertFalse(os.path.exists(os.path.join(dest, ".DS_Store")))

    def test_https_ssl_error_falls_back_to_safe_curl_only(self):
        loader = importlib.machinery.SourceFileLoader("bmc_index_skills_mod", self.cli)
        spec = importlib.util.spec_from_loader("bmc_index_skills_mod", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)

        ssl_err = urllib.error.URLError(ssl.SSLCertVerificationError("CERTIFICATE_VERIFY_FAILED"))
        with mock.patch.object(mod.urllib.request, "urlretrieve", side_effect=ssl_err), \
             mock.patch.object(mod.subprocess, "run") as mock_run:
            mod.download_archive("https://github.com/owner/repo/archive/abc.tar.gz", "/tmp/out.tar.gz")
            mock_run.assert_called_once()
            cmd_args = mock_run.call_args[0][0]
            self.assertEqual(cmd_args[:5], ["curl", "-fsSL", "--max-time", "60", "-o"])
            self.assertNotIn("-k", cmd_args)
            self.assertNotIn("--insecure", cmd_args)

        # file:// and non-SSL errors must NOT invoke curl
        with mock.patch.object(mod.urllib.request, "urlretrieve", side_effect=ssl_err), \
             mock.patch.object(mod.subprocess, "run") as mock_run:
            with self.assertRaises(urllib.error.URLError):
                mod.download_archive("file:///tmp/local.tar.gz", "/tmp/out.tar.gz")
            mock_run.assert_not_called()

        non_ssl_err = urllib.error.URLError("Name or service not known")
        with mock.patch.object(mod.urllib.request, "urlretrieve", side_effect=non_ssl_err), \
             mock.patch.object(mod.subprocess, "run") as mock_run:
            with self.assertRaises(urllib.error.URLError):
                mod.download_archive("https://github.com/owner/repo/archive/abc.tar.gz", "/tmp/out.tar.gz")
            mock_run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
