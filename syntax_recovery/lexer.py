"""Module 1 - Lexical analyzer and indentation handler.

Produces tokens with line/column information, INDENT/DEDENT tokens, and reports
lexical errors (invalid characters, unterminated strings, unbalanced brackets,
inconsistent indentation). Lexical errors are repaired locally so that the
parser can still run on the rest of the program.
"""
import re
from tokens import Token, Diagnostic, Edit, KEYWORDS

NUM_RE = re.compile(r'\d+\.\d+(?:[eE][+-]?\d+)?|\d+(?:[eE][+-]?\d+)?')
NAME_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
OPS3 = ('//=', '**=')
OPS2 = ('**', '//', '==', '!=', '<=', '>=', '+=', '-=', '*=', '/=', '%=')
SINGLE = set('+-*/%<>=()[]{},:.')
OPEN = {'(': ')', '[': ']', '{': '}'}
CLOSE = {')': '(', ']': '[', '}': '{'}
PREFIX_RE = re.compile(r'(?:rb|br|fr|rf|r|b|f|u)(?=["\'])', re.I)
# a line ending with one of these continues on the next line inside brackets
CONTINUE_TYPES = {',', '(', '[', '{', ':', 'is', 'ADDOP', 'MULOP', 'COMPOP', '=', 'AUGASSIGN',
                  '**', 'and', 'or', 'not', 'in'}


def op_type(op):
    if op in ('==', '!=', '<', '>', '<=', '>='):
        return 'COMPOP'
    if op in ('+', '-'):
        return 'ADDOP'
    if op in ('*', '/', '//', '%'):
        return 'MULOP'
    if op in ('+=', '-=', '*=', '/=', '%=', '//='):
        return 'AUGASSIGN'
    return op


