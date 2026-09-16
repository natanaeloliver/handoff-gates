# -*- coding: utf-8 -*-
"""Checks over the card FOLDER. No network, no database: files only.

Every check has a code, and the code shows up in the output because the agent reading the alert needs
to know which rule caught what -- and, when it is a false positive, which rule to loosen.

  P1  the contract artifact exists and is not empty (a header with no content is not a delivery);
  P2  an unchecked `[ ]` box in a gate/delivery section -> the stage did not close. A box under "Next
      steps" is declared pending work, not a block: they are different things, and treating them the
      same was this check's first false positive;
  P3  the required section is present in each artifact (the artifact exists but without the part that
      matters);
  P4  the context file declares `Stage:`, `Chain:`, `Received:` and `Delivering:` at the top;
  P5  a leftover placeholder (`TODO`, `XXX`, `TBD`, `<fill in>`, `???`) inside a CONTRACT artifact;
  P6  what `Received:` points at exists -- this is the intake inspection of the previous stage.

The size floor exists for a measured reason: an artifact created with its header and not one line of
content passes any existence check, and that is how a "delivered" contract reached the next stage
empty.
"""

import os
import re

MIN_BYTES = 400        # below this the artifact is a header, not a delivery
# UPPERCASE markers, compared case-SENSITIVELY. The rule was born from a real false positive in this
# kit: `TODO` matched the Portuguese word "todo" ("every") inside "**todo** filtro que o painel
# oferece", ordinary prose in a legitimate field contract, in a repository written in Portuguese. A
# validator that rejects correct text trains the agent to ignore it, and an ignored validator is a
# checkbox with different syntax.
UPPERCASE_PLACEHOLDERS = ('TODO', 'XXX', 'TBD', 'FIXME', '???')
# A common word only counts when DELIMITED: `<fill in>`, `[to be defined]`, `{complete}`.
DELIMITED_PLACEHOLDERS = ('fill in', 'to be defined', 'complete')

# A section whose unchecked box BLOCKS. The rest of the document may have open boxes at will.
BLOCKING_SECTION = re.compile(r'^#+\s*.*(gate|checklist|deliver|handoff|clos)', re.I)
ANY_SECTION = re.compile(r'^#+\s')
UNCHECKED_BOX = re.compile(r'^\s*[-*]\s*\[ \]')

CONTEXT_FIELDS = ('Stage:', 'Chain:', 'Received:', 'Delivering:')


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


def _size(path):
    """Bytes of the file, or the sum of the files when the artifact is a folder."""
    if os.path.isdir(path):
        total = 0
        for root, _, files in os.walk(path):
            for f in files:
                total += os.path.getsize(os.path.join(root, f))
        return total
    return os.path.getsize(path) if os.path.isfile(path) else 0


def p1_artifacts(folder, contract, stage):
    findings = []
    for a in contract.delivers(stage):
        path = os.path.join(folder, a.file)
        floor = a.min_bytes if a.min_bytes is not None else MIN_BYTES
        if not os.path.exists(path):
            findings.append(_error('P1', f'{a.key}: `{a.file}` is missing -- if missing: {a.if_missing}'))
        elif _size(path) < floor:
            findings.append(_error('P1', f'{a.key}: `{a.file}` is under {floor} bytes '
                                         f'-- a header with no content is not a delivery'))
    return findings


def p2_boxes(text, origin):
    """An unchecked box inside a gate/delivery section."""
    findings, blocking = [], False
    for line in (text or '').splitlines():
        if ANY_SECTION.match(line):
            blocking = bool(BLOCKING_SECTION.match(line))
            continue
        if blocking and UNCHECKED_BOX.match(line):
            findings.append(_error('P2', f'{origin}: unchecked box in a gate section: '
                                         f'{line.strip()[:70]}'))
    return findings


def p3_sections(folder, contract, stage):
    findings = []
    for file, terms in contract.sections(stage).items():
        text = read_file(os.path.join(folder, file))
        if text is None:
            continue                       # its absence is already P1; do not count it twice
        lower = text.lower()
        for term in terms:
            if term.lower() not in lower:
                findings.append(_error('P3', f'{file}: missing required section/term "{term}"'))
    return findings


def p4_context(text):
    findings = []
    if text is None:
        return [_error('P4', 'no context file in the card folder')]
    for field in CONTEXT_FIELDS:
        if field not in text:
            findings.append(_error('P4', f'the context does not declare `{field}` at the top -- '
                                         f'without it the next session rebuilds from memory where it is'))
    return findings


def p5_placeholders(folder, contract, stage):
    findings = []
    for a in contract.delivers(stage):
        path = os.path.join(folder, a.file)
        if os.path.isdir(path) or not os.path.isfile(path):
            continue
        text = read_file(path) or ''
        found = _placeholder(text)
        if found:
            findings.append(_error('P5', f'{a.file}: leftover placeholder `{found}` in a '
                                         f'contract artifact'))
    return findings


def _placeholder(text):
    """The first draft marker found, or None."""
    for mark in UPPERCASE_PLACEHOLDERS:
        if re.search(rf'(?<![\w`]){re.escape(mark)}(?![\w`])', text):
            return mark
    for mark in DELIMITED_PLACEHOLDERS:
        if re.search(rf'[<\[{{]\s*{re.escape(mark)}[^>\]}}]*[>\]}}]', text, re.I):
            return mark
    return None


def p6_received(folder, text, resolve):
    """Every path cited in `Received:` exists. `resolve` translates a ticket into a folder."""
    findings = []
    if not text:
        return findings
    m = re.search(r'Received:\*{0,2}\s*(.+)', text)
    if not m:
        return findings
    raw = m.group(1).strip()
    if raw in ('-', ''):
        return findings
    for item in re.split(r'[,;]', raw):
        target = item.strip().strip('`*').strip()
        if not target or '/' not in target:
            continue
        owner, _, rest = target.partition('/')
        base = resolve(owner) if resolve else os.path.join(folder, '..', owner)
        if not os.path.exists(os.path.join(base, rest)):
            findings.append(_error('P6', f'`Received:` points at `{target}`, which does not exist'))
    return findings


def run(folder, contract, stage, intake_only=False, resolve=None):
    """Returns the list of findings. Printing and deciding the exit code is the gate's job."""
    context = read_file(os.path.join(folder, 'CONTEXT.md'))
    findings = p4_context(context) + p6_received(folder, context, resolve)
    if intake_only:
        return findings
    findings += p1_artifacts(folder, contract, stage)
    findings += p3_sections(folder, contract, stage)
    findings += p5_placeholders(folder, contract, stage)
    findings += p2_boxes(context, 'CONTEXT.md')
    for a in contract.delivers(stage):
        path = os.path.join(folder, a.file)
        if os.path.isfile(path):
            findings += p2_boxes(read_file(path), a.file)
    return findings
