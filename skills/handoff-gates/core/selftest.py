# -*- coding: utf-8 -*-
"""Self-test of the core. Runs with no network, no database and no transformation tool.

**The convention, and it is mandatory for every new check.** Every check arrives with two cases:

  - a **known-bad case**, which is the real defect that made the check exist, with the number from
    the time. Without it, the check proves that it compiles, not that it catches anything;
  - a **negative control**, marked `(-)`, which is the similar and LEGITIMATE case. Without it, the
    check only proves that it rejects.

The negative control is not diligence: it is half the value. On the first run of the original
validators against real data, **half the corrections were false positives**, not false negatives --
and a false positive is the more expensive of the two, because it makes the agent undo what was
right. A validator with no negative control trains the agent to ignore it, and an ignored validator
is a checkbox with different syntax.

Run:  python core/selftest.py
"""

import io
import os
import shutil
import sys
import tempfile
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import assertions, close, gate, gate_folder, plan, registry    # noqa: E402
from core.contract import Artifact, Contract                             # noqa: E402


# ------------------------------------------------------------------ test contract (no domain)

def test_contract():
    return Contract(
        names={1: 'survey', 2: 'build', 3: 'review'},
        artifacts=[
            Artifact('Requirement', 'requirements.md', [1], [2, 3],
                     'the build implements whatever the agent remembers',
                     sections=['acceptance criteria']),
            Artifact('Track', 'tracks.md', [1], [1],
                     'the tracks become pending work only the reviewer asks for',
                     self_delivered=True),
            Artifact('Handoff', 'handoff.md', [2], [3],
                     'the review rewrites the mapping by guesswork'),
            Artifact('Number', 'measures', [1, 3], [2, 3],
                     'the number changes between stages and nobody knows why'),
            Artifact('Verdict', 'verdict.md', [3], [],
                     'the result of the review does not outlive the card'),
        ])


CONTRACT = test_contract()


# ------------------------------------------------------------------ self-test plumbing

CASES = []


def case(name, expected):
    def decorator(f):
        CASES.append((name, f, expected))
        return f
    return decorator


def silent(function, *args, **kwargs):
    """Runs swallowing the output: the self-test reports the verdict, not each case's report."""
    with redirect_stdout(io.StringIO()):
        return function(*args, **kwargs)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def card(base, ticket, stage, chain_txt, closed=None, artifacts=(), extra=''):
    d = os.path.join(base, ticket)
    lines = [f'# Card {ticket}', '',
             f'> **Stage:** {stage} of 3 - x - **Card:** {ticket}',
             f'> **Chain:** {chain_txt}',
             '> **Received:** -',
             '> **Delivering:** -']
    if closed:
        lines.append(f'> **Closed:** {closed} -- green gate')
    write(os.path.join(d, 'CONTEXT.md'), '\n'.join(lines) + '\n' + extra)
    for rel, body in artifacts:
        write(os.path.join(d, rel), body)
    return d


def full_delivery(stage, body=None):
    """The artifacts the stage delivers, all above the floor and with the required sections."""
    out = []
    for a in CONTRACT.delivers(stage):
        rel = a.file + ('/m1.sql' if a.is_folder else '')
        text = body or ('# ' + a.key + '\n\n' + '\n'.join(
            f'line {i} with real content so it clears the byte floor.' for i in range(20)))
        for term in a.sections:
            text += f'\n\n## {term}\n\ncontent.\n'
        out.append((rel, text))
    return out


# ------------------------------------------------------------------ contract: soundness

@case('a sound contract reports nothing', 0)
def _c1():
    return 1 if CONTRACT.problems() else 0


@case('an artifact nobody consumes is reported', 1)
def _c2():
    c = test_contract()
    c.artifacts.append(Artifact('Orphan', 'orphan.md', [1], [], 'nothing'))
    return 1 if any('nobody consumes' in p for p in c.problems()) else 0


@case('an artifact with no "if missing" is reported (a rule with no defect to justify it)', 1)
def _c3():
    c = test_contract()
    c.artifacts.append(Artifact('Vague', 'vague.md', [1], [2], ''))
    return 1 if any('if missing' in p for p in c.problems()) else 0


@case('the same stage writing and consuming without declaring self-delivery is reported', 1)
def _c4():
    c = test_contract()
    c.artifacts.append(Artifact('False', 'false.md', [2], [2], 'nothing'))
    return 1 if any('both writes and consumes' in p for p in c.problems()) else 0


@case('(-) a DECLARED self-delivery is not reported', 0)
def _c5():
    return 1 if any('tracks.md' in p for p in CONTRACT.problems()) else 0


@case('(-) an artifact of the last stage with no consumer is not reported', 0)
def _c6():
    return 1 if any('verdict.md' in p for p in CONTRACT.problems()) else 0


@case('the generated table has one row per artifact', 0)
def _c7():
    rows = CONTRACT.markdown_table().splitlines()
    return 0 if len(rows) == len(CONTRACT.artifacts) + 2 else 1


@case('an artifact written by two stages shows up as such in the table, not as one stage\'s', 0)
def _c8():
    row = [x for x in CONTRACT.markdown_table().splitlines() if '**Number**' in x][0]
    return 0 if 'all of them' in row or ('survey' in row and 'review' in row) else 1


# ------------------------------------------------------------------ chain parser

