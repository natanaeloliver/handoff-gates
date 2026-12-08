# -*- coding: utf-8 -*-
"""The planning stage: a budget of hypotheses against the reference, and an approved plan before code.

**Why a budget.** When the number a stage produces does not match the requester's reference, the
cheap move is to try one more business rule, then another, until one lands on the number. Past a few
rules that is no longer reproducing the rule, it is fitting it: whichever rule lands first gets
implemented, and the requester never learns that the request was ambiguous. So the attempts are
counted, and after N distinct rules with no match the agent stops and hands back a short table
(rule, number obtained, reference, difference) instead of a ninth guess.

What counts is the RULE, not the attempt. Fixing a programming error inside a rule already tried is
the same hypothesis (`fix`); changing the logic is a new one (`rule`). Each attempt has to say which
it is, because a logic change filed as a fix is exactly how a budget gets spent without being counted.

**Why the plan is approved before code.** Code written before the plan is agreed is code the plan then
has to justify. The approval is the one line here a human writes (`**Plan approved:** <date> by
<name>`): the reverse of `Closed:`, which only the gate writes. The gate cannot tell who typed it; it
prevents code sitting next to a plan nobody approved.

    python core/plan.py <card folder> [--code <glob>]...   # the stop condition, exit 1 when broken
    python core/plan.py <card folder> --stop               # writes stop_report.md from the log

N comes from `HANDOFF_GATES_MAX_HYPOTHESES` (environment first, then a `.env` file in the working
directory), default 3. An invalid value is an error, never a silent fall back to the default.
"""

import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.assertions import NO_REFERENCE          # noqa: E402
from core.close import read_file, without_code_blocks  # noqa: E402

VARIABLE = 'HANDOFF_GATES_MAX_HYPOTHESES'
DEFAULT_MAX = 3
LOG, STOP, PLAN, REPLY = 'hypotheses.md', 'stop_report.md', 'implementation_plan.md', 'reply.md'
CODE = ('code/**',)
KINDS = ('rule', 'fix')

ANSWERED = re.compile(r'\*\*Requester answered:\*\*\s*(\d{4}-\d{2}-\d{2})?\s*(.*)', re.I)
TOLERANCE = re.compile(r'^\s*Tolerance\s*:\s*([-+\d.,]+)', re.I | re.M)
APPROVED = re.compile(r'^\s*>?\s*\*\*Plan approved:\*\*\s*\d{4}-\d{2}-\d{2}\s+by\s+\S', re.I | re.M)
REQUESTER_ITEM = re.compile(r'^\d+(\.\d+)+$')
BLOCKING_QUESTION = re.compile(r'^\W*Blocking question\s*\(phase:\s*[^)\s][^)]*\)', re.I)


# ------------------------------------------------------------------ N, from the environment or .env

def read_env_file(path):
    """{KEY: value} from a `.env` file: `KEY=value`, `export KEY=value`, `#` comments, quotes stripped."""
    values = {}
    for line in (read_file(path) or '').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, _, value = line.partition('=')
        key = key.strip()
        if key.startswith('export '):
            key = key[len('export '):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
            value = value[1:-1]
        values[key] = value
    return values


def max_hypotheses(environ=None, env_file=None):
    """N. The environment wins over `.env`; absent from both is 3; anything but an integer >= 1 raises."""
    environ = os.environ if environ is None else environ
    env_file = os.path.join(os.getcwd(), '.env') if env_file is None else env_file
    if VARIABLE in environ:
        raw, origin = environ[VARIABLE], 'the environment'
    else:
        values = read_env_file(env_file)
        if VARIABLE not in values:
            return DEFAULT_MAX
        raw, origin = values[VARIABLE], env_file
    try:
        n = int(str(raw).strip())
    except ValueError:
        n = 0
    if n < 1:
        raise ValueError(f'{VARIABLE}={raw!r} (from {origin}) is not a whole number >= 1. Fix it, '
                         f'or remove it to use the default of {DEFAULT_MAX}')
    return n


# ------------------------------------------------------------------ the hypothesis log

def _number(cell):
    try:
        return float(cell.replace(',', '').replace(' ', ''))
    except ValueError:
        return None


def read_log(text):
    """(rounds, tolerance, problems). A round is a list of attempts; `Requester answered:` opens a new one.

    An attempt is a table row `| # | Rule | Kind | Obtained | Reference |`.
    """
    rounds, problems = [[]], []
    clean = without_code_blocks(text)
    m = TOLERANCE.search(clean)
    tolerance = _number(m.group(1)) if m else 0.0
    for line in clean.splitlines():
        answer = ANSWERED.search(line)
        if answer:
            if not answer.group(1) or not answer.group(2).strip():
                problems.append(('H6', '`Requester answered:` with no date or no answer: a new '
                                       'budget opens on the requester\'s answer, not on silence'))
            rounds.append([])
            continue
        if not line.lstrip().startswith('|'):
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) < 5 or not cells[0].isdigit():
            continue
        number, rule, kind, obtained, reference = cells[:5]
        if kind.lower() not in KINDS:
            problems.append(('H1', f'attempt {number} ({rule}) does not say `rule` or `fix`: a logic '
                                   f'change filed as a fix spends the budget without counting'))
        if _number(obtained) is None or _number(reference) is None:
            problems.append(('H1', f'attempt {number} ({rule}): obtained {obtained!r} and reference '
                                   f'{reference!r} must both be numbers'))
        rounds[-1].append({'n': number, 'rule': ' '.join(rule.lower().split()), 'label': rule,
                           'kind': kind.lower(), 'obtained': _number(obtained),
                           'reference': _number(reference)})
    return rounds, tolerance or 0.0, problems


