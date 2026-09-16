# -*- coding: utf-8 -*-
"""The indicator query that CROSSES all four stages: accumulating header and traversal.

**The problem this module solves.** Without it, an indicator's query is rewritten four times:
analysis writes it against the source system, modelling rewrites it for the new tables, validation
rewrites it for production and the view rewrites it again. Four rewrites are four chances to diverge,
and that is where it diverged: a band cut different from the one already validated on screen, a
window of 13 snapshots where the reference uses 12, an aggregate that does not reproduce the fact
table, a null universe flag dropping 7.2% of the total.

**The contract.** One `.sql` file per indicator, which travels through the stages and is **edited in
place**. A stage does not create a new query: it migrates the source, runs it, and appends ITS OWN
`measured[N]` line.

**What that makes mechanical**, and it is the reason the header accumulates instead of holding only
the current value: `measured[N]` different from `measured[N-1]` **with no `change[N]` written is an
error**, with exit code 1. One check, and it catches the whole class of defects where the number
drifts between stages and nobody notices.

Shape of the header (a valid SQL comment, so the query still runs with it, and machine-readable):

    -- read-only                             (required when the query belongs to stage 4)
    -- indicator: #4 Total cost
    -- stage: 3
    -- formula: sum of amount where the earnings flag is true
    -- universe: permanent employment type
    -- grain: one row per period
    -- filters: period, department, cost centre
    -- bands: -
    -- caveat: the last period is partial; the screen opens on the last CLOSED one
    -- source[1]: <source system table>
    -- source[2]: <warehouse fact table>
    -- source[3]: <warehouse aggregate>
    -- measured[1]: total=8400000.00 | people=2000 on 2026-08-06
    -- measured[2]: total=8400000.00 | people=2000 on 2026-08-07
    -- measured[3]: total=8400000.00 | people=2000 on 2026-08-10
    -- change[3]: none
"""

import os
import re
from decimal import Decimal, InvalidOperation

SIMPLE_KEYS = ('indicator', 'stage', 'formula', 'universe', 'grain', 'denominator',
               'filters', 'bands', 'caveat', 'contract', 'scale', 'validated', 'chart')
PER_STAGE_KEYS = ('source', 'measured', 'change')

# `Expected:` was the name the validation handoff header already used. Accepted as a synonym instead
# of creating a second competing format: two formats are the same problem as two sources.
SYNONYMS = {'expected': 'measured'}
UNINDEXED_APPLY_TO_STAGE = ('source', 'measured')
EMPTY = ('', '-', 'none', 'no', 'n/a', 'na', 'no change')

_LINE = re.compile(r'^\s*--\s*([a-z_]+)(?:\[(\d+)\])?\s*:\s*(.*?)\s*$', re.I)
_DATE = re.compile(r'\bon\s+(\d{4}-\d{2}-\d{2})\s*$')


class Problem:
    def __init__(self, code, severity, text):
        self.code, self.severity, self.text = code, severity, text

    def __str__(self):
        return f'[{self.code}] {self.text}'


def _error(c, t):
    return Problem(c, 'error', t)


def _warning(c, t):
    return Problem(c, 'warning', t)


def _number(txt):
    t = str(txt).strip().replace('$', '').replace('%', '').strip()
    if not t:
        return None
    if ',' in t and '.' in t:
        t = t.replace('.', '').replace(',', '.') if t.rfind(',') > t.rfind('.') else t.replace(',', '')
    elif ',' in t:
        t = t.replace(',', '.')
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


class Value:
    """One `measured[N]`: name=number pairs, plus the date of the measurement."""

    def __init__(self, pairs, date, raw):
        self.pairs, self.date, self.raw = pairs, date, raw

    def compare(self, other):
        diffs = []
        for name in sorted(set(self.pairs) | set(other.pairs)):
            a, b = other.pairs.get(name), self.pairs.get(name)
            if a is None:
                diffs.append(f'{name} started being measured ({b})')
            elif b is None:
                diffs.append(f'{name} stopped being measured (was {a})')
            elif a != b:
                diffs.append(f'{name}: {a} -> {b}')
        return diffs


