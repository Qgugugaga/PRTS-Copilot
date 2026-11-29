"""Export project Git history with GitHub noreply identity into a separate bare repo."""
import argparse
import io
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / 'build/i1/github-publish.git'
TAG = 'refs/tags/inc-00-accepted'
IDENTITY = b'Qgugugaga <265500203+Qgugugaga@users.noreply.github.com>'
PERSON = re.compile(rb'(author|committer|tagger) [^\r\n]* <[^<>\r\n]+> ([0-9]+ [+-][0-9]{4})\n')


def git(*args, cwd=ROOT, input_data=None):
    return subprocess.run(['git', *args], cwd=cwd, input=input_data, capture_output=True, check=True).stdout


def rewrite_people(export):
    source = io.BytesIO(export)
    rewritten = io.BytesIO()
    while line := source.readline():
        if line.startswith((b'author ', b'committer ', b'tagger ')):
            matches = PERSON.fullmatch(line)
            if matches is None:
                raise ValueError('Unrecognized author record in fast-export')
            line = matches[1] + b' ' + IDENTITY + b' ' + matches[2] + b'\n'
        rewritten.write(line)
        if line.startswith(b'data '):
            expected = int(line.split()[1])
            blob = source.read(expected)
            if len(blob) != expected:
                raise ValueError('Truncated Git data record')
            rewritten.write(blob)
    return rewritten.getvalue()


def main(source_branch):
    source_ref = f'refs/heads/{source_branch}'
    git('show-ref', '--verify', source_ref)
    expected_tree = git('rev-parse', f'{source_ref}^{{tree}}')
    expected_count = git('rev-list', '--count', source_ref)
    expected_tag_tree = git('rev-parse', f'{TAG}^{{tree}}')
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    if not DESTINATION.exists():
        git('init', '--bare', '--initial-branch=main', str(DESTINATION))
    if DESTINATION.is_symlink() or DESTINATION.is_junction():
        raise ValueError('Public export path must be a local bare repository')
    export = git('fast-export', '--signed-tags=abort', '--use-done-feature',
                 f'--refspec={source_ref}:refs/heads/main', source_ref, TAG)
    git('fast-import', '--quiet', cwd=DESTINATION, input_data=rewrite_people(export))
    if git('rev-parse', 'main^{tree}', cwd=DESTINATION) != expected_tree:
        raise ValueError('The public source tree differs')
    if git('rev-list', '--count', 'main', cwd=DESTINATION) != expected_count:
        raise ValueError('The public commit count differs')
    if git('rev-parse', f'{TAG}^{{tree}}', cwd=DESTINATION) != expected_tag_tree:
        raise ValueError('The public I0 acceptance tree differs')
    print('Public main:', git('rev-parse', 'main', cwd=DESTINATION).decode().strip())
    print('Public I0 acceptance:', git('rev-parse', f'{TAG}^{{commit}}', cwd=DESTINATION).decode().strip())


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('source_branch')
    main(args.parse_args().source_branch)