@case('a chain broken across two quote lines is read whole', 0)
def _d1():
    chain = gate.chain_from_text('> **Chain:** CARD-8001 (a) ->\n> CARD-8002 (b) -> CARD-8003 (c)\n')
    return 0 if chain == {1: 'CARD-8001', 2: 'CARD-8002', 3: 'CARD-8003'} else 1


@case('(-) the parser stops at the next header field, it does not swallow the rest', 0)
def _d2():
    chain = gate.chain_from_text('> **Chain:** CARD-8001 (a) -> CARD-8002 (b)\n'
                                 '> **Received:** CARD-9999/handoff.md\n')
    return 0 if chain == {1: 'CARD-8001', 2: 'CARD-8002'} else 1


@case('the position in the line is the stage, even with the current stage in bold', 0)
def _d3():
    chain = gate.chain_from_text('> **Chain:** A-1 (a) -> **B-2 (b)** -> C-3 (c)')
    return 0 if chain == {1: 'A-1', 2: 'B-2', 3: 'C-3'} else 1


# ------------------------------------------------------------------ gate_folder

def _with_folder(f):
    base = tempfile.mkdtemp(prefix='hg_core_')
    try:
        return f(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def _errors(findings, code=None):
    return [f for f in findings
            if f.severity == 'error' and (code is None or f.code == code)]


@case('P1 reports a contract artifact that is missing', 1)
def _p1():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)')
        return 1 if _errors(gate_folder.run(d, CONTRACT, 1), 'P1') else 0
    return _with_folder(body)


@case('P1 reports an artifact that exists but is a header with no content', 1)
def _p1b():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)',
                 artifacts=[(a.file + ('/m.sql' if a.is_folder else ''), '# just the title\n')
                            for a in CONTRACT.delivers(1)])
        return 1 if _errors(gate_folder.run(d, CONTRACT, 1), 'P1') else 0
    return _with_folder(body)


# The per-artifact floor was born from a false positive measured on 2026-09-06, when wiring this core
# into the job application chain: a complete `job.json`, with the four fields P3 charges for, is 380
# bytes and failed the general floor of 400. A false positive is the more expensive of the two
# errors -- there it would have told the agent to pad an identity record just to pass the gate.


@case('(-) an artifact with its own floor passes below the general floor', 0)
def _p1d():
    def body(base):
        contract = Contract(names={1: 'a', 2: 'b'}, artifacts=[
            Artifact('Record', 'record.json', [1], [2], 'stage 2 does not know what this is about',
                     min_bytes=200)])
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)',
                 artifacts=[('record.json', '{"id": 1}' + ' ' * 240)])
        return 1 if _errors(gate_folder.run(d, contract, 1), 'P1') else 0
    return _with_folder(body)


@case('its own floor is still a floor: below it the artifact fails', 1)
def _p1e():
    def body(base):
        contract = Contract(names={1: 'a', 2: 'b'}, artifacts=[
            Artifact('Record', 'record.json', [1], [2], 'stage 2 does not know what this is about',
                     min_bytes=200)])
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', artifacts=[('record.json', '{}')])
        return 1 if _errors(gate_folder.run(d, contract, 1), 'P1') else 0
    return _with_folder(body)


@case('(-) a complete delivery above the floor passes clean', 0)
def _p1c():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', artifacts=full_delivery(1))
        return 1 if _errors(gate_folder.run(d, CONTRACT, 1)) else 0
    return _with_folder(body)


@case('P2 reports an unchecked box in a gate section', 1)
def _p2():
    text = '# Card\n\n## Stage gate\n\n- [x] done\n- [ ] not done\n'
    return 1 if gate_folder.p2_boxes(text, 'x') else 0


@case('(-) P2 does not report a box under "Next steps": declared pending work is not a block', 0)
def _p2b():
    text = '# Card\n\n## Next steps\n\n- [ ] consider a future improvement\n'
    return 1 if gate_folder.p2_boxes(text, 'x') else 0


@case('P3 reports an artifact delivered without its required section', 1)
def _p3():
    def body(base):
        artifacts = [(a.file + ('/m.sql' if a.is_folder else ''), 'x' * 900)
                     for a in CONTRACT.delivers(1)]
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', artifacts=artifacts)
        return 1 if _errors(gate_folder.run(d, CONTRACT, 1), 'P3') else 0
    return _with_folder(body)


@case('P4 reports a context with no chain block', 1)
def _p4():
    return 1 if _errors(gate_folder.p4_context('# Card\n\n> **Stage:** 1 of 3\n')) else 0


@case('P5 reports a leftover placeholder in a contract artifact', 1)
def _p5():
    def body(base):
        artifacts = full_delivery(1)
        artifacts = [(rel, txt + '\n\nTODO: fill in the source\n') for rel, txt in artifacts]
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', artifacts=artifacts)
        return 1 if _errors(gate_folder.run(d, CONTRACT, 1), 'P5') else 0
    return _with_folder(body)


