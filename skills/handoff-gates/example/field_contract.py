# -*- coding: utf-8 -*-
"""The second domain validator of the example: a pending field has to carry proof it was tried.

It is charged at the CLOSE of stage 1, because whoever pays is stage 2, and by then it is too late.
"""

import os
import re
import unicodedata

_MISSING = re.compile(r'not\s+extracted|to\s+extract', re.I)
_HAS_NUMBER = re.compile(r'\d')
# Phrases that state, explicitly, that the source was queried and did NOT answer. Without one of
# them, the only accepted proof is a measured number, which only exists if someone ran the query.
_NO_ANSWER = ('does not answer', 'no access', 'no permission', 'no grant', 'awaiting grant',
              'does not exist in the source', 'table does not exist')


def _unaccented(txt):
    stripped = unicodedata.normalize('NFKD', str(txt))
    return ''.join(c for c in stripped if not unicodedata.combining(c)).lower()


def fields_without_proof(text):
    """The fields marked as pending extraction with NO proof at all that the source answers.

    Originating defect: stage 1 marked rows as "not extracted" without querying the source, and stage
    2 only discovered, while writing the extraction, that two tables did not answer -- one for lack of
    permission, the other because it did not exist under that name. The rule that came out of it: **a
    source that was never tried does not pass**.

    The accepted proof is a measured number (a count, a coverage, a percentage), which only exists if
    someone ran the query; the alternative is to declare that the source does NOT answer, and why,
    which is also the result of having tried. What does not pass is the row that only says "not
    extracted", indistinguishable from a guess. Same criterion as the mandatory number in the defect
    registry: the justification is verifiable or it does not count.
    """
    without_proof = []
    in_block = False
    for line in (text or '').splitlines():
        if line.lstrip().startswith('```'):
            in_block = not in_block
            continue
        if in_block or not line.lstrip().startswith('|'):
            continue
        col = [c.strip() for c in line.strip().strip('|').split('|')]
        # The status is the LAST cell of the row, by convention of the field contract.
        if len(col) < 3 or not _MISSING.search(col[-1]):
            continue
        status = _unaccented(col[-1])
        if any(f in status for f in _NO_ANSWER) or _HAS_NUMBER.search(status):
            continue
        without_proof.append(col[0].strip('` '))
    return without_proof


def check_folder(folder, out=print):
    path = os.path.join(folder, 'fields_and_sources.md')
    if not os.path.isfile(path):
        out('  (no field contract in this folder)')
        return 0
    with open(path, encoding='utf-8') as f:
        without_proof = fields_without_proof(f.read())
    if not without_proof:
        out('  [ok] every field pending extraction has a measured number or a declared reason')
        return 0
    out(f'  [FC1] ERROR {len(without_proof)} field(s) pending extraction with no measured number and no '
        f'declaration that the source does not answer: {", ".join(without_proof[:5])}')
    out('        query the source over the connection extraction will use and write the number, or '
        'declare why it does not answer')
    return 1
