"""Module 6c - Tkinter interface.

Left : source editor (errors highlighted, live re-analysis while you type).
Right: tabs - Errors | Fixed code | Vs Python | Tokens | Parse tree | FIRST/FOLLOW | Evaluation
"""
import tkinter as tk
from tkinter import filedialog, scrolledtext, ttk

from analyzer import analyze
from autofix import autofix
from evaluate import report_text
from grammar import GRAMMAR
from pycompare import compare_text
from reporter import format_diag
from testcases import INVALID
from views import changed_lines, fix_text, tokens_text, tree_text

MONO = ('Courier New', 11)
SAMPLE = (
    'x = 10\nif x > 5\n    print("big")\nwhlie x < 20:\n    x = x + 1\n'
    'if x = 3:\n    print("eq")\nesle:\n    print("no")\ny = (1 + 2\nz = 3 +\n'
    'print("hello)\ndef f(a b):\n    return a\nw = 4 5\n')


class App:
    def __init__(self, root):
        self.root = root
        root.title('Intelligent Syntax Error Recovery System')
        root.geometry('1250x720')
        self.res = None
        self.fx = None
        self.after_id = None
        self._build()
        self.set(self.ed, SAMPLE, keep_state=True)
        self.analyze()

    # ------------------------------------------------------------ layout
    def _build(self):
        bar = ttk.Frame(self.root, padding=4)
        bar.pack(fill='x')
        ttk.Button(bar, text='Open file...', command=self.open_file).pack(side='left', padx=2)
        ttk.Button(bar, text='Analyze', command=self.analyze).pack(side='left', padx=2)
        ttk.Button(bar, text='Apply fix to editor', command=self.apply_fix).pack(side='left', padx=2)
        ttk.Label(bar, text='   Example:').pack(side='left')
        self.combo = ttk.Combobox(bar, state='readonly', width=34,
                                  values=['(sample with many errors)'] + [n for n, _, _ in INVALID])
        self.combo.current(0)
        self.combo.pack(side='left')
        self.combo.bind('<<ComboboxSelected>>', self.load_example)
        self.status = ttk.Label(self.root, anchor='w', relief='sunken', padding=3)
        self.status.pack(side='bottom', fill='x')

        pan = ttk.PanedWindow(self.root, orient='horizontal')
        pan.pack(fill='both', expand=True)
        left = ttk.Frame(pan)
        pan.add(left, weight=1)
        self.gutter = tk.Text(left, width=4, font=MONO, state='disabled', bg='#eeeeee',
                              fg='#777777', takefocus=0, relief='flat')
        self.gutter.pack(side='left', fill='y')
        self.ed = tk.Text(left, font=MONO, undo=True, wrap='none')
        sb = ttk.Scrollbar(left, command=self._yview)
        self.ed.configure(yscrollcommand=lambda a, b: (sb.set(a, b), self.gutter.yview_moveto(a)))
        sb.pack(side='right', fill='y')
        self.ed.pack(side='left', fill='both', expand=True)
        self.ed.tag_config('err', background='#ffd6d6')
        self.ed.bind('<KeyRelease>', self.schedule)

        nb = ttk.Notebook(pan)
        pan.add(nb, weight=1)
        # Errors
        t = ttk.Frame(nb)
        nb.add(t, text='Errors')
        self.lst = tk.Listbox(t, height=9, font=('Courier New', 10), exportselection=False)
        self.lst.pack(fill='x')
        self.lst.bind('<<ListboxSelect>>', self.on_select)
        self.detail = self._text(t)
        # Fixed code
        t = ttk.Frame(nb)
        nb.add(t, text='Fixed code')
        self.fix_info = tk.Label(t, justify='left', anchor='w', font=('Courier New', 10))
        self.fix_info.pack(fill='x')
        self.fixed = self._text(t)
        self.fixed.tag_config('chg', background='#d6f5d6')
        # Vs Python
        self.cmp = self._text(self._tab(nb, 'Vs Python'))
        # Tokens / tree / grammar / evaluation
        self.tok = self._text(self._tab(nb, 'Tokens'))
        self.tree = self._text(self._tab(nb, 'Parse tree'))
        g = self._text(self._tab(nb, 'FIRST / FOLLOW'))
        self.set(g, GRAMMAR.table_text() + '\n\nLL(1) conflicts: ' +
                 (str(GRAMMAR.ll1_conflicts()) or 'none'))
        t = self._tab(nb, 'Evaluation')
        ttk.Button(t, text='Run evaluation on the test suite', command=self.run_eval).pack(anchor='w')
        self.ev = self._text(t)

    def _tab(self, nb, title):
        f = ttk.Frame(nb)
        nb.add(f, text=title)
        return f

    def _text(self, parent):
        w = scrolledtext.ScrolledText(parent, font=('Courier New', 10), wrap='none', state='disabled')
        w.pack(fill='both', expand=True)
        return w

    def _yview(self, *a):
        self.ed.yview(*a)
        self.gutter.yview(*a)

    # ----------------------------------------------------------- helpers
    def set(self, w, text, keep_state=False):
        old = str(w.cget('state'))
        w.config(state='normal')
        w.delete('1.0', 'end')
        w.insert('1.0', text)
        if not keep_state:
            w.config(state='disabled' if old == 'disabled' else old)

    def number_lines(self):
        n = int(self.ed.index('end-1c').split('.')[0])
        self.gutter.config(state='normal')
        self.gutter.delete('1.0', 'end')
        self.gutter.insert('1.0', '\n'.join(str(i) for i in range(1, n + 1)))
        self.gutter.config(state='disabled')
        self.gutter.yview_moveto(self.ed.yview()[0])

    def schedule(self, _=None):
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.after_id = self.root.after(600, self.analyze)

    # ----------------------------------------------------------- actions
    def analyze(self):
        self.after_id = None
        src = self.ed.get('1.0', 'end-1c')
        self.res = res = analyze(src)
        self.fx = fx = autofix(src)
        self.number_lines()
        self.ed.tag_remove('err', '1.0', 'end')
        self.lst.delete(0, 'end')
        for d in res.diags:
            self.lst.insert('end', 'L%-3d C%-3d %s' % (d.line, d.col, d.message))
            self.ed.tag_add('err', '%d.0' % d.line, '%d.end+1c' % d.line)
        self.set(self.detail, 'No syntax errors found.' if not res.diags else
                 'Select an error above for details, recovery strategy and ranked candidates.')
        self.set(self.fixed, fx.fixed)
        self.fixed.config(state='normal')
        self.fixed.tag_remove('chg', '1.0', 'end')
        for ln in changed_lines(src, fx.fixed):
            self.fixed.tag_add('chg', '%d.0' % ln, '%d.end+1c' % ln)
        self.fixed.config(state='disabled')
        self.fix_info.config(text=fix_text(fx))
        self.set(self.cmp, compare_text(src, res))
        self.set(self.tok, tokens_text(res))
        self.set(self.tree, tree_text(res))
        self.status.config(text='%d error(s)  |  %d cascading error(s) suppressed  |  auto-fix: %s' % (
            len(res.diags), res.suppressed,
            'n/a' if not res.diags else ('verified' if fx.ok else '%d need manual review' % len(fx.remaining))))

    def on_select(self, _=None):
        sel = self.lst.curselection()
        if sel and self.res:
            d = self.res.diags[sel[0]]
            self.set(self.detail, format_diag(d, sel[0] + 1, verbose=True))
            self.ed.see('%d.0' % d.line)

    def apply_fix(self):
        if self.fx and self.fx.passes:
            self.set(self.ed, self.fx.fixed, keep_state=True)
            self.analyze()

    def load_example(self, _=None):
        i = self.combo.current()
        self.set(self.ed, SAMPLE if i == 0 else INVALID[i - 1][1], keep_state=True)
        self.analyze()

    def open_file(self):
        p = filedialog.askopenfilename(filetypes=[('Python', '*.py'), ('All files', '*.*')])
        if p:
            self.set(self.ed, open(p, encoding='utf-8').read(), keep_state=True)
            self.analyze()

    def run_eval(self):
        self.set(self.ev, report_text(compare=True))


def run():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    run()