@case('(-) P5 does not confuse the word "todo" in prose with the TODO marker', 0)
def _p5b():
    # A real false positive of this kit: the check rejected a legitimate field contract whose
    # sentence was "todo filtro que o painel oferece" -- "todo" is ordinary Portuguese for "every",
    # and the repository was written in Portuguese. It was the worked example that caught it, not the
    # self-test, and that is why the case lives here. The English equivalent exercises the same rule:
    # the marker is matched case-SENSITIVELY, so a lowercase "todo" in prose must not fire.
    def body(base):
        artifacts = [(rel, txt + '\n\nThe todo list of the next stage lives in its own card.\n')
                     for rel, txt in full_delivery(1)]
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', artifacts=artifacts)
        return 1 if _errors(gate_folder.run(d, CONTRACT, 1), 'P5') else 0
    return _with_folder(body)


@case('P5 reports a delimited marker made of a common word (`<fill in>`)', 1)
def _p5c():
    def body(base):
        artifacts = [(rel, txt + '\n\n| source | <fill in> |\n')
                     for rel, txt in full_delivery(1)]
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', artifacts=artifacts)
        return 1 if _errors(gate_folder.run(d, CONTRACT, 1), 'P5') else 0
    return _with_folder(body)


@case('P6 reports a `Received:` pointing at a file that does not exist', 1)
def _p6():
    def body(base):
        d = card(base, 'T-2', 2, 'T-1 (a) -> T-2 (b)')
        text = gate_folder.read_file(os.path.join(d, 'CONTEXT.md')).replace(
            '> **Received:** -', '> **Received:** T-1/handoff.md')
        write(os.path.join(d, 'CONTEXT.md'), text)
        return 1 if _errors(gate_folder.p6_received(d, text, lambda t: os.path.join(base, t)),
                            'P6') else 0
    return _with_folder(body)


@case('(-) P6 accepts `Received:` when the file exists in the deliverer\'s folder', 0)
def _p6b():
    def body(base):
        card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)',
             artifacts=[('handoff.md', 'x' * 900)])
        d = card(base, 'T-2', 2, 'T-1 (a) -> T-2 (b)')
        text = '> **Received:** T-1/handoff.md'
        return 1 if gate_folder.p6_received(d, text, lambda t: os.path.join(base, t)) else 0
    return _with_folder(body)


# ------------------------------------------------------------------ defect registry

REGISTRY = """# Registry

| ID | Source | Found by | Defect | Measured number | State | Remedy |
|---|---|---|---|---|---|---|
| DEF-001 | 2 | 3 | a column promised in the contract never reached the fact table | 44 columns in 7 tables | open | - |
| DEF-002 | 2 | 3 | staging with no downstream model at all | 3 staging, 0 consumers | fixed | no check |
| DEF-003 | 1 | 3 | the band cut was not settled in the requirement | 4 diverging derivations | fixed | no check |
"""


@case('an `open` defect whose source equals the stage blocks the close', 1)
def _r1():
    def body(base):
        p = os.path.join(base, 'reg.md')
        write(p, REGISTRY)
        return silent(registry.report, p, 2, False)
    return _with_folder(body)


@case('an `open` defect sourced at N-1 blocks the intake of stage N', 1)
def _r2():
    def body(base):
        p = os.path.join(base, 'reg.md')
        write(p, REGISTRY)
        return silent(registry.report, p, 3, True)
    return _with_folder(body)


@case('(-) a `fixed` defect is listed and does not block', 0)
def _r3():
    def body(base):
        p = os.path.join(base, 'reg.md')
        write(p, REGISTRY.replace('| open |', '| fixed |'))
        return silent(registry.report, p, 2, False)
    return _with_folder(body)


@case('(-) a defect from another source does not block this stage', 0)
def _r4():
    def body(base):
        p = os.path.join(base, 'reg.md')
        write(p, REGISTRY)
        return silent(registry.report, p, 3, False)     # source 3 is not in the table
    return _with_folder(body)


@case('a defect with no measured number is reported: with no number there is no telling if it came back', 1)
def _r5():
    row = '| DEF-009 | 2 | 3 | something went wrong | - | open | - |\n'
    _, problems = registry.read_text(REGISTRY + row)
    return 1 if any('no measured number' in p for p in problems) else 0


@case('a state outside the four declared ones is reported', 1)
def _r6():
    row = '| DEF-010 | 2 | 3 | something | 12 rows | resolved | - |\n'
    _, problems = registry.read_text(REGISTRY + row)
    return 1 if any('is not one of' in p for p in problems) else 0


# ---- `deferred`: deferring only counts when declared AND with a deadline. Both ways of deferring
# without commitment go back to blocking, otherwise `deferred` becomes a synonym for `open` wearing a
# resolved face.

def _with_registry(text, stage=2, intake=False, today='2026-08-13'):
    def body(base):
        p = os.path.join(base, 'reg.md')
        write(p, text)
        return silent(registry.report, p, stage, intake, today)
    return _with_folder(body)


DEFERRED = ('| DEF-020 | 2 | 3 | the chain builds empty in the pipeline environment | 0 rows | deferred '
            '| {remedy} |\n')


@case('`deferred` with no deadline keeps blocking: deferring with no date is silencing', 1)
def _r7():
    # The `open` row of REGISTRY becomes `fixed` in all of these cases: without that they would be
    # green because of the old block, not because of the state being exercised.
    return _with_registry(REGISTRY.replace('| open |', '| fixed |')
                          + DEFERRED.format(remedy='architecture decision pending'))


@case('`deferred` with an EXPIRED deadline blocks again', 1)
def _r8():
    return _with_registry(REGISTRY.replace('| open |', '| fixed |')
                          + DEFERRED.format(remedy='owner: analyst, review by 2026-08-01'))


