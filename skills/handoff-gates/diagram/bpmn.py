# -*- coding: utf-8 -*-
"""BPMN-style process diagram from a JSON spec: validate (exit 1 on error), lay out, write SVG and optional PNG."""

import copy
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from html import escape
from pathlib import Path

TASKS = {'user_task', 'service_task', 'rule_task'}
STARTS = {'start', 'message_start', 'timer_start'}
INTERMEDIATE = {'message', 'timer'}
GATEWAYS = {'exclusive_gateway', 'parallel_gateway'}
LINKS = {'link_out', 'link_in'}
ARTIFACTS = {'data_store', 'annotation'}
NODES = TASKS | STARTS | INTERMEDIATE | GATEWAYS | LINKS | {'end'}
STATES = {'', 'ok', 'pending', 'confirm'}
NOTE_STATES = {'', 'pending', 'confirm', 'config'}
PREFIX = {'user_task': 'T', 'service_task': 'T', 'rule_task': 'T', 'start': 'S', 'message_start': 'S',
          'timer_start': 'S', 'message': 'M', 'timer': 'TM', 'exclusive_gateway': 'GX',
          'parallel_gateway': 'GP', 'end': 'E', 'link_out': 'LO', 'link_in': 'LI',
          'data_store': 'DS', 'annotation': 'AN'}
LISTS = ('lanes', 'elements', 'flows', 'associations', 'notes', 'changelog')


def normalize(spec):
    """Drops `_comment` keys (and list items made only of them) and fills the optional fields."""
    s = {k: v for k, v in spec.items() if not k.startswith('_')}
    for k in LISTS:
        s[k] = [i for i in s.get(k) or []
                if not (isinstance(i, dict) and i and all(c.startswith('_') for c in i))]
    for e in s['elements']:
        for k in ('label', 'detail', 'state', 'config'):
            e.setdefault(k, '')
    for f in s['flows']:
        f.setdefault('label', '')
        f.setdefault('state', '')
        f.setdefault('default', False)
    return s


