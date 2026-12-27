"""The console reads .aus pixels as RGB(A). Checked on the console: a BGR theme shows yellow as light blue.

A source check: theme.py and preview.py run as scripts and need Pillow and card art, which CI does not have.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class PixelOrder(unittest.TestCase):
    def test_aus_pixels_are_read_and_written_as_rgb(self):
        for script in ('theme.py', 'preview.py'):
            with self.subTest(script):
                self.assertNotIn('BGR', (ROOT / script).read_text())


if __name__ == '__main__':
    unittest.main()