@case('(-) `deferred` with a live deadline warns and releases', 0)
def _r9():
    return _with_registry(REGISTRY.replace('| open |', '| fixed |')
                          + DEFERRED.format(remedy='owner: analyst, review by 2026-09-30'))


@case('(-) an EXAMPLE row inside a code block does not become a defect', 0)
def _r10():
    # Real case: while documenting the format of `deferred`, the example row inside a fenced block was
    # read as a defect sourced at stage 2 and started blocking every stage 2.
    text = (REGISTRY.replace('| open |', '| fixed |')
            + '\n```\n| DEF-0xx | 2 | 3 | format example | n | open | |\n```\n')
    return _with_registry(text)


# ---- an ID minted twice: two parallel sessions on the same checkout read the same `max(id)`.

DUPLICATE = ('| DEF-021 | 1 | 1 | the analysis tracks were not run | 2 cases in 5 days '
             '| documented | P1/P3 |\n'
             '| DEF-021 | 2 | 3 | a named value never reached the aggregate | 5,502.00 | fixed '
             '| recompute query |\n')


@case('an ID minted twice is reported', 1)
def _r11():
    return _with_registry(REGISTRY.replace('| open |', '| fixed |') + DUPLICATE)


@case('the collision is reported even at the intake of stage 1, which has no earlier source', 1)
def _r12():
    return _with_registry(REGISTRY.replace('| open |', '| fixed |') + DUPLICATE,
                          stage=1, intake=True)


@case('(-) distinct IDs from the same source do not report a collision', 0)
def _r13():
    text = (REGISTRY.replace('| open |', '| fixed |')
            + '| DEF-021 | 2 | 3 | one defect | 1 case | fixed | x |\n'
              '| DEF-022 | 2 | 3 | another defect | 2 cases | fixed | y |\n')
    return _with_registry(text)


@case('(-) the same ID repeated INSIDE a code block does not collide', 0)
def _r14():
    text = (REGISTRY.replace('| open |', '| fixed |')
            + '| DEF-021 | 2 | 3 | one defect | 1 case | fixed | x |\n'
            + '\n```\n| DEF-021 | 2 | 3 | format example | n | open | |\n```\n')
    return _with_registry(text)


@case('(-) the same ID repeated inside a ~~~ block does not collide', 0)
def _r15():
    text = (REGISTRY.replace('| open |', '| fixed |')
            + '| DEF-021 | 2 | 3 | one defect | 1 case | fixed | x |\n'
            + '\n~~~\n| DEF-021 | 2 | 3 | format example | n | open | |\n~~~\n')
    return _with_registry(text)


@case('a ``` line inside a ~~~ block does not close it: the real collision after it is caught', 1)
def _r16():
    text = (REGISTRY.replace('| open |', '| fixed |')
            + '\n~~~\n```\n| DEF-021 | 2 | 3 | format example | n | open | |\n~~~\n'
            + DUPLICATE)
    return _with_registry(text)


@case('the collision names the line of each row', 0)
def _r17():
    defects, _ = registry.read_text(REGISTRY + DUPLICATE)
    lines = [d.line for d in defects if d.ident == 'DEF-021']
    buf = io.StringIO()
    with redirect_stdout(buf):
        registry.report_duplicates(defects)
    return 0 if lines == [8, 9] and 'line 8' in buf.getvalue() and 'line 9' in buf.getvalue() else 1


@case('the standalone ID check exits 1 on a collision (pre-commit, CI)', 1)
def _r18():
    def body(base):
        p = os.path.join(base, 'reg.md')
        write(p, REGISTRY + DUPLICATE)
        return silent(registry.main, [p])
    return _with_folder(body)


@case('(-) the standalone ID check passes a registry with unique IDs', 0)
def _r19():
    def body(base):
        p = os.path.join(base, 'reg.md')
        write(p, REGISTRY)
        return silent(registry.main, [p])
    return _with_folder(body)


@case('the standalone ID check aborts on a missing registry instead of passing it as clean', 2)
def _r20():
    return _with_folder(lambda base: silent(registry.main, [os.path.join(base, 'nope.md')]))


# ------------------------------------------------------------------ assertions for one change

def _check():
    return assertions.Check(out=lambda *a, **k: None)


@case('a case whose filter matched nothing is FAILED, never OK', 1)
def _a1():
    t = _check()
    return 1 if t.case('x', [], 'account') == assertions.FAILED else 0


@case('(-) an optional case that matched nothing is SKIPPED and does not fail the verdict', 0)
def _a2():
    t = _check()
    t.universe('u', 3)
    skipped = t.case('x', [], 'account', required=False) == assertions.SKIPPED
    return 0 if skipped and t.verdict() == 0 else 1


@case('an empty universe fails, and "none wrong" over 0 rows fails with it', 1)
def _a3():
    t = _check()
    t.universe('u', 0)
    t.none('n', [], 0)
    return 1 if t.failures() == 2 else 0


@case('a run that never asserted its universe fails the verdict', 1)
def _a4():
    t = _check()
    t.case('x', ['a'], 'a')
    return t.verdict()


@case('a known exception whose number moved is FAILED, in either direction', 1)
def _a5():
    t = _check()
    up = t.pending('p', 3, 2, 'decision open')
    down = t.pending('p', 1, 2, 'decision open')
    return 1 if up == down == assertions.FAILED else 0