def validate(spec):
    """(errors, warnings). An error stops the drawing; a warning is only printed."""
    s = normalize(copy.deepcopy(spec))
    errors, warnings = [], []
    for k in ('title', 'version', 'date'):
        if not str(s.get(k, '')).strip():
            errors.append(f"missing field '{k}'")
    lanes = {lane.get('id') for lane in s['lanes']}
    if not lanes:
        errors.append('no lane declared')
    el = {}
    for e in s['elements']:
        i, t = e.get('id'), e.get('type')
        if not i or i in el:
            errors.append(f'id missing or duplicated: {i}')
            continue
        el[i] = e
        if t not in NODES | ARTIFACTS:
            errors.append(f"'{i}' has unknown type '{t}'")
            continue
        if e['state'] not in STATES:
            errors.append(f"'{i}' has invalid state '{e['state']}'")
        if t in NODES and e.get('lane') not in lanes:
            errors.append(f"'{i}' is in lane '{e.get('lane')}', which does not exist")
        if t in TASKS | GATEWAYS | ARTIFACTS and not e['label'].strip():
            errors.append(f"'{i}' has no label")
        if not re.fullmatch(PREFIX[t] + r'\d{2}', i):
            warnings.append(f"'{i}' is a {t}: the id should be {PREFIX[t]} plus two digits")
    ins, outs = {i: [] for i in el}, {i: [] for i in el}
    for n, f in enumerate(s['flows'], 1):
        a, b = f.get('from'), f.get('to')
        if a not in el or b not in el or a == b:
            errors.append(f'flow {n} ({a} -> {b}) points at a missing element or at itself')
            continue
        if {el[a].get('type'), el[b].get('type')} & ARTIFACTS:
            errors.append(f'flow {n} touches a data store or annotation: that is an association')
            continue
        outs[a].append(f)
        ins[b].append(f)
    associated = set()
    for a in s['associations']:
        associated.update((a.get('from'), a.get('to')))
    link_out, link_in = {}, {}
    for i, e in el.items():
        t, i_n, o_n = e.get('type'), ins[i], outs[i]
        if t not in NODES | ARTIFACTS:
            continue
        if t in ARTIFACTS:
            if i not in associated:
                errors.append(f"'{i}' ({t}) has no association")
            continue
        if not i_n and not o_n:
            errors.append(f"'{i}' is an orphan: no flow in or out")
            continue
        if t in STARTS and (i_n or len(o_n) != 1):
            errors.append(f"'{i}' is a start: it receives nothing and has exactly one way out")
        elif t == 'end' and (o_n or not i_n):
            errors.append(f"'{i}' is an end: it only receives")
        elif t in TASKS | INTERMEDIATE:
            if not i_n or not o_n:
                errors.append(f"'{i}' needs a way in and a way out")
            if len(o_n) > 1:
                errors.append(f"'{i}' has {len(o_n)} ways out and no gateway: route them through "
                              f"a gateway that decides")
        elif t in GATEWAYS:
            if not i_n or not o_n:
                errors.append(f"'{i}' needs a way in and a way out")
            if t == 'exclusive_gateway' and len(o_n) >= 2:
                defaults = [f for f in o_n if f['default']]
                if len(defaults) != 1:
                    errors.append(f"'{i}' decides and needs exactly one default way out "
                                  f"(has {len(defaults)})")
                if any(not f['label'].strip() and not f['default'] for f in o_n):
                    errors.append(f"'{i}' has a way out with no condition label")
                labels = ' '.join(f['label'] for f in o_n)
                if ('<' in labels or '>' in labels) and not ('≤' in labels or '≥' in labels):
                    warnings.append(f"'{i}' splits a range with < and >: use ≤ on one side so the "
                                    f"boundary value has a path")
            if t == 'parallel_gateway' and any(f['default'] for f in o_n):
                errors.append(f"'{i}' is parallel and has a default way out")
            if len(i_n) == 1 and len(o_n) == 1:
                warnings.append(f"'{i}' has one way in and one way out: it neither decides nor joins")
        elif t == 'link_out':
            if o_n or not i_n:
                errors.append(f"'{i}' is a link out: it only receives")
            link_out[i] = e
        elif t == 'link_in':
            if i_n or len(o_n) != 1:
                errors.append(f"'{i}' is a link in: it receives nothing and has exactly one way out")
            link_in[i] = e
    for i, e in {**link_out, **link_in}.items():
        if e.get('target') not in el:
            errors.append(f"'{i}' is a link with no valid 'target'")
    arrivals = {e.get('target') for e in link_in.values()}
    for i, e in link_out.items():
        if e.get('target') not in arrivals:
            errors.append(f"'{i}' jumps to '{e.get('target')}' with no link in for that target: a "
                          f"return is always a pair")
    if not errors:
        cycle = find_cycle(el, outs)
        if cycle:
            errors.append('arrow going back (' + ' -> '.join(cycle) + '): draw a return as a pair '
                          'of links')
    if not s['notes']:
        warnings.append('no notes: pending and to-confirm points must be visible')
    if not s['changelog']:
        warnings.append('empty changelog')
    for block in s['notes']:
        for item in block.get('items', []):
            if isinstance(item, dict) and item.get('state', '') not in NOTE_STATES:
                errors.append(f"note item has invalid state '{item.get('state')}'")
    return errors, warnings


def find_cycle(el, outs):
    color, stack = {i: 0 for i in el}, []

    def visit(n):
        color[n] = 1
        stack.append(n)
        for f in outs[n]:
            m = f['to']
            if color[m] == 1:
                return stack[stack.index(m):] + [m]
            if color[m] == 0:
                found = visit(m)
                if found:
                    return found
        stack.pop()
        color[n] = 2
        return None

    for n in el:
        if color[n] == 0:
            found = visit(n)
            if found:
                return found
    return None


# ---------------------------------------------------------------- layout

W, H, GAP, ROW, X0, Y0 = 170, 64, 70, 110, 70, 90


