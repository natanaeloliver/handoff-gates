# -*- coding: utf-8 -*-
"""Measuring the result when the work produces NUMBERS IN TABLES. D1 to D8, with the CORRECTED thresholds.

This is the reference pattern of the whole kit: the gate does not read the transformation code, it
runs the same expression against the source and against the target and compares what comes back.

**The two sides may live in different engines, and that is the sharpest form of the idea.** When the
source system is one database and the warehouse is another, the only thing that proves the pipeline
preserved the number is the same expression executed on both and the two results compared -- not a
unit test over the transformation, which can only be as right as the assumption it encodes. Every
`sql_*` here returns text on purpose: run it on whichever side you are measuring, with whichever
client that side needs, and hand both rows to the matching `read_*`. `read_grain` already takes the
source measurement as its second argument for exactly this.

**The shape, and why it is like this.** Every check is a pair of pure functions: `sql_*` builds the
query, `read_*` interprets the row that comes back. The split is not cosmetic -- it is what lets the
self-test exercise both **with no database at all**, feeding `read_*` synthetic results. Without it
the gate itself would be one more untested validator, which is the category of thing this kit exists
to remove.

**The gate is declarative.** The card writes what each model promises (key, universe flag,
aggregate/fact pair, domain, source) and the command measures. Declaring is already half the value:
it is the act of writing the key down that forces someone to decide what the key is.

**Every threshold here replaces one that passed with the defect present.** The table below is the
summary, and each check repeats in its own body the number that proved the previous one was loose:

| check | old threshold (passed with the defect) | this module's threshold |
|---|---|---|
| D1 grain | `count(*) = count(distinct key)` on the table itself | checked **on the source too**, with the same key expression |
| D2 universe flag | "it must not come 100% null" | **zero** nulls, with the summed measure of the null rows |
| D3 aggregate | "it has fewer rows than the fact table" | reproduces **the sum and the key count** of the fact table |
| D4 domain | distinct values == the declared ones | in **both directions** |
| D5 materialization | "it exists in production" | written by the engine, and **a copy only passes when declared**; stalled for more days than the cycle warns |
| D6 composite key | column by column | measured **on the pair** |
| D7 spelling | (did not exist) | compared **across the domains that are joined** |
| D8 the stage's test | "the model has a test" | declared vs executed **in both directions**, and over a **non-empty** table |

**What to adapt, and what not to.** The SQL builders assume one dialect and one `where` shape: swap
them for yours. What transports is the form -- compare against the source with the same expression,
measure the key on the pair, accept an exception only with an exact number and a reason -- not the
literal SQL.
"""

CODES = {
    'D1': 'grain',
    'D2': 'universe flag with nulls',
    'D3': 'the aggregate reproduces the fact table',
    'D4': 'closed domain',
    'D5': 'materialization by the transformation engine',
    'D6': 'composite key',
    'D7': 'spelling across domains that are joined',
    'D8': 'the stage\'s test: executed, declared and over a non-empty table',
}


class Problem:
    def __init__(self, code, severity, text):
        self.code, self.severity, self.text = code, severity, text

    def __str__(self):
        return f'[{self.code}] {self.text}'


def _error(c, t):
    return Problem(c, 'error', t)


def _warning(c, t):
    return Problem(c, 'warning', t)


def _num(value):
    """Reads a number coming from the command line client's CSV. None when it cannot."""
    if value is None:
        return None
    t = str(value).strip()
    if not t or t.lower() in ('null', 'none'):
        return None
    try:
        return float(t) if '.' in t or 'e' in t.lower() else int(t)
    except ValueError:
        return None


def key_sql(columns):
    """A concatenated key with a sentinel.

    The `ifnull` is NOT a detail: `concat` with any null part returns null, and the distinct key count
    then ignores exactly the rows where data is missing -- the test would come out green where the
    defect lives. It is the same trap as the null-blind test: `countif(a != b)` does not count null as
    a difference, so it passes where the data is missing.
    """
    parts = [f"ifnull(cast({c} as string), 'null')" for c in columns]
    return "concat(" + ", '|', ".join(parts) + ")" if len(parts) > 1 else parts[0]


def _where(cfg):
    period = cfg.get('period')
    return f"where {period['column']} = date '{period['value']}'" if period else ''


# ------------------------------------------------------------------------------ D1 grain

def sql_grain(table, key, cfg):
    return (f"select count(*) as rows, count(distinct {key_sql(key)}) as keys\n"
            f"from {table}\n{_where(cfg)}")


