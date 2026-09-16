# -*- coding: utf-8 -*-
"""The SESSION close gate. It applies to any kind of work item, with or without a chain.

**Why this is not `gate.py`, and why both have to exist.** `gate.py` validates the boundary BETWEEN
STAGES: the contract stage N hands to N+1. Nothing validated the other axis -- the end of the session
-- which applies even to a work item with no chain at all (planning, internal improvement, a one-off
fix).

The measured case that produced this script: a work item declared its close in the context file
while, at the same time, (a) the Current Status of that very file said "under review with the analyst,
report still to be regenerated" and (b) the session log had no entry for the day -- the session's work
(19 query headers, one new query, two renames, one defect promotion) stayed out of the audit trail.
The boundary gate passed green on the first two and does not look at the third, because none of them
is a contract between stages.

**Two natures of check, and the second is what makes this script work.** The mechanical ones the
script decides on its own. The ones that depend on a human decision (log the hours? move the card?
notify the team?) it does NOT decide and does NOT execute: it requires the answer to be **declared**
in the day's entry. Both answers pass; silence does not. It is the same pattern as the exception
declared with a number and a reason -- the only one that has been shown to hold.
"""

import os
import re
import subprocess

MIN_ENTRY_BYTES = 400        # below this the entry is a header, not an audit trail

# What CONTRADICTS a work item declared closed.
#
# Only the DECLARATIVE form -- `Pending:` with a colon, and "under review". The bare word `pending`
# does NOT count, and this check's first version got exactly that wrong: in a phase table, the later
# phases of an ongoing work item are legitimately marked `pending`, and the legend line itself
# enumerates the statuses. Three false positives in a single work item.
CONTRADICTS = re.compile(r'\*{0,2}Pending\*{0,2}\s*:|under review|in review', re.I)
LEGEND_LINE = re.compile(r'^\s*>?\s*\*{0,2}Legend\*{0,2}\s*:.*$', re.I | re.M)

# Declarations required in the day's entry: (name, what the line has to carry besides the label).
# Swapping this list is how the script is adapted to another context -- the mechanism does not change.
DEFAULT_DECLARATIONS = (
    ('Hours', re.compile(r'^\s*Hours\s*:\s*\S+', re.I | re.M)),
    ('Delivery', re.compile(r'^\s*Delivery\s*:\s*\S+', re.I | re.M)),
)


class Finding:
    def __init__(self, code, severity, text):
        self.code, self.severity, self.text = code, severity, text

    def __str__(self):
        return f'[{self.code}] {self.text}'


def _error(c, t):
    return Finding(c, 'error', t)


def _warning(c, t):
    return Finding(c, 'warning', t)


def read_file(path):
    try:
        with open(path, encoding='utf-8') as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def without_code_blocks(text):
    """Strips ``` ... ``` so an example is not analysed as if it were a real declaration."""
    return re.sub(r'```.*?```', '', text or '', flags=re.S)


def entry_for_day(text, day):
    """The slice of the session log that starts at the day's heading and runs to the next heading."""
    if not text:
        return None
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.lstrip().startswith('#') and day in line:
            start = i
            break
    if start is None:
        return None
    # Heading level = how many `#` it has, counted on the line WITHOUT its indentation. Until
    # 2026-09-04 the cut compared `len(line) - len(line.lstrip())`, which is the INDENTATION and not
    # the level: since headings are rarely indented, that returned 0 for everyone, and the day's entry
    # ended at the first `###` inside it. Effect: an entry with a subsection became "a header, not an
    # audit trail" under F2. Found when wiring this core into a real gate.
    raw_start = lines[start].lstrip()
    level = len(raw_start) - len(raw_start.lstrip('#'))
    for j in range(start + 1, len(lines)):
        raw = lines[j].lstrip()
        if not raw.startswith('#'):
            continue
        if (len(raw) - len(raw.lstrip('#'))) <= level:
            return '\n'.join(lines[start:j])
    return '\n'.join(lines[start:])


def f1_contradiction(context):
    """A declared close against the context's own text."""
    if not context or not re.search(r'\*\*Closed(?: stage \d+)?:', context):
        return []
    clean = LEGEND_LINE.sub('', without_code_blocks(context))
    findings = []
    for m in CONTRADICTS.finditer(clean):
        excerpt = clean[m.start():m.start() + 90].replace('\n', ' ')
        findings.append(_error('F1', f'the context declares a close and at the same time says: "{excerpt}"'))
    return findings


def f2_entry(entry, day):
    if entry is None:
        return [_error('F2', f'the session log has no entry for {day}: the session\'s work stays '
                             f'out of the audit trail')]
    if len(entry.encode('utf-8')) < MIN_ENTRY_BYTES:
        return [_error('F2', f'the entry for {day} is under {MIN_ENTRY_BYTES} bytes -- a header, '
                             f'not a record of what was done')]
    return []


def f3_declarations(entry, declarations):
    """The decisions the script does NOT make: it requires the written answer, whatever it is."""
    if entry is None:
        return []
    findings = []
    for name, pattern in declarations:
        if not pattern.search(entry):
            findings.append(_error('F3', f'the day\'s entry does not declare `{name}:`. The script '
                                         f'does not decide for you, but silence does not pass: both '
                                         f'answers count, absence does not'))
    return findings


def f4_repos(repos):
    """A repository touched and not committed. A warning, not an error: it may be deliberate work in progress."""
    findings = []
    for repo in repos or ():
        if not os.path.isdir(os.path.join(repo, '.git')):
            continue
        try:
            r = subprocess.run(['git', '-C', repo, 'status', '--porcelain'],
                               capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            findings.append(_warning('F4', f'{os.path.basename(repo)}: could not run git status'))
            continue
        dirty = [x for x in r.stdout.splitlines() if x.strip()]
        if dirty:
            findings.append(_warning('F4', f'{os.path.basename(repo)}: {len(dirty)} file(s) '
                                           f'changed and not committed'))
    return findings


def run(folder, day, declarations=DEFAULT_DECLARATIONS, repos=()):
    context = read_file(os.path.join(folder, 'CONTEXT.md'))
    log = read_file(os.path.join(folder, 'session_log.md'))
    entry = entry_for_day(log, day)
    return (f1_contradiction(context) + f2_entry(entry, day)
            + f3_declarations(entry, declarations) + f4_repos(repos))


def report(folder, day, declarations=DEFAULT_DECLARATIONS, repos=(), out=print):
    findings = run(folder, day, declarations, repos)
    for f in findings:
        out(f'  {f}')
    if not findings:
        out('  close ok: context is consistent, the day\'s entry is there and decisions are declared')
    return 1 if any(f.severity == 'error' for f in findings) else 0