def layout(s):
    """Column = longest path from a source (Kahn); sources sit one column before their first successor."""
    el = {e['id']: e for e in s['elements'] if e['type'] in NODES}
    succ, pred = {i: [] for i in el}, {i: [] for i in el}
    for k, f in enumerate(s['flows']):
        succ[f['from']].append(f['to'])
        pred[f['to']].append((k, f['from']))
    degree = {i: len(pred[i]) for i in el}
    queue = [i for i in el if degree[i] == 0]
    col = {i: 0 for i in el}
    while queue:
        n = queue.pop(0)
        for m in succ[n]:
            col[m] = max(col[m], col[n] + 1)
            degree[m] -= 1
            if degree[m] == 0:
                queue.append(m)
    for n in el:
        if not pred[n] and succ[n]:
            col[n] = max(0, min(col[m] for m in succ[n]) - 1)
    # within a lane an element keeps its predecessor's row; a clash in the same column moves down
    taken, row = set(), {}
    order = [e['id'] for e in s['elements'] if e['id'] in el]
    for n in sorted(order, key=lambda n: (col[n], min((k for k, _ in pred[n]), default=-1))):
        pref = [row[d] for _, d in pred[n] if d in row and el[d]['lane'] == el[n]['lane']]
        r = min(pref) if pref else 0
        while (el[n]['lane'], col[n], r) in taken:
            r += 1
        taken.add((el[n]['lane'], col[n], r))
        row[n] = r
    y, top = Y0, {}
    for lane in s['lanes']:
        rows = 1 + max([row[n] for n in el if el[n]['lane'] == lane['id']], default=0)
        top[lane['id']] = (y, rows * ROW)
        y += rows * ROW
    pos = {n: (X0 + 40 + col[n] * (W + GAP) + W / 2, top[el[n]['lane']][0] + row[n] * ROW + ROW / 2)
           for n in el}
    width = X0 + 40 + (max(col.values(), default=0) + 1) * (W + GAP) + 20
    return el, pos, top, width, y, col


# ---------------------------------------------------------------- svg

COLOR = {'user_task': '#4a7fc1', 'service_task': '#7a5fd0', 'rule_task': '#2e9a7e', 'gateway': '#6f57c9',
         'start': '#35a06a', 'end': '#9b1b3b', 'event': '#e08a12', 'pending': '#d4456a',
         'confirm': '#c07a12', 'config': '#2f6db5', 'arrow': '#8f8f8f'}
DASH = ' stroke-dasharray="6 4"'


def _half(e):
    return W / 2 if e['type'] in TASKS else 22 if e['type'] in GATEWAYS else 16


def _node(e, x, y):
    t, st = e['type'], e['state']
    kind = 'gateway' if t in GATEWAYS else 'start' if t in STARTS else t if t in COLOR else 'event'
    stroke = COLOR.get(st) or COLOR[kind]
    dash = DASH if st in ('pending', 'confirm') else ''
    fill = '#fdeef2' if st == 'pending' else '#fff'
    italic = ' font-style="italic"' if st == 'confirm' else ''
    out = []
    if t in TASKS:
        out.append(f'<rect x="{x - W / 2}" y="{y - H / 2}" width="{W}" height="{H}" rx="9" fill="{fill}" '
                   f'stroke="{stroke}" stroke-width="1.8"{dash}/>')
        out.append(f'<text x="{x}" y="{y - 4}" text-anchor="middle" font-size="12"{italic}>'
                   f'{escape(e["id"] + " · " + e["label"])}</text>')
        if e['detail']:
            out.append(f'<text x="{x}" y="{y + 13}" text-anchor="middle" font-size="10" fill="#7b7b7b">'
                       f'{escape(e["detail"])}</text>')
    elif t in GATEWAYS:
        out.append(f'<path d="M{x} {y - 22} L{x + 22} {y} L{x} {y + 22} L{x - 22} {y} Z" fill="#fff" '
                   f'stroke="{stroke}" stroke-width="1.8"{dash}/>')
        out.append(f'<text x="{x}" y="{y + 6}" text-anchor="middle" font-size="18" fill="{stroke}">'
                   f'{"x" if t == "exclusive_gateway" else "+"}</text>')
        out.append(f'<text x="{x}" y="{y - 30}" text-anchor="middle" font-size="11"{italic}>'
                   f'{escape(e["id"] + " · " + e["label"])}</text>')
    else:
        out.append(f'<circle cx="{x}" cy="{y}" r="16" fill="{fill}" stroke="{stroke}" '
                   f'stroke-width="{4 if t == "end" else 1.8}"{dash}/>')
        if t in INTERMEDIATE | LINKS:
            out.append(f'<circle cx="{x}" cy="{y}" r="12" fill="none" stroke="{stroke}" stroke-width="1.2"/>')
        label = e['label'] or ('to ' + e.get('target', '') if t in LINKS else '')
        out.append(f'<text x="{x}" y="{y + 30}" text-anchor="middle" font-size="10.5"{italic}>'
                   f'{escape(e["id"] + (" · " + label if label else ""))}</text>')
    if e['config']:
        out.append(f'<text x="{x}" y="{y + H / 2 + 14}" text-anchor="middle" font-size="10" '
                   f'font-style="italic" fill="{COLOR["config"]}">{escape(e["config"])}</text>')
    return '\n'.join(out)


