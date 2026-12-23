"""Module 6b - Evaluation: detected vs seeded errors, spurious errors, cascades avoided,
and (optionally) a comparison against CPython's compile(), which reports only the first error."""
import sys
from analyzer import analyze
from autofix import autofix
from pycompare import python_check
from testcases import VALID, INVALID


def run(compare=True):
    rows = []
    T = dict(seeded=0, found=0, missed=0, spurious=0, supp=0, py=0, fixed=0, n_inv=0)
    for name, src, expected in VALID + INVALID:
        res = analyze(src)
        lines = {d.line for d in res.diags}
        found = len(expected & lines)
        spurious = len(res.diags) - found
        py = python_check(src)
        py_found = 1 if (py and py['line'] in expected) else 0
        fixed = '-' if not expected else ('yes' if autofix(src).ok else 'no')
        rows.append((name, len(expected), found, len(expected) - found, spurious, res.suppressed,
                     py_found, fixed))
        T['seeded'] += len(expected); T['found'] += found; T['missed'] += len(expected) - found
        T['spurious'] += spurious; T['supp'] += res.suppressed; T['py'] += py_found
        if expected:
            T['n_inv'] += 1
            T['fixed'] += fixed == 'yes'
    return rows, T


def report_text(compare=True):
    rows, T = run(compare)
    hdr = '%-36s %6s %6s %6s %9s %10s' % ('test case', 'seeded', 'found', 'missed', 'spurious', 'suppressed')
    if compare:
        hdr += ' %8s' % 'Python'
    hdr += ' %9s' % 'auto-fix'
    out = [hdr]
    for r in rows:
        line = '%-36s %6d %6d %6d %9d %10d' % r[:6]
        if compare:
            line += ' %8d' % r[6]
        out.append(line + ' %9s' % r[7])
    out.append('-' * len(hdr))
    tot = '%-36s %6d %6d %6d %9d %10d' % ('TOTAL', T['seeded'], T['found'], T['missed'],
                                          T['spurious'], T['supp'])
    if compare:
        tot += ' %8d' % T['py']
    out.append(tot + ' %6d/%-2d' % (T['fixed'], T['n_inv']))
    out.append('')
    out.append('Detection accuracy (this system): %.1f%%   Spurious errors: %d   Cascades suppressed: %d' % (
        100.0 * T['found'] / max(1, T['seeded']), T['spurious'], T['supp']))
    if compare:
        out.append("CPython compile(): found %d of %d seeded errors (%.1f%%) - it stops at the first error."
                   % (T['py'], T['seeded'], 100.0 * T['py'] / max(1, T['seeded'])))
    out.append('Automatic fix verified (corrected program re-parses cleanly): %d of %d invalid programs.'
               % (T['fixed'], T['n_inv']))
    return '\n'.join(out)


if __name__ == '__main__':
    print(report_text(compare='--no-python' not in sys.argv))
