# -*- coding: utf-8 -*-
"""Assertions for a test written for one change: three states, a non-empty universe, exact exceptions."""

import os

OK, FAILED, SKIPPED, PENDING = 'OK', 'FAILED', 'SKIPPED', 'PENDING'
NO_REFERENCE = 'no reference:'


def preflight(paths, out=print):
    """The files the test will read that are missing or empty. Exit 2 on any, before reading anything."""
    missing = [str(p) for p in paths if not os.path.isfile(p) or os.path.getsize(p) == 0]
    if missing:
        out(f'ABORTED: not found or empty: {missing}')
    return missing


class Check:
    def __init__(self, out=print):
        self.results = []
        self.out = out
        self.universe_seen = False

    def record(self, name, state, detail=''):
        self.results.append((name, state))
        self.out(f'[{state:9}] {name}' + (f' -- {detail}' if detail else ''))
        return state

    def universe(self, name, n):
        """Assertion zero. When it fails, return the verdict: every other check would be green by vacuity."""
        self.universe_seen = True
        self.record(name, OK if n > 0 else FAILED, f'{n} row(s)')
        return n > 0

    def case(self, name, values, expected, required=True):
        """A concrete case: matched and right, matched and wrong, or matched nothing (never OK)."""
        if not values:
            return self.record(name, FAILED if required else SKIPPED, 'the filter matched nothing')
        wrong = [v for v in values if v != expected]
        if not wrong:
            return self.record(name, OK, f'{len(values)} row(s) = {expected!r}')
        return self.record(name, FAILED, f'{len(wrong)} of {len(values)} != {expected!r}: {wrong[:5]}')

    def none(self, name, culprits, total):
        if total == 0:
            return self.record(name, FAILED, 'empty universe: nothing was tested')
        if culprits:
            return self.record(name, FAILED, f'{len(culprits)} row(s): {list(culprits)[:5]}')
        return self.record(name, OK, f'0 of {total}')

    def pending(self, name, measured, declared, reason):
        """A known exception passes only at exactly the declared number, and only with a reason."""
        if not str(reason or '').strip():
            return self.record(name, FAILED, 'exception declared with no reason')
        if measured != declared:
            return self.record(name, FAILED, f'declared {declared}, measured {measured}: the '
                                             f'exception moved, review it')
        return self.record(name, PENDING, f'{measured} known case(s): {reason}')

    def reference(self, item, reference):
        """Every validated item names what it was checked against, or says `no reference: <why>`."""
        ref = str(reference or '').strip()
        if ref.lower().startswith(NO_REFERENCE):
            why = ref[len(NO_REFERENCE):].strip()
            if why:
                return self.record(f'reference for {item}', OK, f'none, declared: {why}')
            return self.record(f'reference for {item}', FAILED, '`no reference:` with no reason')
        if not ref:
            return self.record(f'reference for {item}', FAILED, 'no reference and no declared '
                                                                'absence: silence is not a deliverable')
        return self.record(f'reference for {item}', OK, ref)

    def impact(self, rows):
        """Prints `before -> after | rows | value` from (before, after, value) rows, largest value first."""
        pairs = {}
        for before, after, value in rows:
            n, total = pairs.get((before, after), (0, 0.0))
            pairs[(before, after)] = (n + 1, total + (value or 0))
        self.out('\nimpact (before -> after | rows | value)')
        for (before, after), (n, total) in sorted(pairs.items(), key=lambda kv: -kv[1][1]):
            self.out(f'  {before} -> {after} | {n} | {total:,.2f}' + ('' if before == after else '  *'))
        self.out('')
        return pairs

    def failures(self):
        return sum(1 for _, state in self.results if state == FAILED) + (0 if self.universe_seen else 1)

    def verdict(self):
        if not self.universe_seen:
            self.out('[FAILED   ] no universe assertion: a check over an unknown universe can pass empty')
        n = self.failures()
        self.out('TEST PASSED' if n == 0 else f'TEST FAILED ({n})')
        return 1 if n else 0
