"""Text views of an analysis result, shared by the CLI and the GUI tabs."""
import difflib
from reporter import format_diag
from autofix import autofix


def errors_text(res, verbose=True):
    if not res.diags:
        return 'No syntax errors found.'
    return '\n\n'.join(format_diag(d, i, verbose) for i, d in enumerate(res.diags, 1))


def tokens_text(res):
    rows = ['%-8s %-10s %s' % ('line:col', 'type', 'value')]
    for t in res.tokens:
        rows.append('%-8s %-10s %r%s' % ('%d:%d' % (t.line, t.col), t.type, t.value,
                                         '   (inserted by recovery)' if t.synthetic else ''))
    return '\n'.join(rows)


def tree_text(res):
    head = 'Parse tree' + (' (after error recovery)' if res.diags else '') + ':\n'
    return head + res.tree.pretty()


def fix_text(fx):
    """Summary of an autofix run (FixResult)."""
    if fx.first_pass_errors == 0:
        return 'Nothing to fix: no syntax errors.'
    out = ['%d error(s) found; %d fixing pass(es) applied.' % (fx.first_pass_errors, fx.passes)]
    if fx.ok:
        out.append('Verification: the corrected program parses with NO errors.')
    else:
        out.append('Verification: %d error(s) remain and need manual attention:' % len(fx.remaining))
        out += ['   line %d: %s' % (d.line, d.message) for d in fx.remaining]
    if fx.placeholders:
        out.append('Please review these guessed insertions:')
        out += ["   line %d: inserted '%s'" % (ln, t) for ln, t in fx.placeholders]
    return '\n'.join(out)


def changed_lines(old, new):
    """1-based line numbers in `new` that differ from `old` (for highlighting)."""
    a, b = old.split('\n'), new.split('\n')
    out = set()
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag != 'equal':
            out.update(range(j1 + 1, max(j2, j1 + 1) + 1))
    return out
