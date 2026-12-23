"""Comparison with CPython's own compiler: Python stops at the FIRST syntax error."""


def python_check(source):
    """Return None if CPython accepts the source, else dict(line, col, msg, kind)."""
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')          # keep the console clean
            compile(source, '<input>', 'exec')
        return None
    except SyntaxError as e:                     # IndentationError / TabError are subclasses
        return {'line': e.lineno or 0, 'col': e.offset or 0, 'msg': e.msg,
                'kind': type(e).__name__}
    except (ValueError, RecursionError, MemoryError) as e:
        return {'line': 0, 'col': 0, 'msg': str(e), 'kind': type(e).__name__}


def compare_text(source, result):
    """Readable side-by-side comparison for one program."""
    py = python_check(source)
    lines = source.replace('\r\n', '\n').split('\n')
    out = ["CPython %s compile()   vs   Intelligent Syntax Error Recovery System" % _pyver(),
           '=' * 72, '', 'Python reports:']
    if py is None:
        out.append('  no syntax error')
    else:
        out.append('  %s at line %d, column %d: %s' % (py['kind'], py['line'], py['col'], py['msg']))
        if 0 < py['line'] <= len(lines):
            out.append('  %4d | %s' % (py['line'], lines[py['line'] - 1]))
        out.append('  -> 1 error shown. Python stops here; later errors stay hidden.')
    n = len(result.diags)
    out += ['', 'This system reports:']
    if not n:
        out.append('  no syntax error')
    for d in result.diags:
        out.append('  line %-3d col %-3d %s' % (d.line, d.col, d.message))
        if d.suggestion:
            out.append('                 fix: %s' % d.suggestion)
    out += ['', 'Result:']
    if py is None and not n:
        out.append('  Both accept the program.')
    elif py is None:
        out.append('  Python accepts it, but this subset-checker flags %d issue(s) '
                   '(outside the supported subset?).' % n)
    else:
        out.append('  Python: 1 error per run, so fixing all %d problem(s) takes at least %d '
                   'edit-and-rerun cycles.' % (max(n, 1), max(n, 1)))
        out.append('  This system: %d error(s) found in ONE run, with a fix for each.' % n)
        if n:
            first = result.diags[0].line
            out.append('  Python\'s first error is on line %d; ours starts on line %d (%s).' % (
                py['line'], first, 'same line' if first == py['line'] else 'different line'))
    return '\n'.join(out)


def _pyver():
    import sys
    return '%d.%d' % sys.version_info[:2]