def read_grain(row, table, source=None):
    """`source` is the SAME measurement taken on the source table, with the same key expression.

    The old threshold measured only the warehouse table, and therefore could not tell "the key is
    incomplete" from "the source duplicates and that is a property of the data". The distinction
    decides between fixing the key and documenting the caveat, and it only appears when both sides are
    measured.

    Originating defect: a count over an inflated grain, with 2.2% more rows than keys, which inflated
    the published stock by 2.1% with nothing failing.
    """
    rows, keys = _num(row.get('rows')), _num(row.get('keys'))
    if rows is None or keys is None:
        return [_error('D1', f'{table}: could not read rows/keys')]
    if rows == keys:
        return []
    excess = (rows - keys) / keys * 100 if keys else 0
    if source:
        s_rows, s_keys = _num(source.get('rows')), _num(source.get('keys'))
        if s_rows is not None and s_keys is not None and s_rows > s_keys:
            return [_warning('D1', f'{table}: {excess:.1f}% more rows than keys, and the SOURCE '
                                   f'duplicates in the same proportion -- a property of the data, it '
                                   f'becomes a declared caveat, not a key fix')]
    return [_error('D1', f'{table}: {excess:.1f}% more rows than keys and the source does not '
                         f'duplicate -- the key omits a component of the grain. Every downstream '
                         f'count inflates')]


# ------------------------------------------------------------------------------ D2 universe flag

def sql_universe_flag(table, flag, measure, cfg):
    return (f"select countif({flag} is null) as nulls, "
            f"sum(if({flag} is null, {measure}, 0)) as null_measure\n"
            f"from {table}\n{_where(cfg)}")


def read_universe_flag(row, table, flag, accepted=None, why=None):
    """Zero nulls. An exception only with the EXACT NUMBER and the reason.

    Originating defect: the threshold "it must not come 100% null" passed with the flag null on
    exactly the rows carrying 7.2% of the universe's value. A flag that is 92.8% populated passes that
    threshold and takes the total down with it.

    The declared exception follows the only pattern that has been shown to hold: an exact number plus
    a reason. If the number moves, it fails again; a number with no reason fails too, because a
    justification nobody can check is not a justification.
    """
    nulls = _num(row.get('nulls'))
    if nulls is None:
        return [_error('D2', f'{table}.{flag}: could not count nulls')]
    if nulls == 0:
        return []
    measure = _num(row.get('null_measure')) or 0
    if accepted is None:
        return [_error('D2', f'{table}.{flag}: {nulls} row(s) with a null universe flag, carrying '
                             f'measure {measure}. The universe is a column, and a universe column '
                             f'does not accept nulls')]
    if why in (None, '', '-'):
        return [_error('D2', f'{table}.{flag}: `accepted` declared with no `why` -- an exception with '
                             f'no checkable reason is not an exception')]
    if nulls != accepted:
        return [_error('D2', f'{table}.{flag}: accepted nulls were {accepted} and today they are '
                             f'{nulls}. The number moved: the declared exception stopped applying')]
    return [_warning('D2', f'{table}.{flag}: {nulls} accepted null(s) -- {why}')]


# ------------------------------------------------------------------------------ D3 aggregate vs fact

def sql_aggregate_matches_fact(agg, fact, measure, key, cfg):
    k = key_sql(key)
    return (f"with f as (select sum({measure}) as total, count(distinct {k}) as keys "
            f"from {fact} {_where(cfg)}),\n"
            f"     a as (select sum({measure}) as total, count(distinct {k}) as keys "
            f"from {agg} {_where(cfg)})\n"
            f"select f.total as fact_sum, a.total as agg_sum, "
            f"f.keys as fact_keys, a.keys as agg_keys from f, a")