@case('a known exception with no reason is FAILED', 1)
def _a6():
    return 1 if _check().pending('p', 2, 2, ' ') == assertions.FAILED else 0


@case('(-) a known exception at exactly the declared number is PENDING and does not fail', 0)
def _a7():
    t = _check()
    t.universe('u', 7)
    pending = t.pending('p', 2, 2, 'decision open') == assertions.PENDING
    return 0 if pending and t.verdict() == 0 else 1


@case('an item with no reference and no declared absence fails', 1)
def _a8():
    return 1 if _check().reference('R20', '') == assertions.FAILED else 0


@case('`no reference:` with no reason fails', 1)
def _a9():
    return 1 if _check().reference('R20', 'No reference:  ') == assertions.FAILED else 0


@case('(-) a declared absence with a reason is a deliverable', 0)
def _a10():
    return 0 if _check().reference('R99', 'no reference: not decided yet') == assertions.OK else 1


@case('pre-flight names a missing file and an empty one', 1)
def _a11():
    def body(base):
        empty = os.path.join(base, 'empty.db')
        write(empty, '')
        missing = assertions.preflight([empty, os.path.join(base, 'nope.db')], out=lambda *a: None)
        return 1 if len(missing) == 2 else 0
    return _with_folder(body)


@case('(-) pre-flight passes a file that exists and has content', 0)
def _a12():
    def body(base):
        p = os.path.join(base, 'data.db')
        write(p, 'x')
        return 1 if assertions.preflight([p], out=lambda *a: None) else 0
    return _with_folder(body)


@case('the impact table groups before -> after with rows and value', 0)
def _a13():
    pairs = _check().impact([('billing', 'account', 45.0), ('billing', 'account', 15.0),
                             ('other', None, 5.0)])
    return 0 if pairs == {('billing', 'account'): (2, 60.0), ('other', None): (1, 5.0)} else 1


# ------------------------------------------------------------------ the planning stage: N

def _n(environ, env_text=None):
    def body(base):
        env = os.path.join(base, '.env')
        if env_text is not None:
            write(env, env_text)
        return plan.max_hypotheses(environ, env)
    return _with_folder(body)


@case('(-) with no variable and no .env, N is 3', 0)
def _n1():
    return 0 if _n({}) == 3 else 1


@case('(-) HANDOFF_GATES_MAX_HYPOTHESES=5 in the environment sets N to 5', 0)
def _n2():
    return 0 if _n({plan.VARIABLE: '5'}) == 5 else 1


@case('(-) N can come from .env, and the environment wins over it', 0)
def _n3():
    env = f'# budget\nexport {plan.VARIABLE}="4"\n'
    return 0 if _n({}, env) == 4 and _n({plan.VARIABLE: '6'}, env) == 6 else 1


@case('an invalid N fails naming the variable, never falling back to 3', 1)
def _n4():
    raised = 0
    for raw in ('abc', '0', '-1', '2.5', ''):
        try:
            _n({plan.VARIABLE: raw})
        except ValueError as e:
            raised += plan.VARIABLE in str(e)
    return 1 if raised == 5 else 0


@case('an invalid N in .env fails too, naming the file', 1)
def _n5():
    try:
        _n({}, f'{plan.VARIABLE}=three\n')
    except ValueError as e:
        return 1 if '.env' in str(e) else 0
    return 0


# ------------------------------------------------------------------ the planning stage: hypotheses

PLAN_OK = """# Plan

> **Plan approved:** 2026-11-20 by the requester

## Requested items

| Item | Measured | Source | Proposed fix |
|---|---|---|---|
| 1.1 | 13.9 against 12.4 in the sheet | ticket table | closed tickets only |
| 2.0 | 3 tickets above the weeks | week boundary | assign by close date |

## Tests

1. baseline: a closed month against the reference, tolerance 0.05
2. the grain is unique

## Validation cost

2 queries, 1.3 GB scanned, 4 minutes
"""

ALL, CLOSED, MEDIAN, P90 = 'mean all', 'mean closed', 'median', 'p90'


def _log(rows, extra=''):
    table = '\n'.join(f'| {i} | {rule} | {kind} | {got} | 12.40 |'
                      for i, (rule, kind, got) in enumerate(rows, 1))
    return ('# Hypotheses\n\nTolerance: 0.05\n\n| # | Rule | Kind | Obtained | Reference |\n'
            '|---|---|---|---|---|\n' + table + '\n' + extra)


def _stage(rows, n=3, closing=False, plan_text=None, code=False, files=(), extra=''):
    """Exit of plan.check_folder over a folder written for the case."""
    def body(base):
        write(os.path.join(base, plan.LOG), _log(rows, extra))
        if plan_text is not None:
            write(os.path.join(base, plan.PLAN), plan_text)
        if code:
            write(os.path.join(base, 'code', 'model.sql'), 'select 1\n')
        for rel, text in files:
            write(os.path.join(base, rel), text)
        return plan.check_folder(base, n, closing, out=lambda *a: None)
    return _with_folder(body)


THREE_MISSES = [(ALL, 'rule', '13.90'), (CLOSED, 'rule', '12.90'), (MEDIAN, 'rule', '11.80')]


@case('an attempt that does not say `rule` or `fix` is reported', 1)
def _h1():
    return _stage([(ALL, 'rule', '13.90'), (CLOSED, 'retry', '12.40')])


