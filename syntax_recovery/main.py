"""Command-line interface: python main.py FILE [--verbose] [--tree] [--tokens] [--fix] [--compare] [--tables] [--gui]"""
import argparse
import sys
from analyzer import analyze
from reporter import format_report


def main(argv=None):
    ap = argparse.ArgumentParser(description='Intelligent Syntax Error Recovery System')
    ap.add_argument('file', nargs='?', help="Python source file ('-' for stdin)")
    ap.add_argument('--verbose', '-v', action='store_true', help='show ranked repair candidates')
    ap.add_argument('--tree', action='store_true', help='print the parse tree')
    ap.add_argument('--tokens', action='store_true', help='print the token stream')
    ap.add_argument('--fix', action='store_true', help='show the automatically corrected program (diff)')
    ap.add_argument('-o', '--output', help='with --fix: write the corrected program to this file')
    ap.add_argument('--compare', action='store_true', help="compare with Python's own compile()")
    ap.add_argument('--tables', action='store_true', help='print FIRST/FOLLOW sets and exit')
    ap.add_argument('--gui', action='store_true', help='open the Tkinter interface')
    a = ap.parse_args(argv)
    if a.tables:
        from grammar import GRAMMAR
        print(GRAMMAR.table_text())
        print('\nLL(1) conflicts:', GRAMMAR.ll1_conflicts() or 'none')
        return 0
    if a.gui:
        import gui
        gui.run()
        return 0
    if not a.file:
        ap.error('a file is required (or use --gui / --tables)')
    src = sys.stdin.read() if a.file == '-' else open(a.file, encoding='utf-8').read()
    res = analyze(src)
    if a.tokens:
        for t in res.tokens:
            print('%3d:%-3d %-10s %r%s' % (t.line, t.col, t.type, t.value, '  (synthetic)' if t.synthetic else ''))
        print()
    print(format_report(res, a.file, a.verbose))
    if a.compare:
        from pycompare import compare_text
        print('\n' + compare_text(src, res))
    if a.fix:
        from autofix import autofix
        from views import fix_text
        fx = autofix(src)
        print('\nAutomatic fix:\n' + fix_text(fx))
        if fx.passes:
            print('\n' + fx.diff(a.file if a.file != '-' else 'input.py'))
        if a.output:
            open(a.output, 'w', encoding='utf-8').write(fx.fixed)
            print('Corrected program written to', a.output)
    if a.tree:
        print('\nParse tree%s:' % (' (after recovery)' if res.diags else ''))
        print(res.tree.pretty())
    return 1 if res.diags else 0


if __name__ == '__main__':
    sys.exit(main())
