"""Module 5 - Intelligent repair ranking and suggestions.

At a syntax error the parser asks this module for candidate single-token repairs
(insert / delete / replace). Each candidate is scored by
  * edit cost   (insert = 1, delete = 1, replace = 2, keyword typo fix = 0.5)
  * progress    (how many original tokens a trial parse consumes after the
                 repair before it hits its next error, capped at WINDOW)
and the candidate that continues furthest, then costs least, is chosen.
"""
from dataclasses import dataclass
from tokens import Token, Edit, KEYWORDS, TrialFail, TrialDone

WINDOW = 8          # look-ahead window (original tokens) used to compare repairs
MIN_PROGRESS = 2    # a repair must let the parser consume at least this many tokens
OPERAND = ('NAME', 'NUMBER', 'STRING', 'True', 'False', 'None')
STRUCTURAL = ('NEWLINE', 'INDENT', 'DEDENT', 'EOF', 'ERRTOK')


def edit_distance(a, b):
    """Levenshtein distance extended with adjacent transpositions
    (optimal string alignment), so 'whlie' -> 'while' costs 1."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def nearest_keyword(word, candidates):
    """Closest keyword to `word` within a length-dependent distance, else (None, None)."""
    best, bd = None, None
    for kw in candidates:
        dist = edit_distance(word, kw)
        limit = 1 if len(kw) <= 4 else 2
        if word != kw and dist <= limit and (bd is None or dist < bd):
            best, bd = kw, dist
    return best, bd


def near_keywords(word, candidates):
    """All keywords within the length-dependent distance, closest first."""
    out = []
    for kw in candidates:
        dist = edit_distance(word, kw)
        if word != kw and dist <= (1 if len(kw) <= 4 else 2):
            out.append((dist, kw))
    return [kw for _, kw in sorted(out, key=lambda x: x[0])]


@dataclass
class Candidate:
    kind: str            # insert | insert-op | delete | replace
    token: object        # token to insert / replace with (None for delete)
    cost: float
    order: int = 0
    progress: int = 0
    typo: bool = False

    def label(self):
        v = self.token.value if self.token else ''
        v = {'\n': 'end of line'}.get(v, v)
        return '%s %s' % (self.kind, ("'%s'" % v) if v else '')


def _mk(ty, tok, synthetic=True):
    value = {'NAME': '<name>', 'NEWLINE': '\n'}.get(ty, ty)
    return Token(ty, value, tok.line, tok.col, synthetic)


def make_candidates(p, types, operand):
    tok, prev = p.tok, p.prev()
    structural = tok.type in STRUCTURAL
    operandish = tok.type in OPERAND
    prev_operand = prev is not None and prev.type in OPERAND + (')', ']')
    cands = []
    if operand:
        ph = Token('NAME', '<expr>', tok.line, tok.col, True)
        ins = Candidate('insert', ph, 1.0)
        dele = Candidate('delete', None, 1.5 if tok.type == 'NEWLINE' else 1.0)
        if tok.type in ('EOF', 'INDENT', 'DEDENT', 'ERRTOK'):
            dele = None
        if structural or tok.type in (')', ']', ',', ':', '='):
            cands = [ins, dele]
        else:
            cands = [dele, ins]
    else:
        for e in types:                         # misspelled keyword -> replace (cheap)
            if tok.type == 'NAME' and e in KEYWORDS:
                kw, _ = nearest_keyword(tok.value, [e])
                if kw:
                    cands.append(Candidate('replace', Token(e, e, tok.line, tok.col, True), 0.5, typo=True))
        for e in types:
            cost = 2.0 if (e == 'NEWLINE' and operandish) else 1.0
            cands.append(Candidate('insert', _mk(e, tok), cost))
        if prev_operand and operandish and set(types) & {'NEWLINE', ')', ']', ',', ':'}:
            cands.append(Candidate('insert-op', Token('ADDOP', '+', tok.line, tok.col, True), 1.0))
        if tok.type not in ('EOF', 'INDENT', 'DEDENT', 'ERRTOK'):
            cands.append(Candidate('delete', None, 1.5 if tok.type == 'NEWLINE' else 1.0))
        if not structural:
            for e in types:
                if e != 'NEWLINE':
                    cands.append(Candidate('replace', _mk(e, tok), 2.0))
    cands = [c for c in cands if c]
    for i, c in enumerate(cands):
        c.order = i
    return cands


def apply_edit(tokens, pos, c):
    if c.kind in ('insert', 'insert-op'):
        tokens.insert(pos, c.token)
    elif c.kind == 'delete':
        del tokens[pos]
    else:
        tokens[pos] = c.token


def rank(p, cands, window=WINDOW):
    """Score every candidate with a trial parse and return them best-first."""
    tokens, pos = p.tokens, p.pos
    base = sum(1 for t in tokens[:pos] if not t.synthetic)
    stop, cnt = tokens[-1], 0
    for t in tokens[pos:]:
        cnt += 0 if t.synthetic else 1
        if cnt >= window:
            stop = t
            break
    for c in cands:
        tl = tokens[:]
        apply_edit(tl, pos, c)
        trial = type(p)(tl, trial=True, shared=p.shared, stop=stop)
        bonus = 1 if c.kind in ('delete', 'replace') else 0
        try:
            trial.parse_program()
            c.progress = window
        except TrialDone:
            c.progress = window
        except TrialFail as f:
            got = sum(1 for t in tl[:f.idx] if not t.synthetic) - base + bonus
            c.progress = max(0, min(window, got))
        except RecursionError:
            c.progress = 0
    return sorted(cands, key=lambda c: (-c.progress, c.cost, c.order))


# ------------------------------------------------------------ messages
def display(t):
    return {'NEWLINE': 'end of line', 'NAME': 'a name', 'NUMBER': 'a number', 'STRING': 'a string',
            'COMPOP': 'a comparison operator', 'ADDOP': "'+' or '-'", 'MULOP': "'*', '/' or '%'",
            'AUGASSIGN': 'an augmented assignment'}.get(t, "'%s'" % t)


def expected_text(types, operand):
    return 'an expression' if operand else ' or '.join(display(t) for t in types)


def describe(c, p, types, operand):
    """-> (line, col, message, suggestion, strategy)"""
    tok, prev = p.tok, p.prev()
    after_prev = (prev is not None and prev.end_col > prev.col and
                  (tok.type in STRUCTURAL or tok.line != prev.line))
    line, col = (prev.line, prev.end_col) if after_prev else (tok.line, tok.col)
    exp = expected_text(types, operand)
    if c.kind == 'insert':
        v = c.token.value
        if operand:
            msg = 'Missing operand' + (" after %s" % prev.describe() if prev and prev.value else '')
            return line, col, msg, 'Add an expression (a value or variable) here', 'phrase-level (insert)'
        if c.token.type == 'NAME':
            return line, col, 'Missing name', 'Insert an identifier here', 'phrase-level (insert)'
        if c.token.type == 'NEWLINE':
            return (tok.line, tok.col, 'Two statements on one line',
                    'Put %s on a new line' % tok.describe(), 'phrase-level (insert)')
        where = (' at the end of line %d' % line) if tok.type in STRUCTURAL else ''
        sug = ("Add '%s' at the end of line %d" % (v, line)) if where else \
              ("Insert '%s' before %s" % (v, tok.describe()))
        return line, col, "Missing '%s'%s" % (v, where), sug, 'phrase-level (insert)'
    if c.kind == 'insert-op':
        return (line, col, 'Missing operator between %s and %s' % (prev.describe(), tok.describe()),
                "Insert an operator (for example '+', '-', '*') or a comma between them",
                'phrase-level (insert)')
    if c.kind == 'delete':
        sug = 'Remove %s' % tok.describe()
        if tok.type == 'NEWLINE':
            sug = 'Join this line with the next one'
        return tok.line, tok.col, 'Unexpected %s' % tok.describe(), sug, 'phrase-level (delete)'
    v = c.token.value
    if c.typo:
        return (tok.line, tok.col, "Misspelled keyword '%s'" % tok.value,
                "Did you mean '%s' instead of '%s'?" % (v, tok.value), 'phrase-level (replace)')
    return (tok.line, tok.col, 'Expected %s but found %s' % (exp, tok.describe()),
            "Replace %s with '%s'" % (tok.describe(), v), 'phrase-level (replace)')


# ----------------------------------------------------- automatic fixes
def fix_edit(c, p):
    """Source-text edit that realises candidate `c` at the parser's current token
    (None when the repair cannot be expressed as a change to the source)."""
    tok, prev = p.tok, p.prev()
    adj = (prev is not None and prev.value and prev.type not in STRUCTURAL and
           (prev.end_line == tok.line or tok.type in STRUCTURAL))
    if c.kind == 'insert':
        t = c.token
        if t.type == 'NEWLINE':
            return Edit(tok.line, tok.col, 0, '', indent=True)
        if t.value == '<expr>':                         # missing operand: placeholder
            if adj:
                text = '0' if prev.value in ('(', '[') else ' 0'
                return Edit(prev.end_line, prev.end_col, 0, text, placeholder=True)
            return Edit(tok.line, tok.col, 0, '0 ', placeholder=True)
        if t.type == 'NAME':                            # missing name: placeholder
            if adj:
                return Edit(prev.end_line, prev.end_col, 0, ' name', placeholder=True)
            return Edit(tok.line, tok.col, 0, 'name ', placeholder=True)
        text = t.value
        if adj:
            return Edit(prev.end_line, prev.end_col, 0, (' ' + text) if text.isalpha() else text)
        return Edit(tok.line, tok.col, 0, text + (' ' if text.isalpha() else ''))
    if c.kind == 'insert-op':                           # operator is a guess
        text = ' + ' if (prev is not None and prev.end_col == tok.col) else '+ '
        return Edit(tok.line, tok.col, 0, text, placeholder=True)
    if tok.synthetic or tok.type in STRUCTURAL:
        return None
    if c.kind == 'delete':
        return Edit(tok.line, tok.col, len(tok.value), '', eat_space=True)
    v = c.token.value
    return Edit(tok.line, tok.col, len(tok.value), 'name' if v == '<name>' else v,
                placeholder=(v == '<name>'))
