"""Automatic correction: apply the repairs chosen by the recovery engine to the
source text, then re-analyse the result to prove the fix (Module 5/6 extension)."""
import difflib
from dataclasses import dataclass, field
from analyzer import analyze


def apply_edits(source, edits):
    """Apply Edit objects (original coordinates) to `source` and return new text."""
    lines = source.replace('\r\n', '\n').split('\n')
    uniq, seen = [], set()
    for e in edits:
        key = (e.line, e.col, e.delete, e.insert, e.indent)
        if key not in seen:
            seen.add(key)
            uniq.append(e)
    by_line = {}
    for e in uniq:
        by_line.setdefault(e.line, []).append(e)
    for ln, es in by_line.items():
        if not 1 <= ln <= len(lines):
            continue
        s = lines[ln - 1]
        ws = s[:len(s) - len(s.lstrip(' \t'))]
        floor = None                                   # start of the edit applied last
        for e in sorted(es, key=lambda e: (e.col, e.seq), reverse=True):
            i = min(e.col - 1, len(s))
            end = min(i + e.delete, len(s))
            if e.delete and floor is not None and end > floor:
                continue                               # overlaps an edit already applied
            if e.delete and e.eat_space and end < len(s) and s[end] == ' ':
                end += 1
            ins = ('\n' + ws + e.insert) if e.indent else e.insert
            s = s[:i] + ins + s[end:]
            floor = i
        lines[ln - 1] = s
    return '\n'.join(lines)


@dataclass
class FixResult:
    original: str
    fixed: str
    passes: int
    remaining: list                                    # diagnostics left after fixing
    placeholders: list = field(default_factory=list)   # (line, text) guesses to review
    first_pass_errors: int = 0

    @property
    def ok(self):
        return not self.remaining

    def diff(self, name='program.py'):
        return ''.join(difflib.unified_diff(
            self.original.splitlines(True), self.fixed.splitlines(True),
            'original/' + name, 'fixed/' + name))


def autofix(source, max_passes=3):
    cur, passes, notes, first = source, 0, [], 0
    for _ in range(max_passes):
        res = analyze(cur)
        if passes == 0:
            first = len(res.diags)
        if not res.diags or not res.edits:
            break
        new = apply_edits(cur, res.edits)
        if new == cur:
            break
        notes += [(e.line, e.insert.strip()) for e in res.edits if e.placeholder]
        cur, passes = new, passes + 1
    final = analyze(cur)
    return FixResult(source, cur, passes, final.diags, notes, first)