def to_svg(spec):
    """(svg text, (width, height)). Only call it on a spec that validated without errors."""
    s = normalize(copy.deepcopy(spec))
    el, pos, top, width, bottom, _ = layout(s)
    names = {lane['id']: lane['name'] for lane in s['lanes']}
    p = []
    for lid, (y, h) in top.items():
        p.append(f'<rect x="{X0}" y="{y}" width="{width - X0 - 10}" height="{h}" fill="none" stroke="#6a6a6a"/>')
        p.append(f'<text transform="translate({X0 + 18},{y + h / 2}) rotate(-90)" text-anchor="middle" '
                 f'font-size="12" font-weight="600">{escape(names[lid])}</text>')
    p.append(f'<rect x="20" y="{Y0}" width="{width - 30}" height="{bottom - Y0}" fill="none" stroke="#333" '
             f'stroke-width="1.5"/>')
    p.append(f'<text transform="translate(42,{(Y0 + bottom) / 2}) rotate(-90)" text-anchor="middle" '
             f'font-size="14" font-weight="700">{escape(s.get("pool") or s["title"])}</text>')
    for f in s['flows']:
        (x1, y1), (x2, y2) = pos[f['from']], pos[f['to']]
        x1 += _half(el[f['from']])
        x2 -= _half(el[f['to']])
        xm = (x1 + x2) / 2
        dash = DASH if f['state'] in ('pending', 'confirm') else ''
        p.append(f'<path d="M{x1} {y1} H{xm} V{y2} H{x2}" fill="none" stroke="{COLOR.get(f["state"], COLOR["arrow"])}" '
                 f'stroke-width="1.5" marker-end="url(#arrow)"{dash}/>')
        label = f['label'] + (' (default)' if f['default'] else '')
        if label.strip():
            lx, ly, anchor = (xm, y1 - 6, 'middle') if y1 == y2 else (xm + 4, (y1 + y2) / 2, 'start')
            p.append(f'<text x="{lx}" y="{ly}" text-anchor="{anchor}" font-size="10" fill="#555">{escape(label)}</text>')
    for n, (x, y) in pos.items():
        p.append(_node(el[n], x, y))
    y = bottom + 40
    for block in s['notes']:
        p.append(f'<text x="30" y="{y}" font-size="12" font-weight="700">{escape(block.get("title", ""))}</text>')
        y += 18
        for item in block.get('items', []):
            text, st = (item, '') if isinstance(item, str) else (item.get('text', ''), item.get('state', ''))
            color = COLOR.get(st, '#333') if st else '#333'
            p.append(f'<text x="40" y="{y}" font-size="11" fill="{color}">'
                     f'{escape("- " + (f"[{st}] " if st else "") + text)}</text>')
            y += 16
        y += 8
    p.append(f'<text x="30" y="{y}" font-size="12" font-weight="700">History</text>')
    y += 18
    for c in s['changelog']:
        p.append(f'<text x="40" y="{y}" font-size="11">'
                 f'{escape("v" + str(c.get("version")) + " (" + str(c.get("date")) + "): " + str(c.get("change")))}</text>')
        y += 16
    height = y + 20
    head = (f'<text x="30" y="40" font-size="20" font-weight="700">{escape(s["title"])}</text>'
            f'<text x="30" y="62" font-size="12" fill="#666">{escape(s.get("subtitle", ""))} · '
            f'v{escape(str(s["version"]))} · {escape(str(s["date"]))}</text>')
    defs = ('<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            'orient="auto"><path d="M0 0 L10 5 L0 10 z" fill="#8f8f8f"/></marker></defs>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Arial, sans-serif">{defs}'
           f'<rect width="100%" height="100%" fill="#fff"/>{head}' + '\n'.join(p) + '</svg>')
    return svg, (int(width), int(height))