@case('(-) fixes inside a rule already tried do not spend the budget', 0)
def _h2():
    return _stage([(ALL, 'rule', '13.90'), (ALL, 'fix', '13.60'), (CLOSED, 'rule', '12.70'),
                   (CLOSED, 'fix', '12.60'), (MEDIAN, 'rule', '12.40')])


@case('a `fix` of a rule not tried before is a logic change, and is reported', 1)
def _h3():
    return _stage([(ALL, 'rule', '13.90'), (CLOSED, 'fix', '12.40')])


@case('a fourth rule with N=3 is reported, even when it matches', 1)
def _h4():
    return _stage(THREE_MISSES + [(P90, 'rule', '12.40')])


@case('(-) the same four rules pass with N=5', 0)
def _h5():
    return _stage(THREE_MISSES + [(P90, 'rule', '12.40')], n=5)


@case('N rules, none matched and no stop report: the agent did not stop', 1)
def _h6():
    return _stage(THREE_MISSES)


@case('(-) N rules, none matched, stop report written by --stop: stopped correctly', 0)
def _h7():
    def body(base):
        write(os.path.join(base, plan.LOG), _log(THREE_MISSES))
        quiet = lambda *a: None                       # noqa: E731
        plan.write_stop(base, 3, quiet)
        report = open(os.path.join(base, plan.STOP), encoding='utf-8').read()
        ok = '| median | 11.80 | 12.40 | -0.60 |' in report
        return plan.check_folder(base, 3, out=quiet) if ok else 1
    return _with_folder(body)


@case('a stop report that does not cover every rule tried is reported', 1)
def _h8():
    return _stage(THREE_MISSES, files=[(plan.STOP, '| mean all | 13.90 | 12.40 | +1.50 |\n')])


@case('(-) the requester\'s answer opens a new budget', 0)
def _h9():
    answer = ('\n**Requester answered:** 2026-11-21 count reopened tickets once\n\n'
              '| 4 | p90 | rule | 12.40 | 12.40 |\n')
    return _stage(THREE_MISSES, extra=answer)


@case('`Requester answered:` with no answer is reported', 1)
def _h10():
    return _stage(THREE_MISSES, extra='\n**Requester answered:** 2026-11-21\n\n'
                                      '| 4 | p90 | rule | 12.40 | 12.40 |\n')


@case('a log with no attempt and no declared absence of reference fails', 1)
def _h11():
    return _stage([])


@case('(-) `no reference: <reason>` is a deliverable', 0)
def _h12():
    return _stage([], extra='\nno reference: the indicator is new, nobody computes it today\n')


@case('at close, a round still searching fails the stage', 1)
def _h13():
    return _stage([(ALL, 'rule', '13.90')], closing=True, plan_text=PLAN_OK, code=True)


@case('--stop refuses when a rule matched: there is nothing to stop', 1)
def _h14():
    def body(base):
        write(os.path.join(base, plan.LOG), _log([(ALL, 'rule', '12.40')]))
        return plan.write_stop(base, 3, lambda *a: None)
    return _with_folder(body)


# ------------------------------------------------------------------ the planning stage: plan and code

UNAPPROVED = PLAN_OK.replace('> **Plan approved:** 2026-11-20 by the requester', '')
MATCHED = [(ALL, 'rule', '12.40')]


@case('code next to a plan nobody approved fails', 1)
def _g1():
    return _stage(MATCHED, plan_text=UNAPPROVED, code=True)


@case('(-) a plan waiting for approval, with no code yet, passes', 0)
def _g2():
    return _stage(MATCHED, plan_text=UNAPPROVED)


@case('(-) approved plan, code and a matched rule close green', 0)
def _g3():
    return _stage(MATCHED, closing=True, plan_text=PLAN_OK, code=True)


@case('an approval line inside a code block does not approve', 1)
def _g4():
    return _stage(MATCHED, plan_text=UNAPPROVED + '\n```\n> **Plan approved:** 2026-11-20 by x\n```\n',
                  code=True)


@case('requested items in a numbering of its own (1, 2) are reported', 1)
def _g5():
    return _stage(MATCHED, plan_text=PLAN_OK.replace('| 1.1 |', '| 1 |').replace('| 2.0 |', '| 2 |'))


@case('a requested item with no source is reported', 1)
def _g6():
    return _stage(MATCHED, plan_text=PLAN_OK.replace('| ticket table |', '| - |'))


@case('tests that do not start with the baseline are reported', 1)
def _g7():
    text = PLAN_OK.replace('1. baseline: a closed month against the reference, tolerance 0.05\n', '')
    return _stage(MATCHED, plan_text=text)


@case('a validation cost with no number is reported', 1)
def _g8():
    return _stage(MATCHED, plan_text=PLAN_OK.replace('2 queries, 1.3 GB scanned, 4 minutes',
                                                     'cheap'))


@case('a reply to the requester before the implementation fails', 1)
def _g9():
    return _stage(MATCHED, plan_text=UNAPPROVED, files=[(plan.REPLY, 'Done, the numbers match.\n')])


@case('(-) a question that blocks a phase goes out at once', 0)
def _g10():
    reply = 'Blocking question (phase: plan): are reopened tickets counted once or twice?\n'
    return _stage(MATCHED, plan_text=UNAPPROVED, files=[(plan.REPLY, reply)])