def _read_value(raw):
    date, body = None, raw
    m = _DATE.search(raw)
    if m:
        date, body = m.group(1), raw[:m.start()].strip()
    pairs = {}
    for i, part in enumerate(p for p in body.split('|') if p.strip()):
        if '=' in part:
            name, _, val = part.partition('=')
            name = name.strip().lower()
        else:
            name, val = (f'value{i + 1}' if i else 'value'), part
        num = _number(val)
        if num is not None:
            pairs[name] = num
    return Value(pairs, date, raw)


class Header:
    def __init__(self, simple, per_stage, body, read_only):
        self.simple, self.per_stage = simple, per_stage
        self.body, self.read_only = body, read_only

    @property
    def stage(self):
        try:
            return int(self.simple.get('stage', ''))
        except ValueError:
            return None

    def has(self, key):
        v = self.simple.get(key)
        return v is not None and v.strip().lower() not in EMPTY

    def as_list(self, key):
        v = self.simple.get(key, '')
        if v.strip().lower() in EMPTY:
            return []
        sep = '|' if '|' in v else ','
        return [x.strip() for x in v.split(sep) if x.strip()]

    def measured_stages(self):
        return sorted(self.per_stage.get('measured', {}))

    def source(self, stage):
        return self.per_stage.get('source', {}).get(stage)

    def measured(self, stage):
        return self.per_stage.get('measured', {}).get(stage)

    def change(self, stage):
        v = self.per_stage.get('change', {}).get(stage)
        return None if v is None or v.strip().lower() in EMPTY else v.strip()


def read_text(text):
    """Returns (Header, format_problems)."""
    lines = text.splitlines()
    simple, per_stage, problems, unindexed = {}, {}, [], {}
    read_only, n = False, 0
    for line in lines:
        raw = line.strip()
        if not raw:
            n += 1
            continue
        if not raw.startswith('--'):
            break
        n += 1
        if raw.lower().replace(' ', '') == '--read-only':
            read_only = True
            continue
        m = _LINE.match(raw)
        if not m:
            continue                      # a free-form comment in the header is allowed
        key, idx, value = m.group(1).lower(), m.group(2), m.group(3)
        key = SYNONYMS.get(key, key)
        if idx is None and key in UNINDEXED_APPLY_TO_STAGE:
            unindexed.setdefault(key, value)
            continue
        if idx is None:
            if key not in SIMPLE_KEYS:
                continue
            if key in simple:
                problems.append(f'key `{key}` repeated')
            simple[key] = value
        else:
            if key not in PER_STAGE_KEYS:
                continue
            target = per_stage.setdefault(key, {})
            s = int(idx)
            if s in target:
                problems.append(f'key `{key}[{s}]` repeated')
            target[s] = _read_value(value) if key == 'measured' else value
    header = Header(simple, per_stage, '\n'.join(lines[n:]), read_only)
    if header.stage is not None:
        for key, value in unindexed.items():
            target = per_stage.setdefault(key, {})
            target.setdefault(header.stage, _read_value(value) if key == 'measured' else value)
    elif unindexed:
        problems.append('`source:`/`measured:` without `[stage]` require the `stage` key in the header')
    for s, val in per_stage.get('measured', {}).items():
        if not val.pairs:
            problems.append(f'`measured[{s}]` has no readable number: {val.raw!r}')
        if not val.date:
            problems.append(f'`measured[{s}]` has no date (expected "... on YYYY-MM-DD")')
    return header, problems


# ------------------------------------------------------------------------ C: traversal between stages

REQUIRED = ('indicator', 'stage', 'formula', 'universe', 'grain')


