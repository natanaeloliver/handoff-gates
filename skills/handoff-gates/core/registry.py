# -*- coding: utf-8 -*-
"""The boundary defect registry: parser, the four states and the blocking rule.

**Why it exists.** A context file and a session log are WRITE memory: a human accumulates tacitly
across work items, an agent starts every work item at zero. That is how the same defects came back
from one chain to the next, with the method already written between them.

The registry only holds defects where **a stage should have delivered something and did not**.
`source` is the stage that should have delivered; `found_by` is the stage that paid. **A measured
number is mandatory:** a defect with no number does not get in, because without it there is no way to
tell whether it came back.

The four states, and why they are not two:

    open        not fixed yet                               -> BLOCKS the stage with the same source
    deferred    it has no fix WITHIN the stage it blocks,   -> warning while the deadline holds;
                and the deferral is declared with a            BLOCKS again with no deadline or
                reason, an owner and a deadline                with an expired one
    fixed       the data/code was repaired, but nothing     -> listed, does not block
                prevents recurrence (prevention is prose)
    documented  it became an executable check               -> leaves the active table

**Only `documented` clears the row, and `documented` requires a check that exits non-zero.** A rule
written in a method document is not enough: in the system this kit came from, out of the 11 times a
validation stage handed work back to the previous stage, **6 had a written, in-force gate item** and
passed anyway. The intended consequence: the only way to shrink this file is to turn a defect into a
check.

**`deferred` is the release valve the error message promised and the code did not have.** While the
states were three, the block said "fix it, or declare the deferral with a reason" and there was no
state in which to declare it: writing the deferral did not change the verdict, so the only options
were fixing it or staying blocked. The case that exposed the gap: a defect with source stage 2 and no
fix inside stage 2 (it needed an architecture decision) blocked EVERY stage 2 in the shop, including
work items unrelated to the chain that caused it. So that `deferred` does not become `open` wearing a
resolved face, the deferral **has a deadline** (`review by YYYY-MM-DD` in the remedy column): with no
date, or with an expired one, it blocks again. Deferring is a decision with an expiry, not an
archive.

**The ID is unique, and that is a check, not a convention.** The ID comes from `max(id) + 1`, and two
parallel sessions on the same checkout read the same maximum and mint the same number -- measured
twice in two days. It is an error and not a warning because the ID is the ONLY way to cite a defect
from outside this file (the method, a check's docstring, a session log): an ambiguous ID makes every
citation point at two defects at once.

The registry does not depend on anyone remembering to open it. The gate reads it at the two moments
every stage necessarily passes through: at the INTAKE of stage N it shows the ones sourced at N-1
(what the stage handing work to you has already failed to deliver before); at the CLOSE of stage N,
the ones sourced at N (what you have already let through before). It is printed in the face of
whoever is about to repeat the defect, at the moment before repeating it.
"""

import datetime
import os
import re
import sys

STATES = ('open', 'deferred', 'fixed', 'documented')

# A markdown table row with at least 6 cells: ID | Source | Found by | Defect | Number | State [| Remedy]
_ROW = re.compile(r'^\s*\|(.+)\|\s*$')
_SEPARATOR = re.compile(r'^\s*\|[\s:|-]+\|\s*$')
_DEADLINE = re.compile(r'\b(?:review|revisit|recheck|deadline|due|by)\b[^0-9]{0,12}(\d{4}-\d{2}-\d{2})', re.I)


class Defect:
    def __init__(self, ident, source, found_by, text, number, state, remedy='', line=None):
        self.line = line
        self.ident = ident
        self.source = source
        self.found_by = found_by
        self.text = text
        self.number = number
        self.state = state
        self.remedy = remedy

    def __str__(self):
        return f'{self.ident} (source {self.source}, found by {self.found_by}) [{self.state}] {self.text}'

    def deadline(self):
        """The review date declared in the remedy column, or None. Only meaningful for `deferred`."""
        m = _DEADLINE.search(self.remedy or '')
        return m.group(1) if m else None

    def blocks(self, today=None):
        """(blocks?, reason). `deferred` with no deadline, or an expired one, is `open` renamed."""
        if self.state == 'open':
            return True, 'open'
        if self.state != 'deferred':
            return False, self.state
        deadline = self.deadline()
        if not deadline:
            return True, 'deferred WITH NO DEADLINE'
        if deadline < (today or datetime.date.today().isoformat()):
            return True, f'DEFERRAL EXPIRED on {deadline}'
        return False, f'deferred until {deadline}'


def _cells(row):
    return [c.strip() for c in row.strip().strip('|').split('|')]


def _stage(txt):
    m = re.search(r'\d+', txt or '')
    return int(m.group()) if m else None