def read_aggregate_matches_fact(row, agg, fact):
    """The sum AND the key count, in both directions.

    Originating defect, and it is the canonical example of a loose threshold: "the aggregate has fewer
    rows than the fact table" **passes with the defect present**, because an aggregate can have fewer
    rows precisely because it LOST keys. Measured on a real breakdown: the aggregate returned 153 keys
    where the fact table returned 169, and the screen would publish "100% of one category" where the
    fact table returns three -- because the cube only emits a row where an event happened, and the
    group with no event disappears taking the denominator with it.

    On the other side, MORE keys than the fact table is the signature of a cube of isolated slices:
    one row per slice, which never answers "department X and role Y" and can end up larger than the
    fact table.
    """
    fs, ags = _num(row.get('fact_sum')), _num(row.get('agg_sum'))
    fk, ak = _num(row.get('fact_keys')), _num(row.get('agg_keys'))
    if None in (fs, ags, fk, ak):
        return [_error('D3', f'{agg}: could not read sum/keys on both sides')]
    p = []
    if fs != ags:
        diff = (ags - fs) / fs * 100 if fs else 0
        p.append(_error('D3', f'{agg} does not reproduce the sum of {fact}: {diff:+.2f}%. The '
                              f'aggregate is losing or duplicating measure'))
    if ak < fk:
        diff = (fk - ak) / fk * 100 if fk else 0
        p.append(_error('D3', f'{agg} lost {diff:.1f}% of the keys of {fact}: a category with no '
                              f'event disappears from the breakdown AND takes the denominator with '
                              f'it. "Fewer rows than the fact table" is exactly the symptom the old '
                              f'threshold approved'))
    if ak > fk:
        p.append(_error('D3', f'{agg} has MORE keys than {fact}: it does not aggregate, it is a cube '
                              f'of slices. One row per isolated slice never answers two filters at once'))
    return p


# ------------------------------------------------------------------------------ D4 closed domain

def sql_domain(table, column, cfg):
    return (f"select {column} as value, count(*) as n\nfrom {table}\n{_where(cfg)}\n"
            f"group by 1 order by 1")


def read_domain(rows, table, column, declared):
    """In BOTH directions: a value too many and a value too few.

    The direction that usually goes missing is the second. A declared value that does not show up in
    the table is the symptom of a filter that swallowed a whole category, and no "every value is in
    the domain" check catches it.
    """
    seen = {str(x.get('value')) for x in rows}
    declared = {str(x) for x in declared}
    p = []
    extra = sorted(seen - declared)
    absent = sorted(declared - seen)
    if extra:
        p.append(_error('D4', f'{table}.{column}: value outside the declared domain: {extra}'))
    if absent:
        p.append(_warning('D4', f'{table}.{column}: declared value absent from the table: {absent} '
                                f'-- it may be a filter swallowing a whole category'))
    return p


# ------------------------------------------------------------------------------ D5 materialization

def read_materialization(job, table, promoted=None, why=None, days_stalled=None, days_ok=3):
    """Written by the transformation engine, not by a manual copy.

    Originating defect: a table "existed in production" and had been copied by hand the day before.
    The threshold "it exists in production" approves that. The job type and the author are what
    separate the cycle's materialization from a one-off copy -- and a manual copy is overwritten on
    the next cycle, meaning the number checked today disappears tomorrow.

    **A declared copy passes, and does not disappear.** They are two different questions, and treating
    them as one made the gate block people who had no way to fix it: a table promoted by copy is in
    production and readable, so the next stage has something to read and no delivery is missing at the
    boundary; what it still owes is being built by the cycle, and that becomes a CHAIN-LEVEL PENDING
    ITEM. What separates the two cases is the declaration (`promoted` + `why`), the same criterion as
    the D2 exception: the exception counts when it is written where the next stage reads, not when the
    author remembers it.

    `days_stalled` is how many days the table has not been rewritten. The threshold is the cycle
    period (daily, hence the default of 3) and not "no job in the last 30 days", which only caught the
    terminal case: a table stalled for 29 days passed clean, and reading stale data is
    indistinguishable from reading good data.
    """
    p = []
    kind = (job.get('type') or '').upper()
    author = job.get('author') or ''
    declared = {t.split('.')[-1].lower() for t in (promoted or [])}
    if days_stalled is not None and days_stalled > days_ok:
        p.append(_warning('D5', f'{table}: has not been rebuilt for {days_stalled} day(s), and the '
                                f'cycle is daily -- it is in production and readable, so it does not '
                                f'block, but the number read may come from an old run. Check whether '
                                f'the model is failing in the cycle'))
    if kind == 'COPY':
        if table.split('.')[-1].lower() in declared:
            reason = f' Declared reason: {why}' if why else ''
            p.append(_warning('D5', f'{table}: promoted by COPY ({author}) and DECLARED -- in '
                                    f'production and released to the next stage; chain-level pending '
                                    f'item: confirm the cycle builds it on its own in the next run, '
                                    f'which is what undoes the copy.{reason}'))
        else:
            p.append(_error('D5', f'{table}: the last write was a COPY ({author}) and the card does '
                                  f'not declare the promotion. A copy does not block the next stage, '
                                  f'but it cannot pass in silence: declare it, with the reason, so '
                                  f'the pending item crosses the boundary'))
        return p
    if kind != 'QUERY':
        p.append(_error('D5', f'{table}: unexpected write job type ({kind or "empty"})'))
    elif not job.get('service_account'):
        p.append(_warning('D5', f'{table}: materialized by a query, but the author ({author}) is not '
                                f'the orchestrator service account -- a one-off run?'))
    return p


