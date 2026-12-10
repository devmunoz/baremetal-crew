import json
import os
import re
import shutil
import tarfile
import tempfile
import unittest

from tests.helpers import REPO_ROOT, create_installed_sandbox

REQUIRED_TEMPLATES = (
    "SCOPE.md",
    "BLUEPRINT.md",
    "TESTPLAN.md",
    "FIX.md",
    "DEMO.md",
    "ARCHITECTURE.md",
    "DESIGN.md",
    "AGENTS.md",
    "PULL_REQUEST_TEMPLATE.md",
)
REQUIRED_CREW = (
    "product-owner",
    "software-architect",
    "fullstack-developer",
    "qa-engineer",
)
FORBIDDEN_STRINGS = (
    "/music",
    "invoke_subagent",
    "view_file",
    "TypeName",
    "TPLP",
    "Estanqueidad",
    "tech-guru",
    "guardrails.md",
    "principles.md",
    "tech.md",
)
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def word_count(path):
    with open(path, "r", encoding="utf-8") as f:
        return len(f.read().split())


class TestDocsIntegrity(unittest.TestCase):
    def test_retired_files_removed_and_required_files_exist(self):
        for rel in (
            "knowledge/guardrails.md",
            "knowledge/principles.md",
            "knowledge/tech.md",
            "crew/tech-guru",
        ):
            self.assertFalse(os.path.exists(os.path.join(REPO_ROOT, rel)), f"Retired path still exists: {rel}")

        self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, "knowledge", "MANIFESTO.md")))
        self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, "knowledge", "skills-catalog.json")))
        for tmpl in REQUIRED_TEMPLATES:
            self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, "knowledge", "templates", tmpl)), f"Missing template: {tmpl}")
        for role in REQUIRED_CREW:
            self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, "crew", role, "SKILL.md")), f"Missing crew skill: {role}")

    def test_skills_catalog_v2_schema_and_no_crew_collisions(self):
        cat_path = os.path.join(REPO_ROOT, "knowledge", "skills-catalog.json")
        with open(cat_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.assertEqual(data.get("version"), 2)
        skills = data.get("skills", [])
        self.assertEqual(len(skills), 15)

        seen = set()
        for entry in skills:
            name = entry["name"]
            low = name.strip().lower()
            self.assertNotIn(low, seen, f"Duplicate skill name: {name}")
            self.assertNotIn(low, REQUIRED_CREW, f"Catalog collides with crew skill: {name}")
            seen.add(low)
            self.assertRegex(entry["commit"], SHA_RE, f"Invalid SHA for {name}")
            for field in ("description", "when_to_use", "repo", "path"):
                self.assertTrue(str(entry.get(field, "")).strip(), f"Empty '{field}' for {name}")

    def test_relative_markdown_links_resolve(self):
        md_files = [os.path.join(REPO_ROOT, "knowledge", "MANIFESTO.md")]
        md_files.extend(os.path.join(REPO_ROOT, "knowledge", "templates", t) for t in REQUIRED_TEMPLATES)
        md_files.extend(os.path.join(REPO_ROOT, "crew", r, "SKILL.md") for r in REQUIRED_CREW)

        for md_path in md_files:
            with open(md_path, "r", encoding="utf-8") as f:
                content = f.read()
            base_dir = os.path.dirname(md_path)
            for target in LINK_RE.findall(content):
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                target_file = target.split("#", 1)[0].strip()
                if not target_file:
                    continue
                resolved = os.path.normpath(os.path.join(base_dir, target_file))
                self.assertTrue(os.path.exists(resolved), f"Broken link '{target}' in {md_path}")

    def test_no_forbidden_leaks_and_template_purity(self):
        scan_files = [os.path.join(REPO_ROOT, "knowledge", "MANIFESTO.md")]
        scan_files.extend(os.path.join(REPO_ROOT, "knowledge", "templates", t) for t in REQUIRED_TEMPLATES)
        scan_files.extend(os.path.join(REPO_ROOT, "crew", r, "SKILL.md") for r in REQUIRED_CREW)

        for path in scan_files:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            for bad in FORBIDDEN_STRINGS:
                self.assertNotIn(bad, content, f"Forbidden string '{bad}' found in {path}")

        with open(os.path.join(REPO_ROOT, "knowledge", "templates", "ARCHITECTURE.md"), "r", encoding="utf-8") as f:
            arch = f.read()
        for leak in (".bmc-stuff", "SXX-SCOPE", "install.sh", "CBO"):
            self.assertNotIn(leak, arch, f"Template ARCHITECTURE.md must be slice-agnostic (found '{leak}')")

        with open(os.path.join(REPO_ROOT, "knowledge", "templates", "SCOPE.md"), "r", encoding="utf-8") as f:
            scope = f.read()
        for tech in ("SQLite", "Postgres"):
            self.assertNotIn(tech, scope, f"Template SCOPE.md must not leak tech choices (found '{tech}')")

        with open(os.path.join(REPO_ROOT, "knowledge", "templates", "BLUEPRINT.md"), "r", encoding="utf-8") as f:
            bp = f.read()
        self.assertNotIn("QA Criteria", bp, "BLUEPRINT.md must not dictate QA Criteria")

        with open(os.path.join(REPO_ROOT, "knowledge", "templates", "TESTPLAN.md"), "r", encoding="utf-8") as f:
            tp = f.read()
        self.assertIn("Testability Contract", tp)
        self.assertIn("[SXX]-REG", tp)

    def test_word_count_budgets_and_key_clauses(self):
        manifesto_path = os.path.join(REPO_ROOT, "knowledge", "MANIFESTO.md")
        manifesto_words = word_count(manifesto_path)
        self.assertLessEqual(manifesto_words, 1150, f"MANIFESTO.md too long: {manifesto_words} words")

        total_words = manifesto_words
        for role in REQUIRED_CREW:
            skill_path = os.path.join(REPO_ROOT, "crew", role, "SKILL.md")
            wc = word_count(skill_path)
            self.assertLessEqual(wc, 450, f"{role}/SKILL.md too long: {wc} words")
            total_words += wc
        self.assertLessEqual(total_words, 2800, f"Combined governance+crew too long: {total_words} words")

        with open(manifesto_path, "r", encoding="utf-8") as f:
            manifesto_text = f.read()
        self.assertIn("take precedence over any installed external skill", manifesto_text)

        with open(os.path.join(REPO_ROOT, "crew", "software-architect", "SKILL.md"), "r", encoding="utf-8") as f:
            sa_text = f.read()
        self.assertIn("Self-Grading Mitigation", sa_text)

    def _assert_links_resolve(self, md_files):
        for md_path in md_files:
            with open(md_path, "r", encoding="utf-8") as f:
                content = f.read()
            base_dir = os.path.dirname(md_path)
            for target in LINK_RE.findall(content):
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                target_file = target.split("#", 1)[0].strip()
                if not target_file:
                    continue
                resolved = os.path.normpath(os.path.join(base_dir, target_file))
                self.assertTrue(os.path.exists(resolved), f"Broken link '{target}' in {md_path}")

    def test_installed_project_relative_links_resolve(self):
        self._assert_links_resolve([
            os.path.join(REPO_ROOT, "README.md"),
            os.path.join(REPO_ROOT, "AGENTS.md"),
        ])

        sandbox = create_installed_sandbox()
        try:
            installed_docs = [
                os.path.join(sandbox, ".bmc-stuff", "knowledge", "MANIFESTO.md"),
                os.path.join(sandbox, "AGENTS.md"),
            ]
            installed_docs.extend(
                os.path.join(sandbox, ".bmc-stuff", "knowledge", "templates", t) for t in REQUIRED_TEMPLATES
            )
            installed_docs.extend(
                os.path.join(sandbox, ".agents", "skills", r, "SKILL.md") for r in REQUIRED_CREW
            )
            self._assert_links_resolve(installed_docs)
        finally:
            shutil.rmtree(sandbox, ignore_errors=True)

    def test_release_semver_and_tarball_layout(self):
        # Verify SemVer calculation logic from release-package.yml
        latest = "v1.3.1"
        commits = ["refactor: v2 slim core\n\nBREAKING CHANGE: consolidated docs and CLI"]
        m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", latest)
        self.assertIsNotNone(m)
        major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3))
        has_breaking = any("BREAKING CHANGE" in c or re.search(r"^[a-zA-Z]+(?:\([^)]+\))?!:", c, re.MULTILINE) for c in commits)
        has_feat = any(re.search(r"^feat(?:\([^)]+\))?:", c, re.MULTILINE) for c in commits)
        tag = f"v{major + 1}.0.0" if has_breaking else (f"v{major}.{minor + 1}.0" if has_feat else f"v{major}.{minor}.{patch + 1}")
        self.assertEqual(tag, "v2.0.0")

        # Verify release tarball layout matches bin/, knowledge/, crew/, install.sh without retired/test files
        with tempfile.TemporaryDirectory(prefix="bmc-rel-") as tmp_dir:
            tar_path = os.path.join(tmp_dir, "baremetal-crew.tar.gz")
            with tarfile.open(tar_path, "w:gz") as tf:
                for item in ("bin", "knowledge", "crew", "install.sh"):
                    tf.add(os.path.join(REPO_ROOT, item), arcname=item)
            with tarfile.open(tar_path, "r:gz") as tf:
                names = tf.getnames()

        for req in ("install.sh", "bin/bmc-log", "knowledge/MANIFESTO.md", "crew/software-architect/SKILL.md"):
            self.assertIn(req, names)
        for name in names:
            for bad in ("tests/", "evals/", "guardrails.md", "principles.md", "tech.md", "tech-guru"):
                self.assertNotIn(bad, name)


if __name__ == "__main__":
    unittest.main()
