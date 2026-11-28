/** Resolve an original A-batch manifest with the existing npm's metadata resolver only. */
const fs = require('node:fs');
const path = require('node:path');
const https = require('node:https');
const http = require('node:http');
const child = require('node:child_process');

const root = path.resolve(__dirname, '..', '.cache', 'i1', 'DEP-I1-001', 'metadata', 'npm-candidate');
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
const incomingLimit = Math.min(20 * 1024 * 1024, 48 * 1024 * 1024 - bytes(path.dirname(root)));
https.request = function (options, callback) {
  const host = options.hostname ?? options.host;
  if (host !== 'registry.npmjs.org') stop();
  const headers = Object.fromEntries(Object.entries(options.headers ?? {})
    .filter(([key]) => key.toLowerCase() !== 'accept-encoding'));
  const guarded = request.call(this, { ...options, headers: { ...headers, 'accept-encoding': 'identity' } }, callback);
  guarded.prependListener('response', response => {
    response.prependListener('data', chunk => {
      incoming += chunk.length;
      if (incoming > incomingLimit) {
        console.error(`Registry response exceeded ${incomingLimit} bytes of remaining retrieval allowance`);
        guarded.destroy(new Error('npm metadata byte budget exceeded'));
      }
    });
  });
  return guarded;
};

async function main() {
  const Arborist = require('C:/Program Files/nodejs/node_modules/npm/node_modules/@npmcli/arborist');
  if (incomingLimit <= 0) throw new Error('No remaining npm metadata capacity');
  fs.mkdirSync(root, { recursive: true });
  const manifest = {
    name: 'prts-i1-a-static-review', version: '0.0.0', private: true,
    dependencies: { '@tauri-apps/api': '2.12.5', react: '19.2.6', 'react-dom': '19.2.6' },
    devDependencies: {
      '@tauri-apps/cli': '2.12.6', '@types/react': '19.2.14', '@types/react-dom': '19.2.3',
      '@vitejs/plugin-react': '6.0.1', typescript: '6.0.3', vite: '8.0.12',
    },
  };
  const packagePath = path.join(root, 'package.json');
  const intended = JSON.stringify(manifest, null, 2);
  if (fs.existsSync(packagePath)) {
    if (fs.readFileSync(packagePath, 'utf8') !== intended) throw new Error('Existing manifest changed');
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
  fs.writeFileSync(path.join(root, 'package-lock.json'), JSON.stringify(lock, null, 2), { flag: 'wx' });
  fs.writeFileSync(path.join(root, 'inventory.json'), JSON.stringify({ incoming, entries }, null, 2), { flag: 'wx' });
  if (fs.existsSync(path.join(root, 'node_modules'))) throw new Error('Unexpected installation directory');
  console.log(JSON.stringify({ incoming, entries: entries.length, lockVersion: lock.lockfileVersion }));
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
