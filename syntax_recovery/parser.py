"""Modules 2b and 4 - Recursive-descent (LL(1)) parser and error recovery engine.

Recovery techniques used
  * Panic mode      : skip tokens until a synchronizing token (NEWLINE, DEDENT,
                      EOF or a statement keyword - derived from FIRST/FOLLOW sets).
  * Phrase level    : insert / delete / replace one token; the best repair is
                      chosen by repair.rank() using trial parses.
  * Error productions: '=' used for '==' in a condition, misspelled keywords,
                      stray else/elif, missing or unexpected indentation.

Trial parses: to score a candidate repair, a fresh Parser re-parses the (edited)
token list in `trial` mode, where the first unrecoverable error aborts the run.
Previous panic-mode recoveries are replayed deterministically through
`shared['panic_sites']`, because panic mode leaves an ERRTOK marker in the list.
"""
from tokens import Token, Diagnostic, Edit, KEYWORDS, PanicRecover, TrialFail, TrialDone, Reparse
from grammar import GRAMMAR
import repair

G = GRAMMAR
FIRST_EXPR = G.first['expr'] - {'eps'}
ATOM_START = G.first['atom'] - {'eps'}
# synchronizing tokens derived from the grammar: FOLLOW(statements) + statement keywords
STMT_KEYWORDS = (G.first['statement'] & set(KEYWORDS)) - FIRST_EXPR
SYNC = {'NEWLINE'} | G.follow['statements'] | STMT_KEYWORDS
COMPOUND_KW = ('if', 'elif', 'else', 'while', 'for', 'def', 'try', 'except', 'finally', 'class', 'with')
SIMPLE_KW = ('return', 'pass', 'break', 'continue', 'import', 'from', 'raise', 'assert', 'del')
ALL_KW = COMPOUND_KW + SIMPLE_KW
CLAUSE_KW = ('elif', 'else', 'except', 'finally')      # clauses that must follow if / try
PANIC_COST = 5.0


class Node:
    def __init__(self, label, children=None, token=None):
        self.label, self.children, self.token = label, children or [], token

    def pretty(self, indent=0):
        out = ['  ' * indent + self.label]
        for c in self.children:
            out.append(c.pretty(indent + 1))
        return '\n'.join(out)


