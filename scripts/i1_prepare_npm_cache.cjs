/** Seed npm's isolated content store from already-audited local Windows tarballs. */
const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { spawnSync } = require('node:child_process');

const workspace = path.resolve(__dirname, '..');
const scope = path.join(workspace, '.cache', 'i1', 'DEP-I1-001');
const firstCache = path.join(scope, 'b3-npm-offline-cache');
const cache = process.argv.includes('--retry') ? `${firstCache}-retry` : firstCache;
const originals = path.join(scope, 'originals');
const nodeBin = 'C:/Program Files/nodejs/node.exe';
const npmLib = 'C:/Program Files/nodejs/node_modules/npm';
const cacache = require(`${npmLib}/node_modules/cacache`);
const evidence = JSON.parse(fs.readFileSync(path.join(workspace, 'reports/I1/B3-npm-win-x64-evidence.json'), 'utf8'));

function sum(directory) {
  return fs.readdirSync(directory, { withFileTypes: true }).reduce((bytes, entry) => {
    const candidate = path.join(directory, entry.name);
    return bytes + (entry.isDirectory() ? sum(candidate) : fs.statSync(candidate).size);
  }, 0);
}

function cli(args, env) {
  const result = spawnSync(nodeBin, [`${npmLib}/bin/npm-cli.js`, ...args], {
    cwd: workspace, encoding: 'utf8', env, timeout: 120000, windowsHide: true,
  });
  if (result.error || result.status !== 0) {
    throw new Error(`npm cache command failed: ${result.error || result.stderr}`);
  }
  return result.stdout;
}

async function main() {
  if (fs.existsSync(cache)) throw new Error('Preserve the existing cache for review before reusing this path');
  const archives = evidence.entries.map(entry => {
    if (path.basename(entry.file) !== entry.file || !entry.signature_verification.some(row => row.cryptographicValid)) {
      throw new Error(`Missing trusted registry signature: ${entry.name}`);
    }
    const file = path.join(originals, entry.file);
    const digest = createHash('sha512').update(fs.readFileSync(file)).digest('hex');
    if (digest !== entry.digest || fs.statSync(file).size !== entry.bytes) throw new Error(`Archive mismatch: ${entry.file}`);
    return file;
  });
  const planned = evidence.entries.reduce((bytes, row) => bytes + row.bytes, 0);
  const cargoLinks = path.join(scope, 'metadata', 'b3-cargo-home', 'registry', 'cache');
  const raw = sum(originals) + (fs.existsSync(cargoLinks) ? sum(cargoLinks) : 0) +
    (cache !== firstCache && fs.existsSync(firstCache) ? sum(firstCache) : 0);
  if (planned + raw > 1024 ** 3) throw new Error('Aggregate original archive limit would be exceeded');
  fs.mkdirSync(cache);
  const env = {
    SystemRoot: process.env.SystemRoot, PATH: path.join(process.env.SystemRoot, 'System32'),
    TEMP: cache, TMP: cache, npm_config_userconfig: path.join(cache, 'user.npmrc'),
    npm_config_globalconfig: path.join(cache, 'global.npmrc'), npm_config_cache: cache,
    npm_config_logs_max: '0', npm_config_update_notifier: 'false', npm_config_audit: 'false',
    npm_config_ignore_scripts: 'true', npm_config_offline: 'true',
  };
  const add = cli(['cache', 'add', '--offline', '--ignore-scripts', ...archives], env);
  const verify = cli(['cache', 'verify', '--offline', '--ignore-scripts'], env);
  for (const entry of evidence.entries) {
    const lock = await cacache.get.hasContent(path.join(cache, '_cacache'), entry.integrity);
    if (!lock || lock.size !== entry.bytes) throw new Error(`Cache is missing digest ${entry.integrity}`);
  }
  if (fs.existsSync(path.join(workspace, 'apps', 'desktop', 'node_modules'))) throw new Error('Unexpected installation tree');
  console.log(JSON.stringify({ cache, cached_digests: evidence.entries.length, bytes: sum(cache), add, verify }, null, 2));
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
