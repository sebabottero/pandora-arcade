"""Repo rules that must hold on every change. Standard library only, so CI needs no install step."""
import ast
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED = {'.py', '.md', '.html', '.yml'}
ALLOWED_NAMES = {'.gitignore'}
MAX_BYTES = 200_000  # a page or script this big has catalog data or images inside


def tracked():
    out = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, check=True, capture_output=True).stdout
    return [name for name in out.decode().split('\0') if name]


class Guardrails(unittest.TestCase):
    def test_no_card_content_in_git(self):
        files = tracked()
        self.assertIn('README.md', files, 'git ls-files looks wrong: nothing was checked')
        bad = [f for f in files if Path(f).suffix.lower() not in ALLOWED and Path(f).name not in ALLOWED_NAMES]
        bad += [f'{f} ({(ROOT / f).stat().st_size} bytes)' for f in files
                if f not in bad and (ROOT / f).is_file() and (ROOT / f).stat().st_size > MAX_BYTES]
        self.assertEqual(bad, [], '\nOnly code and docs go in this repo: ROMs, factory art and key.bin are not ours '
                         'to publish.\nKeep these files in the data folder and run `git rm --cached` on them.')

    def test_sources_parse(self):
        sources = [f for f in tracked() if f.endswith('.py')]
        self.assertIn('build.py', sources, 'build.py is missing: update this test if it moved')
        for f in sources:
            with self.subTest(f):
                ast.parse((ROOT / f).read_text(encoding='utf8'), f)


if __name__ == '__main__':
    unittest.main()
