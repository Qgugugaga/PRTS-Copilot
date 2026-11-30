"""Fast-forward the approved public handoff using GitHub's Git Data API."""
import argparse
import base64
from contextlib import closing
import http.client
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
USER = 'Qgugugaga'
REPO = f'/repos/{USER}/PRTS-Copilot'
IDENTITY = f'265500203+{USER}@users.noreply.github.com'
SHA = re.compile(r'[0-9a-f]{40}')
SECRETS = re.compile(
    rb'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{36,}|'
    rb'-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|AKIA[0-9A-Z]{16}|'
    rb'(?:postgres(?:ql)?|https?)://[^ /:]+:[^ /@]+@')
EXCLUDED = {'.cache', 'private', 'data', 'assets', 'models', 'logs', 'backup', 'build', 'dist', 'node_modules', 'target'}
SOURCE_SUFFIXES = {'.md', '.rs', '.py', '.ps1', '.js', '.cjs', '.mjs', '.tsx', '.ts',
                   '.json', '.toml', '.yaml', '.yml', '.txt', '.css', '.html', '.lock'}


def git(*args, input_data=None):
    return subprocess.run(['git', *args], cwd=ROOT, input=input_data, capture_output=True, check=True).stdout


def local_tree(commit):
    tree = {}
    for row in git('ls-tree', '-rz', commit).split(b'\0'):
        if not row:
            continue
        mode_type, name = row.split(b'\t', 1)
        mode, kind, oid = mode_type.decode('ascii').split()
        if kind != 'blob':
            raise ValueError('Unsupported object in the project tree')
        tree[name.decode('utf-8')] = (mode, oid)
    return tree


def make_api():
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='Never')
    result = subprocess.run(['git', 'credential', 'fill'], cwd=ROOT, env=env, text=True, capture_output=True,
                            timeout=25, input=f'protocol=https\nhost=github.com\nusername={USER}\n\n')
    account = dict(row.split('=', 1) for row in result.stdout.splitlines() if '=' in row)
    if result.returncode or account.get('username', '').casefold() != USER.casefold() or not account.get('password'):
        raise RuntimeError('GitHub credential is missing or belongs to a different account')
    headers = {'Authorization': 'Bearer ' + account['password'], 'Accept': 'application/vnd.github+json',
               'Content-Type': 'application/json', 'X-GitHub-Api-Version': '2022-11-28',
               'User-Agent': 'PRTS-Copilot-handoff'}

    def api(method, path, body=None):
        with closing(http.client.HTTPSConnection('api.github.com', timeout=25)) as conn:
            conn.request(method, path, None if body is None else json.dumps(body), headers)
            result = conn.getresponse()
            payload = result.read(2 * 1024**2 + 1)
            if result.status not in (200, 201) or len(payload) > 2 * 1024**2:
                raise RuntimeError(f'GitHub {method} {path} returned HTTP {result.status} or exceeded its bound')
            return json.loads(payload)

    return api


def publish(local_base, expected_remote):
    if not SHA.fullmatch(local_base) or not SHA.fullmatch(expected_remote):
        raise ValueError('Supply exact verified base and remote commit SHAs')
    if git('status', '--porcelain'):
        raise ValueError('Commit the reviewed local changes before publishing')
    head = git('rev-parse', 'HEAD').decode('ascii').strip()
    git('merge-base', '--is-ancestor', local_base, head)
    base, local = local_tree(local_base), local_tree(head)
    api = make_api()
    if api('GET', '/user')['login'].casefold() != USER.casefold() or api('GET', REPO)['private']:
        raise RuntimeError('GitHub owner or visibility differs')
    ref = REPO + '/git/ref/heads/main'
    if api('GET', ref)['object']['sha'] != expected_remote:
        raise RuntimeError('GitHub main changed since the handoff audit')
    remote_commit = api('GET', REPO + '/git/commits/' + expected_remote)
    remote_tree = remote_commit['tree']['sha']
    records = api('GET', REPO + '/git/trees/' + remote_tree + '?recursive=1')
    if records['truncated'] or any(row['type'] not in ('tree', 'blob') for row in records['tree']):
        raise RuntimeError('Could not obtain the complete remote file tree')
    remote = {row['path']: (row['mode'], row['sha']) for row in records['tree'] if row['type'] == 'blob'}
    for path in base.keys() | remote.keys():
        if base.get(path) != remote.get(path) and local.get(path) != remote.get(path):
            raise RuntimeError(f'Unsynchronized remote edit: {path}')
    pending = []
    for path in sorted(remote.keys() | local.keys()):
        if local.get(path) == remote.get(path):
            continue
        member = Path(path)
        if path == 'prompts/NEXT_STEP.md' or set(member.parts) & EXCLUDED or member.suffix not in SOURCE_SUFFIXES and path not in ('.gitignore', '.gitattributes'):
            raise RuntimeError(f'Not within text handoff publication scope: {path}')
        if path not in local:
            raise RuntimeError(f'Public deletion requires separate review: {path}')
        mode, oid = local[path]
        raw = git('cat-file', 'blob', oid)
        if mode not in ('100644', '100755') or len(raw) > 350 * 1024 or SECRETS.search(raw):
            raise RuntimeError(f'Unexpected mode, size or potential secret in {path}')
        pending.append((path, mode, oid, raw))
    if not pending:
        print(f'No public tree changes: {expected_remote}')
        return
    entries = []
    for path, mode, oid, raw in pending:
        blob = api('POST', REPO + '/git/blobs', {'content': base64.b64encode(raw).decode(), 'encoding': 'base64'})
        if blob['sha'] != oid:
            raise RuntimeError(f'Published blob differs: {path}')
        entries.append({'path': path, 'mode': mode, 'type': 'blob', 'sha': oid})
    tree = api('POST', REPO + '/git/trees', {'base_tree': remote_tree, 'tree': entries})['sha']
    if tree != git('rev-parse', 'HEAD^{tree}').decode('ascii').strip():
        raise RuntimeError('GitHub tree does not match the audited local commit')
    person = {'name': USER, 'email': IDENTITY,
              'date': git('show', '-s', '--format=%cI', head).decode('ascii').strip()}
    subject = git('show', '-s', '--format=%s', head).decode('utf-8').strip()
    commit = api('POST', REPO + '/git/commits',
                 {'message': subject + '\n\nLocal source ' + head,
                  'tree': tree, 'parents': [expected_remote], 'author': person, 'committer': person})['sha']
    if api('GET', ref)['object']['sha'] != expected_remote:
        raise RuntimeError('GitHub main advanced during review; no ref was changed')
    pushed = api('PATCH', REPO + '/git/refs/heads/main', {'sha': commit, 'force': False})['object']['sha']
    if pushed != commit or api('GET', ref)['object']['sha'] != commit:
        raise RuntimeError('Could not confirm the new main commit')
    print(f'Local {head}; public {commit}; tree {tree}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('local_base')
    parser.add_argument('expected_remote')
    args = parser.parse_args()
    publish(args.local_base, args.expected_remote)
