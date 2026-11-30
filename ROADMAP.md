# Roadmap and acceptance gates

| Milestone | Dependency and acceptance evidence |
| --- | --- |
| M1 Installable foundation | Run both [installer journeys](tools/install_smoke.py), the offline suite and current-head CI. The Windows CRLF regression requires the candidate fix. |
| M2 Public alpha | M1 plus one agent passing the [recorded scenarios](skills/git-flowkit/references/compatibility.md), safety regressions and reviewed support limits. |
| M3 Reliable beta | M2 plus a second independent agent, native Release Please comparisons and an authorized rehearsal covering version, changelog, tag, GitHub Release and repeat run. |
| M4 Stable scoped release | M3 plus [project-local upgrade and rollback](skills/git-flowkit/references/upgrading.md), security review, repeated real-project use and closure of critical safety/release issues. |
| M5 Demand-led expansion | Add fixture-driven native semantic-release and Changesets behavior, package selection, prerelease and maintenance channels, then read-only provider evidence with pagination, permissions, review semantics, queues and HEAD races. Design publishing/signing separately. |

Use reproducible setup reports, repeat use, policy errors and reported defects to
prioritize changes. Keep telemetry opt-in. Distribution candidates include project
documentation and community tutorials when maintainers approve publication.

## Rehearse project-local rollback for a candidate

From a full source checkout, pass the previous public commit and the proposed public commit to the installer rehearsal. Both must already be fetchable from the project repository. With no arguments the script runs its historical pair.

```sh
python tools/upgrade_smoke.py --revisions e580c903ae3fd238136385b4a77deeb0b17dcc3c 1c8c6d8273c543bc3c779f948751a47796613bcc
```

On Windows this pair exercised a change to the installed release helper. The installer restored all 19 tracked skill files and the original lock entry after rollback. The consuming project's branch policy, PR template and sibling skill retained their bytes. An untracked note inside the installer-managed directory disappeared during upgrade. Back up local edits before reinstalling, as described in the [recovery procedure](skills/git-flowkit/references/upgrading.md).

## Reproduce the native version comparison

The [maintainer comparison](tools/compare_release.cjs) invokes the Python CLI
from the source tree and the native Release Please
manifest planner. Its GitHub fixture supplies configuration, releases, tags and
commit history in memory. It checks the proposed version and the content that
the native engine would write to the version file, manifest and changelog.
This exercises the planning gate for M3. Publishing and repeated hosted release
runs require the separate rehearsal.

Run each comparison with the dependencies of the workflow it tests. The
repository CI and the installer template pin different action revisions.
These commands require GitHub CLI and npm for setup. The comparisons use the
local files and a read-only GitHub fixture.

```sh
compare_release() (
  set -e
  action_ref=$1
  shift
  deps=$(mktemp -d)
  for file in package.json package-lock.json; do
    gh api -H 'Accept: application/vnd.github.raw+json' \
      "repos/googleapis/release-please-action/contents/$file?ref=$action_ref" > "$deps/$file"
  done
  npm ci --prefix "$deps" --omit=dev --ignore-scripts --no-audit --no-fund
  NODE_PATH="$deps/node_modules" node tools/compare_release.cjs "$@"
)
compare_release 45996ed1f6d02564a971a2fa1b5860e934307cf7
compare_release 5c625bfb5d1ff62eadeeb3772007f7f66fdcf071 --scaffold
```

