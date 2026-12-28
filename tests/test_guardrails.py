"""Repo rules that must hold on every change. Standard library only, so CI needs no install step."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED = {'.py', '.md', '.html', '.yml'}
ALLOWED_NAMES = {'.gitignore'}
IMAGES = {'docs/img/menu.png', 'docs/img/search.png'}  # drawn for the README, without game or factory art
MAX_BYTES = 60_000  # a page or script this big has catalog data or images inside


def allowed(path):
    return Path(path).suffix.lower() in ALLOWED or Path(path).name in ALLOWED_NAMES or path in IMAGES


def git(*args, stdin=None):
    return subprocess.run(['git', *args], cwd=ROOT, check=True, capture_output=True, input=stdin).stdout


def staged():
    """path -> blob id, for every file in the index."""
    rows = [row.split('\t', 1) for row in git('ls-files', '-s', '-z').decode().split('\0') if row]
    return {path: meta.split()[1] for meta, path in rows}


def committed():
    """(path, blob id) for every file in any commit up to HEAD: a deleted or renamed ROM is still published."""
    # one row per path of each commit: listing objects would name each content once and hide its other paths
    out = git('log', '--diff-merges=separate', '--root', '--raw', '--no-renames', '--no-abbrev', '-z', '--format=', 'HEAD').decode()
    fields = [field for field in out.split('\0') if field.strip()]
    files = set()
    for meta, path in zip(fields[::2], fields[1::2], strict=True):
        _, mode, _, blob, _ = meta.split()
        if mode != '160000' and blob.strip('0'):  # not a submodule, not a deletion
            files.add((path, blob))
    return files


class Guardrails(unittest.TestCase):
    def test_no_card_content_in_git(self):
        self.assertEqual(git('rev-parse', '--is-shallow-repository').strip(), b'false',
                         'Shallow clone: the history cannot be checked. Fetch it all first.')
        files = committed() | set(staged().items())
        self.assertIn('README.md', {path for path, _ in files}, 'git output looks wrong: nothing was checked')
        info = git('cat-file', '--batch-check', stdin='\n'.join(blob for _, blob in files).encode())
        bad = set()
        for (path, _), row in zip(files, info.decode().splitlines(), strict=True):
            _, kind, size = row.split()
            if kind != 'blob':
                continue
            if not allowed(path):
                bad.add(path)
            elif int(size) > MAX_BYTES:
                bad.add(f'{path} ({size} bytes)')
        self.assertEqual(sorted(bad), [], '\nOnly small code and docs files go in this repo: ROMs, factory art and '
                         'key.bin are not ours to publish.\nKeep them in the data folder. Deleting the file in a new '
                         'commit is not enough: remove it from the commit that added it, before pushing.\nIf it was '
                         'already pushed, tell the owner.')

    def test_only_the_two_readme_screens_may_be_images(self):
        for path in ('docs/img/menu.png', 'docs/img/search.png'):
            self.assertTrue(allowed(path), path)
        for path in ('docs/img/list.png', 'docs/menu.png', 'menu.png', 'docs/img/menu.jpg', 'docs/img/x/menu.png', 'icon.aus', 'key.bin'):
            self.assertFalse(allowed(path), path)

    def test_sources_compile(self):
        sources = [path for path in staged() if path.lower().endswith('.py')]
        self.assertIn('build.py', sources, 'build.py is missing: update this test if it moved')
        for path in sources:
            with self.subTest(path):
                compile((ROOT / path).read_bytes(), path, 'exec')


if __name__ == '__main__':
    unittest.main()
