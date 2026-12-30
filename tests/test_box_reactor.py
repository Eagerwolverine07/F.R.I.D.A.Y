"""The box's header wears the Control Room's reactor: Swift cuts it from control.html by these two marks."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class BoxReactorTests(unittest.TestCase):
    def test_marks_cut_out_one_whole_reactor(self):
        page = (ROOT / 'ui/control.html').read_text()
        a = page.index('<div class="reactor gyro"')
        cut = page[a:page.index('<div id="mode">', a)]
        self.assertEqual(cut.count('<div'), cut.count('</div>'))
        self.assertEqual(cut.count('<svg'), cut.count('</svg>'))
        self.assertEqual((ROOT / 'ui/ui.html').read_text().count('<!--REACTOR-->'), 1)
        self.assertIn('with: reactorMarkup()', (ROOT / 'Atticus.swift').read_text())


if __name__ == '__main__':
    unittest.main()
