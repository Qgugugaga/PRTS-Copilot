/** Resolve the pinned desktop manifest with the existing npm's metadata resolver only. */
const fs = require('node:fs');
const path = require('node:path');
const https = require('node:https');
const http = require('node:http');
const child = require('node:child_process');

const workspace = path.resolve(__dirname, '..');
const root = path.join(workspace, '.cache', 'i1', 'DEP-I1-001', 'metadata', 'npm-vite-8.3.7-compact');
const npmLib = 'C:/Program Files/nodejs/node_modules/npm/node_modules';
function bytes(directory) {
  return fs.readdirSync(directory, { withFileTypes: true }).reduce((sum, entry) => {
    const item = path.join(directory, entry.name);
    return sum + (entry.isDirectory() ? bytes(item) : fs.statSync(item).size);
  }, 0);
}
const stop = () => { throw new Error('Resolution permits only HTTPS npm registry metadata and no child process'); };
for (const method of ['spawn', 'spawnSync', 'exec', 'execFile', 'execSync', 'execFileSync', 'fork']) child[method] = stop;
http.request = stop;
const request = https.request;
let incoming = 0;
const incomingLimit = Math.min(64 * 1024 * 1024, 120 * 1024 * 1024 - bytes(path.dirname(root)));
https.request = function (options, callback) {
  const host = options.hostname ?? options.host;
  if (host !== 'registry.npmjs.org') stop();
  const guarded = request.call(this, options, callback);
  guarded.prependListener('response', response => {
    response.prependListener('data', chunk => {
      incoming += chunk.length;
      if (incoming > incomingLimit || bytes(path.dirname(root)) > 124 * 1024 * 1024) {
        console.error(`Registry response exceeded ${incomingLimit} bytes of remaining retrieval allowance`);
        guarded.destroy(new Error('npm metadata byte budget exceeded'));
      }
    });
  });
  return guarded;
};

async function main() {
  const pacote = require(`${npmLib}/pacote`);
  const fetch = require(`${npmLib}/npm-registry-fetch`);
  const semver = require(`${npmLib}/semver`);
  const readManifest = pacote.manifest;
  pacote.manifest = async (spec, options) => {
    if (!spec.registry) stop();
    if (spec.type !== 'version') return readManifest(spec, { ...options, fullMetadata: false });
    const version = semver.clean(spec.fetchSpec);
    if (!version) stop();
    const filename = path.join(path.dirname(root), `b3-meta-${spec.name.replace('@', '').replace('/', '-')}.json`);
    const cached = fs.existsSync(filename) ? JSON.parse(fs.readFileSync(filename, 'utf8')) : null;
    const row = cached?.version === version ? cached :
      await fetch.json(`https://registry.npmjs.org/${spec.escapedName}/${version}`, options);
    if (row.version !== version || row.name !== spec.name || !row.dist.integrity) stop();
    return { ...row, _resolved: row.dist.tarball, _integrity: row.dist.integrity,
      _from: `${row.name}@${row.version}` };
  };
  const Arborist = require(`${npmLib}/@npmcli/arborist`);
  if (incomingLimit <= 0) throw new Error('No remaining npm metadata capacity');
  fs.mkdirSync(root, { recursive: true });
  const packagePath = path.join(root, 'package.json');
  const intended = fs.readFileSync(path.join(workspace, 'apps', 'desktop', 'package.json'), 'utf8');
  if (fs.existsSync(packagePath)) {
    if (fs.readFileSync(packagePath, 'utf8') !== intended) {
      if (fs.existsSync(path.join(root, 'package-lock.json'))) throw new Error('Existing locked manifest changed');
      fs.renameSync(packagePath, path.join(root, 'previous-package.json'));
      fs.writeFileSync(packagePath, intended, { flag: 'wx' });
    }
  } else {
    fs.writeFileSync(packagePath, intended, { flag: 'wx' });
  }
  const resolver = new Arborist({
    path: root, cache: path.join(root, 'query-cache'), registry: 'https://registry.npmjs.org/',
    audit: false, ignoreScripts: true, preferOffline: true, lockfileVersion: 3, fetchRetries: 0, fetchTimeout: 20000, maxSockets: 2,
    os: 'win32', cpu: 'x64',
  });
  const tree = await resolver.buildIdealTree();
  const lock = tree.meta.toJSON();
  const entries = [...tree.inventory.values()].filter(node => !node.isRoot).map(node => ({
    location: node.location, name: node.name, version: node.version, resolved: node.resolved,
    integrity: node.integrity, optional: node.optional, os: node.package.os ?? [],
    cpu: node.package.cpu ?? [], engines: node.package.engines ?? {}, license: node.package.license ?? null,
    lifecycle: Object.fromEntries(Object.entries(node.package.scripts ?? {})
      .filter(([key]) => ['preinstall', 'install', 'postinstall', 'prepare'].includes(key))),
  }));
  for (const row of entries) {
    if (new URL(row.resolved).origin !== 'https://registry.npmjs.org' || !row.integrity) stop();
  }
  const roles = entries.filter(row => ['rolldown', '@rolldown/binding-win32-x64-msvc'].includes(row.name));
  if (roles.length !== 2 || roles.some(row => row.version !== '1.2.18')) {
    throw new Error(`Vite lock does not match the reviewed Rolldown and Windows binding versions: ${JSON.stringify(roles)}`);
  }
  fs.writeFileSync(path.join(root, 'package-lock.json'), JSON.stringify(lock, null, 2), { flag: 'wx' });
  fs.writeFileSync(path.join(root, 'inventory.json'), JSON.stringify({ incoming, entries }, null, 2), { flag: 'wx' });
  if (fs.existsSync(path.join(root, 'node_modules'))) throw new Error('Unexpected installation directory');
  console.log(JSON.stringify({ incoming, entries: entries.length, lockVersion: lock.lockfileVersion }));
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
