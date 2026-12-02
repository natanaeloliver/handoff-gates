# -*- coding: utf-8 -*-
"""Self-test of the diagram validator: each known-bad breaks ONE rule of the clean example and must fail only by it."""

import copy
import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from diagram import bpmn                                  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, 'example', 'equipment-request-v1.json'), encoding='utf-8') as _f:
    BASE = json.load(_f)


def _flow(s, a, b):
    return next(f for f in s['flows'] if f['from'] == a and f['to'] == b)


def _element(s, i):
    return next(e for e in s['elements'] if e['id'] == i)


def _drop_flow(s, a, b):
    s['flows'].remove(_flow(s, a, b))


# (name, how to break the clean example, the fragment EVERY error must contain)
KNOWN_BAD = [
    ('a deciding gateway with no default way out', lambda s: _flow(s, 'GX01', 'T03').pop('default'),
     'exactly one default'),
    ('a deciding gateway with two defaults', lambda s: _flow(s, 'GX01', 'TM01').update(default=True),
     'exactly one default'),
    ('an arrow going back instead of a pair of links',
     lambda s: s['flows'].append({'from': 'M01', 'to': 'T04'}) or _drop_flow(s, 'M01', 'E01')
     or s['elements'].remove(_element(s, 'E01')), 'arrow going back'),
    ('an orphan element', lambda s: s['elements'].append(
        {'id': 'T09', 'type': 'user_task', 'label': 'x', 'lane': 'req'}), 'orphan'),
    ('a task with two ways out and no gateway', lambda s: s['flows'].append(
        {'from': 'T01', 'to': 'T03'}), 'no gateway'),
    ('a link out with no link in for its target', lambda s: _element(s, 'LI01').update(target='T01'),
     'always a pair'),
    ('a parallel gateway with a default', lambda s: _element(s, 'GX01').update(type='parallel_gateway'),
     'parallel'),
    ('an end that emits', lambda s: s['flows'].append({'from': 'E01', 'to': 'T04'}), 'end'),
    ('an element in a lane that does not exist', lambda s: _element(s, 'T02').update(lane='hr'),
     'does not exist'),
    ('a data store with no association', lambda s: s['associations'].clear(), 'no association'),
    ('an unlabelled condition on a deciding gateway', lambda s: _flow(s, 'GX01', 'TM01').update(label=''),
     'no condition label'),
    ('a duplicated id', lambda s: s['elements'].append(dict(_element(s, 'T04'))), 'duplicated'),
]

CONTROLS = [
    ('the default moved to the other way out', lambda s: (_flow(s, 'GX01', 'T03').pop('default'),
                                                        _flow(s, 'GX01', 'TM01').update(default=True))),
    ('only a label changed', lambda s: _element(s, 'T02').update(label='Check the request')),
    ('a task with two ways IN and no joining gateway (the link in)', lambda s: None),
    ('a `_comment` item in a list is ignored', lambda s: s['flows'].append({'_note': 'draft'})),
    ('a range split with an inclusive bound on one side', lambda s: (_flow(s, 'GX01', 'TM01').update(label='cost ≤ 500'),
                                              _flow(s, 'GX01', 'T03').update(label='cost > 500'))),
]


def _test_contract():
    from core.contract import Artifact, Contract
    return Contract({1: 'survey', 2: 'build', 3: 'review'}, [
        Artifact('Req', 'req.md', [1], [2, 3], 'the build guesses'),
        Artifact('Out', 'out.md', [2], [3], 'the review guesses'),
        Artifact('Verdict', 'verdict.md', [3], [], 'nothing outlives the card')])


def _tiny_png():
    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
            + chunk(b'pHYs', struct.pack('>IIB', 2835, 2835, 1))
            + chunk(b'IDAT', zlib.compress(b'\x00\xff\xff\xff')) + chunk(b'IEND', b''))


def main():
    results = []
    errors, warnings = bpmn.validate(BASE)
    results.append(('(-) the clean example has no error and no warning', not errors and not warnings,
                    errors + warnings))
    for name, breaks, fragment in KNOWN_BAD:
        s = copy.deepcopy(BASE)
        breaks(s)
        errors, _ = bpmn.validate(s)
        results.append((f'rejected by the right rule only: {name}',
                        bool(errors) and all(fragment in e for e in errors), errors))
    for name, change in CONTROLS:
        s = copy.deepcopy(BASE)
        change(s)
        errors, warnings = bpmn.validate(s)
        results.append((f'(-) still valid: {name}', not errors and not warnings, errors + warnings))
    s = copy.deepcopy(BASE)
    _flow(s, 'GX01', 'TM01').update(label='cost < 500')
    _flow(s, 'GX01', 'T03').update(label='cost > 500')
    errors, warnings = bpmn.validate(s)
    results.append(('a range split with < and > warns: the boundary value has no path',
                    not errors and any('≤' in w for w in warnings), errors + warnings))

    spec = bpmn.from_contract(_test_contract(), date='2026-12-01')
    errors, warnings = bpmn.validate(spec)
    results.append(('(-) the spec derived from a contract validates clean', not errors and not warnings,
                    errors + warnings))
    _, _, _, _, _, col = bpmn.layout(bpmn.normalize(spec))
    results.append(('the column is the longest path from the start (the gate after stage 2 is col 4)',
                    col['GX02'] == 4 and col['LI02'] == col['T02'] - 1, col))
    svg, _ = bpmn.to_svg(BASE)
    results.append(('pending and to-confirm are drawn dashed, never clean',
                    svg.count('stroke-dasharray') >= 3, ''))

    png = bpmn.set_dpi(_tiny_png(), 300)
    i = png.find(b'pHYs')
    ppm = struct.unpack('>I', png[i + 4:i + 8])[0]
    results.append(('the PNG keeps one pHYs chunk and reads back at 300 dpi or more',
                    png.count(b'pHYs') == 1 and ppm * 0.0254 >= 300, ppm))

    failures = [r for r in results if not r[1]]
    print(f'diagram self-test: {len(results)} cases, no browser and no network\n')
    for name, ok, detail in results:
        print(f'  {"ok    " if ok else "FAILED"} {name}' + ('' if ok else f'  {detail}'))
    negatives = sum(1 for name, _, _ in results if name.startswith('(-)'))
    print(f'\n  {len(results) - len(failures)} of {len(results)} cases passed ({negatives} negative controls)')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
