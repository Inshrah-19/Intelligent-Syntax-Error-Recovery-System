"""Pipeline: lexer -> parser (with recovery) -> sorted diagnostics."""
from dataclasses import dataclass, field
from lexer import Lexer
from parser import Parser


@dataclass
class Result:
    tree: object
    tokens: list
    diags: list
    suppressed: int
    source: str
    edits: list = field(default_factory=list)    # every source edit (incl. those of suppressed errors)


def analyze(source):
    lx = Lexer(source)
    tokens = lx.tokenize()
    p = Parser(tokens)
    p.src_lines = source.replace('\r\n', '\n').split('\n')
    tree = p.parse_program()
    # cascade control: a parser error right next to a character the lexer dropped
    # is a consequence of that deletion, not an independent mistake
    dropped = [d for d in lx.diags if d.strategy == 'lexical recovery (delete)' and d.kind == 'lexical']
    keep, extra, hidden = [], 0, list(lx.hidden)
    for d in p.diags:
        if d.kind == 'syntax' and any(x.line == d.line and abs(x.col - d.col) <= 3 for x in dropped):
            extra += 1
            hidden.extend(d.edits)
        else:
            keep.append(d)
    diags = lx.diags + keep
    diags.sort(key=lambda d: (d.line, d.col))
    lines = source.replace('\r\n', '\n').split('\n')
    for d in diags:
        d.source = lines[d.line - 1] if 0 < d.line <= len(lines) else ''
    edits = hidden + [e for d in diags for e in d.edits]
    return Result(tree, lx.tokens, diags, lx.suppressed + p.suppressed + extra, source, edits)
