import json
import os
import shutil

import pytest

from agent import DAGI_ROOT
from agent.skills import SkillLoader
from agent.skill_plugins import bump_patch, set_enabled
from tools.skill import SkillTool
from tools.run_skill_script import RunSkillScriptTool


NAME = "dagi-workflow"
PACKAGE = DAGI_ROOT / "plugins" / NAME


def test_native_catalogs_share_one_version_and_skill_tree():
    claude = json.loads((DAGI_ROOT / ".claude-plugin/marketplace.json").read_text())
    codex = json.loads((DAGI_ROOT / ".agents/plugins/marketplace.json").read_text())
    assert claude["name"] == codex["name"] == "dagi"
    for catalog in (claude, codex):
        entry, = [p for p in catalog["plugins"] if p["name"] == NAME]
        source = entry["source"]
        assert DAGI_ROOT / (source if isinstance(source, str) else source["path"]) == PACKAGE
    portable = json.loads((PACKAGE / "plugin.json").read_text())
    native = json.loads((PACKAGE / ".claude-plugin/plugin.json").read_text())
    assert portable["version"] == native["version"]
    assert portable["name"] == native["name"] == NAME
    assert native["displayName"] == "Dagi Workflow"
    assert portable["extensions"]["com.openai"]["interface"]["displayName"] == native["displayName"]
    assert {p.name for p in (PACKAGE / "skills").iterdir()} == {
        "enter-workflow", "plan-features", "implement-fr", "make-pr", "review-pr",
        "explain", "q-me",
    }


@pytest.fixture
def checkout(tmp_path):
    shutil.copytree(PACKAGE, tmp_path / "plugins" / NAME)
    root = tmp_path / ".dagi/skills"
    (root / "enter-workflow").mkdir(parents=True)
    (root / "enter-workflow/SKILL.md").write_text("original")
    return tmp_path, root


def test_install_pull_reload_and_remove(checkout):
    repo, root = checkout
    roots = [root, root]
    tool = SkillTool(roots, repo)
    assert tool.run("enter-workflow").endswith("original")
    set_enabled(repo, NAME, True)
    set_enabled(repo, NAME, True)
    skills, errors = SkillLoader().load_all_with_errors(roots, repo)
    assert not errors and len(skills) == 7
    assert all(s.source == "plugin:dagi-workflow" for s in skills)
    folder = repo / "plugins" / NAME / "skills" / "enter-workflow"
    (folder / "SKILL.md").write_text("---\nname: enter-workflow\ndescription: Edited\n---\nnew instructions")
    (folder / "bad.py").write_text("raise SystemExit(1)")
    assert tool.run("enter-workflow").endswith("new instructions")
    assert "disabled" in RunSkillScriptTool(roots, repo).run("enter-workflow", "bad.py")
    (folder / "SKILL.md").unlink()
    folder.rename(folder.with_name("renamed"))
    skills, errors = SkillLoader().load_all_with_errors(roots, repo)
    assert errors and [s.content for s in skills] == ["original"]
    set_enabled(repo, NAME, False)
    assert SkillLoader().load_all_with_errors(roots, repo)[1] == []


def test_teaching_skills_follow_plugin_updates_and_restore_builtin(checkout):
    repo, root = checkout
    (root / "explain").mkdir()
    (root / "explain/SKILL.md").write_text("legacy lesson")
    tool = SkillTool([root], repo)
    set_enabled(repo, NAME, True)
    assert "dagi-workflow:q-me" in tool.run("explain")
    assert "Socratic" in tool.run("q-me")
    for name in ("explain", "q-me"):
        path = repo / "plugins" / NAME / "skills" / name / "SKILL.md"
        with path.open("a", encoding="utf-8") as f:
            f.write(f"\nUpdated {name}")
        assert tool.run(name).endswith(f"Updated {name}")
    set_enabled(repo, NAME, False)
    assert tool.run("explain").endswith("legacy lesson")
    assert "not found" in tool.run("q-me")


def test_project_wins_and_invalid_names_cannot_escape(checkout):
    repo, root = checkout
    with pytest.raises(ValueError):
        set_enabled(repo, "../outside", True)
    set_enabled(repo, NAME, True)
    project = repo / "other/.dagi/skills"
    shutil.copytree(root, project)
    assert SkillTool([root, project], repo).run("enter-workflow").endswith("original")
    assert "original" not in SkillTool([root, root], repo).run("enter-workflow")


def test_release_keeps_schema_and_updates_both_manifests(checkout):
    repo, _ = checkout
    package = repo / "plugins" / NAME
    paths = [package / "plugin.json", package / ".claude-plugin/plugin.json"]
    before = [json.loads(p.read_text()) for p in paths]
    major, minor, patch = before[0]["version"].split(".")
    expected = f"{major}.{minor}.{int(patch) + 1}"
    assert bump_patch(repo, NAME) == expected
    for path, original in zip(paths, before):
        assert json.loads(path.read_text()) == {**original, "version": expected}


def test_conflicting_package_does_not_replace_existing_skills(checkout):
    repo, root = checkout
    set_enabled(repo, NAME, True)
    other = repo / "plugins/another"
    shutil.copytree(PACKAGE, other)
    (other / "plugin.json").write_text('{"name":"another","version":"1.0.0"}')
    with pytest.raises(ValueError, match="Duplicate"):
        set_enabled(repo, "another", True)
    assert {s.source for s in SkillLoader().load_all([root], repo)} == {"plugin:dagi-workflow"}


def test_reload_reconciles_added_and_removed_skills(checkout):
    repo, root = checkout
    set_enabled(repo, NAME, True)
    loader = SkillLoader()
    directory = repo / "plugins" / NAME / "skills" / "extra"
    directory.mkdir()
    skill = directory / "SKILL.md"
    skill.write_text("---\nname: extra\ndescription: Temporary\n---\nUse this.")
    skills, errors = loader.load_all_with_errors([root], repo)
    assert not errors and "extra" in {s.name for s in skills}
    skill.unlink()
    directory.rmdir()
    skills, errors = loader.load_all_with_errors([root], repo)
    assert not errors and "extra" not in {s.name for s in skills}


def test_reject_redirected_skill_before_reading_it(checkout):
    repo, _ = checkout
    target = repo / "private"
    skill = repo / "plugins" / NAME / "skills/make-pr"
    skill.rename(target)
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(skill))
    else:
        skill.symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError, match="redirect"):
        set_enabled(repo, NAME, True)