@case('(-) the reply after the implementation passes', 0)
def _g11():
    return _stage(MATCHED, plan_text=PLAN_OK, code=True, files=[(plan.REPLY, 'Done.\n')])


# ------------------------------------------------------------------ the closing loop

def _gate(base):
    return gate.Gate(CONTRACT, base, out=lambda *a, **k: None)


@case('a green close WITHOUT the declaration does not end the stage', 1)
def _f1():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', artifacts=full_delivery(1))
        return silent(_gate(base).finish, d, 1, 0, False)
    return _with_folder(body)


@case('(-) with the declaration, the close ends the stage and releases the next one', 0)
def _f2():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', closed='2026-08-13',
                 artifacts=full_delivery(1))
        return silent(_gate(base).finish, d, 1, 0, False)
    return _with_folder(body)


@case('intake fails when the previous stage did not DECLARE, even with the artifact in place', 1)
def _f3():
    def body(base):
        card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', artifacts=full_delivery(1))
        d2 = card(base, 'T-2', 2, 'T-1 (a) -> T-2 (b)')
        return silent(_gate(base).intake, d2, 2)
    return _with_folder(body)


@case('(-) intake accepts when the previous stage declared and delivered', 0)
def _f4():
    def body(base):
        card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', closed='2026-08-13',
             artifacts=full_delivery(1))
        d2 = card(base, 'T-2', 2, 'T-1 (a) -> T-2 (b)')
        return silent(_gate(base).intake, d2, 2)
    return _with_folder(body)


REGISTRY_HEADER = ('| ID | Source | Found by | Defect | Measured number | State | Remedy |\n'
                   '|---|---|---|---|---|---|---|\n')


def _intake_with_registry(base, rows):
    """Intake of stage 2 against a CONTROLLED registry, written for this case."""
    p = os.path.join(base, 'reg.md')
    write(p, '# controlled registry\n\n' + REGISTRY_HEADER + rows)
    card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', closed='2026-08-13',
         artifacts=full_delivery(1))
    d2 = card(base, 'T-2', 2, 'T-1 (a) -> T-2 (b)')
    g = gate.Gate(CONTRACT, base, registry_file=p, out=lambda *a, **k: None)
    return silent(g.intake, d2, 2)


@case('(-) intake against a controlled registry with NO defects passes', 0)
def _f4b():
    # The gate reads the GLOBAL registry, not the one in the card folder. Without being able to
    # inject a controlled one, this suite would measure the real state of today's file -- and a defect
    # correctly recorded by a real card would turn the self-test red. Recording a defect must not
    # break the gate.
    return _with_folder(lambda base: _intake_with_registry(base, ''))


@case('intake fails with an open defect in the previous stage', 1)
def _f4c():
    # The negative control of the isolation itself: without this case, swapping the controlled
    # registry for a nonexistent path would go unnoticed, and the check would be SWITCHED OFF inside
    # the self-test.
    return _with_folder(lambda base: _intake_with_registry(
        base, '| DEF-901 | 1 | 2 | synthetic defect sourced at stage 1 | 1 case | open | - |\n'))


@case('intake fails when a contract artifact is missing from the writer\'s folder', 1)
def _f5():
    def body(base):
        card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', closed='2026-08-13')
        d2 = card(base, 'T-2', 2, 'T-1 (a) -> T-2 (b)')
        return silent(_gate(base).intake, d2, 2)
    return _with_folder(body)


@case('a chain that does not reach the next stage fails the close', 1)
def _f6():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a)', artifacts=full_delivery(1))
        return silent(_gate(base).next_would_receive, d, 1)
    return _with_folder(body)


@case('(-) the last stage of the chain really ends: nothing to release', 0)
def _f7():
    def body(base):
        d = card(base, 'T-3', 3, 'T-1 (a) -> T-2 (b) -> T-3 (c)')
        return silent(_gate(base).next_would_receive, d, 3)
    return _with_folder(body)


@case('`--close` writes the declaration into the context, and it is read back', 0)
def _f8():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', artifacts=full_delivery(1))
        g = _gate(base)
        silent(g.finish, d, 1, 0, False, True)
        return 0 if g.declared_close(d) else 1
    return _with_folder(body)


# ------------------------------------------- one folder for several stages: the mark carries the number
#
# Known-bad: in the job application chain the six stages write in the SAME folder (the posting's
# folder), because the folder is the item travelled and not the stage. With the mark carrying no
# number, the declaration of stage 1 answered for all of them: the intake of stages 2 to 6 found
# `Closed:` and took the previous close as proven, which is the check that ENDS a stage. Six stages,
# one declaration, five boundaries passing for free.


@case('a numbered mark: the close of stage 1 does not answer for stage 2', 0)
def _f9():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-1 (b)')
        with open(os.path.join(d, 'CONTEXT.md'), 'a', encoding='utf-8') as f:
            f.write(chr(10) + '> **Closed stage 1:** 2026-09-06 -- green gate' + chr(10))
        g = _gate(base)
        return 0 if (g.declared_close(d, 1) == '2026-09-06'
                     and g.declared_close(d, 2) is None) else 1
    return _with_folder(body)


