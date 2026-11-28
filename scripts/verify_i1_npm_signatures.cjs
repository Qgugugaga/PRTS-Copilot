/** Verify the registry's signature over each npm package version and integrity string. */
const fs = require('node:fs');
const path = require('node:path');
const { createPublicKey, verify } = require('node:crypto');
const root = path.resolve(__dirname, '..', '.cache', 'i1', 'DEP-I1-001', 'metadata');
const read = file => JSON.parse(fs.readFileSync(path.join(root, file), 'utf8'));
const { keys } = read('npm-signing-keys.json');
const desktop = process.argv[2] === '--desktop';
const { entries } = read(desktop ? 'b3-npm-win-x64-audit.json' : 'npm-registry-verified.json');
const results = entries.map(item => ({
  name: item.name,
  version: item.version,
  artifact_status: item.status,
  signatures: item.registry_signatures.map(signature => {
    const key = keys.find(candidate => candidate.keyid === signature.keyid);
    if (!key) return { keyid: signature.keyid, status: 'trusted registry key unavailable' };
    const signer = createPublicKey({ key: Buffer.from(key.key, 'base64'), format: 'der', type: 'spki' });
    const message = Buffer.from(`${item.name}@${item.version}:${item.integrity}`);
    const cryptographicValid = verify('sha256', message, signer, Buffer.from(signature.sig, 'base64'));
    return { keyid: key.keyid, expires: key.expires, cryptographicValid };
  }),
}));
fs.writeFileSync(path.join(root, desktop ? 'b3-npm-signature-results.json' : 'npm-signature-results.json'),
  JSON.stringify(results, null, 2), { flag: 'wx' });
console.log(JSON.stringify({ packages: results.length, signed: results.filter(x => x.signatures.length).length,
  verified: results.filter(x => x.signatures.some(sig => sig.cryptographicValid)).length }));
if (results.some(x => !x.signatures.some(sig => sig.cryptographicValid))) process.exitCode = 1;
