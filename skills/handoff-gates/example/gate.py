# -*- coding: utf-8 -*-
"""The single boundary command, wired to the example chain.

This is the file you copy and adapt. The core already defines the two moments (intake and close);
this file only says where the chain lives and which domain validators run at each moment.

    HANDOFF_GATES_ROOT=example/chain HANDOFF_GATES_REGISTRY=example/defect_registry.md \\
        python example/gate.py CARD-102 --stage 2 --intake

`extras` is where your domain validators go, and the example ships one on purpose: a check that
MEASURES THE RESULT instead of reading the code that produced it. Here it reads the accumulating
header of each query (`source[N]` / `measured[N]`) and requires the number to be restated when a
source changes -- see `patterns/` for the full catalogue, by medium.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import plan                            # noqa: E402
from core.gate import Gate                       # noqa: E402
from example.chain import CONTRACT               # noqa: E402
from example import field_contract, query_header  # noqa: E402


def build(root, registry=None):
    extras = {
        'intake': [
            ('numbers delivered by the previous stage [informational]',
             lambda folder, stage, chain: _previous_numbers(chain, stage, root)),
        ],
        'close': [
            ('numbers this stage delivers',
             lambda folder, stage, chain: query_header.check_folder(folder, stage)),
            ('do the fields pending extraction carry proof?',
             lambda folder, stage, chain: field_contract.check_folder(folder) if stage == 1 else 0),
            ('hypotheses within budget, plan approved before code?',
             lambda folder, stage, chain: plan.check_folder(folder, closing=True) if stage == 2 else 0),
        ],
    }
    return Gate(CONTRACT, root, registry_file=registry, extras=extras)


def _previous_numbers(chain, stage, root):
    """At intake, what the previous stage delivered is INFORMATIONAL.

    A rule worth copying: at intake, whatever sits in the folder of whoever delivered is informational;
    it blocks at the close of whoever can fix it. A gate that becomes an obstacle gets worked around.
    """
    owner = chain.get(stage - 1)
    if not owner:
        print('  (the chain does not declare the previous stage)')
        return 0
    query_header.check_folder(os.path.join(root, owner), stage - 1, blocking=False)
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    root = os.environ.get('HANDOFF_GATES_ROOT') or os.getcwd()
    registry = os.environ.get('HANDOFF_GATES_REGISTRY')
    return build(root, registry).main(argv)


if __name__ == '__main__':
    sys.exit(main())
