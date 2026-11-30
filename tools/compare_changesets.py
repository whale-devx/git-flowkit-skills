"""Exercise native Changesets plans and version-file edits in disposable workspaces."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

FLOWKIT = Path(__file__).resolve().parents[1] / "skills/git-flowkit/scripts/flowkit.py"


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def check_packed_install(root, run, expected_core, expected_reader):
    npm = shutil.which("npm") or "npm"
    with tempfile.TemporaryDirectory() as temp:
        consumer = Path(temp)
        write_json(consumer / "package.json", {"name": "fixture-consumer", "private": True})
        tarballs = []
        for package in ("core", "reader"):
            packed = run(npm, "pack", str(root / "packages" / package), "--json",
                         "--offline", "--ignore-scripts", "--pack-destination", str(consumer))
            tarballs.append(str(consumer / json.loads(packed)[0]["filename"]))
        run(npm, "install", "--prefix", str(consumer), "--offline", "--ignore-scripts",
            "--no-audit", "--no-fund", *tarballs)
        probe = consumer / "check.cjs"
        probe.write_text("console.log(JSON.stringify(require('reader')))\n", encoding="utf-8")
        versions = json.loads(run("node", str(probe)))
        if versions != {"core": expected_core, "reader": expected_reader}:
            raise AssertionError(f"Installed reader resolved unexpected package versions: {versions}")
        return versions


def compare_prerelease(cli, root, run, commit):
    changeset = root / ".changeset/core.md"
    state = root / ".changeset/pre.json"
    native = ("node", str(cli))
    run(*native, "pre", "enter", "next")
    changeset.write_text("---\n'core': major\n---\n\nChange core.\n", encoding="utf-8")
    stages = []
    for stage, core, reader in (("next", "2.0.0-next.0", "1.0.1-next.0"),
                                ("exit", "2.0.0", "1.0.1")):
        if stage == "exit":
            run(*native, "pre", "exit")
        run(*native, "status", "--output", "status.json")
        releases = json.loads((root / "status.json").read_bytes())["releases"]
        planned = {item["name"]: item["newVersion"] for item in releases}
        if planned != {"core": core, "reader": reader}:
            raise AssertionError(f"{stage}: unexpected native plan {planned}")
        run(*native, "version")
        for package, version in planned.items():
            manifest = json.loads((root / "packages" / package / "package.json").read_bytes())
            if manifest["version"] != version:
                raise AssertionError(f"{stage}: {package} did not receive {version}")
            if package == "reader" and manifest["dependencies"]["core"] != "^" + core:
                raise AssertionError(f"{stage}: reader dependency disagrees with the core version")
        archived = changeset.parent / "pre" / changeset.name
        if changeset.exists() or archived.exists() != (stage == "next") or state.exists() != (stage == "next"):
            raise AssertionError(f"{stage}: unexpected prerelease state or pending changeset")
        commit(f"chore: version {stage} workspace")
        installed = check_packed_install(root, run, core, reader)
        stages.append({"stage": stage, "releases": planned, "installed": installed})
    run(*native, "status", "--output", "after.json")
    if json.loads((root / "after.json").read_bytes())["releases"]:
        raise AssertionError("Release plan still pending after prerelease exit")
    return {"case": "core major through next and exit", "stages": stages}


def compare(cli, name, bump=None, expected=None, *, group=None, reader_version="1.0.0", expected_range="^1.0.0",
            prerelease=False):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        def run(*args):
            result = subprocess.run(args, cwd=root, text=True, encoding="utf-8", capture_output=True,
                                    env={**os.environ, "GIT_FLOWKIT_NO_GLOBAL": "1", "CI": "true"})
            if result.returncode:
                raise RuntimeError(f"{args}: {result.stdout} {result.stderr}")
            return result.stdout

        run("git", "init", "-q", "-b", "main")
        write_json(root / "package.json", {"name": "fixture", "private": True, "workspaces": ["packages/*"]})
        for package in ("core", "reader"):
            manifest = {"name": package, "version": "1.0.0"}
            if package == "reader":
                manifest["version"] = reader_version
                manifest["dependencies"] = {"core": "^1.0.0"}
            write_json(root / "packages" / package / "package.json", manifest)
            if prerelease:
                entry = ("module.exports = require('./package.json').version" if package == "core" else
                         "module.exports = {core: require('core'), reader: require('./package.json').version}")
                (root / "packages" / package / "index.js").write_text(entry + "\n", encoding="utf-8")
        write_json(root / ".changeset/config.json", {"changelog": False, "baseBranch": "main",
                   "fixed": [["core", "reader"]] if group == "fixed" else [],
                   "linked": [["core", "reader"]] if group == "linked" else [],
                   "access": "restricted", "updateInternalDependencies": "patch",
                   "ignore": [], "commit": False})
        run(shutil.which("npm") or "npm", "install", "--package-lock-only", "--offline", "--ignore-scripts",
            "--no-audit", "--no-fund")
        def commit(message):
            run("git", "add", ".changeset", "packages", "package.json", "package-lock.json")
            run("git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "-c", "commit.gpgsign=false", "-c", "core.hooksPath=", "commit", "-qm", message)

        commit("chore: initialize fixture")
        flowkit = [sys.executable, str(FLOWKIT), "--repo", str(root)]
        if json.loads(run(*flowkit, "doctor"))["release_engine"] != "changesets":
            raise AssertionError("FlowKit did not select the existing Changesets engine")
        preview = subprocess.run([*flowkit, "release-preview", "--current", "1.0.0", "--since", "HEAD"],
                                 capture_output=True, text=True, env={**os.environ, "GIT_FLOWKIT_NO_GLOBAL": "1"})
        if preview.returncode == 0 or "Monorepo previews require the native engine" not in preview.stderr:
            raise AssertionError("FlowKit did not direct this workspace to its native planner")
        if prerelease:
            return compare_prerelease(cli, root, run, commit)
        if bump:
            (root / ".changeset/core.md").write_text(f"---\n'core': {bump}\n---\n\nChange core.\n", encoding="utf-8")
        run("node", str(cli), "status", "--output", "status.json")
        releases = json.loads((root / "status.json").read_bytes())["releases"]
        observed = {r["name"]: r["newVersion"] for r in releases}
        if observed != expected:
            raise AssertionError(f"{name}: expected {expected}, got {observed}")
        if releases:
            run("node", str(cli), "version")
        manifests = {p: json.loads((root / "packages" / p / "package.json").read_bytes()) for p in ("core", "reader")}
        for package, manifest in manifests.items():
            initial_version = reader_version if package == "reader" else "1.0.0"
            if manifest["version"] != expected.get(package, initial_version):
                raise AssertionError(f"{name}: unexpected {package} version")
        dependency = manifests["reader"]["dependencies"]["core"]
        if dependency != expected_range:
            raise AssertionError(f"{name}: unexpected reader dependency {dependency}")
        if releases:
            commit("chore: version workspace packages")
        run("node", str(cli), "status", "--output", "after.json")
        if json.loads((root / "after.json").read_bytes())["releases"]:
            raise AssertionError(f"{name}: changeset still pending after version")
        return {"case": name, "releases": observed, "reader_core_range": dependency}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deps", type=Path, help="Temporary npm prefix containing @changesets/cli")
    cli = parser.parse_args().deps.resolve() / "node_modules/@changesets/cli/bin.js"
    print(json.dumps(compare(cli, "no changeset", None, {})))
    print(json.dumps(compare(cli, "compatible core patch", "patch", {"core": "1.0.1"})))
    print(json.dumps(compare(cli, "incompatible core major", "major", {"core": "2.0.0", "reader": "1.0.1"},
                             expected_range="^2.0.0")))
    print(json.dumps(compare(cli, "fixed group core patch", "patch", {"core": "1.2.1", "reader": "1.2.1"},
                             group="fixed", reader_version="1.2.0", expected_range="^1.2.1")))
    print(json.dumps(compare(cli, "linked group core patch", "patch", {"core": "1.2.1"},
                             group="linked", reader_version="1.2.0")))
    print(json.dumps(compare(cli, "prerelease", prerelease=True)))
