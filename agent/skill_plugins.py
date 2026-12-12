"""Opt-in Markdown packages shipped with this Dagi checkout."""

import argparse
import json
import re
from pathlib import Path

from agent import DAGI_ROOT

_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_REFERENCE = re.compile(r"\]\(\.\./\.\./references/([A-Za-z0-9][A-Za-z0-9_.-]*\.md)\)")


def _markers(repo: Path) -> Path:
    return repo / ".dagi" / "enabled-plugins"


def _package(repo: Path, name: str):
    from agent.skills import SkillLoader

    if not _NAME.fullmatch(name):
        raise ValueError(f"Invalid plugin name: {name!r}")
    package = repo.resolve() / "plugins" / name

    def checked(path: Path) -> Path:
        if path.resolve(strict=True) != path:
            raise ValueError(f"Plugin paths must not redirect: {path}")
        return path

    manifest = json.loads(checked(package / "plugin.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("name") != name:
        raise ValueError(f"Expected plugin name {name} in {package}/plugin.json")
    version = manifest.get("version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError(f"Missing version in {package}/plugin.json")
    loader = SkillLoader()
    skills = {}
    references = {}
    for directory in sorted(checked(package / "skills").iterdir()):
        if not directory.is_dir():
            continue
        path = checked(directory / "SKILL.md")
        skill, error = loader._load_file_checked(path, f"plugin:{name}")
        if not skill or not skill.description or not skill.content:
            raise ValueError(f"{path}: {error or 'expected description and instructions'}")
        if not _NAME.fullmatch(skill.name) or skill.name != directory.name:
            raise ValueError(f"{path}: skill name must match its kebab-case directory")
        # Dagi passes instructions without the SKILL.md location. Include only
        # directly linked package references, once each, without recursive expansion.
        for filename in dict.fromkeys(_REFERENCE.findall(skill.content)):
            if filename not in references:
                ref = checked(package / "references" / filename)
                references[filename] = ref.read_text(encoding="utf-8").strip()
                if not references[filename]:
                    raise ValueError(f"Empty plugin reference: {ref}")
            skill.content += f"\n\n## {filename}\n\n{references[filename]}"
        skills[skill.name] = skill
    if not skills:
        raise ValueError(f"No skills found in {package}")
    return version, skills


def enabled_skills(repo: Path):
    """Load packages atomically. Earlier names win if a later update conflicts."""
    skills, errors = {}, []
    for marker in sorted(_markers(repo).glob("*.enabled")):
        try:
            _, package = _package(repo, marker.stem)
            conflicts = package.keys() & skills.keys()
            if conflicts:
                raise ValueError(f"Duplicate plugin skills: {sorted(conflicts)}")
            skills.update(package)
        except (OSError, ValueError) as exc:
            errors.append((str(repo / "plugins" / marker.stem), str(exc)))
    return skills, errors


def set_enabled(repo: Path, name: str, enabled: bool) -> None:
    if not _NAME.fullmatch(name):
        raise ValueError(f"Invalid plugin name: {name!r}")
    marker = _markers(repo) / f"{name}.enabled"
    if not enabled:
        marker.unlink(missing_ok=True)
        return
    _, package = _package(repo, name)
    current, errors = enabled_skills(repo)
    conflicts = [key for key in package if key in current and current[key].source != f"plugin:{name}"]
    if conflicts:
        raise ValueError(f"Duplicate plugin skills: {conflicts}")
    if errors:
        raise ValueError(f"Resolve enabled plugin errors first: {errors}")
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()


def bump_patch(repo: Path, name: str) -> str:
    """Advance both native manifests together without changing the schema URL."""
    version, _ = _package(repo, name)
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError(f"Expected major.minor.patch, got {version}")
    prefix, patch = version.rsplit(".", 1)
    updated = f"{prefix}.{int(patch) + 1}"
    package = repo.resolve() / "plugins" / name
    portable = package / "plugin.json"
    claude = package / ".claude-plugin/plugin.json"
    if claude.resolve(strict=True) != claude:
        raise ValueError(f"Unexpected manifest link: {claude}")
    original = portable.read_bytes()
    manifests = [json.loads(original), json.loads(claude.read_bytes())]
    for data in manifests:
        if not isinstance(data, dict) or data.get("name") != name or data.get("version") != version:
            raise ValueError("Align plugin names and versions before releasing")
        data["version"] = updated
    first, second = [json.dumps(data, indent=2, ensure_ascii=False) + "\n" for data in manifests]
    portable.write_text(first, encoding="utf-8")
    try:
        claude.write_text(second, encoding="utf-8")
    except OSError:
        portable.write_bytes(original)
        raise
    return updated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("list", "install", "uninstall", "bump-patch"))
    parser.add_argument("name", nargs="?")
    args = parser.parse_args()
    if (args.action == "list") != (args.name is None):
        parser.error("Supply a plugin name for every action except list")
    try:
        if args.action == "bump-patch":
            print(f"{args.name} {bump_patch(DAGI_ROOT, args.name)}")
            return
        if args.name:
            set_enabled(DAGI_ROOT, args.name, args.action == "install")
            print(f"{args.name}: {args.action} complete. Reload skills or restart Dagi.")
            return
        names = {p.stem for p in _markers(DAGI_ROOT).glob("*.enabled")}
        available = {p.parent.name for p in (DAGI_ROOT / "plugins").glob("*/plugin.json")}
        for name in sorted(names | available):
            version, skills = _package(DAGI_ROOT, name)
            state = "enabled" if name in names else "disabled"
            label = name.replace("-", " ").title()
            print(f"{label} [{name}] {version} ({state}): {', '.join(skills)}")
        _, errors = enabled_skills(DAGI_ROOT)
        if errors:
            parser.error(str(errors))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
