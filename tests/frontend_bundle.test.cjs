// The generated classic-script frontend is assembled from separately maintained modules.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const ROOT = path.join(__dirname, '../app/SSB_Speech_Lab_v4_2_0');

test('frontend bundle matches its source modules', () => {
  const r = spawnSync('python3', ['build_frontend.py', '--check'], {cwd: ROOT, encoding: 'utf8'});
  assert.equal(r.status, 0, (r.stdout || '') + '\n' + (r.stderr || ''));
});

test('HTML loads generated script and stylesheet without inline implementations', () => {
  const html = fs.readFileSync(path.join(ROOT, 'ssb/interface/interface.html'), 'utf8');
  assert.match(html, /app_ui\.js\?v=__UI_BUILD__/);
  assert.match(html, /app_styles\.css\?v=__UI_BUILD__/);
  assert.doesNotMatch(html, /<style>/i);
  assert.doesNotMatch(html, /<script>\s*[\s\S]{1000}/i);
});
