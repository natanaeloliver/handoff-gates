# -*- coding: utf-8 -*-
"""Self-test of the result-measurement patterns. No database, no browser, no network.

Every check here arrives with the same pair the core requires: the **known-bad case** that made it
exist, and the **negative control** marked `(-)`, which is the similar and legitimate case. The
patterns are split into `probe/sql` and `read` precisely so this file can exist: the measurement is
synthetic, the threshold is real.

Run:  python patterns/selftest.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from patterns import extracted_text as x       # noqa: E402
from patterns import rendered_ui as u          # noqa: E402
from patterns import tabular as d              # noqa: E402

CASES = []


def case(name, expected):
    def decorator(f):
        CASES.append((name, f, expected))
        return f
    return decorator


def bad(problems):
    """1 when any problem is an error. A warning is a declared measurement, not a block."""
    return 1 if any(p.severity == 'error' for p in problems) else 0


# ------------------------------------------------------------------ tabular: numbers in tables

@case('D1 the key omits a component of the grain and the source does not duplicate', 1)
def _d1():
    return bad(d.read_grain({'rows': 1022, 'keys': 1000}, 'fact_entry',
                            source={'rows': 1000, 'keys': 1000}))


@case('(-) D1 the source duplicates in the same proportion: a caveat, not a key fix', 0)
def _d1b():
    return bad(d.read_grain({'rows': 1022, 'keys': 1000}, 'fact_entry',
                            source={'rows': 1022, 'keys': 1000}))


@case('D2 a null universe flag with no declared exception', 1)
def _d2():
    return bad(d.read_universe_flag({'nulls': 118, 'null_measure': 604000}, 't', 'in_universe'))


@case('(-) D2 the exception with an exact number and a reason passes as a warning', 0)
def _d2b():
    return bad(d.read_universe_flag({'nulls': 118, 'null_measure': 604000}, 't', 'in_universe',
                                    accepted=118, why='rows before the system migration'))


@case('D2 the accepted number moved: the declared exception stopped applying', 1)
def _d2c():
    return bad(d.read_universe_flag({'nulls': 204, 'null_measure': 900000}, 't', 'in_universe',
                                    accepted=118, why='rows before the system migration'))


@case('D2 an accepted number with no reason does not pass: it cannot be checked', 1)
def _d2d():
    return bad(d.read_universe_flag({'nulls': 118, 'null_measure': 1}, 't', 'f', accepted=118))


@case('D3 the aggregate has fewer rows than the fact table because it LOST keys', 1)
def _d3():
    # The canonical case of the whole kit: "fewer rows than the fact table" was the old threshold,
    # and it approves exactly this.
    return bad(d.read_aggregate_matches_fact(
        {'fact_sum': 100, 'agg_sum': 100, 'fact_keys': 169, 'agg_keys': 153}, 'agg', 'fact'))


@case('D3 the aggregate has MORE keys than the fact table: a cube of isolated slices', 1)
def _d3b():
    return bad(d.read_aggregate_matches_fact(
        {'fact_sum': 100, 'agg_sum': 100, 'fact_keys': 169, 'agg_keys': 402}, 'agg', 'fact'))


@case('(-) D3 the same sum and the same key count passes', 0)
def _d3c():
    return bad(d.read_aggregate_matches_fact(
        {'fact_sum': 100, 'agg_sum': 100, 'fact_keys': 169, 'agg_keys': 169}, 'agg', 'fact'))


@case('D4 a value outside the declared domain', 1)
def _d4():
    return bad(d.read_domain([{'value': 'A'}, {'value': 'Z'}], 't', 'c', ['A', 'B']))


@case('D4 the other direction: a declared value absent from the table warns', 0)
def _d4b():
    # A warning and not an error on purpose: it may be a legitimately empty category. What cannot
    # happen is nobody being told, which is what every "all values are in the domain" check does.
    p = d.read_domain([{'value': 'A'}], 't', 'c', ['A', 'B'])
    assert p and p[0].severity == 'warning'
    return bad(p)


@case('(-) D4 an exact domain in both directions reports nothing', 0)
def _d4c():
    return 1 if d.read_domain([{'value': 'A'}, {'value': 'B'}], 't', 'c', ['A', 'B']) else 0


@case('D5 the last write was a manual copy and the card does not declare it', 1)
def _d5():
    return bad(d.read_materialization({'type': 'COPY', 'author': 'someone'}, 'db.t'))


@case('(-) D5 a declared copy passes as a chain-level pending item', 0)
def _d5b():
    return bad(d.read_materialization({'type': 'COPY', 'author': 'someone'}, 'db.t',
                                      promoted=['db.t'], why='the cycle rebuilds it in the next run'))


@case('(-) D5 stalled for longer than the cycle warns and does not block', 0)
def _d5c():
    p = d.read_materialization({'type': 'QUERY', 'author': 'svc', 'service_account': True},
                               'db.t', days_stalled=9)
    assert p and p[0].severity == 'warning'
    return bad(p)


@case('D6 the composite key is not unique: every join through it duplicates', 1)
def _d6():
    return bad(d.read_composite_key({'rows': 1575, 'pairs': 1000, 'd_0': 900, 'd_1': 40},
                                    't', ['code', 'period']))


@case('(-) D6 a unique pair passes, with a warning when one column alone is enough', 0)
def _d6b():
    p = d.read_composite_key({'rows': 1000, 'pairs': 1000, 'd_0': 1000, 'd_1': 40},
                             't', ['code', 'period'])
    assert any(q.severity == 'warning' for q in p)
    return bad(p)


@case('D7 the same category spelled two ways across domains that are joined', 1)
def _d7():
    return bad(d.read_spelling({'a': ['nao'], 'b': ['não']}, 'nao'))


@case('(-) D7 one spelling across every domain reports nothing', 0)
def _d7b():
    return bad(d.read_spelling({'a': ['no'], 'b': ['no']}, 'no'))


@case('D8 a declared test that did not run', 1)
def _d8():
    return bad(d.read_tests({'m': ['t_unique']}, [{'name': 'other', 'status': 'pass'}]))


@case('D8 the other direction: a test that ran and is not declared', 1)
def _d8b():
    return bad(d.read_tests({'m': ['t_unique']},
                            [{'name': 't_unique', 'status': 'pass'},
                             {'name': 't_surprise', 'status': 'pass'}]))


@case('D8 a skipped test is not a green test', 1)
def _d8c():
    return bad(d.read_tests({'m': ['t_unique']}, [{'name': 't_unique', 'status': 'skipped'}]))


@case('(-) D8 declared and executed, matching on both sides', 0)
def _d8d():
    return bad(d.read_tests({'m': ['t_unique']}, [{'name': 't_unique', 'status': 'pass'}]))


@case('D8 the test passed over a table with 0 rows: green confirming the defect', 1)
def _d8e():
    return bad(d.read_tested_rows('dev', ['db.t'],
                                  [{'table': 'db.t', 'rows': 0, 'last_write': 1}], 2))


@case('D8 the table was written AFTER the suite: the green is about other content', 1)
def _d8f():
    return bad(d.read_tested_rows('dev', ['db.t'],
                                  [{'table': 'db.t', 'rows': 500, 'last_write': 9}], 2))


@case('(-) D8 a non-empty table written before the suite passes', 0)
def _d8g():
    return bad(d.read_tested_rows('dev', ['db.t'],
                                  [{'table': 'db.t', 'rows': 500, 'last_write': 1}], 2))


@case('D8 a run with no test at all: "0 tests" usually exits 0', 1)
def _d8h():
    return bad(d.read_run(1, 'test', 'dev', []))


@case('D8 the suite ran against production: it measures what is already there', 1)
def _d8i():
    return bad(d.read_run(1, 'test', 'prod', [{'name': 't', 'status': 'pass'}]))


@case('(-) D8 a usable run: an instant, the test subcommand, a working environment and tests', 0)
def _d8j():
    return bad(d.read_run(1, 'test', 'dev', [{'name': 't', 'status': 'pass'}]))


@case('D8 the test command pins --indirect-selection instead of leaving it implicit', 0)
def _d8k():
    cmd = d.test_command('dbt', ['b', 'a'])
    return 0 if cmd[-2:] == ['--indirect-selection', 'eager'] and cmd[3:5] == ['a', 'b'] else 1


# ------------------------------------------------------------------ rendered UI: pixels in a browser

@case('U1 a visible child spilling inside `main` is a real overflow', 1)
def _u1():
    return bad(u.read_overflow([{'selector': 'div.card', 'scrollWidth': 600, 'clientWidth': 442,
                                 'overflowX': 'visible', 'inMain': True,
                                 'culprits': [{'tag': 'TABLE', 'width': 600}]}]))


@case('(-) U1 a parked invisible tooltip inflates scrollWidth and is not a defect', 0)
def _u1b():
    # Measured: a 442px card with scrollWidth 587, the culprit a 116px tooltip at translate(471,103),
    # `visibility: hidden`. The naive probe reports it; the viewer never sees it.
    return bad(u.read_overflow([{'selector': 'div.card', 'scrollWidth': 587, 'clientWidth': 442,
                                 'overflowX': 'visible', 'inMain': True, 'culprits': []}]))


@case('(-) U1 the shell overflow is not the view\'s: outside `main` it does not block', 0)
def _u1c():
    # At 500px the shared shell forces scrollWidth 713 in any view, including the reference one.
    return bad(u.read_overflow([{'selector': 'div.shell', 'scrollWidth': 713, 'clientWidth': 500,
                                 'overflowX': 'visible', 'inMain': False,
                                 'culprits': [{'tag': 'HEADER', 'width': 713}]}], baseline=131))


@case('U2 the rendered grid drifted from the approved design', 1)
def _u2():
    return bad(u.read_grid({'columns': '1fr 1fr 1fr', 'children': 6},
                           {'columns': '2fr 1fr', 'children': 6}))


@case('(-) U2 the rendered grid matches the design', 0)
def _u2b():
    return bad(u.read_grid({'columns': '2fr 1fr', 'children': 6},
                           {'columns': '2fr 1fr', 'children': 6}))


@case('U3 32px of dead space at the base of the chart: a band reserved for nothing', 1)
def _u3():
    return bad(u.read_ink({'height': 300, 'topSlack': 4, 'bottomSlack': 32, 'widestGap': 10}))


@case('(-) U3 slack within the limit after fixing it in the primitive', 0)
def _u3b():
    return bad(u.read_ink({'height': 300, 'topSlack': 4, 'bottomSlack': 8, 'widestGap': 10}))


@case('U4 a runtime error in the console blocks: an empty render looks like no data', 1)
def _u4():
    return bad(u.read_console([{'type': 'error', 'text': 'Cannot read properties of undefined'}]))


@case('(-) U4 a warning is listed and does not block', 0)
def _u4b():
    return bad(u.read_console([{'type': 'warn', 'text': 'deprecated option'}]))


@case('U5 a component declared in the design and never rendered', 1)
def _u5():
    return bad(u.read_component_count(['kpi', 'trend'], ['kpi', 'trend', 'forest']))


@case('U5 the other direction: a component rendered and not declared', 1)
def _u5b():
    return bad(u.read_component_count(['kpi', 'trend', 'extra'], ['kpi', 'trend']))


@case('(-) U5 rendered and declared match on both sides', 0)
def _u5c():
    return bad(u.read_component_count(['kpi', 'trend'], ['trend', 'kpi']))


@case('U6 a visual change declared done with no screenshot', 1)
def _u6():
    return bad(u.read_visual_evidence({'inspected': 'legend and labels'}))


@case('U6 a screenshot with no verdict is an attachment, not a check', 1)
def _u6b():
    return bad(u.read_visual_evidence({'screenshot': 'shots/after.png'}))


@case('(-) U6 a screenshot plus what was inspected in it passes', 0)
def _u6c():
    return bad(u.read_visual_evidence({'screenshot': 'shots/after.png',
                                       'inspected': 'legend, labels and the lower bound of the CI'}))


@case('U6 an enum value that does not exist draws nothing and raises nothing', 1)
def _u6d():
    return bad(u.read_enum_option('line', {'circle', 'rect', 'roundRect', 'triangle', 'none'}))


@case('(-) U6 a valid enum value passes', 0)
def _u6e():
    return bad(u.read_enum_option('circle', {'circle', 'rect', 'roundRect', 'triangle', 'none'}))


# ------------------------------------------------------------------ extracted text: labels over language

@case('X1 a short read against a plain-text source: the extraction is losing content', 1)
def _x1():
    return bad(x.read_reading_unit(2000, 6982, source_is_markup=False))


@case('(-) X1 the same proportion against a markup source is the expected ratio', 0)
def _x1b():
    # Measured: 2,758 of 3,415 sources were HTML, the raw form 2.56x the plain text. The check
    # rejected a legitimate read of 5,025 against 6,982 -- two different units compared as one.
    return bad(x.read_reading_unit(5025, 6982, source_is_markup=True))


@case('X1 a source measuring 0 characters: a check over nothing passes', 1)
def _x1c():
    return bad(x.read_reading_unit(0, 0, source_is_markup=True))


@case('X2 a rule over free text with no hand-read sample', 1)
def _x2():
    return bad(x.read_sample(sample_size=0, false_positives=None, population=3415))


@case('X2 a sample read with the false positive count left unwritten', 1)
def _x2b():
    return bad(x.read_sample(sample_size=14, false_positives=None, population=3415))


@case('(-) X2 a sample with a high but DECLARED rate does not block', 0)
def _x2c():
    # 6 false positives in 14 read by hand. A rate that high is a number to beat, not a blocker.
    p = x.read_sample(sample_size=14, false_positives=6, population=3415)
    assert any(q.severity == 'warning' for q in p)
    return bad(p)


@case('X3 a result with no `unknown` bucket folds absence into an answer', 1)
def _x3():
    return bad(x.read_absence({'yes': 120, 'no': 880}))


@case('(-) X3 the third state present, at a usable proportion', 0)
def _x3b():
    return bad(x.read_absence({'yes': 120, 'no': 780, 'unknown': 100}))


@case('X4 the filtered result is identical to the control: the parameter is ignored', 1)
def _x4():
    return bad(x.read_filter_control(filtered=3415, control=3415, parameter='company'))


@case('(-) X4 the filter changes the result against the control', 0)
def _x4b():
    return bad(x.read_filter_control(filtered=112, control=3415, parameter='company'))


@case('X5 0 items extracted and the run came back green', 1)
def _x5():
    return bad(x.read_volume(extracted=0, attempted=3415))


@case('(-) X5 a partial extraction warns with the number and does not block', 0)
def _x5b():
    return bad(x.read_volume(extracted=1200, attempted=3415))


# ------------------------------------------------------------------ runner

def main():
    failures, negatives = [], 0
    print(f'patterns self-test: {len(CASES)} cases, no database, no browser, no network\n')
    for name, function, expected in CASES:
        if name.startswith('(-)'):
            negatives += 1
        try:
            got = function()
        except Exception as e:                        # noqa: BLE001
            got, name = -1, f'{name}  [exception: {e}]'
        mark = 'ok    ' if got == expected else 'FAILED'
        print(f'  {mark} {name:<78} (exit {got}, expected {expected})')
        if got != expected:
            failures.append(name)
    print(f'\n  {len(CASES) - len(failures)} of {len(CASES)} cases passed '
          f'({negatives} negative controls, {len(CASES) - negatives} known-bads)')
    if failures:
        print(f'  FAILED: {", ".join(failures)}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
