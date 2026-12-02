# -*- coding: utf-8 -*-
"""A read-only test for one change (R20 moves to `account`); usage in example/README.md."""

import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.assertions import Check, preflight      # noqa: E402

ROWS = [('R10', 30.0, 'account'), ('R20', 45.0, 'billing'), ('R20', 15.0, 'billing'),
        ('R30', 20.0, 'billing'), ('R40', 10.0, 'shipping'), ('R99', 5.0, 'other'),
        ('R99', 8.0, 'other')]

# Copy of the production rule, so the test does not grade the code with the code it is grading.
MAPPING = {'R10': 'account', 'R20': 'account', 'R30': 'billing', 'R40': 'shipping'}


def seed(path, rows=ROWS):
    con = sqlite3.connect(path)
    con.execute('create table if not exists ticket '
                '(id integer primary key, reason text, minutes real, category text)')
    con.execute('delete from ticket')
    con.executemany('insert into ticket (reason, minutes, category) values (?, ?, ?)', rows)
    con.commit()
    con.close()


def run(path, out=print):
    if preflight([path], out):
        return 2
    con = sqlite3.connect(path)
    rows = con.execute('select id, reason, minutes, category from ticket').fetchall()
    con.close()
    new = [(i, r, m, before, MAPPING.get(r)) for i, r, m, before in rows]

    t = Check(out)
    if not t.universe('0 the universe is not empty', len(new)):
        return t.verdict()
    t.case('1 R20 goes to account', [a for _, r, _, _, a in new if r == 'R20'], 'account')
    t.case('2 R30 stays in billing', [a for _, r, _, _, a in new if r == 'R30'], 'billing')
    t.case('3 R50 (a code that may not exist yet)', [a for _, r, _, _, a in new if r == 'R50'],
           'shipping', required=False)
    t.pending('4 R99 has no destination', sum(1 for _, r, _, _, a in new if r == 'R99' and a is None),
              2, 'no category agreed yet, the rule owner has not decided')
    t.none('5 no other reason code without a destination',
           [i for i, r, _, _, a in new if a is None and r != 'R99'], len(new))
    t.reference('R20', 'the rule owner\'s mapping sheet, read on 2026-01-15')
    t.reference('R99', 'no reference: the rule owner has not decided the category yet')
    t.impact([(before, after, m) for _, _, m, before, after in new])
    return t.verdict()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['--seed'] and len(argv) == 2:
        seed(argv[1])
        print(f'fixture written to {argv[1]}')
        return 0
    return run(argv[0] if argv else 'tickets.db')


if __name__ == '__main__':
    sys.exit(main())
