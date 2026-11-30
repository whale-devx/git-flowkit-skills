"""Rehearse npm channels against a disposable loopback-only Verdaccio registry."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
from urllib.request import urlopen

from compare_changesets import write_json


def write_packages(root, core, reader, registry):
    for name, version in (("core", core), ("reader", reader)):
        package = root / name
        manifest = {"name": name, "version": version, "main": "index.js", "publishConfig": {"registry": registry}}
        entry = "module.exports = require('./package.json').version"
        if name == "reader":
            manifest["dependencies"] = {"core": "^" + core}
            entry = "module.exports = {core: require('core'), reader: require('./package.json').version}"
        write_json(package / "package.json", manifest)
        (package / "index.js").write_text(entry, encoding="utf-8")


def publish_workspace(cli, workspace, stage, registry, env):
    def run(*args):
        subprocess.run(args, cwd=workspace, env=env, check=True, timeout=90)

    if stage == "initial":
        write_json(workspace / "package.json", {"name": "fixture", "private": True,
                                                "workspaces": ["core", "reader"]})
        write_packages(workspace, "1.0.0", "1.0.0", registry)
        write_json(workspace / ".changeset/config.json", {"changelog": False, "baseBranch": "main",
                   "access": "public", "updateInternalDependencies": "patch", "commit": False})
        run(shutil.which("npm") or "npm", "install", "--package-lock-only", "--offline", "--ignore-scripts",
            "--no-audit", "--no-fund", "--registry", registry)
        run("git", "init", "-qb", "main")
        run("git", "add", ".")
        run("git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "-qm", "fixture baseline")
    else:
        if stage == "prerelease":
            run("node", str(cli), "pre", "enter", "next")
            (workspace / ".changeset/core.md").write_text("---\n'core': major\n---\n\nChange core.\n", encoding="utf-8")
        else:
            run("node", str(cli), "pre", "exit")
        run("node", str(cli), "version")
    run("node", str(cli), "publish", "--no-git-tag")


def rehearse(prefix, changesets_prefix=None):
    cli = prefix.resolve() / "node_modules/verdaccio/bin/verdaccio"
    if not cli.is_file():
        raise ValueError("Install Verdaccio in the supplied npm prefix first")
    changesets_cli = changesets_prefix.resolve() / "node_modules/@changesets/cli/bin.js" if changesets_prefix else None
    if changesets_cli and not changesets_cli.is_file():
        raise ValueError("Install Changesets in the supplied npm prefix first")
    npm = shutil.which("npm") or "npm"
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        address = f"127.0.0.1:{port}"
        registry = f"http://{address}/"
        config = root / "config.yaml"
        config.write_text("storage: ./storage\nauth:\n  htpasswd:\n    file: ./htpasswd\n"
                          "uplinks: {}\npackages:\n  '**':\n    access: $all\n    publish: $all\n"
                          "log: {type: stdout, format: pretty, level: warn}\n", encoding="utf-8")
        userconfig = root / "user.npmrc"
        userconfig.write_text(f"registry={registry}\n//{address}/:_authToken=local-fixture\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k.upper() in
               {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "LANG"}}
        env.update(HOME=temp, USERPROFILE=temp, APPDATA=temp, LOCALAPPDATA=temp,
                   NPM_CONFIG_USERCONFIG=str(userconfig), NPM_CONFIG_GLOBALCONFIG=str(root / "global.npmrc"),
                   npm_config_registry=registry, CI="true", NPM_CONFIG_CACHE=str(root / "cache"), NO_PROXY="127.0.0.1")

        def npm_run(directory, *args):
            return subprocess.check_output([npm, *args, "--registry", registry], cwd=directory,
                                           env=env, text=True, timeout=60)

        with (root / "server.log").open("wb") as log:
            server = subprocess.Popen(["node", str(cli), "--config", str(config), "--listen", address],
                                      cwd=root, env=env, stdout=log, stderr=log)
            try:
                for _ in range(100):
                    if server.poll() is not None:
                        raise RuntimeError("Local registry exited before it was ready")
                    try:
                        with urlopen(registry + "-/ping", timeout=1):
                            break
                    except OSError:
                        time.sleep(.2)
                else:
                    raise RuntimeError("Local registry did not respond")

                versions_by_tag = {}
                for stage, tag, core, reader in (
                    ("initial", "latest", "1.0.0", "1.0.0"),
                    ("prerelease", "next", "2.0.0-next.0", "1.0.1-next.0"),
                    ("stable", "latest", "2.0.0", "1.0.1"),
                ):
                    if changesets_cli:
                        publish_workspace(changesets_cli, root / "workspace", stage, registry, env)
                    else:
                        write_packages(root, core, reader, registry)
                        for name in ("core", "reader"):
                            npm_run(root / name, "publish", "--tag", tag, "--ignore-scripts")
                    versions_by_tag[tag] = {"core": core, "reader": reader}
                    for channel, expected in versions_by_tag.items():
                        consumer = root / f"{stage}-{channel}"
                        write_json(consumer / "package.json", {"name": "consumer", "private": True})
                        npm_run(consumer, "install", "reader@" + channel, "--no-audit", "--no-fund", "--ignore-scripts")
                        output = subprocess.check_output(["node", "-p", "JSON.stringify(require('reader'))"],
                                                         cwd=consumer, env=env, text=True)
                        actual = json.loads(output)
                        # A prerelease dependency range can admit its stable version after promotion.
                        wanted = dict(expected)
                        if stage == "stable" and channel == "next":
                            wanted["core"] = core
                        if actual != wanted:
                            raise AssertionError(f"{stage}/{channel}: expected {wanted}, observed {actual}")
                        print(json.dumps({"stage": stage, "channel": channel, "installed": actual}), flush=True)
                    for name in ("core", "reader"):
                        tags = json.loads(npm_run(root, "view", name, "dist-tags", "--json"))
                        if tags != {channel: values[name] for channel, values in versions_by_tag.items()}:
                            raise AssertionError(f"{stage}/{name}: unexpected dist-tags {tags}")
            finally:
                server.terminate()
                server.wait(timeout=15)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path, help="npm prefix containing Verdaccio")
    parser.add_argument("--changesets-prefix", type=Path, help="run native Changesets version and publish")
    args = parser.parse_args()
    rehearse(args.prefix, args.changesets_prefix)