On Windows, set `NODE_PATH` to the corresponding absolute `node_modules`
directory before each run. On 2026-11-21, the seven repository cases passed
with Release Please 17.6.0. All four scaffold cases passed with 17.3.0.
Each scaffold case applied the shipped CLI in a new tagless repository and
passed the generated files to the native manifest planner. See the
[release setup examples](skills/git-flowkit/references/releases.md#new-repositories-release-please-scaffold)
for the observed candidates.

## Native semantic-release commit analysis

The [maintainer comparison](tools/compare_semantic_release.mjs) runs the official commit analyzer and the shipped FlowKit CLI against the same seven message sets. It uses a disposable repository and a starting version of 1.2.3. On Windows with Node 24.19.0 and analyzer 13.0.1, a fix, a mixed fix/feature history, a breaking footer, documentation alone and an empty history produced equivalent bump decisions.

Two fixtures show when the advisory preview differs. The default native parser proposed no release for a breaking change written only as `feat!: change cursor format`, while FlowKit proposed major. A native release rule for `docs(api)` proposed patch, while FlowKit's default preview proposed no release. Check the project's configured preset and rules when interpreting its result. The comparison exercises commit analysis only. Branch selection, tags, next-version calculation by semantic-release and publishing require separate evidence.

With Node and npm installed, run the following from the repository root in a POSIX shell. On Windows, pass a fresh temporary directory to the same npm and Node commands. Installation needs registry access. The comparison itself uses local inputs.

```sh
deps=$(mktemp -d)
npm install --prefix "$deps" --ignore-scripts --legacy-peer-deps --no-audit --no-fund @semantic-release/commit-analyzer@13.0.1
node tools/compare_semantic_release.mjs "$deps"
```

Only the analyzer is needed for these fixtures. See the [plugin's configuration and release rules](https://github.com/semantic-release/commit-analyzer).

## Native Changesets workspace versioning

The [workspace comparison](tools/compare_changesets.py) uses Changesets CLI 3.1.0 in disposable npm workspaces. The three ungrouped cases start with `core@1.0.0` and `reader@1.0.0`, where the reader depends on `core@^1.0.0`. FlowKit's doctor selected Changesets in each workspace and its commit-only preview directed the caller to the native dependency graph.

| Pending changeset | Native version plan | Reader's core range after versioning |
| --- | --- | --- |
| None | Empty | `^1.0.0` |
| Core patch | `core@1.0.1` | `^1.0.0` |
| Core major | `core@2.0.0` and `reader@1.0.1` | `^2.0.0` |

For each nonempty plan the comparison runs `changeset version`, checks the written package manifests, commits the changes locally, and verifies an empty subsequent status. The fixture generates its npm lockfile offline. This records local planning and file changes on Windows with Node 24.19.0. Two additional fixtures start with `core@1.0.0` and `reader@1.2.0`. Both put a patch changeset on core alone and keep the same initial dependency range. The group setting changes which package manifests the native engine writes.

| Group | Core after versioning | Reader after versioning | Reader’s core range |
| --- | --- | --- | --- |
| Fixed | 1.2.1 | 1.2.1 | `^1.2.1` |
| Linked | 1.2.1 | 1.2.0 | `^1.0.0` |

Both group fixtures also verify that no changesets remain pending after versioning.

A sixth fixture enters the `next` channel with both packages at `1.0.0` and a major changeset for core. It compares the native status plan to both package manifests at each stage.

| Local operation | Core | Reader | Reader's core range |
| --- | --- | --- | --- |
| Enter `next`, then version | 2.0.0-next.0 | 1.0.1-next.0 | `^2.0.0-next.0` |
| Exit prerelease mode, then version | 2.0.0 | 1.0.1 | `^2.0.0` |

Changesets 3.1.0 moved the consumed changeset into `.changeset/pre/` during the prerelease. After exit and versioning, both the archived changeset and `.changeset/pre.json` were absent and the subsequent status plan was empty. At both stages the fixture packs core and reader, installs both tarballs offline in a fresh consumer outside the workspace, and loads reader through Node. The versions reported by reader and its imported core match the table. The separate loopback rehearsal below checks npm publication and dist-tags with these fixture versions.

Use a fresh temporary npm prefix with Node and Python installed. In PowerShell, pass the same absolute directory to both commands.

```sh
deps=$(mktemp -d)
npm install --prefix "$deps" --ignore-scripts --no-audit --no-fund @changesets/cli@3.1.0
python tools/compare_changesets.py "$deps"
```


### Rehearse npm dist-tags and consumer installs locally

The Windows trial published six synthetic package versions to a temporary Verdaccio 6.11.4 registry bound to the loopback interface with no upstream registry configured. It queried each package's dist-tags after each publication stage and installed `reader` by tag in a fresh consumer. The reader module reported the core version it actually loaded.

| Stage | Install request | Installed reader | Loaded core |
| --- | --- | --- | --- |
| Initial release | `reader@latest` | 1.0.0 | 1.0.0 |
| Prerelease | `reader@latest` | 1.0.0 | 1.0.0 |
| Prerelease | `reader@next` | 1.0.1-next.0 | 2.0.0-next.0 |
| Stable promotion | `reader@latest` | 1.0.1 | 2.0.0 |
| Stable promotion | `reader@next` | 1.0.1-next.0 | 2.0.0 |

After promotion the two `next` tags still pointed at the prerelease versions, but the prerelease reader's dependency range `^2.0.0-next.0` admitted the newer stable core. A dist-tag selected the requested reader, while its manifest determined which dependency versions npm could resolve.

Install the optional registry into a disposable prefix and pass its path to the rehearsal:

```sh
npm install --prefix <temporary-prefix> --ignore-scripts --no-audit --no-fund verdaccio@6.11.4
python tools/rehearse_npm_channels.py <temporary-prefix>
```

To exercise native Changesets publication, also install `@changesets/cli@3.1.0` into the temporary prefix and run:

```sh
python tools/rehearse_npm_channels.py <temporary-prefix> --changesets-prefix <temporary-prefix>
```

This mode initializes a disposable npm workspace and lockfile, publishes the initial versions, enters prerelease mode with a core major changeset, then exits to stable. Changesets runs its own version and publish commands; the rehearsal does not pass a tag to the publisher. All five consumer installs matched the table above, and the registry reported the expected tags for both packages. During development the workspace without its npm lockfile yielded no publish candidates on this setup. A restricted-access fixture with unscoped names was rejected; the working fixture uses public package access on the loopback registry. Public registry credentials, hosted CI publishing and provenance remain untested.
