import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const dependencies = process.argv[2];
if (!dependencies) throw new Error('Pass the temporary npm installation directory.');
const requireFromInstall = createRequire(path.resolve(dependencies, 'package.json'));
const analyzer = requireFromInstall.resolve('@semantic-release/commit-analyzer');
const { analyzeCommits } = await import(pathToFileURL(analyzer).href);
const cli = fileURLToPath(new URL('../skills/git-flowkit/scripts/flowkit.py', import.meta.url));
const docs = 'docs(api): describe pagination';
const cases = [
  { name: 'fix', messages: ['fix: retain page size'], native: 'patch', preview: 'patch' },
  { name: 'mixed', messages: ['fix: retain page size', 'feat: add cursor'], native: 'minor', preview: 'minor' },
  { name: 'breaking footer', messages: ['fix: remove old flag\n\nBREAKING CHANGE: Use --cursor.'], native: 'major', preview: 'major' },
  { name: 'breaking header only', messages: ['feat!: change cursor format'], native: null, preview: 'major' },
  { name: 'docs default', messages: [docs], native: null, preview: 'none' },
  { name: 'docs custom rule', messages: [docs], options: { releaseRules: [{type: 'docs', scope: 'api', release: 'patch'}] },
    native: 'patch', preview: 'none' },
  { name: 'empty history', messages: [], native: null, preview: 'none' },
];

const cwd = mkdtempSync(path.join(tmpdir(), 'flowkit-semantic-'));
try {
  execFileSync('git', ['init', '-q'], { cwd });
  for (const test of cases) {
    const commits = test.messages.map((message, i) => ({message, hash: (i + 1).toString(16).padStart(40, '0')}));
    const native = await analyzeCommits(test.options ?? {}, { cwd, commits, logger: { log() {} } });
    const input = path.join(cwd, 'messages.json');
    writeFileSync(input, JSON.stringify(test.messages));
    const output = execFileSync(process.env.PYTHON || 'python', [cli, '--repo', cwd,
      'release-preview', '--current', '1.2.3', '--commits', input], {
      encoding: 'utf8', env: { ...process.env, GIT_FLOWKIT_NO_GLOBAL: '1', PYTHONDONTWRITEBYTECODE: '1' },
    });
    const preview = JSON.parse(output).bump;
    assert.equal(native, test.native, test.name);
    assert.equal(preview, test.preview, test.name);
    console.log(JSON.stringify({ case: test.name, native, preview }));
  }
} finally {
  rmSync(cwd, { recursive: true, force: true });
}