class Parser:
    def __init__(self, tokens, trial=False, shared=None, stop=None):
        self.tokens, self.pos, self.trial, self.stop = tokens, 0, trial, stop
        self.shared = shared if shared is not None else \
            {'panic_sites': {}, 'quiet': set(), 'reported': set()}
        self.diags, self.suppressed = [], 0
        self.in_cond = False
        self.hits = {}
        self.src_lines = []          # original source lines (for indentation fixes)

    # ---------------------------------------------------------- basics
    @property
    def tok(self):
        return self.tokens[self.pos]

    def prev(self):
        return self.tokens[self.pos - 1] if self.pos > 0 else None

    def peek(self, k=1):
        return self.tokens[min(self.pos + k, len(self.tokens) - 1)]

    def advance(self):
        t = self.tokens[self.pos]
        if self.stop is not None and t is self.stop:
            raise TrialDone()
        if t.type != 'EOF':
            self.pos += 1
        return t

    def report(self, site, kind, line, col, msg, sug='', strategy='', found='', expected='',
               cost=0.0, alts=None, edits=None):
        if self.trial:
            return None
        key = (id(site), msg)
        if key in self.shared['reported']:
            return None
        self.shared['reported'].add(key)
        d = Diagnostic(kind, line, col, msg, sug, strategy, found, expected, cost, alts or [],
                       edits=[e for e in (edits or []) if e])
        self.diags.append(d)
        return d

    # ------------------------------------------------- error handling
    def handle_error(self, types, ctx, operand=False):
        """Called when the current token is not acceptable. Repairs the token
        list so the caller can retry, or raises PanicRecover."""
        t = self.tok
        if id(t) in self.shared['panic_sites']:
            raise PanicRecover()
        if self.trial:
            raise TrialFail(self.pos)
        self.hits[id(t)] = self.hits.get(id(t), 0) + 1
        ranked = repair.rank(self, repair.make_candidates(self, types, operand))
        best = ranked[0] if ranked else None
        if best is None or best.progress < repair.MIN_PROGRESS or self.hits[id(t)] > 4:
            self.panic('Expected %s but found %s' % (repair.expected_text(types, operand), t.describe()),
                       'Skipping to the next statement to resume parsing',
                       expected=repair.expected_text(types, operand))
        line, col, msg, sug, strat = repair.describe(best, self, types, operand)
        alts = ['%s  (cost %.1f, parses %d tokens further)' % (c.label(), c.cost, c.progress) for c in ranked]
        self.report(t, 'syntax', line, col, msg, sug, strat, t.describe(),
                    repair.expected_text(types, operand), best.cost, alts,
                    edits=[repair.fix_edit(best, self)])
        repair.apply_edit(self.tokens, self.pos, best)
        if best.kind == 'insert-op':      # the operator belongs *inside* the expression
            raise Reparse()               # -> parse the statement again with the new token

    def panic(self, msg, sug, expected='', kind='syntax', fix=True):
        """Panic-mode recovery: discard tokens up to a synchronizing token."""
        t = self.tok
        i = self.pos
        while self.tokens[i].type not in SYNC:
            i += 1
        skipped = self.tokens[self.pos:i]
        edit = None             # auto-fix: delete the skipped text (same-line regions only)
        if fix and skipped and all(not s.synthetic and s.line == t.line for s in skipped):
            edit = Edit(t.line, t.col, skipped[-1].end_col - t.col, '', eat_space=True)
        self.report(t, kind, t.line, t.col, msg, sug, 'panic-mode', t.describe(), expected,
                    PANIC_COST, edits=[edit])
        err = Token('ERRTOK', '<skipped>', t.line, t.col, True)
        self.tokens[self.pos:i] = [err]
        self.shared['panic_sites'][id(err)] = True
        nxt = self.pos + 1
        if self.tokens[nxt].type == 'NEWLINE' and self.tokens[nxt + 1].type == 'INDENT':
            self.shared['quiet'].add(id(self.tokens[nxt + 1]))   # body of a broken header
        raise PanicRecover()

    def expect(self, types, ctx):
        types = (types,) if isinstance(types, str) else types
        while True:
            if self.tok.type in types:
                return self.advance()
            self.handle_error(types, ctx)

    def list_sep(self, close, ctx):
        """After a list/argument/parameter item: consume ',' (True) or see close (False)."""
        while True:
            if self.tok.type == ',':
                self.advance()
                return True
            if self.tok.type == close:
                return False
            self.handle_error((',', close), ctx)

    # --------------------------------------------- keyword typo detection
    def fix_keyword(self, allowed=None):
        """Error production: a NAME at the start of a statement that is one edit
        away from a keyword, in a position where that keyword makes sense."""
        t = self.tok
        if t.type != 'NAME':
            return
        nxt, j = self.peek(1), self.pos
        while self.tokens[j].type not in ('NEWLINE', 'EOF'):
            j += 1
        colon = self.tokens[j - 1].type == ':'
        ex = nxt.type in FIRST_EXPR and nxt.type not in ('(', '[')

        def fits(kw):                    # does the rest of the line look like this keyword's statement?
            if kw in ('else', 'try', 'finally'):
                return colon and nxt.type == ':'
            if kw in ('if', 'elif', 'while', 'with'):
                return colon and nxt.type in FIRST_EXPR
            if kw == 'except':
                return colon and (nxt.type == ':' or nxt.type in FIRST_EXPR)
            if kw in ('for', 'def', 'class'):
                return colon and nxt.type == 'NAME'
            if kw in ('return', 'raise'):
                return not colon and (nxt.type == 'NEWLINE' or ex)
            if kw in ('import', 'from', 'del'):
                return not colon and nxt.type == 'NAME'
            if kw == 'assert':
                return not colon and ex
            return not colon and nxt.type == 'NEWLINE'          # pass / break / continue

        kw = next((k for k in repair.near_keywords(t.value, allowed or ALL_KW) if fits(k)), None)
        if not kw:
            return
        self.report(t, 'syntax', t.line, t.col, "Misspelled keyword '%s'" % t.value,
                    "Did you mean '%s' instead of '%s'?" % (kw, t.value),
                    'error production (keyword typo)', "'%s'" % t.value, "'%s'" % kw, 0.5,
                    edits=[Edit(t.line, t.col, len(t.value), kw)])
        self.tokens[self.pos] = Token(kw, kw, t.line, t.col, False)

    # ------------------------------------------------------ statements
    def parse_program(self):
        return Node('program', self.parse_statements(('EOF',)))

    def parse_statements(self, terms):
        out = []
        while self.tok.type not in terms:
            start, size = self.pos, len(self.tokens)
            try:
                n = self.parse_statement()
                if n:
                    out.append(n)
            except PanicRecover:
                pass
            except Reparse:
                self.pos, self.in_cond = start, False
                continue
            if self.pos == start and len(self.tokens) == size:   # guarantee progress
                t = self.tok
                if t.type == 'EOF':
                    break
                if t.type != 'DEDENT':
                    self.report(t, 'syntax', t.line, t.col, 'Unexpected %s' % t.describe(),
                                'Remove %s' % t.describe(), 'panic-mode', t.describe())
                del self.tokens[self.pos]
        return out

    def parse_statement(self):
        t = self.tok
        if t.type == 'ERRTOK':                    # region skipped by panic mode
            self.advance()
            if self.tok.type == 'NEWLINE':
                self.advance()
            return None
        if t.type == 'NEWLINE':
            self.advance()
            return None
        if t.type == 'INDENT':
            return self.parse_stray_indent()
        if t.type == 'NAME':
            self.fix_keyword()
        ty = self.tok.type
        if ty == 'if':
            return self.parse_if()
        if ty == 'while':
            return self.parse_while()
        if ty == 'for':
            return self.parse_for()
        if ty == 'def':
            return self.parse_def()
        if ty == 'try':
            return self.parse_try()
        if ty == 'class':
            return self.parse_class()
        if ty == 'with':
            return self.parse_with()
        if ty in CLAUSE_KW:
            owner = 'try' if ty in ('except', 'finally') else 'if'
            self.panic("'%s' without a matching '%s'" % (ty, owner),
                       "Remove this clause, or put it right after the '%s' block at the same indentation" % owner,
                       "a '%s' statement" % owner, fix=False)
        node = self.parse_simple_stmt()
        self.expect('NEWLINE', 'end of statement')
        return node

    def parse_stray_indent(self):
        t = self.tok
        quiet = id(t) in self.shared['quiet']
        if quiet:
            if not self.trial and (id(t), 'q') not in self.shared['reported']:
                self.shared['reported'].add((id(t), 'q'))
                self.suppressed += 1                     # cascade avoided
            d = None
        else:
            d = self.report(t, 'indentation', t.line, t.col, 'Unexpected indent',
                            'Remove the extra indentation (it does not follow a statement ending in ":")',
                            'error production (indentation)', 'indent', 'same indentation as previous line')
        self.advance()
        body = self.parse_statements(('DEDENT', 'EOF'))
        end = self.tok
        if end.type == 'DEDENT':
            self.advance()
        if d is not None:
            d.edits = self.dedent_edits(t.line, end.line if end.type == 'DEDENT' else end.line + 1)
        return Node('block(unexpected indent)', body)

    def dedent_edits(self, first, stop):
        """Edits that move lines first..stop-1 back to the previous code line's indentation."""
        src = self.src_lines
        if not src:
            return []
        lead = lambda s: s[:len(s) - len(s.lstrip(' \t'))]
        inner, k = lead(src[first - 1]), first - 2
        while k >= 0 and (not src[k].strip() or src[k].strip().startswith('#')):
            k -= 1
        outer = lead(src[k]) if k >= 0 else ''
        out = []
        for ln in range(first, min(stop, len(src) + 1)):
            s = src[ln - 1]
            if s.strip() and len(lead(s)) >= len(inner):
                new = outer + lead(s)[len(inner):]
                if new != lead(s):
                    out.append(Edit(ln, 1, len(lead(s)), new))
        return out

    def parse_block(self, kw):
        if self.tok.type != 'NEWLINE':               # one-line body:  if x: return 1
            node = self.parse_simple_stmt()
            self.expect('NEWLINE', 'end of statement')
            return Node('block', [node])
        self.advance()
        if self.tok.type == 'INDENT':
            self.advance()
            body = self.parse_statements(('DEDENT', 'EOF'))
            if self.tok.type == 'DEDENT':
                self.advance()
            return Node('block', body)
        t = self.tok                                  # missing indentation
        nl = self.prev()                              # the NEWLINE ending the header
        d = self.report(t, 'indentation', t.line, t.col, "Expected an indented block after '%s'" % kw,
                        'Indent the statement(s) that belong to this %s' % kw,
                        'error production (indentation)', t.describe(), 'indent')
        body = []
        if t.type not in ('DEDENT', 'EOF', 'INDENT', 'ERRTOK') + CLAUSE_KW:
            n = self.parse_statement()
            if n:
                body.append(n)
            if d is not None and self.src_lines:
                last = self.tokens[self.pos - 1].line   # last line the body occupies
                d.edits = [Edit(ln, 1, 0, '    ') for ln in range(t.line, last + 1)
                           if ln <= len(self.src_lines) and self.src_lines[ln - 1].strip()]
        elif d is not None:                           # empty body: add a 'pass' line
            d.edits = [Edit(nl.line, 10 ** 6, 0, '    pass', indent=True)]
        return Node('block(missing indent)', body)

    def parse_simple_stmt(self):
        ty = self.tok.type
        if ty in ('pass', 'break', 'continue'):
            return Node(self.advance().value)
        if ty in ('return', 'raise'):
            self.advance()
            if self.tok.type not in FIRST_EXPR:
                return Node(ty)
            return Node(ty, [self.parse_expr_list() if ty == 'return' else self.parse_expr()])
        if ty == 'import':
            self.advance()
            kids = [self.parse_dotted_as()]
            while self.tok.type == ',':
                self.advance()
                kids.append(self.parse_dotted_as())
            return Node('import', kids)
        if ty == 'from':
            self.advance()
            kids = [self.parse_dotted()]
            self.expect('import', "'from' import")
            if self.tok.type == 'MULOP' and self.tok.value == '*':
                kids.append(Node(self.advance().value))
            else:
                while True:
                    kids.append(self.parse_name_as('imported name'))
                    if self.tok.type != ',':
                        break
                    self.advance()
            return Node('from-import', kids)
        if ty == 'assert':
            self.advance()
            kids = [self.parse_expr()]
            if self.tok.type == ',':
                self.advance()
                kids.append(self.parse_expr())
            return Node('assert', kids)
        if ty == 'del':
            self.advance()
            return Node('del', [self.parse_expr()])
        left = self.parse_expr_list()
        kids = [left]
        while self.tok.type == '=':
            self.advance()
            kids.append(self.parse_expr_list())
        if self.tok.type == 'AUGASSIGN':
            kids.append(Node(self.advance().value))
            kids.append(self.parse_expr_list())
        return Node('assign' if len(kids) > 1 else 'expr_stmt', kids)

    def parse_expr_list(self):
        """expr {, expr} [,]  -> a tuple when there is a comma (x, y = 1, 2)."""
        first = self.parse_expr()
        if self.tok.type != ',':
            return first
        items = [first]
        while self.tok.type == ',':
            self.advance()
            if self.tok.type not in FIRST_EXPR:         # trailing comma
                break
            items.append(self.parse_expr())
        return Node('tuple', items)

    def parse_dotted(self):
        parts = [self.expect('NAME', 'module name').value]
        while self.tok.type == '.':
            self.advance()
            parts.append(self.expect('NAME', 'module name').value)
        return Node('.'.join(parts))

    def parse_name_as(self, ctx):
        name = self.expect('NAME', ctx).value
        if self.tok.type == 'as':
            self.advance()
            return Node('%s as %s' % (name, self.expect('NAME', 'alias').value))
        return Node(name)

    def parse_dotted_as(self):
        n = self.parse_dotted()
        if self.tok.type == 'as':
            self.advance()
            n.label += ' as ' + self.expect('NAME', 'alias').value
        return n

    def parse_condition(self):
        saved, self.in_cond = self.in_cond, True
        try:
            return self.parse_expr()
        finally:
            self.in_cond = saved

    def parse_if(self):
        self.advance()
        node = Node('if', [self.parse_condition()])
        self.expect(':', "'if' header")
        node.children.append(self.parse_block('if'))
        while True:
            if self.tok.type == 'NAME':
                self.fix_keyword(('elif', 'else'))
            if self.tok.type == 'elif':
                self.advance()
                cond = self.parse_condition()
                self.expect(':', "'elif' header")
                node.children.append(Node('elif', [cond, self.parse_block('elif')]))
            elif self.tok.type == 'else':
                self.advance()
                self.expect(':', "'else' header")
                node.children.append(Node('else', [self.parse_block('else')]))
                break
            else:
                break
        return node

    def parse_try(self):
        t = self.advance()
        self.expect(':', "'try' header")
        node = Node('try', [self.parse_block('try')])
        handlers = 0
        while True:
            if self.tok.type == 'NAME':
                self.fix_keyword(('except', 'else', 'finally'))
            if self.tok.type != 'except':
                break
            self.advance()
            head = []
            if self.tok.type != ':':
                head.append(self.parse_expr())
                if self.tok.type == 'as':
                    self.advance()
                    head.append(Node('as ' + self.expect('NAME', 'exception name').value))
            self.expect(':', "'except' header")
            node.children.append(Node('except', head + [self.parse_block('except')]))
            handlers += 1
        if handlers and self.tok.type == 'else':
            self.advance()
            self.expect(':', "'else' header")
            node.children.append(Node('else', [self.parse_block('else')]))
        has_finally = False
        if self.tok.type == 'finally':
            self.advance()
            self.expect(':', "'finally' header")
            node.children.append(Node('finally', [self.parse_block('finally')]))
            has_finally = True
        if not handlers and not has_finally:                 # error production
            j = self.pos - 1
            while j > 0 and self.tokens[j].type in ('DEDENT', 'INDENT'):
                j -= 1
            nl, ws = self.tokens[j], ''
            if self.src_lines and t.line <= len(self.src_lines):
                s = self.src_lines[t.line - 1]
                ws = s[:len(s) - len(s.lstrip(' \t'))]
            self.report(self.tok, 'syntax', t.line, t.col, "'try' block has no 'except' or 'finally' clause",
                        "Add 'except Exception:' (or 'finally:') after the try block",
                        'error production (missing handler)', 'end of try block', "'except' or 'finally'", 1.0,
                        edits=[Edit(nl.line, 10 ** 6, 0, '\n%sexcept Exception:\n%s    pass' % (ws, ws))])
        return node

    def parse_class(self):
        self.advance()
        name = self.expect('NAME', 'class name')
        bases = []
        if self.tok.type == '(':
            self.advance()
            bases = self.parse_call_args(')')
            self.expect(')', 'base classes')
        self.expect(':', "'class' header")
        return Node('class ' + name.value, bases + [self.parse_block('class')])

    def parse_with(self):
        self.advance()
        kids = [self.parse_expr()]
        if self.tok.type == 'as':
            self.advance()
            kids.append(Node('as ' + self.expect('NAME', 'name').value))
        self.expect(':', "'with' header")
        return Node('with', kids + [self.parse_block('with')])

    def parse_while(self):
        self.advance()
        cond = self.parse_condition()
        self.expect(':', "'while' header")
        return Node('while', [cond, self.parse_block('while')])

    def parse_for(self):
        self.advance()
        names = [self.expect('NAME', 'loop variable').value]
        while self.tok.type == ',':
            self.advance()
            names.append(self.expect('NAME', 'loop variable').value)
        self.expect('in', "'for' header")
        it = self.parse_expr_list()
        self.expect(':', "'for' header")
        return Node('for', [Node(', '.join(names)), it, self.parse_block('for')])

    def parse_def(self):
        self.advance()
        name = self.expect('NAME', 'function name')
        self.expect('(', 'parameter list')
        params = []
        if self.tok.type != ')':
            while True:
                pn = Node(self.expect('NAME', 'parameter').value)
                if self.tok.type == '=':                 # default value
                    self.advance()
                    pn = Node('default', [pn, self.parse_expr()])
                params.append(pn)
                if not self.list_sep(')', 'parameter list'):
                    break
        self.expect(')', 'parameter list')
        self.expect(':', "'def' header")
        return Node('def ' + name.value, [Node('params', params), self.parse_block('def')])

    # ----------------------------------------------------- expressions
    def parse_expr(self):
        left = self.parse_and()
        while self.tok.type == 'or':
            self.advance()
            left = Node('or', [left, self.parse_and()])
        return left

    def parse_and(self):
        left = self.parse_not()
        while self.tok.type == 'and':
            self.advance()
            left = Node('and', [left, self.parse_not()])
        return left

    def parse_not(self):
        if self.tok.type == 'not':
            self.advance()
            return Node('not', [self.parse_not()])
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_arith()
        while True:
            t = self.tok
            if t.type == 'COMPOP':
                op = self.advance()
            elif t.type == 'in':
                op = self.advance()
            elif t.type == 'is':
                op = self.advance()
                if self.tok.type == 'not':
                    self.advance()
                    op = Token('is', 'is not', t.line, t.col)
            elif t.type == 'not' and self.peek(1).type == 'in':
                self.advance()
                self.advance()
                op = Token('in', 'not in', t.line, t.col)
            elif t.type == '=' and self.in_cond:     # error production: '=' for '=='
                self.report(t, 'syntax', t.line, t.col, "Assignment '=' used inside a condition",
                            "Use '==' to compare values (did you mean '=='?)",
                            'error production (= vs ==)', "'='", "'=='", 0.5,
                            edits=[Edit(t.line, t.col, 1, '==')])
                self.tokens[self.pos] = Token('COMPOP', '==', t.line, t.col, False)
                op = self.advance()
            else:
                break
            left = Node('compare ' + op.value, [left, self.parse_arith()])
        return left

    def parse_arith(self):
        left = self.parse_term()
        while self.tok.type == 'ADDOP':
            op = self.advance()
            left = Node(op.value, [left, self.parse_term()])
        return left

    def parse_term(self):
        left = self.parse_unary()
        while self.tok.type == 'MULOP':
            op = self.advance()
            left = Node(op.value, [left, self.parse_unary()])
        return left

    def parse_unary(self):
        if self.tok.type == 'ADDOP':
            op = self.advance()
            return Node('unary' + op.value, [self.parse_unary()])
        base = self.parse_primary()
        if self.tok.type == '**':
            self.advance()
            return Node('**', [base, self.parse_unary()])
        return base

    def parse_primary(self):
        node = self.parse_atom()
        while self.tok.type in ('(', '[', '.'):
            t = self.advance()
            saved, self.in_cond = self.in_cond, False
            try:
                if t.type == '(':
                    node = Node('call', [node] + self.parse_call_args(')'))
                    self.expect(')', 'call arguments')
                elif t.type == '[':
                    node = self.parse_subscript(node)
                    self.expect(']', 'subscript')
                else:
                    node = Node('attr', [node, Node(self.expect('NAME', 'attribute name').value)])
            finally:
                self.in_cond = saved
        return node

    def parse_subscript(self, base):
        lo = hi = None
        if self.tok.type != ':':
            lo = self.parse_expr()
        if self.tok.type == ':':
            self.advance()
            if self.tok.type in FIRST_EXPR:
                hi = self.parse_expr()
            return Node('slice', [base] + [x for x in (lo, hi) if x])
        return Node('index', [base, lo])

    def parse_call_args(self, close):
        """Arguments / base classes: expr or name=expr, comma separated."""
        items = []
        if self.tok.type == close:
            return items
        while True:
            e = self.parse_expr()
            if self.tok.type == '=':
                self.advance()
                e = Node('kwarg', [e, self.parse_expr()])
            items.append(e)
            if not self.list_sep(close, 'call arguments'):
                break
            if self.tok.type == close:               # trailing comma
                break
        return items

    def parse_items(self, close, first=None):
        items = []
        if first is None and self.tok.type == close:
            return items
        while True:
            items.append(first if first is not None else self.parse_expr())
            first = None
            if not self.list_sep(close, 'list or set items'):
                break
            if self.tok.type == close:               # trailing comma
                break
        return items

    def parse_atom(self):
        while self.tok.type not in ATOM_START:
            self.handle_error(tuple(sorted(ATOM_START)), 'expression', operand=True)
        t = self.advance()
        if t.type == '(':
            if self.tok.type == ')':                 # empty tuple
                self.advance()
                return Node('tuple')
            e = self.parse_expr()                    # keeps in_cond: '(x = 3)' is still caught
            if self.tok.type == ',':                 # tuple
                saved, self.in_cond = self.in_cond, False
                try:
                    kids = self.parse_items(')', e)
                finally:
                    self.in_cond = saved
                self.expect(')', 'tuple')
                return Node('tuple', kids)
            self.expect(')', 'parenthesised expression')
            return Node('group', [e])
        if t.type in ('[', '{'):
            saved, self.in_cond = self.in_cond, False
            try:
                return self.parse_list(t) if t.type == '[' else self.parse_brace()
            finally:
                self.in_cond = saved
        return Node('%s %s' % (t.type if t.type in ('NAME', 'NUMBER', 'STRING') else 'const', t.value))

    def parse_list(self, open_tok):
        if self.tok.type == ']':
            self.advance()
            return Node('list')
        first = self.parse_expr()
        if self.tok.type == 'for':                   # list comprehension
            self.advance()
            var = self.expect('NAME', 'loop variable')
            self.expect('in', 'comprehension')
            it = self.parse_expr()
            kids = [first, Node(var.value), it]
            if self.tok.type == 'if':
                self.advance()
                kids.append(Node('if', [self.parse_expr()]))
            self.expect(']', 'list comprehension')
            return Node('listcomp', kids)
        kids = self.parse_items(']', first)
        self.expect(']', 'list')
        return Node('list', kids)

    def parse_brace(self):
        if self.tok.type == '}':
            self.advance()
            return Node('dict')
        first = self.parse_expr()
        if self.tok.type == ':':                     # dictionary
            self.advance()
            kids = [Node('pair', [first, self.parse_expr()])]
            while self.list_sep('}', 'dictionary'):
                if self.tok.type == '}':             # trailing comma
                    break
                k = self.parse_expr()
                self.expect(':', 'dictionary entry')
                kids.append(Node('pair', [k, self.parse_expr()]))
            self.expect('}', 'dictionary')
            return Node('dict', kids)
        kids = self.parse_items('}', first)
        self.expect('}', 'set')
        return Node('set', kids)