# ---------------------------------------------------------------- png

def find_browser():
    for c in (r'%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe',
              r'%ProgramFiles%\Microsoft\Edge\Application\msedge.exe',
              r'%ProgramFiles%\Google\Chrome\Application\chrome.exe',
              '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'):
        path = os.path.expandvars(c)
        if os.path.isfile(path):
            return path
    for name in ('msedge', 'chrome', 'google-chrome', 'chromium', 'chromium-browser'):
        if shutil.which(name):
            return shutil.which(name)
    return None


def set_dpi(png, dpi):
    """Rewrites the pHYs chunk. Pixels per metre are rounded UP, or 300 dpi reads back as 299.99."""
    ppm = math.ceil(dpi / 0.0254)
    body = struct.pack('>IIB', ppm, ppm, 1)
    chunk = struct.pack('>I', len(body)) + b'pHYs' + body + struct.pack('>I', zlib.crc32(b'pHYs' + body))
    out, i = [png[:8]], 8
    while i < len(png):
        n = struct.unpack('>I', png[i:i + 4])[0]
        kind, end = png[i + 4:i + 8], i + 12 + n
        if kind != b'pHYs':
            out.append(png[i:end])
        if kind == b'IHDR':
            out.append(chunk)
        i = end
    return b''.join(out)


def png_size(png):
    return struct.unpack('>II', png[16:24])


def to_png(svg, size, dest, dpi=300, target_width=3508):
    """Screenshots the SVG in headless Chromium at a scale of max(2, A4 landscape at 300 dpi), capped at 16000 px."""
    browser = find_browser()
    if not browser:
        raise RuntimeError('no Edge, Chrome or Chromium found: the SVG was written, the PNG was not')
    w, h = size
    scale = math.floor(min(max(2.0, target_width / w), 16000 / w, 16000 / h) * 100) / 100
    folder = tempfile.mkdtemp(prefix='bpmn_')
    try:
        page = os.path.join(folder, 'd.html')
        with open(page, 'w', encoding='utf-8') as f:
            f.write('<!doctype html><meta charset="utf-8"><style>html,body{margin:0;overflow:hidden}'
                    'svg{display:block}</style>' + svg)
        raw = os.path.join(folder, 'shot.png')
        cmd = [browser, '--headless=new', '--disable-gpu', '--hide-scrollbars',
               f'--user-data-dir={os.path.join(folder, "profile")}', f'--force-device-scale-factor={scale}',
               f'--window-size={w},{h}', f'--screenshot={raw}', Path(page).resolve().as_uri()]
        subprocess.run(cmd, capture_output=True, timeout=240)
        if not os.path.isfile(raw):
            cmd[1] = '--headless'
            subprocess.run(cmd, capture_output=True, timeout=240)
        if not os.path.isfile(raw):
            raise RuntimeError(f'the browser wrote no screenshot: {browser}')
        with open(raw, 'rb') as f:
            png = f.read()
        expected = (round(w * scale), round(h * scale))
        if png_size(png) != expected:
            raise RuntimeError(f'screenshot is {png_size(png)}, expected {expected}: check by eye')
        with open(dest, 'wb') as f:
            f.write(set_dpi(png, dpi))
        return expected
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------- the stage chain as a diagram