@case('(-) a mark with NO number still answers for any stage (one folder per stage)', 0)
def _f10():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a) -> T-2 (b)', closed='2026-08-13')
        g = _gate(base)
        return 0 if (g.declared_close(d) == '2026-08-13'
                     and g.declared_close(d, 2) == '2026-08-13') else 1
    return _with_folder(body)


@case('`--close` with a per-stage mark writes the stage number into the declaration', 0)
def _f11():
    def body(base):
        d = card(base, 'T-1', 2, 'T-1 (a) -> T-1 (b) -> T-1 (c)',
                 artifacts=full_delivery(2))
        g = gate.Gate(CONTRACT, base, out=lambda *a, **k: None, mark_per_stage=True)
        silent(g.finish, d, 2, 0, False, True)
        text = open(os.path.join(d, 'CONTEXT.md'), encoding='utf-8').read()
        return 0 if ('**Closed stage 2:**' in text
                     and g.declared_close(d, 1) is None) else 1
    return _with_folder(body)


# ------------------------------------------------------------------ session close

LOG = """# Session log

## 2026-08-13

Repos: example

Hours: 3h logged
Delivery: report reviewed with the analyst

Done: {filler}
"""


@case('F2 reports a card closed with no entry for the day in the log', 1)
def _s1():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a)', closed='2026-08-13')
        write(os.path.join(d, 'session_log.md'), '# Log\n\n## 2026-08-01\n\nsomething\n')
        return silent(close.report, d, '2026-08-13')
    return _with_folder(body)


@case('(-) the day\'s entry with a subsection is not truncated at the first `###`', 0)
def _s2a():
    """Known-bad case until 2026-09-04, found in the core's first real consumer.

    `entry_for_day` computed the heading level as `len(line) - len(line.lstrip())` -- the
    INDENTATION, not the level. Since a markdown heading is never indented, that returned 0 for every
    line and the cut at "the next heading of equal or higher level" stopped at the first `###` INSIDE
    the entry. F2 then rejected the entry as "a header, not an audit trail": the gate refused exactly
    the well-recorded session, and accepted the badly recorded one that uses no subsection.

    The self-test did not catch it because every case came from the origin system, where the day's
    entry is running prose. A generic function needs a case in the shape the CONSUMER uses.
    """
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a)')
        # The subsection comes BEFORE the filler: if the cut goes wrong again, what is left is only
        # the day's heading and the case turns red on size.
        log = LOG.format(filler='x' * 600).replace(
            'Done: ', '### What was done\n\nDone: ')
        write(os.path.join(d, 'session_log.md'), log)
        return silent(close.report, d, '2026-08-13')
    return _with_folder(body)


@case('the day\'s entry stops at the next day, it does not swallow the whole log', 0)
def _s2b():
    """The control for the case above: the cut has to keep existing.

    Without this pair, "never cut" would pass as a fix -- and one day's entry would carry the next
    day's declarations, which would make F3 accept silence."""
    def body(base):
        log = LOG.format(filler='x' * 600) + '\n## 2026-08-14\n\nHours: 9h logged\n'
        assert 'Hours: 9h' not in close.entry_for_day(log, '2026-08-13')
        d = card(base, 'T-1', 1, 'T-1 (a)')
        write(os.path.join(d, 'session_log.md'), log)
        return silent(close.report, d, '2026-08-13')
    return _with_folder(body)


@case('F3 reports a day entry with no declared decision', 1)
def _s2():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a)', closed='2026-08-13')
        write(os.path.join(d, 'session_log.md'),
              LOG.format(filler='x' * 600).replace('Hours: 3h logged\n', ''))
        return silent(close.report, d, '2026-08-13')
    return _with_folder(body)


@case('(-) "not logging, with a reason" also passes: the script requires the answer, not one of them', 0)
def _s3():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a)')
        write(os.path.join(d, 'session_log.md'),
              LOG.format(filler='x' * 600).replace(
                  'Hours: 3h logged', 'Hours: not logging -- the card is still in validation'))
        return silent(close.report, d, '2026-08-13')
    return _with_folder(body)


@case('F1 reports a declared close with pending work declared in the same file', 1)
def _s4():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a)', closed='2026-08-13',
                 extra='\n## Current Status\n\nPending: regenerate the report\n')
        write(os.path.join(d, 'session_log.md'), LOG.format(filler='x' * 600))
        return silent(close.report, d, '2026-08-13')
    return _with_folder(body)


@case('(-) F1 does not confuse the status legend with real pending work', 0)
def _s5():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a)', closed='2026-08-13',
                 extra='\n> **Legend:** pending - in progress - done - blocked\n')
        write(os.path.join(d, 'session_log.md'), LOG.format(filler='x' * 600))
        return silent(close.report, d, '2026-08-13')
    return _with_folder(body)


@case('(-) F1 does not confuse a later phase marked `pending` in a table with a contradiction', 0)
def _s6():
    def body(base):
        d = card(base, 'T-1', 1, 'T-1 (a)', closed='2026-08-13',
                 extra='\n| Phase | Status |\n|---|---|\n| Analysis | done |\n'
                       '| Delivery | pending |\n')
        write(os.path.join(d, 'session_log.md'), LOG.format(filler='x' * 600))
        return silent(close.report, d, '2026-08-13')
    return _with_folder(body)


# ------------------------------------------------------------------ runner

def main():
    failures, negatives = [], 0
    print(f'core self-test: {len(CASES)} cases, no network and no database\n')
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