def _fmt(x):
    return '?' if x is None else f'{x:,.2f}'


def _matches(attempt, tolerance):
    o, r = attempt['obtained'], attempt['reference']
    return o is not None and r is not None and abs(o - r) <= tolerance


def _rules(attempts):
    """The distinct rules of a round, in the order they were first tried."""
    out = []
    for a in attempts:
        if a['rule'] not in out:
            out.append(a['rule'])
    return out


def stop_report(attempts):
    """The table that goes back to the requester: the last attempt of each rule tried."""
    last = {a['rule']: a for a in attempts}
    rows = ['| Rule | Obtained | Reference | Difference |', '|---|---|---|---|']
    for rule in _rules(attempts):
        o, r = last[rule]['obtained'], last[rule]['reference']
        diff = f'{o - r:+,.2f}' if o is not None and r is not None else '?'
        rows.append(f'| {last[rule]["label"]} | {_fmt(o)} | {_fmt(r)} | {diff} |')
    return '\n'.join(rows)


def check_log(folder, n, closing=False):
    """[(code, text)] for the hypothesis log of the card folder, plus the state of its last round."""
    text = read_file(os.path.join(folder, LOG))
    if text is None:
        return [('H0', f'no `{LOG}`: with no log there is no telling how many rules were tried')], 'none'
    rounds, tolerance, problems = read_log(text)
    attempts = rounds[-1]
    absence = re.search(re.escape(NO_REFERENCE) + r'[ \t]*(\S?)', without_code_blocks(text), re.I)
    if not any(rounds) and absence:
        if not absence.group(1):
            problems.append(('H0', '`no reference:` with no reason'))
        return problems, 'no reference'
    if not attempts:
        return problems + [('H0', 'the last round has no attempt and the log declares no '
                                  '`no reference: <reason>`')], 'none'
    rules = _rules(attempts)
    seen = set()
    for a in attempts:
        if a['kind'] == 'fix' and a['rule'] not in seen:
            problems.append(('H2', f'attempt {a["n"]} is a `fix` of `{a["label"]}`, a rule not tried '
                                   f'before it in this round: that is a new rule'))
        seen.add(a['rule'])
    if len(rules) > n:
        problems.append(('H3', f'{len(rules)} distinct rules in this round, budget {n}: the agent did '
                               f'not stop at rule {n} ({VARIABLE})'))
    if any(_matches(a, tolerance) for a in attempts):
        return problems, 'matched'
    state = 'searching'
    if len(rules) >= n:
        state = 'stopped'
        report = read_file(os.path.join(folder, STOP))
        covered = {' '.join(x.split('|')[1].lower().split()) for x in (report or '').splitlines()
                   if x.lstrip().startswith('|')}
        missing = [a['label'] for a in attempts if a['rule'] not in covered]
        if report is None:
            problems.append(('H4', f'{n} rules tried, none matched the reference, and no `{STOP}`: '
                                   f'stop and run `python core/plan.py <folder> --stop`'))
        elif missing:
            problems.append(('H4', f'`{STOP}` does not cover {sorted(set(missing))}: regenerate it '
                                   f'with --stop'))
    if closing:
        problems.append(('H5', f'the stage closes on a rule that matched the reference or on a '
                               f'declared `no reference:`; the last round is {state} '
                               f'({len(rules)} of {n} rules, none within {tolerance})'))
    return problems, state


# ------------------------------------------------------------------ the plan and the code

def _section(text, name):
    """The body under the first heading containing `name`, up to the next heading."""
    lines = (text or '').splitlines()
    for i, line in enumerate(lines):
        if line.lstrip().startswith('#') and name.lower() in line.lower():
            body = []
            for following in lines[i + 1:]:
                if following.lstrip().startswith('#'):
                    break
                body.append(following)
            return '\n'.join(body)
    return None