# ------------------------------------------------------------------------------ D6 composite key

def sql_composite_key(table, columns, cfg):
    parts = [f'count(distinct {c}) as d_{i}' for i, c in enumerate(columns)]
    return (f"select count(*) as rows, count(distinct {key_sql(columns)}) as pairs, "
            + ', '.join(parts) + f"\nfrom {table}\n{_where(cfg)}")


def read_composite_key(row, table, columns):
    """Measured ON THE PAIR, plus a warning when one column alone is already unique.

    Originating defect: a code typed as an integer collided ('0002' and '02' both become 2), and the
    table had more rows than distinct pairs. The join duplicated and inflated the published measure by
    57.5%. Checking column by column does not catch that: each column, in isolation, looked sound.

    The warning on the other side matters because an unnecessary composite key is a sign of a
    misunderstood grain.
    """
    rows, pairs = _num(row.get('rows')), _num(row.get('pairs'))
    if rows is None or pairs is None:
        return [_error('D6', f'{table}: could not measure the composite key')]
    p = []
    if rows != pairs:
        diff = (rows - pairs) / pairs * 100 if pairs else 0
        p.append(_error('D6', f'{table}: the composite key {tuple(columns)} is not unique '
                              f'({diff:.2f}% more rows than pairs). Every join through it duplicates'))
    for i, c in enumerate(columns):
        if _num(row.get(f'd_{i}')) == pairs and len(columns) > 1:
            p.append(_warning('D6', f'{table}: the column {c} alone already has as many distinct '
                                    f'values as the pair -- the composite key may be redundant'))
    return p


# ------------------------------------------------------------------------------ D7 spelling

def read_spelling(by_domain, category):
    """The same category spelled differently across domains that are joined.

    Originating defect, and it is a treacherous one: one domain spelled the negative with an accent
    and the other without. A singular test written with the wrong spelling returns **zero rows**,
    which is the definition of PASS. It goes green without testing anything, and the whole gate starts
    measuring its own typing.
    """
    spellings = {}
    for domain, values in by_domain.items():
        for v in values:
            if _normalized(v) == _normalized(category):
                spellings.setdefault(v, []).append(domain)
    if len(spellings) > 1:
        detail = '; '.join(f'{s!r} in {sorted(d)}' for s, d in sorted(spellings.items()))
        return [_error('D7', f'the category {category!r} has {len(spellings)} spellings across '
                             f'domains that are joined: {detail}. A test with the wrong spelling '
                             f'returns 0 rows, which passes as PASS')]
    return []


def _normalized(txt):
    import unicodedata
    stripped = unicodedata.normalize('NFKD', str(txt))
    return ''.join(c for c in stripped if not unicodedata.combining(c)).strip().lower()


# --------------------------------------------------------------- D8 the test the stage created
#
# **The check that closes the hole between "it has a test" and "the test measured something".** The
# stage declares WHICH tests it created and on which tables; the gate runs the suite, reads the result
# it has just written and checks in BOTH directions -- a declared test that did not run and a test
# that ran without being declared fail alike. One direction is not enough: charging only "the declared
# one ran" lets through a test nobody declared (the card does not know what it has), and charging only
# the inverse lets a renamed test disappear in silence.
#
# **The second leg is the one that matters:** a test that passes EMPTY passes. A not-null check over 0
# rows returns 0 failures and exits green -- that is how an entire chain had a green suite at every
# review while building with 0 rows in the pipeline environment. Looking only at the test status
# CONFIRMS the defect instead of catching it.
#
# **Why run it now instead of reading a stored result.** A versioned result is a claim about the past:
# it survives a commit without surviving "does this still hold for today's code?". Running it now is
# measurement, and it is the same rule the rest of the gate already follows.
#
# The execution itself (the `subprocess`) is a dirty boundary and lives in the caller; what stays here
# are the pure functions, which is what makes D8 exercisable with no transformation tool installed.

GREEN = ('pass', 'success')
RED = ('fail', 'error', 'runtime error')
YELLOW = ('warn',)
DID_NOT_RUN = ('skipped', 'skip')


