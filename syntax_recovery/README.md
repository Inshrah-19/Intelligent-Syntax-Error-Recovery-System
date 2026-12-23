# Intelligent Syntax Error Recovery System
Compiler Construction Lab (CSL-323) - Bahria University, Karachi Campus
Group: Inshrah (Team Lead), Ayman Khan

A front-end for a substantial subset of Python that reports **all** independent
syntax errors in one run, recovers from each, avoids cascading errors, suggests fixes and
can produce the corrected program.

**Supported language:** assignments (incl. tuple unpacking, augmented), arithmetic,
comparison (`==  <  in  not in  is  is not`), logical operators, lists, tuples, dicts, sets,
list comprehensions, calls with keyword arguments, indexing and slicing, attribute access,
`if/elif/else`, `while`, `for` (multi-target), `def` (default values) / `return`,
`class`, `try/except/else/finally`, `with ... as`, `import` / `from ... import ... as`,
`raise`, `assert`, `del`, `pass/break/continue`, strings with `r/b/f/u` prefixes and
triple-quoted (multi-line) strings, indentation-based blocks. The grammar is still LL(1)
(`python main.py --tables` proves it).

## Run
Easiest: `python main.py --gui` - one window with everything (tabs: Errors, Fixed code,
Vs Python, Tokens, Parse tree, FIRST/FOLLOW, Evaluation). Pick an example from the
drop-down or type/paste code; it re-analyses as you type.

Command line equivalents:

    python main.py samples/errors.py            # error report
    python main.py samples/errors.py -v         # + ranked repair candidates
    python main.py samples/errors.py --fix      # corrected program (diff), verified by re-parsing
    python main.py samples/errors.py --fix -o fixed.py   # write corrected program
    python main.py samples/errors.py --compare  # vs Python's own compile() (first error only)
    python main.py samples/valid.py --tree      # parse tree of a valid program
    python main.py file.py --tokens             # token stream
    python main.py --tables                     # FIRST / FOLLOW sets, LL(1) check
    python evaluate.py                          # evaluation table (incl. Python column + auto-fix)
    python -m unittest discover -s tests -v     # test suite
Requires Python 3.8+ (standard library only; the GUI needs tkinter, which ships with
Python on Windows/macOS; on Linux: `sudo apt install python3-tk`).

## Modules (as in the proposal)
| # | File | Content |
|---|------|---------|
| 1 | `lexer.py`, `tokens.py` | scanner, line/column info, INDENT/DEDENT, lexical errors (invalid char, unterminated string, unbalanced/mismatched brackets, bad dedent, tab/space mix) |
| 2 | `grammar.py`, `parser.py` | LL(1) grammar, computed FIRST/FOLLOW, recursive-descent parser, parse tree |
| 3 | `analyzer.py`, `main.py` | integration of all modules (pipeline + CLI) |
| 4 | `parser.py` | panic-mode recovery, phrase-level recovery, error productions |
| 5 | `repair.py` | edit-cost repair ranking, Levenshtein keyword suggestions, cascade suppression |
| 6 | `reporter.py`, `gui.py`, `views.py`, `evaluate.py`, `testcases.py`, `tests/` | formatted reports, CLI/tabbed GUI, test suite, evaluation |
| ext | `autofix.py` | **automatic correction**: applies the chosen repairs to the source text and re-parses to verify |
| ext | `pycompare.py` | **comparison with CPython**: Python reports only the first error, this system reports all |

## How recovery works
1. **Detection** - the parser stops at the exact token that does not match the grammar and records found/expected.
2. **Phrase-level recovery** - candidate repairs: insert, delete or replace one token (edit cost 1 / 1 / 2; misspelled-keyword replacement 0.5).
3. **Intelligent ranking** - each candidate is scored by a *trial parse* of the edited program: how many original tokens it can consume (up to a window of 8) before the next error. Furthest wins; ties go to the lowest edit cost.
4. **Panic mode** - if no repair lets the parser continue at least 2 tokens, tokens are skipped up to a synchronizing token (NEWLINE, DEDENT, EOF or a statement keyword; the set is derived from FIRST/FOLLOW of the grammar).
5. **Error productions** - `=` inside a condition, misspelled keywords (Levenshtein with transpositions), stray `else`/`elif`, missing/unexpected indentation.
6. **Cascade control** - the repaired token stream is what the parser continues on; panic-skipped bodies are parsed silently; errors caused by a lexical repair (e.g. unterminated string -> unclosed bracket) are suppressed and counted.

## Automatic fix
Every repair carries a text edit (insert / delete / replace at line:col). `autofix.py`
applies them, re-analyses the result and repeats (max 3 passes). The corrected program is
only reported as fixed when it re-parses with zero errors (and, in the tests, is also
accepted by CPython's `compile()`). Guessed insertions (a missing operand becomes `0`, a
missing operator becomes `+`) are listed for the user to review. Ambiguous cases (e.g. a
stray `else:`) are left for manual attention.
Measured: 42 of 44 invalid test programs fixed and verified (the other two - a stray
`else` / `except` - are ambiguous). On randomly corrupted programs there were 0 crashes or
hangs and about 75% were fully fixed and verified.

## Comparison with Python
`python evaluate.py` shows CPython's `compile()` finds 43 of the 63 seeded errors
(it stops at the first error of each program) versus 63 of 63 for this system.

## Known limitations
Not supported: `lambda`, conditional expressions (`a if c else b`), decorators, `async/await`,
`yield`, `global/nonlocal`, `*args/**kwargs`, bitwise operators, `;`, walrus, and the inside of
f-strings (they are read as opaque strings). Code using these is outside the subset.
Implicit line joining inside brackets uses a heuristic (a line ending in an operand
closes unclosed brackets unless the next line starts with a closing bracket).