def traversal(header):
    p = []
    for key in REQUIRED:
        if not header.has(key):
            p.append(_error('C1', f'header without `{key}`: the next stage would have to guess'))
    stage = header.stage
    if stage is None:
        p.append(_error('C1', '`stage` absent or not numeric'))
        return p
    if not 1 <= stage <= 4:
        p.append(_error('C1', f'`stage` outside 1..4: {stage}'))
    if not header.source(stage):
        p.append(_error('C2', f'no `source[{stage}]`: which table does this stage read the number from?'))
    if not header.measured(stage):
        p.append(_error('C3', f'no `measured[{stage}]`: the stage does not close without the measured number'))

    # The heart of the module. Comparing only against the immediately previous stage is not enough:
    # the chain may skip a stage (data already in the warehouse), and what matters is the LAST
    # measurement that exists before this one.
    measured = header.measured_stages()
    for i, s in enumerate(measured[1:], start=1):
        prev = measured[i - 1]
        diffs = header.measured(s).compare(header.measured(prev))
        declared = header.change(s)
        if diffs and not declared:
            p.append(_error('C4', f'the value changed from stage {prev} to {s} and `change[{s}]` was '
                                  f'not written: {"; ".join(diffs)}'))
        elif declared and not diffs:
            p.append(_warning('C5', f'`change[{s}]` declared ("{declared[:50]}") and the value is '
                                    f'identical to stage {prev}'))
    return p


# ------------------------------------------------------------------------ Q: static checks over the SQL

_VERBS = re.compile(r'\b(insert|update|delete|merge|create|drop|truncate|alter)\b', re.I)


def _without_comments(sql):
    return re.sub(r'--[^\n]*', '', re.sub(r'/\*.*?\*/', '', sql, flags=re.S))


def _case_literals(sql):
    return re.findall(r"then\s+'([^']+)'", sql, re.I)


def body_checks(header):
    p = []
    sql = header.body.strip()
    if not sql:
        return [_error('Q0', 'file with no SQL after the header')]
    clean = _without_comments(sql)
    stage = header.stage

    # Q1: a declared source absent from the SQL. A source that exists only in the header is the start
    # of an imaginary mapping -- the next stage trusts the declaration and reads another table.
    source = header.source(stage) if stage else None
    if source:
        absent = [t for t in _tables(source) if t not in clean.lower()]
        if absent:
            p.append(_error('Q1', f'`source[{stage}]` declares {absent}, which do not appear in the SQL'))

    # Q13: the query reads a source the header does NOT declare. It is the inverse direction of Q1,
    # and it is the one that usually goes missing. Q1 catches "I declared it and did not read it";
    # this one catches the opposite, which goes unnoticed because everything declared does appear in
    # the SQL. Originating defect: an indicator covered two bases and the header declared only one --
    # the wrong caveat crossed the boundary, and the next stage would inherit the wrong reading of the
    # number itself.
    if source:
        read = _tables_read(clean)
        undeclared = sorted(read - set(_tables(source)))
        if undeclared:
            p.append(_error('Q13', f'the query reads {len(undeclared)} source(s) that `source[{stage}]` '
                                   f'does not declare: {undeclared}. The header describes a SMALLER '
                                   f'scope than what was measured, and the next stage inherits the '
                                   f'wrong caveat'))

    # Q3: a label emitted outside the declared bands. This is the check that closes the defect of the
    # cut decided twice: band, cut and label are REQUIREMENTS, they are born in stage 1, and whoever
    # materializes them copies from the contract instead of deciding.
    bands = header.as_list('bands')
    if bands:
        outside = [x for x in _case_literals(clean) if x not in bands]
        if outside:
            p.append(_error('Q3', f'the SQL emits a label outside the declared `bands`: {sorted(set(outside))}. '
                                  f'A band is a stage 1 requirement, not a decision of whoever materializes it'))

    # Q4: a declared filter absent from the SQL. An error in the stages that deliver to the screen; a
    # warning before that, because in analysis a filter may be declared and deliberately not yet
    # implemented.
    for filt in header.as_list('filters'):
        if filt.lower() not in clean.lower():
            if stage and stage >= 3:
                p.append(_error('Q4', f'filter `{filt}` declared and absent from the SQL: the screen '
                                      f'would not be able to filter by it'))
            else:
                p.append(_warning('Q4', f'filter `{filt}` declared and still absent from the SQL'))

    if stage == 4:
        if not header.read_only:
            p.append(_error('Q5', 'stage 4 query without `-- read-only` on the first line'))
        verb = _VERBS.search(clean)
        if verb:
            p.append(_error('Q5', f'stage 4 query contains `{verb.group()}`: the screen is read only'))
    return p