def test_command(executable, models, selection='eager'):
    """The exact command, as a pure function, so the self-test can assert on it without running anything.

    `--indirect-selection` must NOT stay implicit: it decides whether a test referencing TWO models
    runs when either one is selected (`eager`) or only when all of them are (`cautious`). Left unset,
    the same declaration runs a different set of tests depending on the version, and the
    reproducibility that justifies this design disappears.
    """
    return [executable, 'test', '-m'] + sorted(models) + ['--indirect-selection', selection]


def read_run(generated_at, command_run, target, tests):
    """Is the run usable at all? Before looking at test by test.

    `generated_at` is the result's instant (epoch in ms), `command_run` the subcommand and `target` the
    environment. Comparing an instant as TEXT is the classic error: each file brings its own format,
    so everything becomes a number before any comparison.
    """
    p = []
    if generated_at is None:
        p.append(_error('D8', 'result with no readable instant -- without the run time there is no '
                              'proving the table was not rebuilt afterwards'))
    if command_run and command_run not in ('test', 'build'):
        p.append(_error('D8', f'the result is from `{command_run}`, not from a test: a model that was '
                              f'built is not a model that was tested'))
    if target and str(target).lower() in ('prod', 'production'):
        p.append(_error('D8', 'the suite ran against production: that measures what is already there, '
                              'not what the card changed -- run it in the author\'s working environment'))
    if not tests:
        p.append(_error('D8', 'no test in the result -- the selection picked up no test at all, and '
                              '"0 tests" usually exits 0, which means it goes unnoticed'))
    return p


def read_tests(declared, executed):
    """Declared vs executed, in both directions. `declared` is {model: [names]}."""
    p = []
    by_name = {t['name']: t['status'] for t in executed}
    all_declared = set()
    for model, names in sorted((declared or {}).items()):
        if not names:
            p.append(_error('D8', f'{model}: no test declared -- a model changed with no test of its '
                                  f'own is what this check exists to prevent'))
            continue
        for name in names:
            all_declared.add(name)
            status = by_name.get(name)
            if status is None:
                p.append(_error('D8', f'{model}: the test `{name}` was declared and did NOT run -- '
                                      f'wrong name, deleted test, or outside the selection'))
            elif status in RED:
                p.append(_error('D8', f'{model}: the test `{name}` came out `{status}`'))
            elif status in DID_NOT_RUN:
                p.append(_error('D8', f'{model}: the test `{name}` came out `{status}` -- a skipped '
                                      f'test is not a green test; usually the upstream failed first'))
            elif status in YELLOW:
                p.append(_warning('D8', f'{model}: the test `{name}` came out `warn` -- it passes, '
                                        f'but the threshold was touched'))
            elif status not in GREEN:
                p.append(_warning('D8', f'{model}: the test `{name}` came out `{status}`, a state '
                                        f'this check does not know'))
    for name, status in sorted(by_name.items()):
        if name not in all_declared:
            p.append(_error('D8', f'the test `{name}` ran ({status}) and is NOT declared -- the card '
                                  f'does not know what it has'))
    return p


def sql_tested_rows(tables, environment, cfg):
    """Row counts and last write of the tables the suite ran on. Metadata, zero cost."""
    names = ', '.join("'" + str(t).replace("'", '') + "'" for t in sorted(tables))
    return (f"select table, rows, last_write\n"
            f"from {cfg.get('catalog', '<table catalog>')}.{environment}\n"
            f"where table in ({names})")


def read_tested_rows(environment, expected, rows, generated_at):
    """The leg that catches the green test over an empty table, and the order between test and write."""
    p = []
    by_table = {str(r.get('table')): r for r in (rows or [])}
    for table in sorted(expected):
        row = by_table.get(table)
        if row is None:
            p.append(_error('D8', f'{table} does not exist in `{environment}`: the suite did not run '
                                  f'over the table the card says it tested'))
            continue
        n = _num(row.get('rows'))
        if n == 0:
            p.append(_error('D8', f'{table} has 0 rows in `{environment}` and the test passed: a test '
                                  f'that passes empty passes. Green that confirms the defect instead '
                                  f'of catching it'))
        elif n is None:
            p.append(_warning('D8', f'{table}: row count not read in `{environment}`'))
        write = _num(row.get('last_write'))
        if write and generated_at and write > generated_at:
            p.append(_error('D8', f'{table} was written AFTER the suite (table {write}, test '
                                  f'{generated_at}): the green is about different content'))
    return p