def from_contract(contract, title='Stage chain', date='', version='1'):
    """A spec derived from a core Contract: one lane per stage, a gate after each, a failed gate loops back."""
    stages = contract.stages
    lanes = [{'id': f's{n}', 'name': f'{n}. {contract.names[n]}'} for n in stages]
    elements = [{'id': 'S01', 'type': 'start', 'label': 'work item opened', 'lane': f's{stages[0]}'}]
    flows = [{'from': 'S01', 'to': f'T{stages[0]:02d}'}]
    for k, n in enumerate(stages):
        task, gate = f'T{n:02d}', f'GX{n:02d}'
        delivered = len(contract.delivers(n))
        elements += [
            {'id': task, 'type': 'user_task', 'label': contract.names[n], 'lane': f's{n}',
             'detail': f'delivers {delivered} artifact(s)'},
            {'id': gate, 'type': 'exclusive_gateway', 'label': f'gate {n} green?', 'lane': f's{n}'},
            {'id': f'LO{n:02d}', 'type': 'link_out', 'lane': f's{n}', 'target': task},
            {'id': f'LI{n:02d}', 'type': 'link_in', 'lane': f's{n}', 'target': task}]
        nxt = f'T{stages[k + 1]:02d}' if k + 1 < len(stages) else 'E01'
        flows += [{'from': task, 'to': gate},
                  {'from': gate, 'to': nxt, 'label': 'exit 0'},
                  {'from': gate, 'to': f'LO{n:02d}', 'label': 'exit 1', 'default': True},
                  {'from': f'LI{n:02d}', 'to': task}]
    elements.append({'id': 'E01', 'type': 'end', 'label': 'chain delivered', 'lane': f's{stages[-1]}'})
    items = []
    for a in contract.artifacts:
        writes = a.writes if isinstance(a.writes, str) else ', '.join(map(str, a.writes))
        reads = ', '.join(map(str, a.consumes)) or '-'
        items.append(f'{a.file}: written by {writes}, read by {reads}')
    return {'title': title, 'subtitle': 'generated from the chain contract', 'version': version,
            'date': date, 'lanes': lanes, 'elements': elements, 'flows': flows,
            'notes': [{'title': 'Artifacts crossing the boundaries', 'items': items}],
            'changelog': [{'version': version, 'date': date, 'change': 'generated from the contract'}]}


# ---------------------------------------------------------------- command

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    paths = [a for a in argv if not a.startswith('--')]
    if len(paths) != 1:
        print('usage: python diagram/bpmn.py <slug>-v<N>.json [--check] [--png]')
        return 2
    path = paths[0]
    if not os.path.isfile(path):
        print(f'ABORTED: spec not found at {path}')
        return 2
    with open(path, encoding='utf-8') as f:
        spec = json.load(f)
    errors, warnings = validate(spec)
    m = re.search(r'-v(\d+)\.json$', path)
    if not m or str(spec.get('version')).split('.')[0] != m.group(1):
        warnings.append('the file name is not <slug>-v<N>.json, or its N differs from the version field')
    for w in warnings:
        print(f'  WARNING {w}')
    for e in errors:
        print(f'  ERROR {e}')
    if errors:
        print(f'{len(errors)} error(s): nothing drawn')
        return 1
    if '--check' in argv:
        print('spec is valid')
        return 0
    svg, size = to_svg(spec)
    base = os.path.splitext(path)[0]
    with open(base + '.svg', 'w', encoding='utf-8') as f:
        f.write(svg)
    print(f'SVG: {base}.svg {size}')
    if '--png' in argv:
        print(f'PNG: {base}.png {to_png(svg, size, base + ".png")}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