# `from` is also a word INSIDE a function (`extract(month from date)`, `trim(both ' ' from x)`), and
# treating those as tables turns a column into an "undeclared source". That was 1 of the 14 false
# positives in Q13's first sweep against real queries.
_FUNCTION_FROM = re.compile(r'\b(extract|substring|substr|trim|position)\s*\(([^()]*?)\bfrom\b', re.I)
_CATALOG = re.compile(r'information_schema|__tables__|__partitions__', re.I)
# A catalog is NOT a data source. Requiring it to appear in `source[N]` would fail every inventory
# query -- 6 of the 14 flagged in the first sweep were exactly this.
_CATALOGS = {'dual', 'columns', 'tables', 'schemata', 'views', 'partitions'}


def _tables_read(sql):
    """The names the query actually reads. A CTE or a temp table does not count: they are the result
    of this query, not a source of data."""
    lower = sql.lower()
    ctes = {m.group(1) for m in re.finditer(r'(?:with|,)\s*([a-z_][a-z0-9_]*)\s+as\s*\(', lower)}
    ctes |= {m.group(1) for m in re.finditer(
        r'create\s+(?:or\s+replace\s+)?temp(?:orary)?\s+table\s+([a-z_][a-z0-9_]*)', lower)}
    scan = _FUNCTION_FROM.sub(r'\1(\2', lower)
    read = set()
    for m in re.finditer(r'\b(?:from|join)\s+([`\w.\-]+)', scan):
        target = m.group(1).strip('`')
        name = target.split('.')[-1].strip('`')
        if not name or name in ctes or name == 'unnest':
            continue
        if _CATALOG.search(target) or name in _CATALOGS or re.match(r'^(?:all|user|dba)_', name):
            continue
        read.add(name)
    return read


def _tables(source):
    raw = re.sub(r'\([^)]*\)', ' ', source)
    names = []
    for part in re.split(r'\s+[x+]\s+|,|\s+and\s+', raw, flags=re.I):
        for token in part.split():
            name = token.split('.')[-1].strip('`').lower()
            if re.fullmatch(r'[a-z_][a-z0-9_]{2,}', name):
                names.append(name)
    return names


def all_checks(header):
    return traversal(header) + body_checks(header)


def validate_text(text):
    header, form = read_text(text)
    problems = [_error('C0', x) for x in form] + all_checks(header)
    return header, problems


def exit_code(problems):
    return 1 if any(p.severity == 'error' for p in problems) else 0


def check_folder(folder, stage, blocking=True, out=print):
    """Runs the header validator over every `.sql` at the root of `queries/`."""
    queries = os.path.join(folder, 'queries')
    if not os.path.isdir(queries):
        out('  (no `queries/` folder)')
        return 0
    files = sorted(f for f in os.listdir(queries) if f.lower().endswith('.sql'))
    if not files:
        out('  (no query at the root of `queries/`)')
        return 0
    bad = 0
    for name in files:
        with open(os.path.join(queries, name), encoding='utf-8') as f:
            _, problems = validate_text(f.read())
        errors = [p for p in problems if p.severity == 'error']
        mark = 'ok   ' if not errors else 'ERROR'
        out(f'  [{mark}] {name}')
        for p in problems:
            out(f'          {p}')
        if errors:
            bad = 1
    return bad if blocking else 0
