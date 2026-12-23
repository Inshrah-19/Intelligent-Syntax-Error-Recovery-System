"""Module 6a - Formatted error reports (line, column, source line, pointer, fix)."""
from collections import Counter

LABEL = {'lexical': 'Lexical error', 'indentation': 'Indentation error', 'syntax': 'Syntax error'}


def format_diag(d, n, verbose=False):
    pad = ''.join('\t' if ch == '\t' else ' ' for ch in d.source[:max(d.col - 1, 0)])
    out = ['%s #%d: %s' % (LABEL.get(d.kind, 'Error'), n, d.message),
           '   --> line %d, column %d' % (d.line, d.col),
           '  %4d | %s' % (d.line, d.source),
           '       | %s^' % pad]
    if d.found or d.expected:
        out.append('   found: %s   expected: %s' % (d.found or '-', d.expected or '-'))
    if d.suggestion:
        out.append('   fix suggestion: %s' % d.suggestion)
    if d.strategy:
        out.append('   recovery: %s%s' % (d.strategy, ' (edit cost %.1f)' % d.cost if d.cost else ''))
    if verbose and d.alternatives:
        out.append('   candidates ranked:')
        out += ['      %d. %s' % (i + 1, a) for i, a in enumerate(d.alternatives)]
    return '\n'.join(out)


def format_report(result, filename='<input>', verbose=False):
    out = []
    if not result.diags:
        out.append('%s: no syntax errors found.' % filename)
    else:
        out.append('%s: %d syntax error(s) found\n' % (filename, len(result.diags)))
        for i, d in enumerate(result.diags, 1):
            out.append(format_diag(d, i, verbose))
            out.append('')
        by = Counter(d.strategy.split(' (')[0] or 'n/a' for d in result.diags)
        out.append('Summary: ' + ', '.join('%d via %s' % (v, k) for k, v in sorted(by.items())))
    out.append('Cascading errors suppressed: %d' % result.suppressed)
    return '\n'.join(out)
