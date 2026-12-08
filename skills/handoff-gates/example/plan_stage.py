# -*- coding: utf-8 -*-
"""A planning stage on a fictitious card: two rules and a fix; usage in example/README.md."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import plan      # noqa: E402

# | # | Rule | Kind | Obtained | Reference | Note |
ROWS = [('1', 'mean over all tickets', 'rule', '13.90', '12.40', 'first reading of item 1.1'),
        ('2', 'mean over all tickets', 'fix', '13.60', '12.40', 'close date read in UTC, same rule'),
        ('3', 'mean over closed tickets only', 'rule', '12.40', '12.40', 'matches the reference')]

PLAN = """# Implementation plan - average handling time

{approval}

## Requested items

Numbered as in the requester's document: section, then item.

| Item | Measured | Source | Proposed fix |
|---|---|---|---|
| 1.1 | 13.9 min against 12.4 in the requester's sheet | ticket table, open and closed tickets | average over closed tickets only |
| 1.2 | 7 agents with no ticket in the month show 0.0 min | agent table | leave them out of the average |
| 2.0 | the monthly total is 3 tickets above the sum of the weeks | tickets closed on a week boundary | assign each ticket by close date |

## Rules

- average handling time = mean of `closed_at - opened_at` in minutes, closed tickets only.

## Tables and columns

- `ticket`: new column `handling_minutes`.
- `agg_handling_time`: one row per agent and month.

## Downstream

- the operations dashboard reads `agg_handling_time`; nothing else reads `ticket.handling_minutes`.

## Tests

1. baseline: November (closed month), 12.4 min against the requester's sheet, tolerance 0.05.
2. no agent with zero tickets in the average.
3. the monthly total equals the sum of the weeks.

## Validation cost

2 queries over one month, 1.3 GB scanned, about 4 minutes.
"""


def seed(folder, rows=ROWS, approved=True, code=True):
    os.makedirs(os.path.join(folder, 'code'), exist_ok=True)
    table = '\n'.join('| ' + ' | '.join(r) + ' |' for r in rows)
    _write(os.path.join(folder, plan.LOG),
           '# Hypotheses\n\nReference: the requester\'s sheet, November.\nTolerance: 0.05\n\n'
           '| # | Rule | Kind | Obtained | Reference | Note |\n|---|---|---|---|---|---|\n' + table + '\n')
    approval = '> **Plan approved:** 2026-11-20 by the operations lead' if approved else ''
    _write(os.path.join(folder, plan.PLAN), PLAN.format(approval=approval))
    path = os.path.join(folder, 'code', 'agg_handling_time.sql')
    if code:
        _write(path, 'select agent_id, avg(handling_minutes) from ticket where closed_at is not null '
                     'group by agent_id\n')
    elif os.path.exists(path):
        os.remove(path)


def _write(path, text):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def run(folder, out=print, n=None):
    return plan.check_folder(folder, n, closing=True, out=out)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['--seed'] and len(argv) == 2:
        seed(argv[1])
        print(f'fixture written to {argv[1]}')
        return 0
    if len(argv) != 1:
        print('usage: python example/plan_stage.py [--seed] <folder>')
        return 2
    return run(argv[0])


if __name__ == '__main__':
    sys.exit(main())
