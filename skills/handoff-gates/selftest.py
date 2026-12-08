# -*- coding: utf-8 -*-
"""Runs the whole kit: the core, the result-measurement patterns and the example chain end to end.

    python selftest.py

Nothing here opens a connection, calls the network or depends on an installed tool. If this command
comes out green on a machine with Python and nothing else, the kit is sound.
"""

import io
import os
import shutil
import sys
import tempfile
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

EXAMPLE = os.path.join(ROOT, 'example', 'chain')
REGISTRY = os.path.join(ROOT, 'example', 'defect_registry.md')


def _silent(function, *args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = function(*args)
    return code, buf.getvalue()


def example_end_to_end():
    """The example chain has to close stage 1 and take in at stage 2, without touching anything.

    This block exists because a self-test that only exercises pure functions does not prove the
    COMMAND works. It was by running the example that the only real false positive of this kit showed
    up: the placeholder check rejected an ordinary word inside a legitimate sentence.
    """
    from example.gate import build
    gate = build(EXAMPLE, REGISTRY)
    cases = []

    folder1 = os.path.join(EXAMPLE, 'CARD-101')
    code, _ = _silent(gate.close, folder1, 1)
    cases.append(('stage 1 of the example closes green', code, 0))

    folder2 = os.path.join(EXAMPLE, 'CARD-102')
    code, _ = _silent(gate.intake, folder2, 2)
    cases.append(('stage 2 of the example takes in with no contract missing', code, 0))

    # The CARD-102 context has its `Chain:` block broken across two lines on purpose.
    chain = gate.chain(folder2)
    cases.append(('the chain broken across two lines is read with all 4 stages', len(chain), 4))

    # Negative control of the command itself: a stage 3 that does not exist cannot "take in" silently.
    code, _ = _silent(gate.intake, os.path.join(EXAMPLE, 'CARD-103'), 3)
    cases.append(('(-) the stage 3 intake fails: stage 2 has not delivered yet', code, 1))

    cases += change_test_cases()
    cases += plan_stage_cases()

    failures = []
    for name, got, expected in cases:
        mark = 'ok    ' if got == expected else 'FAILED'
        print(f'  {mark} {name:<74} (exit {got}, expected {expected})')
        if got != expected:
            failures.append(name)
    print(f'\n  {len(cases) - len(failures)} of {len(cases)} cases passed')
    return 1 if failures else 0


def change_test_cases():
    """The four exits of the one-change test in example/change_test.py, on a throwaway fixture."""
    from example import change_test
    base = tempfile.mkdtemp(prefix='hg_change_')
    db = os.path.join(base, 'tickets.db')
    quiet = lambda *a, **k: None                      # noqa: E731
    try:
        change_test.seed(db)
        cases = [('(-) the one-change test passes on the intact fixture', change_test.run(db, quiet), 0),
                 ('a missing file aborts before reading anything',
                  change_test.run(os.path.join(base, 'nope.db'), quiet), 2)]
        change_test.seed(db, change_test.ROWS + [('R99', 1.0, 'other')])
        cases.append(('a known exception that moved from 2 to 3 fails', change_test.run(db, quiet), 1))
        change_test.seed(db, [])
        cases.append(('an empty universe fails instead of passing by vacuity',
                      change_test.run(db, quiet), 1))
        return cases
    finally:
        shutil.rmtree(base, ignore_errors=True)


def plan_stage_cases():
    """The planning stage of example/plan_stage.py: budget, stop, approval and N from the environment."""
    from core import plan
    from example import plan_stage
    base = tempfile.mkdtemp(prefix='hg_plan_')
    card = os.path.join(base, 'card')
    quiet = lambda *a, **k: None                      # noqa: E731
    four = plan_stage.ROWS + [('4', 'median over closed tickets', 'rule', '11.80', '12.40', ''),
                              ('5', 'p90 over closed tickets', 'rule', '12.40', '12.40', '')]
    misses = [('1', 'mean over all tickets', 'rule', '13.90', '12.40', ''),
              ('2', 'mean over closed tickets', 'rule', '12.90', '12.40', ''),
              ('3', 'median over closed tickets', 'rule', '11.80', '12.40', '')]
    saved = os.environ.pop(plan.VARIABLE, None)
    try:
        plan_stage.seed(card)
        cases = [('(-) the planning stage closes green on the intact fixture',
                  plan_stage.run(card, quiet, 3), 0)]
        plan_stage.seed(card, four)
        cases.append(('a fourth business rule past the budget of 3 fails', plan_stage.run(card, quiet, 3), 1))
        os.environ[plan.VARIABLE] = '5'
        cases.append(('(-) the same log passes with HANDOFF_GATES_MAX_HYPOTHESES=5',
                      plan_stage.run(card, quiet), 0))
        os.environ[plan.VARIABLE] = 'zero'
        cases.append(('an invalid HANDOFF_GATES_MAX_HYPOTHESES aborts with exit 2',
                      plan_stage.run(card, quiet), 2))
        del os.environ[plan.VARIABLE]
        plan_stage.seed(card, misses)
        cases.append(('three rules with no match and no stop report fail', plan_stage.run(card, quiet, 3), 1))
        plan.write_stop(card, 3, quiet)
        cases.append(('(-) after --stop the stage is stopped correctly (check during the stage)',
                      plan.check_folder(card, 3, out=quiet), 0))
        plan_stage.seed(card, approved=False)
        cases.append(('code written before the plan is approved fails', plan_stage.run(card, quiet, 3), 1))
        return cases
    finally:
        os.environ.pop(plan.VARIABLE, None)
        if saved is not None:
            os.environ[plan.VARIABLE] = saved
        shutil.rmtree(base, ignore_errors=True)


def main():
    from core import selftest as core_selftest
    from patterns import selftest as patterns_selftest
    from diagram import selftest as diagram_selftest

    suites = [
        ('core', core_selftest.main),
        ('result-measurement patterns', patterns_selftest.main),
        ('process diagram validator', diagram_selftest.main),
        ('example chain, end to end', example_end_to_end),
    ]
    codes = []
    for name, function in suites:
        print(f'\n{"=" * 78}\n{name}\n{"=" * 78}')
        try:
            codes.append(function() or 0)
        except Exception as e:                        # noqa: BLE001
            print(f'  FAILED to run: {e}')
            codes.append(1)
    bad = sum(1 for c in codes if c)
    print(f'\n{"=" * 78}\n{len(codes) - bad} of {len(codes)} suites green')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
