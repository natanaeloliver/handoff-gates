# -*- coding: utf-8 -*-
"""The four-stage chain of a dashboard card, as an INSTANCE of the core contract.

This file is the reference implementation. It adds no machinery: it only declares which artifacts
exist, who writes them, who consumes them and which measured defect justifies each one. Swapping this
file for another one is how the kit is adapted to a flow that is not BI.

    python example/chain.py --table      # generates the table for the method document

**Never hand-edit the table in the document.** It is the output of this command. The list used to
live in two places (the prose and a structure inside the validator) and the two diverged in three
spots: one contract was promised in the prose and enforced by no code at all -- exactly 1 copy of it
existed in the whole repository, in the folder of whoever was supposed to RECEIVE it -- and two were
enforced by the code without appearing in the prose.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.contract import Artifact, Contract          # noqa: E402

NAMES = {1: 'analysis', 2: 'extraction/model', 3: 'validation', 4: 'visualization'}

ARTIFACTS = [
    Artifact(
        'Indicator', 'indicators.md', writes=[1], consumes=[2, 3, 4],
        if_missing='the structure implements whatever formula the agent remembers',
        sections=['formula', 'grain', 'universe', 'bands']),
    Artifact(
        'Field', 'fields_and_sources.md', writes=[1], consumes=[2],
        if_missing='the models are born without the filter fields',
        # The filter section is required because of a measured defect: the filters the business asked
        # for were not recorded in the contract, and therefore never reached extraction, which built
        # the models without them. The cost showed up two stages later, as 44 missing columns.
        sections=['filter fields']),
    Artifact(
        'Decision', 'decisions_and_questions.md', writes=[1], consumes=[2, 3],
        if_missing='the next stage relitigates what was already decided with the analyst'),
    Artifact(
        'Track', 'tracks.md', writes=[1], consumes=[1], self_delivered=True,
        # SELF-DELIVERY: the only artifact a stage owes to ITSELF, and the shape exists for it.
        # `consumes()` only looks at earlier stages, so it never becomes an intake requirement for
        # anyone -- and that is precisely why it has to be charged at the close of stage 1 itself.
        # Measured: the same defect twice in five days, with the rule already written between them.
        if_missing='external benchmark, EDA and feasibility become pending work only the analyst asks for',
        sections=['Track A', 'Track B', 'Track C']),
    Artifact(
        'Data', 'data_dictionary.md', writes=[2], consumes=[3, 4],
        if_missing='validation rewrites the queries guessing the mapping',
        sections=['query mapping', 'field mapping', 'flag']),
    Artifact(
        'Plan', 'implementation_plan.md', writes=[2], consumes=[3],
        if_missing='the structure is born without the analyst\'s agreement on aggregate vs closed indicator',
        # What is inside the requested items, the tests and the cost is read by core/plan.py; the
        # approval line is the one a human writes, and code without it fails the close.
        sections=['requested items', 'rules', 'tables and columns', 'downstream', 'tests',
                  'validation cost']),
    Artifact(
        'Hypothesis', 'hypotheses.md', writes=[2], consumes=[3],
        if_missing='the rule that lands on the reference first gets implemented, and nobody knows how '
                   'many were tried',
        # A fixed-shape record: core/plan.py measures it by its rows, so the byte floor would be a
        # false positive on a log with one attempt.
        min_bytes=1),
    Artifact(
        'Model', 'gate.json', writes=[2], consumes=[3],
        if_missing='validation becomes the stage that repairs structure'),
    Artifact(
        'Number', 'queries', writes=[1, 3], consumes=[2, 3, 4],
        # `queries/` travels along the chain and is EDITED IN PLACE. Assigning it to a single stage is
        # what licenses every stage to create its own copy, which is where the number that changes for
        # no reason comes from: four rewrites are four chances to diverge.
        if_missing='the number changes between stages and nobody knows why'),
    Artifact(
        'Divergence', 'divergences.md', writes=[3], consumes=[4],
        if_missing='the view publishes a number that changed value without knowing it changed'),
    Artifact(
        'Design', 'design', writes=[4], consumes=[],
        if_missing='the view is written straight into code, with no human refinement step'),
    Artifact(
        'Screen', 'the screen standard (measured, not written)', writes='-', consumes=[3, 4],
        outside_folder=True,
        if_missing='stage 3 materializes a cut that stage 4 had already validated differently'),
    Artifact(
        'Defect', 'the boundary defect registry', writes='whoever pays for the defect',
        consumes=[1, 2, 3, 4], outside_folder=True,
        if_missing='the defect comes back in the next chain: context and log are write memory'),
]

CONTRACT = Contract(NAMES, ARTIFACTS)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    problems = CONTRACT.problems()
    if '--table' in argv:
        print('<!-- generated by: python example/chain.py --table -->\n')
        print(CONTRACT.markdown_table())
        return 0
    if '--diagram' in argv:
        return _diagram(argv[argv.index('--diagram') + 1:])
    for p in problems:
        print(f'  ERROR {p}')
    if problems:
        return 1
    print(f'contract is sound: {len(ARTIFACTS)} artifacts, every one with a producer, a consumer '
          f'and the defect that justifies it')
    for s in CONTRACT.stages:
        delivers = ', '.join(a.file for a in CONTRACT.delivers(s))
        receives = ', '.join(f'{a.file} (from {o})' for a, o in CONTRACT.consumes(s)) or '-'
        print(f'  stage {s} ({NAMES[s]})\n    delivers: {delivers}\n    receives: {receives}')
    return 0


def _diagram(rest):
    """Writes the diagram spec DERIVED from the contract; draw it with `python diagram/bpmn.py`."""
    import datetime
    import json
    from diagram.bpmn import from_contract
    path = rest[0] if rest else 'chain-v1.json'
    spec = from_contract(CONTRACT, date=datetime.date.today().isoformat())
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(spec, f, indent=2)
    print(f'spec written to {path}: python diagram/bpmn.py {path}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
