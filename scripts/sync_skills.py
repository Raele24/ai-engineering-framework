#!/usr/bin/env python3
"""Fetch, pin and verify the official third-party skills in skills/.

skills/sources.json is the single source of truth: for every official skill it records the
repository, folder, commit (or release asset) and the SHA-256 of each file. Files are copied
verbatim (only CRLF -> LF); nothing is summarized, merged or rewritten.

Usage:
    python scripts/sync_skills.py --check              # offline: local files match the pinned originals
    python scripts/sync_skills.py --outdated           # network: which official skills have moved on
    python scripts/sync_skills.py --fetch [NAME ...]   # network: restore files at the pinned version
    python scripts/sync_skills.py --update NAME ...    # network: move the pin to the latest official version
    python scripts/sync_skills.py --update --all

--fetch and --update also refresh skills/registry.json and docs/SKILL_SOURCES.md.
Run python scripts/sync_adapters.py afterwards.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile
from typing import Dict, List, Tuple
import urllib.request
import zipfile

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCES_REL = "skills/sources.json"
REGISTRY_REL = "skills/registry.json"
DOC_REL = "docs/SKILL_SOURCES.md"
LICENSE_COPY = "LICENSE.upstream.txt"
USER_AGENT = "skill-source-sync"
NET_TIMEOUT = 60


class SkillSourceError(RuntimeError):
    """Raised when an official source cannot be fetched or does not match its pin."""


# --------------------------------------------------------------------------- helpers


def normalize(data: bytes) -> bytes:
    """LF-normalize text so hashes are stable across platforms; leave binary data untouched."""
    if b"\0" in data:
        return data
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    return data.replace(b"\r\n", b"\n")


def digest(data: bytes) -> str:
    return hashlib.sha256(normalize(data)).hexdigest()


def load_json(path: Path) -> Dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_text(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


def safe_rel(rel: str) -> str:
    parts = PurePosixPath(rel).parts
    if not rel or rel.startswith("/") or "\\" in rel or ":" in rel or ".." in parts:
        raise SkillSourceError(f"Unsafe path in official source: {rel!r}")
    return rel


def matches(rel: str, patterns: List[str]) -> bool:
    return any(rel == p or rel.startswith(p.rstrip("/") + "/") for p in patterns)


def selected(rel: str, src: Dict[str, object]) -> bool:
    include = list(src.get("include", []))  # type: ignore[arg-type]
    exclude = list(src.get("exclude", {}))  # type: ignore[arg-type]
    return (not include or matches(rel, include)) and not matches(rel, exclude)


def is_license(rel: str) -> bool:
    return rel.lower().split(".")[0] in {"license", "licence", "copying"}


def skill_dir(root: Path, src: Dict[str, object]) -> Path:
    return root / safe_rel(str(src["local_path"]))


def pinned_url(src: Dict[str, object]) -> str:
    if src["type"] == "release":
        return f"https://github.com/{src['repo']}/releases/tag/{src['tag']}"
    folder = "" if src["path"] == "." else f"/{src['path']}"
    return f"https://github.com/{src['repo']}/tree/{src['commit']}{folder}"


def latest_url(src: Dict[str, object]) -> str:
    if src["type"] == "release":
        return f"https://github.com/{src['repo']}/releases/latest"
    folder = "" if src["path"] == "." else f"/tree/HEAD/{src['path']}"
    return f"https://github.com/{src['repo']}{folder}"


# --------------------------------------------------------------------------- offline check


def check_sources(root: Path) -> List[str]:
    """Compare every official skill on disk with the hashes pinned in skills/sources.json."""
    path = root / SOURCES_REL
    if not path.exists():
        return [f"Missing {SOURCES_REL}"]
    errors: List[str] = []
    sources: Dict[str, Dict[str, object]] = load_json(path)["official"]  # type: ignore[assignment]
    registry = {str(s["name"]): s for s in load_json(root / REGISTRY_REL)["skills"]}  # type: ignore[union-attr,index]
    for name, src in sources.items():
        folder = skill_dir(root, src)
        expected: Dict[str, str] = src.get("files", {})  # type: ignore[assignment]
        actual = {
            f.relative_to(folder).as_posix(): f
            for f in folder.rglob("*")
            if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc"
        }
        for rel in sorted(set(expected) - set(actual)):
            errors.append(f"{name}: missing official file '{rel}'")
        for rel in sorted(set(actual) - set(expected)):
            errors.append(f"{name}: '{rel}' does not exist in the official source")
        for rel in sorted(set(expected) & set(actual)):
            if digest(actual[rel].read_bytes()) != expected[rel]:
                errors.append(f"{name}: '{rel}' differs from the official file ({pinned_url(src)})")
        if not expected:
            errors.append(f"{name}: no pinned files; run python scripts/sync_skills.py --fetch {name}")
        if str(registry.get(name, {}).get("origin_type")) != "official":
            errors.append(f"{name}: {REGISTRY_REL} must declare origin_type 'official'")
    for name, entry in registry.items():
        if entry.get("origin_type") == "official" and name not in sources:
            errors.append(f"{name}: declared official but has no entry in {SOURCES_REL}")
    doc = root / DOC_REL
    if not errors and (not doc.exists() or doc.read_text(encoding="utf-8").replace("\r\n", "\n") != render_doc(root)):
        errors.append(f"{DOC_REL} is out of date; run python scripts/sync_skills.py --docs")
    return errors


# --------------------------------------------------------------------------- network


def git(*args: str, cwd: Path | None = None, stdin: bytes = b"") -> bytes:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    cmd = ["git", "-c", "credential.helper=", "-c", "gc.auto=0", *args]
    res = subprocess.run(cmd, cwd=cwd, env=env, input=stdin, capture_output=True, timeout=300)
    if res.returncode:
        raise SkillSourceError(f"git {' '.join(args[:2])}: {res.stderr.decode('utf-8', 'replace').strip()[-300:]}")
    return res.stdout


def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=NET_TIMEOUT) as resp:  # noqa: S310 - https URLs built below
        return resp.read()


def clone(repo: str, dest: Path) -> Path:
    git("clone", "--quiet", "--filter=blob:none", "--no-checkout", "--single-branch",
        f"https://github.com/{repo}.git", str(dest))
    return dest


def latest_commit(repo_dir: Path, path: str) -> Tuple[str, str]:
    """Latest commit that touched the skill folder (not just the repository)."""
    out = git("log", "-1", "--format=%H %cs", "HEAD", "--", path, cwd=repo_dir).decode().split()
    if len(out) != 2:
        raise SkillSourceError(f"'{path}' no longer exists in the official repository")
    return out[0], out[1]


def read_blobs(repo_dir: Path, shas: List[str]) -> Dict[str, bytes]:
    """Download the given blobs in one request and return their exact bytes."""
    wanted = "\n".join(dict.fromkeys(shas)).encode() + b"\n"
    git("-c", "fetch.negotiationAlgorithm=noop", "fetch", "--quiet", "--no-tags", "--no-write-fetch-head",
        "--recurse-submodules=no", "--filter=blob:none", "--stdin", "origin",
        cwd=repo_dir, stdin=wanted)
    out, pos, blobs = git("cat-file", "--batch", cwd=repo_dir, stdin=wanted), 0, {}
    while pos < len(out):
        end = out.index(b"\n", pos)
        header = out[pos:end].decode().split()
        if len(header) != 3 or header[1] != "blob":
            raise SkillSourceError(f"git object not available: {' '.join(header)}")
        size = int(header[2])
        blobs[header[0]] = out[end + 1 : end + 1 + size]
        pos = end + size + 2
    return blobs


def read_git_files(repo_dir: Path, src: Dict[str, object]) -> Dict[str, bytes]:
    commit, path = str(src["commit"]), str(src["path"])
    prefix = "" if path == "." else path.rstrip("/") + "/"
    listing = git("ls-tree", "-r", "-z", "--full-tree", commit, *([] if path == "." else ["--", path]), cwd=repo_dir)
    shas: Dict[str, str] = {}
    for row in filter(None, listing.decode("utf-8").split("\0")):
        meta, full = row.split("\t", 1)
        rel = safe_rel(full.removeprefix(prefix))
        if not full.startswith(prefix) or not selected(rel, src):
            continue
        file_mode, _, sha = meta.split()
        if file_mode not in {"100644", "100755"}:
            raise SkillSourceError(f"'{full}' is a symlink or submodule; add it to 'exclude'")
        shas[rel] = sha
    if "SKILL.md" not in shas:
        raise SkillSourceError(f"No SKILL.md in {pinned_url(src)}")
    if not any(is_license(rel) for rel in shas):
        for row in git("ls-tree", commit, cwd=repo_dir).decode("utf-8").splitlines():
            meta, name = row.split("\t", 1)
            if is_license(name) and meta.split()[1] == "blob":
                shas[LICENSE_COPY] = meta.split()[2]
                break
    blobs = read_blobs(repo_dir, list(shas.values()))
    return {rel: normalize(blobs[sha]) for rel, sha in shas.items()}


def read_release_files(src: Dict[str, object]) -> Dict[str, bytes]:
    base = f"https://github.com/{src['repo']}/releases/download/{src['tag']}"
    version = str(src["tag"]).lstrip("v")
    asset = str(src["asset"]).replace("{version}", version)
    data = http_get(f"{base}/{asset}")
    sha = hashlib.sha256(data).hexdigest()
    published = {
        parts[1].lstrip("*"): parts[0]
        for parts in (line.split() for line in http_get(f"{base}/{src['checksums']}").decode().splitlines())
        if len(parts) == 2
    }
    if published.get(asset) != sha or src.get("asset_sha256") not in (None, sha):
        raise SkillSourceError(f"{asset}: checksum does not match the published or pinned value")
    src["asset_sha256"] = sha
    prefix = str(src["path"]).rstrip("/") + "/"
    files: Dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            if info.is_dir() or not info.filename.startswith(prefix):
                continue
            rel = safe_rel(info.filename[len(prefix):])
            if selected(rel, src):
                files[rel] = normalize(zf.read(info))
    if "SKILL.md" not in files:
        raise SkillSourceError(f"No SKILL.md in {asset}")
    return files


def latest_release(repo: str) -> Tuple[str, str]:
    data = json.loads(http_get(f"https://api.github.com/repos/{repo}/releases/latest"))
    return str(data["tag_name"]), str(data["published_at"])[:10]


def process_repo(repo: str, items: List[Tuple[str, Dict[str, object]]], mode: str) -> Dict[str, object]:
    """Handle all skills of one repository with a single clone. Returns name -> files | (new, date) | error."""
    out: Dict[str, object] = {}
    with tempfile.TemporaryDirectory(prefix="skill-src-", ignore_cleanup_errors=True) as tmp:
        repo_dir: Path | None = None
        for name, src in items:
            try:
                if src["type"] == "release":
                    if mode in {"outdated", "update"}:
                        tag, date = latest_release(repo)
                        if mode == "outdated":
                            out[name] = (tag, date)
                            continue
                        if tag != src["tag"]:
                            src.pop("asset_sha256", None)
                        src["tag"], src["date"] = tag, date
                    out[name] = read_release_files(src)
                    continue
                repo_dir = repo_dir or clone(repo, Path(tmp) / "repo")
                if mode in {"outdated", "update"}:
                    commit, date = latest_commit(repo_dir, str(src["path"]))
                    if mode == "outdated":
                        out[name] = (commit, date)
                        continue
                    src["commit"], src["date"] = commit, date
                out[name] = read_git_files(repo_dir, src)
            except (SkillSourceError, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
                out[name] = exc
    return out


def run_network(sources: Dict[str, Dict[str, object]], names: List[str], mode: str) -> Dict[str, object]:
    by_repo: Dict[str, List[Tuple[str, Dict[str, object]]]] = {}
    for name in names:
        by_repo.setdefault(str(sources[name]["repo"]), []).append((name, sources[name]))
    results: Dict[str, object] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for part in pool.map(lambda kv: process_repo(kv[0], kv[1], mode), by_repo.items()):
            results.update(part)
    return results


# --------------------------------------------------------------------------- writing


def install_files(root: Path, src: Dict[str, object], files: Dict[str, bytes]) -> List[str]:
    """Replace the skill folder with the official files; return the changed relative paths."""
    folder = skill_dir(root, src)
    if not folder.resolve().is_relative_to((root / "skills").resolve()) or folder.name == "skills":
        raise SkillSourceError(f"Refusing to write outside skills/: {folder}")
    old = {
        f.relative_to(folder).as_posix(): digest(f.read_bytes())
        for f in (folder.rglob("*") if folder.exists() else [])
        if f.is_file() and "__pycache__" not in f.parts
    }
    new = {rel: digest(data) for rel, data in files.items()}
    if folder.exists():
        shutil.rmtree(folder)
    for rel, data in files.items():
        dst = folder / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
    src["files"] = dict(sorted(new.items()))
    return sorted(r for r in set(old) | set(new) if old.get(r) != new.get(r))


def refresh_registry(root: Path, sources: Dict[str, Dict[str, object]]) -> None:
    """Mirror pins into the registry, which is also installed in consumer projects."""
    path = root / REGISTRY_REL
    registry = load_json(path)
    for entry in registry["skills"]:  # type: ignore[union-attr]
        skill_md = root / str(entry["path"])
        if skill_md.exists():
            entry["sha256"] = hashlib.sha256(skill_md.read_bytes()).hexdigest()
        src = sources.get(str(entry["name"]))
        if not src:
            continue
        entry["source"] = f"https://github.com/{src['repo']}"
        entry["license"] = src["license"]
        entry["origin_type"] = "official"
        entry["version"] = str(src["tag"]).lstrip("v") if src["type"] == "release" else f"{src['date']}+{str(src['commit'])[:7]}"
        entry["upstream"] = {"pinned_url": pinned_url(src), "latest_url": latest_url(src)}
        entry.pop("upstream_preserved_path", None)
    write_text(path, json.dumps(registry, indent=2, ensure_ascii=False) + "\n")


def render_doc(root: Path) -> str:
    data = load_json(root / SOURCES_REL)
    sources: Dict[str, Dict[str, object]] = data["official"]  # type: ignore[assignment]
    others: List[Dict[str, str]] = data["not_official"]  # type: ignore[assignment]
    lines = [
        "<!-- AUTO-GENERATED BY scripts/sync_skills.py FROM skills/sources.json. DO NOT EDIT. -->",
        "# Skill Sources",
        "",
        "Where every skill comes from. Official skills are byte-for-byte copies (LF line endings) of the linked",
        "repository at a pinned version. Never edit, summarize or rewrite them: change the pin instead.",
        "",
        "## Update a skill",
        "",
        "```bash",
        "python scripts/sync_skills.py --outdated          # what changed in the official repositories",
        "python scripts/sync_skills.py --update <name>     # take the latest official version",
        "python scripts/sync_skills.py --check             # prove local files match the pinned originals",
        "python scripts/sync_adapters.py                   # refresh generated adapters",
        "```",
        "",
        "Run `--outdated` before every release; it is a step of the release checklist in [`CONTRIBUTING.md`](./CONTRIBUTING.md).",
        "Review the `git diff` before committing: skills contain instructions and scripts that agents will follow.",
        "To add an official skill, add its entry to `skills/sources.json` and `skills/registry.json`, then run `--fetch <name>`.",
        "",
        f"## Official skills ({len(sources)})",
        "",
        "| Skill | Official source (latest) | Pinned version | License | Not included |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for name, src in sorted(sources.items()):
        pin = str(src["tag"]) if src["type"] == "release" else str(src["commit"])[:7]
        excluded = "; ".join(f"`{k}` ({v})" for k, v in dict(src.get("exclude", {})).items()) or "-"  # type: ignore[arg-type,call-overload]
        if src.get("include"):
            excluded = "Rest of the repository; copied only " + ", ".join(f"`{p}`" for p in src["include"])  # type: ignore[union-attr]
        lines.append(
            f"| `{name}` | [{src['repo']}]({latest_url(src)}) | [{pin}]({pinned_url(src)}) ({src['date']}) | {src['license']} | {excluded} |"
        )
    lines += [
        "",
        f"## Not official ({len(others)})",
        "",
        "Written or adapted for this framework. The related official project is linked so it can be consulted.",
        "",
        "| Skill | Status | Related official project | Why it is not a copy |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for item in others:
        related = f"[{item['related'].removeprefix('https://github.com/')}]({item['related']})" if item.get("related") else "-"
        lines.append(f"| `{item['name']}` | {item['status']} | {related} | {item['note']} |")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- CLI


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch, pin and verify official skills.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="Verify local files against the pinned originals (offline)")
    group.add_argument("--outdated", action="store_true", help="List official skills with a newer version")
    group.add_argument("--fetch", action="store_true", help="Restore files at the pinned version")
    group.add_argument("--update", action="store_true", help="Move the pin to the latest official version")
    group.add_argument("--docs", action="store_true", help=f"Regenerate {DOC_REL} (offline)")
    parser.add_argument("names", nargs="*", help="Skill names (default: all, except for --update)")
    parser.add_argument("--all", action="store_true", help="Required to --update every skill")
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    root: Path = args.root.resolve()

    if args.check:
        errors = check_sources(root)
        for err in errors:
            print(f"[FAIL] {err}")
        print("Official skills: " + ("FAIL" if errors else "PASS"))
        return 1 if errors else 0
    if args.docs:
        write_text(root / DOC_REL, render_doc(root))
        return 0

    data = load_json(root / SOURCES_REL)
    sources: Dict[str, Dict[str, object]] = data["official"]  # type: ignore[assignment]
    unknown = sorted(set(args.names) - set(sources))
    if unknown:
        parser.error(f"not in {SOURCES_REL}: {', '.join(unknown)}")
    if args.update and not args.names and not args.all:
        parser.error("--update needs skill names or --all")
    names = args.names or list(sources)

    mode = "outdated" if args.outdated else "update" if args.update else "fetch"
    results = run_network(sources, names, mode)
    failed = {n: r for n, r in results.items() if isinstance(r, Exception)}
    for name in names:
        res = results[name]
        src = sources[name]
        if isinstance(res, Exception):
            print(f"[FAIL] {name}: {res}")
        elif mode == "outdated":
            new, date = res  # type: ignore[misc]
            cur = src["tag"] if src["type"] == "release" else src["commit"]
            if new == cur:
                print(f"[ OK ] {name}")
            else:
                link = f"https://github.com/{src['repo']}/compare/{cur}...{new}"
                print(f"[NEW ] {name}: {str(cur)[:7]} ({src['date']}) -> {str(new)[:7]} ({date})  {link}")
    if mode == "outdated":
        return 1 if failed else 0
    if failed:
        print("Nothing written: fix the failures above first.")
        return 1
    for name in names:
        changed = install_files(root, sources[name], results[name])  # type: ignore[arg-type]
        print(f"[{'NEW ' if changed else ' OK '}] {name}: {len(changed)} file(s) changed")
    write_text(root / SOURCES_REL, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    refresh_registry(root, sources)
    write_text(root / DOC_REL, render_doc(root))
    print("Next: python scripts/sync_adapters.py && python scripts/validate.py --mode framework")
    return 0


if __name__ == "__main__":
    sys.exit(main())
