"""Run with:  python -m unittest discover -s tests -v   (from the project folder)"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from analyzer import analyze
from grammar import GRAMMAR
from repair import edit_distance, nearest_keyword
from lexer import Lexer
from testcases import VALID, INVALID
from autofix import autofix, apply_edits
from pycompare import python_check, compare_text
from views import tokens_text, tree_text, fix_text, changed_lines


class TestGrammar(unittest.TestCase):
    def test_ll1(self):
        self.assertEqual(GRAMMAR.ll1_conflicts(), [])

    def test_first_follow(self):
        self.assertIn('if', GRAMMAR.first['statement'])
        self.assertIn('DEDENT', GRAMMAR.follow['statements'])
        self.assertIn('eps', GRAMMAR.first['elif_part'])


class TestLexer(unittest.TestCase):
    def types(self, src):
        return [t.type for t in Lexer(src).tokenize()]

    def test_indent_dedent(self):
        self.assertEqual(self.types('if x:\n    y\nz\n'),
                         ['if', 'NAME', ':', 'NEWLINE', 'INDENT', 'NAME', 'NEWLINE',
                          'DEDENT', 'NAME', 'NEWLINE', 'EOF'])

    def test_positions(self):
        t = Lexer('ab = 1').tokenize()
        self.assertEqual((t[0].line, t[0].col, t[2].col), (1, 1, 6))


class TestRepair(unittest.TestCase):
    def test_edit_distance(self):
        self.assertEqual(edit_distance('whlie', 'while'), 1)   # transposition
        self.assertEqual(edit_distance('kitten', 'sitting'), 3)

    def test_nearest_keyword(self):
        self.assertEqual(nearest_keyword('esle', ['if', 'else'])[0], 'else')
        self.assertIsNone(nearest_keyword('print', ['if', 'else', 'while'])[0])


class TestAnalyzer(unittest.TestCase):
    def test_valid_programs(self):
        for name, src, _ in VALID:
            with self.subTest(name):
                self.assertEqual(analyze(src).diags, [])

    def test_seeded_errors(self):
        for name, src, expected in INVALID:
            with self.subTest(name):
                got = {d.line for d in analyze(src).diags}
                self.assertEqual(got, expected)

    def test_multiple_errors_one_run(self):
        self.assertGreaterEqual(len(analyze(INVALID[-1][1]).diags), 6)

    def test_suggestions(self):
        d = analyze('whlie x < 3:\n    x += 1\n').diags[0]
        self.assertIn("'while'", d.suggestion)
        d = analyze('if x > 3\n    pass\n').diags[0]
        self.assertIn("':'", d.message)
        d = analyze('if x = 3:\n    pass\n').diags[0]
        self.assertIn("'=='", d.suggestion)

    def test_no_cascade_after_string_error(self):
        self.assertEqual(len(analyze('print("hello)\nx = 1\n').diags), 1)


class TestAutoFix(unittest.TestCase):
    def test_every_fixable_case_verifies(self):
        unfixable = {'else without if', 'except without try'}          # genuinely ambiguous -> manual review
        for name, src, _ in INVALID:
            with self.subTest(name):
                fx = autofix(src)
                self.assertEqual(fx.ok, name not in unfixable)

    def test_fixed_code_accepted_by_real_python(self):
        for name, src, _ in INVALID:
            fx = autofix(src)
            if fx.ok:
                with self.subTest(name):
                    self.assertIsNone(python_check(fx.fixed))

    def test_specific_fixes(self):
        self.assertEqual(autofix('if x > 3\n    pass\n').fixed, 'if x > 3:\n    pass\n')
        self.assertEqual(autofix('whlie x:\n    pass\n').fixed, 'while x:\n    pass\n')
        self.assertEqual(autofix('if x = 3:\n    pass\n').fixed, 'if x == 3:\n    pass\n')
        self.assertEqual(autofix('print("hi)\n').fixed, 'print("hi")\n')

    def test_placeholders_reported(self):
        fx = autofix('z = 3 +\n')
        self.assertEqual(fx.fixed, 'z = 3 + 0\n')
        self.assertTrue(fx.placeholders)

    def test_valid_program_untouched(self):
        src = VALID[0][1]
        self.assertEqual(autofix(src).fixed, src)

    def test_apply_edits_is_safe_on_bad_positions(self):
        from tokens import Edit
        self.assertEqual(apply_edits('abc\n', [Edit(99, 1, 0, 'x'), Edit(1, 50, 0, '!')]), 'abc!\n')


class TestPythonComparison(unittest.TestCase):
    def test_python_stops_at_first_error(self):
        src = INVALID[-1][1]
        self.assertIsNotNone(python_check(src))
        self.assertGreater(len(analyze(src).diags), 1)

    def test_valid_accepted(self):
        self.assertIsNone(python_check(VALID[0][1]))

    def test_compare_text(self):
        txt = compare_text(INVALID[-1][1], analyze(INVALID[-1][1]))
        self.assertIn('ONE run', txt)


class TestViews(unittest.TestCase):
    def test_views(self):
        res = analyze('if x\n    y = 1\n')
        self.assertIn('NEWLINE', tokens_text(res))
        self.assertIn('program', tree_text(res))
        self.assertIn('Verification', fix_text(autofix('if x\n    y = 1\n')))
        self.assertEqual(changed_lines('a\nb', 'a\nc'), {2})


if __name__ == '__main__':
    unittest.main()
