"""Official skills must stay identical to the originals pinned in skills/sources.json."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import bootstrap  # noqa: E402
import compose  # noqa: E402
import sync_skills  # noqa: E402
import validate  # noqa: E402

SOURCES = json.loads((REPO_ROOT / "skills" / "sources.json").read_text(encoding="utf-8"))


class TestSkillSources(unittest.TestCase):
    def test_every_skill_has_a_declared_origin_and_matches_it(self) -> None:
        registry = json.loads((REPO_ROOT / "skills" / "registry.json").read_text(encoding="utf-8"))
        declared = set(SOURCES["official"]) | {s["name"] for s in SOURCES["not_official"]}
        self.assertEqual(declared, {s["name"] for s in registry["skills"]})
        self.assertEqual(sync_skills.check_sources(REPO_ROOT), [])

    def test_rewritten_added_or_removed_files_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = SOURCES["official"]["stop-slop"]
            shutil.copytree(REPO_ROOT / src["local_path"], root / src["local_path"])
            (root / "docs").mkdir()
            sources = {"official": {"stop-slop": src}, "not_official": []}
            (root / "skills" / "sources.json").write_text(json.dumps(sources), encoding="utf-8")
            (root / "skills" / "registry.json").write_text(
                json.dumps({"skills": [{"name": "stop-slop", "origin_type": "official"}]}), encoding="utf-8"
            )
            sync_skills.write_text(root / sync_skills.DOC_REL, sync_skills.render_doc(root))
            self.assertEqual(sync_skills.check_sources(root), [])

            folder = root / src["local_path"]
            skill_md = folder / "SKILL.md"
            skill_md.write_bytes(skill_md.read_bytes().replace(b"\n", b"\r\n"))
            self.assertEqual(sync_skills.check_sources(root), [], "line endings are not a rewrite")

            skill_md.write_text("---\nname: stop-slop\ndescription: summary\n---\n", encoding="utf-8")
            (folder / "extra.md").write_text("x", encoding="utf-8")
            (folder / "references" / "phrases.md").unlink()
            errors = "\n".join(sync_skills.check_sources(root))
            self.assertIn("'SKILL.md' differs", errors)
            self.assertIn("'extra.md' does not exist in the official source", errors)
            self.assertIn("missing official file 'references/phrases.md'", errors)

    def test_unsafe_paths_from_a_source_are_rejected(self) -> None:
        for rel in ("../x", "/etc/x", "a/../../x", "C:/x", "a\\b"):
            with self.assertRaises(sync_skills.SkillSourceError):
                sync_skills.safe_rel(rel)

    def test_consumer_projects_receive_verbatim_copies_with_official_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "consumer"
            bootstrap.bootstrap_project(
                target_dir=target, platforms=["claude-code", "codex"], profile="standard", optional_packs=["all"]
            )
            for name, src in SOURCES["official"].items():
                for rel, sha in src["files"].items():
                    for proj in (".agents/skills", ".claude/skills"):
                        installed = target / proj / name / rel
                        self.assertTrue(installed.is_file(), f"{proj}/{name}/{rel}")
                        self.assertEqual(sync_skills.digest(installed.read_bytes()), sha, f"{proj}/{name}/{rel}")
            reg = json.loads((target / ".aief" / "skills" / "registry.json").read_text(encoding="utf-8"))
            ponytail = next(s for s in reg["skills"] if s["name"] == "ponytail")
            self.assertIn(SOURCES["official"]["ponytail"]["commit"], ponytail["upstream"]["pinned_url"])
            passed, report, _, _ = validate.run_validation_full(target, mode="consumer", home_dir=Path(tmp))
            self.assertTrue(passed, report)

    def test_disabled_entries_follow_renamed_skills(self) -> None:
        controls = compose.normalize_project_controls({"disabled": {"skills": ["taste-skill", "caveman"]}})
        self.assertEqual(controls["disabled"]["skills"], {"taste-skill", "design-taste-frontend", "caveman", "multilingual-ui"})


if __name__ == "__main__":
    unittest.main()