def check_plan(text):
    """The request table in the requester's numbering, the baseline first, a measured validation cost."""
    problems = []
    clean = without_code_blocks(text)
    items = _section(clean, 'requested items')
    rows = [[c.strip() for c in x.strip().strip('|').split('|')] for x in (items or '').splitlines()
            if x.lstrip().startswith('|') and not re.match(r'^\s*\|[\s:|-]+\|\s*$', x)][1:]
    if not rows:
        problems.append(('A2', 'no `Requested items` table: one row per item of the request'))
    for row in rows:
        if not REQUESTER_ITEM.match(row[0]):
            problems.append(('A2', f'item {row[0]!r} is not in the requester\'s numbering (section as '
                                   f'prefix: 1.1, 2.0)'))
        if len(row) < 4 or not all(c and c != '-' for c in row[1:4]):
            problems.append(('A2', f'item {row[0]}: measured, source and proposed fix are all required'))
    tests = _section(clean, 'tests')
    first = next((x for x in (tests or '').splitlines() if re.match(r'^\s*(?:[-*]|\d+\.)\s', x)), '')
    if 'baseline' not in first.lower():
        problems.append(('A3', 'the first test in `Tests` is not the baseline against the reference'))
    cost = _section(clean, 'validation cost')
    if cost is None or not re.search(r'\d', cost):
        problems.append(('A4', '`Validation cost` carries no measured number'))
    return problems


def _budget(n, out):
    """N as given, or read from the environment; None (after saying why) when the value is invalid."""
    if n is not None:
        return n
    try:
        return max_hypotheses()
    except ValueError as e:
        out(f'ABORTED: {e}')
        return None


def code_files(folder, code_globs=CODE):
    return sorted({p for g in code_globs for p in glob.glob(os.path.join(folder, g), recursive=True)
                   if os.path.isfile(p)})


def check_folder(folder, n=None, closing=False, code_globs=CODE, out=print):
    """The stop condition of the planning stage. Prints findings, returns 1 on any, 2 on an invalid N."""
    n = _budget(n, out)
    if n is None:
        return 2
    problems, state = check_log(folder, n, closing)
    plan = read_file(os.path.join(folder, PLAN))
    approved = bool(plan and APPROVED.search(without_code_blocks(plan)))
    if plan:
        problems += check_plan(plan)
    code = code_files(folder, code_globs)
    if code and not approved:
        problems.append(('A1', f'{len(code)} code file(s) and no `**Plan approved:** <date> by <name>` '
                               f'in `{PLAN}`: the plan waits for approval before any code'))
    elif closing and not approved:
        problems.append(('A1', f'the stage closes with no approved plan in `{PLAN}`'))
    reply = read_file(os.path.join(folder, REPLY))
    if reply is not None and not (approved and code):
        first = next((x for x in reply.splitlines() if x.strip()), '')
        if not BLOCKING_QUESTION.match(first):
            problems.append(('A5', f'`{REPLY}` before the implementation: the return goes out after it; '
                                   f'before it, only `Blocking question (phase: <phase>): ...`'))
    out(f'  hypotheses: last round {state}, budget {n} rule(s); plan '
        f'{"approved" if approved else "not approved"}; {len(code)} code file(s)')
    for code_, text in problems:
        out(f'  [{code_}] {text}')
    return 1 if problems else 0


def write_stop(folder, n=None, out=print):
    """Writes the stop report from the last round. Refuses when a rule matched: there is nothing to stop."""
    n = _budget(n, out)
    if n is None:
        return 2
    text = read_file(os.path.join(folder, LOG))
    rounds, tolerance, _ = read_log(text or '')
    attempts = rounds[-1]
    if not attempts or any(_matches(a, tolerance) for a in attempts):
        out('  nothing to stop: the last round has no attempt, or a rule matched the reference')
        return 1
    body = (f'# Stop report\n\n{len(_rules(attempts))} business rule(s) tried (budget {n}), none '
            f'within {tolerance} of the reference.\nGenerated by `python core/plan.py <folder> --stop` '
            f'from `{LOG}`; do not edit by hand.\n\n{stop_report(attempts)}\n')
    with open(os.path.join(folder, STOP), 'w', encoding='utf-8', newline='\n') as f:
        f.write(body)
    out(body)
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    globs, rest = [], []
    while argv:
        a = argv.pop(0)
        if a == '--code' and argv:
            globs.append(argv.pop(0))
        else:
            rest.append(a)
    target = [a for a in rest if not a.startswith('--')]
    if len(target) != 1:
        print('usage: python core/plan.py <card folder> [--code <glob>]... [--stop]')
        return 2
    if not os.path.isdir(target[0]):
        print(f'ABORTED: card folder not found at {target[0]}')
        return 2
    if '--stop' in rest:
        return write_stop(target[0])
    return check_folder(target[0], code_globs=globs or CODE)


if __name__ == '__main__':
    sys.exit(main())