def read_text(text):
    """Returns (defects, format_problems). Only reads rows whose state is one of the declared ones."""
    defects, problems = [], []
    fence = None
    for n, raw in enumerate(text.splitlines(), 1):
        # A code block is NOT data. Measured: the EXAMPLE row documenting the format of `deferred`,
        # inside a fenced block, was read as a real defect and started blocking every stage with the
        # same source. Documenting the format must not inject a record -- it is the same principle as
        # the negative control, seen from the parser's side.
        stripped = raw.lstrip()
        if stripped.startswith(('```', '~~~')):
            if fence is None:
                fence = stripped[:3]
            elif stripped.startswith(fence):      # a ~~~ line inside a ``` block does not close it
                fence = None
            continue
        if fence:
            continue
        m = _ROW.match(raw)
        if not m or _SEPARATOR.match(raw):
            continue
        c = _cells(raw)
        if len(c) < 6 or c[0].lower().startswith('id') or not re.match(r'^[A-Z]+-\d+', c[0]):
            continue
        state = c[5].strip().lower()
        if state not in STATES:
            problems.append(f'{c[0]}: state {c[5]!r} is not one of {STATES}')
            continue
        source, found_by = _stage(c[1]), _stage(c[2])
        if source is None:
            problems.append(f'{c[0]}: no readable source stage')
        # A defect with no number does not get in: without it there is no telling whether it came back.
        if not c[4] or c[4] in ('-', 'n/a') or not re.search(r'\d', c[4]):
            problems.append(f'{c[0]}: no measured number -- no way to tell whether the defect came back')
        defects.append(Defect(c[0], source, found_by, c[3], c[4], state,
                              c[6] if len(c) > 6 else '', line=n))
    return defects, problems


def read(path):
    if not os.path.isfile(path):
        return [], [f'defect registry not found at {path}']
    with open(path, encoding='utf-8') as f:
        return read_text(f.read())


def relevant(defects, stage, intake):
    """The defects this moment has to show. Intake looks at the previous stage."""
    target = stage - 1 if intake else stage
    return [d for d in defects if d.source == target]


def duplicate_ids(defects):
    """[(id, [defects])] for the IDs minted more than once.

    It ignores `source` and `state` on purpose, and therefore runs at EVERY boundary, including the
    intake of stage 1: the ambiguity does not belong to the stage running the gate, it belongs to the
    file.
    """
    by_id = {}
    for d in defects:
        by_id.setdefault(d.ident, []).append(d)
    return [(ident, rows) for ident, rows in sorted(by_id.items()) if len(rows) > 1]


def report_duplicates(defects):
    """Prints every ID minted twice, with the tie-break, and returns 1 when there is any."""
    dups = duplicate_ids(defects)
    for ident, rows in dups:
        where = ', '.join(f'line {d.line} (source {d.source})' for d in rows)
        print(f'  [BLOCKS] {ident} appears {len(rows)}x, at {where}: an ambiguous ID makes every '
              f'citation from outside the file point at two defects')
    if dups:
        print('           the ID stays with the row cited by code (check message, selftest case, '
              'docstring); if both or neither are, with the one minted first.')
        print('           renumber the other only after the sessions that wrote them are closed, '
              'and record the renumbering in the registry.')
    return 1 if dups else 0


def main(argv=None):
    """`python core/registry.py <registry.md>`: the ID check alone, for a pre-commit hook or CI."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print('usage: python core/registry.py <registry.md>')
        return 2
    if not os.path.isfile(argv[0]):
        print(f'ABORTED: registry not found at {argv[0]}')      # a missing file must not pass as clean
        return 2
    defects, problems = read(argv[0])
    for p in problems:
        print(f'  WARNING {p}')
    bad = report_duplicates(defects)
    if not bad:
        print(f'  {len(defects)} defect(s), every ID unique')
    return bad


def report(path, stage, intake, today=None):
    """Prints, and returns 1 when a defect blocks, or when an ID was minted twice.

    `today` (ISO) exists so that the expiry of `deferred` is testable without depending on the calendar."""
    defects, problems = read(path)
    for p in problems:
        print(f'  WARNING {p}')
    bad = report_duplicates(defects)
    target = stage - 1 if intake else stage
    if target < 1:
        print('  (stage 1 receives from nobody: no defects from an earlier source)')
        return bad
    rows = relevant(defects, stage, intake)
    if not rows:
        if not bad:
            print(f'  no boundary defect sourced at stage {target}')
        return bad
    for d in rows:
        blocks, reason = d.blocks(today)
        mark = 'BLOCKS ' if blocks else 'listed '
        print(f'  [{mark}] {d.ident} [{reason}] {d.text[:80]}')
        print(f'             measured: {d.number[:100]}')
        if blocks:
            bad = 1
    if bad:
        print(f'\n  a defect is blocking at stage {target}: fix it, promote it to `fixed` with the '
              f'number, or defer it with a deadline (`deferred` + `review by YYYY-MM-DD` in the remedy).')
        print('  Only `documented` (a check that exits non-zero) clears the row.')
    return bad


if __name__ == '__main__':
    sys.exit(main())
