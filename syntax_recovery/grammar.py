"""Module 2a - Grammar of the Python subset, FIRST/FOLLOW sets, LL(1) check.

Terminals are token types produced by the lexer. 'eps' is the empty string.
Non-terminals are the left-hand sides of the productions below.
"""
EPS = 'eps'

GRAMMAR_TEXT = """
program      -> statements EOF
statements   -> statement statements | eps
statement    -> simple_stmt NEWLINE | if_stmt | while_stmt | for_stmt | funcdef | try_stmt | class_def | with_stmt
simple_stmt  -> return_stmt | pass | break | continue | import_stmt | from_stmt | raise_stmt | assert_stmt | del_stmt | expr_stmt
return_stmt  -> return opt_list
opt_list     -> expr_list | eps
expr_list    -> expr elist_tail
elist_tail   -> , elist_more | eps
elist_more   -> expr elist_tail | eps
opt_expr     -> expr | eps
import_stmt  -> import dotted as_part import_tail
import_tail  -> , dotted as_part import_tail | eps
from_stmt    -> from dotted import from_names
from_names   -> MULOP | NAME as_part names_tail
names_tail   -> , NAME as_part names_tail | eps
dotted       -> NAME dotted_tail
dotted_tail  -> . NAME dotted_tail | eps
as_part      -> as NAME | eps
raise_stmt   -> raise opt_expr
assert_stmt  -> assert expr assert_msg
assert_msg   -> , expr | eps
del_stmt     -> del expr
expr_stmt    -> expr_list assign_tail
assign_tail  -> = expr_list assign_tail | AUGASSIGN expr_list | eps
if_stmt      -> if expr : block elif_part else_part
elif_part    -> elif expr : block elif_part | eps
else_part    -> else : block | eps
while_stmt   -> while expr : block
for_stmt     -> for NAME for_tail in expr_list : block
for_tail     -> , NAME for_tail | eps
funcdef      -> def NAME ( params ) : block
params       -> param params_tail | eps
param        -> NAME default
default      -> = expr | eps
params_tail  -> , param params_tail | eps
try_stmt     -> try : block handlers else_part finally_part
handlers     -> except_clause handlers | eps
except_clause -> except opt_expr as_part : block
finally_part -> finally : block | eps
class_def    -> class NAME class_args : block
class_args   -> ( call_args ) | eps
with_stmt    -> with expr as_part : block
block        -> NEWLINE INDENT statements DEDENT | simple_stmt NEWLINE
expr         -> or_expr
or_expr      -> and_expr or_tail
or_tail      -> or and_expr or_tail | eps
and_expr     -> not_expr and_tail
and_tail     -> and not_expr and_tail | eps
not_expr     -> not not_expr | comparison
comparison   -> arith comp_tail
comp_tail    -> comp_op arith comp_tail | eps
comp_op      -> COMPOP | in | is is_not | not in
is_not       -> not | eps
arith        -> term arith_tail
arith_tail   -> ADDOP term arith_tail | eps
term         -> unary term_tail
term_tail    -> MULOP unary term_tail | eps
unary        -> ADDOP unary | power
power        -> primary power_tail
power_tail   -> ** unary | eps
primary      -> atom trailers
trailers     -> ( call_args ) trailers | [ subscript ] trailers | . NAME trailers | eps
call_args    -> expr kwarg_tail args_tail | eps
kwarg_tail   -> = expr | eps
args_tail    -> , call_args | eps
subscript    -> expr slice_tail | : opt_expr
slice_tail   -> : opt_expr | eps
atom         -> NAME | NUMBER | STRING | True | False | None | ( paren_body ) | [ list_body ] | { brace_body }
paren_body   -> expr paren_rest | eps
paren_rest   -> , paren_body | eps
list_body    -> expr list_rest | eps
list_rest    -> for NAME in expr comp_if | , list_body | eps
comp_if      -> if expr | eps
brace_body   -> expr brace_rest | eps
brace_rest   -> : expr pairs_tail | , brace_body | eps
pairs_tail   -> , pair_opt | eps
pair_opt     -> expr : expr pairs_tail | eps
"""


class Grammar:
    def __init__(self, text):
        self.prods, self.order = {}, []
        for line in text.strip().splitlines():
            if '->' not in line:
                continue
            lhs, rhs = line.split('->', 1)
            lhs = lhs.strip()
            self.order.append(lhs)
            self.prods[lhs] = [alt.split() for alt in rhs.split('|')]
        self.start = self.order[0]
        self.first = self._compute_first()
        self.follow = self._compute_follow()

    def is_nt(self, s):
        return s in self.prods

    def first_seq(self, seq, first=None):
        first = first if first is not None else self.first
        res = set()
        for s in seq:
            if s == EPS:
                continue
            if not self.is_nt(s):
                res.add(s)
                return res
            res |= first[s] - {EPS}
            if EPS not in first[s]:
                return res
        res.add(EPS)
        return res

    def _compute_first(self):
        first = {nt: set() for nt in self.prods}
        changed = True
        while changed:
            changed = False
            for nt, alts in self.prods.items():
                for alt in alts:
                    new = self.first_seq(alt, first)
                    if not new <= first[nt]:
                        first[nt] |= new
                        changed = True
        return first

    def _compute_follow(self):
        follow = {nt: set() for nt in self.prods}
        follow[self.start].add('$')
        changed = True
        while changed:
            changed = False
            for nt, alts in self.prods.items():
                for alt in alts:
                    for i, s in enumerate(alt):
                        if not self.is_nt(s):
                            continue
                        rest = self.first_seq(alt[i + 1:])
                        add = rest - {EPS}
                        if EPS in rest:
                            add |= follow[nt]
                        if not add <= follow[s]:
                            follow[s] |= add
                            changed = True
        return follow

    def ll1_conflicts(self):
        """Return a list of LL(1) conflicts (empty list = grammar is LL(1))."""
        out = []
        for nt, alts in self.prods.items():
            sets = [self.first_seq(a) for a in alts]
            for i in range(len(alts)):
                for j in range(i + 1, len(alts)):
                    both = (sets[i] - {EPS}) & (sets[j] - {EPS})
                    if both:
                        out.append((nt, 'FIRST/FIRST', sorted(both)))
                if EPS in sets[i]:
                    for j in range(len(alts)):
                        if j != i and (sets[j] & self.follow[nt]):
                            out.append((nt, 'FIRST/FOLLOW', sorted(sets[j] & self.follow[nt])))
        return out

    def table_text(self):
        w = max(len(n) for n in self.order)
        lines = ['%-*s  %-45s %s' % (w, 'Non-terminal', 'FIRST', 'FOLLOW')]
        for nt in self.order:
            lines.append('%-*s  %-45s %s' % (
                w, nt, '{' + ', '.join(sorted(self.first[nt])) + '}',
                '{' + ', '.join(sorted(self.follow[nt])) + '}'))
        return '\n'.join(lines)


GRAMMAR = Grammar(GRAMMAR_TEXT)

if __name__ == '__main__':
    print(GRAMMAR.table_text())
    print('\nLL(1) conflicts:', GRAMMAR.ll1_conflicts() or 'none')