class Lexer:
    def __init__(self, source):
        self.lines = source.replace('\r\n', '\n').replace('\r', '\n').split('\n')
        self.tokens, self.diags = [], []
        self.indents = [0]
        self.brackets = []          # stack of (char, line, col)
        self.snaps = {}
        self.suppressed = 0         # cascading errors avoided
        self.str_error = False
        self.last_unmatched = None
        self.tri = None             # open triple-quoted string: (quote, line, col, [text parts])
        self.hidden = []            # edits belonging to suppressed (cascade) errors
        self.str_fix_col = None

    # ------------------------------------------------------------ helpers
    def diag(self, kind, line, col, msg, sug, strategy='lexical recovery', found='', expected='',
             edits=None):
        self.diags.append(Diagnostic(kind, line, col, msg, sug, strategy, found, expected, 1.0,
                                     edits=edits or []))

    def emit(self, ty, val, line, col, synthetic=False):
        t = Token(ty, val, line, col, synthetic)
        self.tokens.append(t)
        return t

    # --------------------------------------------------------------- main
    def tokenize(self):
        i, n = 0, len(self.lines)
        while i < n:
            line, ln = self.lines[i], i + 1
            resume = 0
            if self.tri:                                  # inside a triple-quoted string
                q, sl, sc, parts = self.tri
                k = line.find(q * 3)
                if k < 0:
                    parts.append(line)
                    i += 1
                    continue
                parts.append(line[:k + 3])
                tok = self.emit('STRING', '\n'.join(parts), sl, sc)
                tok.eline, tok.ecol = ln, k + 4
                self.tri, resume = None, k + 3
            else:
                stripped = line.strip()
                if not self.brackets:
                    if stripped == '' or stripped.startswith('#'):
                        i += 1
                        continue
                    self.handle_indent(line, ln)
            start = len(self.tokens)
            self.str_error = False
            self.scan_line(line, ln, resume)
            if self.tri:                                  # string continues on the next line
                i += 1
                continue
            if not self.wants_continuation(i, start):
                self.close_unclosed(ln)
                if self.tokens and self.tokens[-1].type not in ('NEWLINE', 'INDENT', 'DEDENT'):
                    last = self.tokens[-1]
                    self.emit('NEWLINE', '\n', ln, last.end_col)
            i += 1
        if self.tri:                                      # unterminated triple-quoted string
            q, sl, sc, parts = self.tri
            last = max(k for k, s in enumerate(self.lines) if s.strip() or k == sl - 1) + 1
            self.diag('lexical', sl, sc, 'Unterminated triple-quoted string',
                      'Add %s at the end of the string' % (q * 3),
                      strategy='lexical recovery (insert quote)', found='end of file', expected=q * 3,
                      edits=[Edit(last, 10 ** 6, 0, q * 3)])
            tok = self.emit('STRING', '\n'.join(parts) + q * 3, sl, sc)
            tok.eline, tok.ecol = last, len(self.lines[last - 1]) + 1
            self.tri = None
            self.tokens.append(Token('NEWLINE', '\n', last, tok.ecol, True))
        if self.brackets:
            self.close_unclosed(n)
        if self.tokens and self.tokens[-1].type != 'NEWLINE':
            last = self.tokens[-1]
            self.emit('NEWLINE', '\n', last.line, last.end_col, True)
        while len(self.indents) > 1:
            self.indents.pop()
            self.emit('DEDENT', '', n, 1)
        self.emit('EOF', '', n, 1)
        return self.tokens

    # -------------------------------------------------------- indentation
    def handle_indent(self, line, ln):
        ws = line[:len(line) - len(line.lstrip(' \t\f'))]
        w = 0
        for ch in ws:
            w = (w // 8 + 1) * 8 if ch == '\t' else w + 1
        if ' ' in ws and '\t' in ws:
            self.diag('indentation', ln, 1, 'Inconsistent use of tabs and spaces in indentation',
                      'Use only spaces (4 per level) for indentation',
                      edits=[Edit(ln, 1, len(ws), ' ' * w)])
        if self.snaps.get(w) in self.indents:
            self.hidden.append(Edit(ln, 1, len(ws), ' ' * self.snaps[w]))
            w = self.snaps[w]
        col = len(ws) + 1
        if w > self.indents[-1]:
            self.indents.append(w)
            self.emit('INDENT', '', ln, col)
        elif w < self.indents[-1]:
            while self.indents[-1] > w:
                self.indents.pop()
                self.emit('DEDENT', '', ln, col)
            if self.indents[-1] != w:
                self.diag('indentation', ln, col,
                          'Unindent does not match any outer indentation level',
                          'Align this line with an enclosing block (%s spaces)' %
                          ' or '.join(str(x) for x in self.indents),
                          found='%d spaces' % w,
                          edits=[Edit(ln, 1, len(ws), ' ' * self.indents[-1])])
                self.snaps[w] = self.indents[-1]

    # ------------------------------------------------------------ scanning
    def scan_line(self, line, ln, start=0):
        j, n = start, len(line)
        while j < n:
            c, col = line[j], j + 1
            if c in ' \t\f':
                j += 1
            elif c == '#':
                break
            elif c.isascii() and c.isalpha() and PREFIX_RE.match(line, j):
                pre = PREFIX_RE.match(line, j).group()      # r'..'  f'..'  b'..'  rb'..'
                j = self.scan_string(line, ln, j + len(pre), pre)
            elif c.isascii() and (c.isalpha() or c == '_'):
                w = NAME_RE.match(line, j).group()
                self.emit(w if w in KEYWORDS else 'NAME', w, ln, col)
                j += len(w)
            elif c.isdigit():
                w = NUM_RE.match(line, j).group()
                self.emit('NUMBER', w, ln, col)
                j += len(w)
            elif c in '"\'':
                j = self.scan_string(line, ln, j)
            elif line.startswith(OPS3, j):
                self.emit('AUGASSIGN', line[j:j + 3], ln, col)
                j += 3
            elif line.startswith(OPS2, j):
                op = line[j:j + 2]
                self.emit(op_type(op), op, ln, col)
                j += 2
            elif c in '([{':
                self.brackets.append((c, ln, col))
                self.emit(c, c, ln, col)
                j += 1
            elif c in ')]}':
                self.scan_closer(c, ln, col)
                j += 1
            elif c in SINGLE:
                self.emit(op_type(c), c, ln, col)
                j += 1
            else:
                self.diag('lexical', ln, col, "Invalid character %r" % c,
                          "Remove %r (not part of the supported Python subset)" % c,
                          strategy='lexical recovery (delete)', found=repr(c),
                          edits=[Edit(ln, col, 1, '', eat_space=True)])
                j += 1

    def scan_string(self, line, ln, j, pre=''):
        q, n, col = line[j], len(line), j - len(pre) + 1
        if line.startswith(q * 3, j):                     # triple-quoted
            k = line.find(q * 3, j + 3)
            if k >= 0:
                tok = self.emit('STRING', line[j - len(pre):k + 3], ln, col)
                return k + 3
            self.tri = (q, ln, col, [line[j - len(pre):]])
            return n
        k = j + 1
        while k < n and line[k] != q:
            k += 2 if line[k] == '\\' else 1
        if k >= n:
            self.diag('lexical', ln, col, 'Unterminated string literal',
                      'Add a closing %s at the end of the string' % q,
                      strategy='lexical recovery (insert quote)', found='end of line', expected=q)
            rest = line[j:].rstrip()
            # trailing closers that match brackets opened before the string were most
            # likely meant to stay OUTSIDE the string:  print("hi)  ->  print("hi")
            m = len(rest) - len(rest.rstrip(')]}'))
            tail = rest[len(rest) - m:] if m else ''
            if m and (m > len(self.brackets) or
                      any(OPEN[b[0]] != c2 for b, c2 in zip(reversed(self.brackets), tail))):
                m = 0
            body = rest[:len(rest) - m]
            self.str_fix_col = j + len(body) + 1
            self.diags[-1].edits = [Edit(ln, self.str_fix_col, 0, q)]
            self.emit('STRING', pre + body + q, ln, col)
            if m:                              # closers are real tokens again: no cascade
                return j + len(body)
            self.str_error = True
            return n
        self.emit('STRING', line[j - len(pre):k + 1], ln, col)
        return k + 1

    def scan_closer(self, c, ln, col):
        if not self.brackets:
            edit = Edit(ln, col, 1, '', eat_space=True)
            if self.last_unmatched == ln:          # same mistake repeated on this line
                self.suppressed += 1
                self.hidden.append(edit)
                return
            self.last_unmatched = ln
            self.diag('lexical', ln, col, "Unmatched '%s' (no opening bracket)" % c,
                      "Remove the extra '%s' or add the missing '%s' earlier" % (c, CLOSE[c]),
                      strategy='lexical recovery (delete)', found="'%s'" % c, edits=[edit])
            return
        o, ol, oc = self.brackets.pop()
        if OPEN[o] != c:
            self.diag('lexical', ln, col,
                      "Mismatched bracket: '%s' opened at line %d closed by '%s'" % (o, ol, c),
                      "Replace '%s' with '%s'" % (c, OPEN[o]),
                      strategy='lexical recovery (replace)', found="'%s'" % c, expected="'%s'" % OPEN[o],
                      edits=[Edit(ln, col, 1, OPEN[o])])
            self.emit(OPEN[o], OPEN[o], ln, col, True)
        else:
            self.emit(c, c, ln, col)

    # ---------------------------------------------- implicit line joining
    def wants_continuation(self, i, start):
        if not self.brackets:
            return False
        if len(self.tokens) == start:          # blank/comment line inside brackets
            return True
        if self.tokens[-1].type in CONTINUE_TYPES:
            return True
        for k in range(i + 1, len(self.lines)):
            s = self.lines[k].strip()
            if s == '' or s.startswith('#'):
                continue
            return s[0] in ')]}'
        return False

    def close_unclosed(self, ln):
        if not self.brackets:
            return
        last0 = self.tokens[-1]
        fix_col = self.str_fix_col if self.str_error else last0.end_col
        while self.brackets:
            ch, ol, oc = self.brackets.pop()
            closer = OPEN[ch]
            last = self.tokens[-1]
            self.emit(closer, closer, last.line, last.end_col, True)
            edit = Edit(last0.line, fix_col, 0, closer)
            if self.str_error:       # cascade of the unterminated string: stay quiet
                self.suppressed += 1
                self.hidden.append(edit)
                continue
            self.diag('lexical', last.line, last.end_col,
                      "Unclosed '%s' opened at line %d, column %d" % (ch, ol, oc),
                      "Add '%s' at the end of line %d" % (closer, last.line),
                      strategy='phrase-level (insert)', found='end of line', expected="'%s'" % closer,
                      edits=[edit])
