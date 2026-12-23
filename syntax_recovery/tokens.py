"""Shared data structures: tokens, diagnostics and control-flow exceptions."""
import itertools
from dataclasses import dataclass, field

_seq = itertools.count()

KEYWORDS = ('if', 'elif', 'else', 'while', 'for', 'in', 'def', 'return', 'pass',
            'break', 'continue', 'and', 'or', 'not', 'True', 'False', 'None',
            'import', 'from', 'as', 'try', 'except', 'finally', 'class', 'with',
            'raise', 'assert', 'del', 'is')


@dataclass(eq=False)          # identity comparison: tokens are tracked by object
class Token:
    type: str
    value: str
    line: int
    col: int
    synthetic: bool = False   # inserted/repaired by the system, not in the source
    eline: int = 0            # end line / end column of multi-line tokens (triple-quoted strings)
    ecol: int = 0

    @property
    def end_line(self):
        return self.eline or self.line

    @property
    def end_col(self):
        return self.ecol or self.col + len(self.value)

    def describe(self):
        names = {'NEWLINE': 'end of line', 'INDENT': 'indent', 'DEDENT': 'dedent',
                 'EOF': 'end of file', 'ERRTOK': 'skipped text'}
        return names.get(self.type, "'%s'" % self.value)


@dataclass
class Edit:
    """A text edit on the ORIGINAL source (1-based line/col): delete `delete`
    characters at (line, col) and insert `insert` there."""
    line: int
    col: int
    delete: int = 0
    insert: str = ''
    placeholder: bool = False    # inserted text is a guess the user must review
    indent: bool = False         # insert '\n' + the line's own indentation + text
    eat_space: bool = False      # when deleting, also remove one following space
    seq: int = field(default_factory=lambda: next(_seq))


@dataclass
class Diagnostic:
    kind: str                 # lexical | indentation | syntax
    line: int
    col: int
    message: str
    suggestion: str = ''
    strategy: str = ''        # which recovery technique handled it
    found: str = ''
    expected: str = ''
    cost: float = 0.0
    alternatives: list = field(default_factory=list)
    source: str = ''
    edits: list = field(default_factory=list)   # automatic fix (see autofix.py)


class PanicRecover(Exception):
    """Unwinds the parser to the statement loop after panic-mode skipping."""


class TrialFail(Exception):
    """A trial parse (used to score a candidate repair) hit its next error."""
    def __init__(self, idx):
        self.idx = idx


class TrialDone(Exception):
    """A trial parse got far enough to prove the candidate repair works."""


class Reparse(Exception):
    """Raised after a repair that needs the current statement parsed again."""
