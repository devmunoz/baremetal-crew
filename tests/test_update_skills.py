import importlib.util
import os
import unittest

from tests.helpers import REPO_ROOT


def _load_module():
    script_path = os.path.join(REPO_ROOT, ".github", "scripts", "check_skills_updates.py")
    spec = importlib.util.spec_from_file_location("check_skills_updates", script_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestCheckSkillsUpdates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = _load_module()

    def test_skips_when_path_commit_is_behind_or_identical(self):
        old_sha = "f72828b1963140a33111a18bb3c4c64ebac305bc"
        older_path_sha = "64dedfb8f9e7fa11ecdac4d0a3d11f26feabb390"
        catalog = {
            "version": 2,
            "skills": [
                {
                    "name": "domain-modeling",
                    "repo": "mattpocock/skills",
                    "path": "skills/engineering/domain-modeling",
                    "commit": old_sha,
                }
            ],
        }

        def fake_fetch(url, token=None):
            if "/commits?" in url:
                return [{"sha": older_path_sha, "commit": {"message": "older path commit"}}]
            if "/compare/" in url:
                return {"status": "behind"}
            raise AssertionError(f"Unexpected URL: {url}")

        changed, summary = self.mod.check_catalog_updates(
            catalog,
            fetch_json_fn=fake_fetch,
            check_url_fn=lambda url, token=None: self.fail("Should not probe SKILL.md when behind"),
        )
        self.assertFalse(changed)
        self.assertEqual(summary, [])
        self.assertEqual(catalog["skills"][0]["commit"], old_sha)

    def test_updates_when_path_commit_is_ahead_and_skill_md_exists(self):
        old_sha = "1111111111111111111111111111111111111111"
        new_sha = "2222222222222222222222222222222222222222"
        catalog = {
            "version": 2,
            "skills": [
                {
                    "name": "domain-modeling",
                    "repo": "mattpocock/skills",
                    "path": "skills/engineering/domain-modeling",
                    "commit": old_sha,
                }
            ],
        }

        def fake_fetch(url, token=None):
            if "/commits?path=skills/engineering/domain-modeling&per_page=1" in url:
                return [{"sha": new_sha, "commit": {"message": "feat: refine domain invariants\n\nbody"}}]
            if f"/compare/{old_sha}...{new_sha}" in url:
                return {"status": "ahead"}
            raise AssertionError(f"Unexpected URL: {url}")

        checked_urls = []

        def fake_check(url, token=None):
            checked_urls.append(url)
            return True

        changed, summary = self.mod.check_catalog_updates(
            catalog, fetch_json_fn=fake_fetch, check_url_fn=fake_check
        )
        self.assertTrue(changed)
        self.assertEqual(catalog["skills"][0]["commit"], new_sha)
        self.assertEqual(
            checked_urls,
            [f"https://raw.githubusercontent.com/mattpocock/skills/{new_sha}/skills/engineering/domain-modeling/SKILL.md"],
        )
        self.assertEqual(len(summary), 1)
        self.assertIn("**domain-modeling**", summary[0])
        self.assertIn(f"https://github.com/mattpocock/skills/compare/{old_sha[:7]}...{new_sha[:7]}", summary[0])

    def test_skips_when_skill_md_missing_or_diverged(self):
        old_sha = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        new_sha = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
        catalog = {
            "version": 2,
            "skills": [
                {"name": "skill-missing", "repo": "org/repo", "path": "skills/a", "commit": old_sha},
                {"name": "skill-diverged", "repo": "org/repo", "path": "skills/b", "commit": old_sha},
            ],
        }

        def fake_fetch(url, token=None):
            if "path=skills/a" in url or "path=skills/b" in url:
                return [{"sha": new_sha, "commit": {"message": "update"}}]
            if "/compare/" in url:
                if "skill-diverged" in url:
                    return {"status": "diverged"}
                # Return ahead for first call, diverged for second
                fake_fetch.calls += 1
                return {"status": "ahead" if fake_fetch.calls == 1 else "diverged"}
            raise AssertionError(f"Unexpected URL: {url}")

        fake_fetch.calls = 0
        changed, summary = self.mod.check_catalog_updates(
            catalog, fetch_json_fn=fake_fetch, check_url_fn=lambda url, token=None: False
        )
        self.assertFalse(changed)
        self.assertEqual(summary, [])
        self.assertEqual(catalog["skills"][0]["commit"], old_sha)
        self.assertEqual(catalog["skills"][1]["commit"], old_sha)

    def test_root_path_dot_queries_repo_commits_without_path_param(self):
        old_sha = "cccccccccccccccccccccccccccccccccccccccc"
        new_sha = "dddddddddddddddddddddddddddddddddddddddd"
        catalog = {
            "version": 2,
            "skills": [
                {"name": "asd-ste100", "repo": "danyuchn/asd-ste100-skill", "path": ".", "commit": old_sha}
            ],
        }
        seen_urls = []

        def fake_fetch(url, token=None):
            seen_urls.append(url)
            if url.endswith("/commits?per_page=1"):
                return [{"sha": new_sha, "commit": {"message": "fix rule"}}]
            if f"/compare/{old_sha}...{new_sha}" in url:
                return {"status": "ahead"}
            raise AssertionError(f"Unexpected URL: {url}")

        checked_urls = []

        def fake_check(url, token=None):
            checked_urls.append(url)
            return True

        changed, _ = self.mod.check_catalog_updates(
            catalog, fetch_json_fn=fake_fetch, check_url_fn=fake_check
        )
        self.assertTrue(changed)
        self.assertEqual(seen_urls[0], "https://api.github.com/repos/danyuchn/asd-ste100-skill/commits?per_page=1")
        self.assertEqual(
            checked_urls,
            [f"https://raw.githubusercontent.com/danyuchn/asd-ste100-skill/{new_sha}/SKILL.md"],
        )


if __name__ == "__main__":
    unittest.main()
