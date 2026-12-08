# handoff-gates

**Executable quality gates at the handoff between stages** - for a team, or for a coding agent.

A Claude Code skill that builds, inside your repository, a staged workflow where every boundary is a
single command that exits non-zero: a written contract of what crosses each handoff, a defect
registry with a measured number per row, and validators that measure **the result of the work**
rather than only the code that produced it.

Most quality gates run on code: lint, coverage, a CI threshold. This one runs on the boundary
*between* stages, and on what the stage actually produced - the numbers in the table, the pixels on
the screen, the labels over the text.

## Why not a checklist

Because checklists were measured, and they do not hold. In the system this kit came from, out of the
11 times a validation stage handed work back to the previous stage, **6 had a written, in-force gate
item** and passed anyway. The box is self-assessed and ticking it costs nothing.

Making the gate executable solved half of it. The other half showed up straight after: there were 3
to 5 commands per boundary, each with its own path convention, and nothing ran them as a set. **A
command the agent has to remember to type is a checkbox with different syntax.** Hence one boundary,
one command, one exit code.

## Install

```
/plugin install github.com/natanaeloliver/handoff-gates
```

Or copy `skills/handoff-gates/` into your project's `.claude/skills/`.

Then ask for what you want built: *"set up handoff gates for our analysis -> modelling -> validation
-> dashboard flow"*. The skill interviews the flow, copies the core in, and writes the domain layer
around it.

## Run it without installing anything

Only Python, no dependencies:

```bash
cd skills/handoff-gates
python selftest.py            # core + patterns + diagram + the example chain: 206 cases
python core/selftest.py       # the core alone: 109 cases, 41 negative controls
python patterns/selftest.py   # the result-measurement patterns: 59 cases, 24 negative controls
python diagram/selftest.py    # the process diagram validator: 23 cases, 7 negative controls
python example/chain.py --table   # the contract table, generated
```

The stage chain can also be drawn from the same contract, through a validator that exits non-zero on
modelling errors (the PNG step needs a Chromium-based browser already installed):

```bash
python example/chain.py --diagram chain-v1.json
python diagram/bpmn.py chain-v1.json [--png]
```

A stage that has to reproduce a number the requester already has can run on a budget of hypotheses,
with its plan approved before any code (`core/plan.py`, rules in `SKILL.md`). The budget is per user:
`HANDOFF_GATES_MAX_HYPOTHESES`, from the environment or from a `.env` file at the project root, default
3. An invalid value aborts with exit 2 instead of falling back to the default.

```bash
python core/plan.py <card folder>          # exit 1 past the budget, with no stop report, or with code before approval
python core/plan.py <card folder> --stop   # writes stop_report.md from the hypothesis log
```

And the boundary command itself, against the example chain:

```bash
cd skills/handoff-gates
HANDOFF_GATES_ROOT=example/chain HANDOFF_GATES_REGISTRY=example/defect_registry.md \
  python example/gate.py CARD-102 --stage 2 --intake
```

What each command must return, and ten ways to break the example on purpose and watch the gate fail,
are in [`example/README.md`](skills/handoff-gates/example/README.md).

## The six ideas

**1. A boundary between two stages needs an artifact, not a verbal handoff.** What is not written
down is reconstructed from memory by the next stage, and it is in the reconstructing that one stage
starts doing another's job. Every artifact declares who writes it, who consumes it and **what happens
if it is missing** - and the "if missing" is not rhetoric: it is the measured defect that made the
artifact exist.

**2. The gate is a command that exits non-zero, never a checkbox.** See above, with the numbers.

**3. A threshold in prose is worse than no threshold**, because it gives the impression of coverage.
Every threshold in this kit replaces one that passed with the defect present, and carries in its own
body the number that proved the old one was loose. The canonical example: "the aggregate has fewer
rows than the fact table" **approves** an aggregate that lost keys, and that is exactly what happened.

**4. Every check enters with a known-bad case and a negative control.** The known-bad is the real
defect that made it exist; the negative control is the similar, legitimate case. Without the first,
the check proves it compiles; without the second, it proves only that it rejects. On the first run of
the original validators against real data, **half the corrections were false positives**, and a false
positive is the more expensive of the two, because it makes the agent undo what was right.

**5. Single source.** The artifact list lives in a data structure, the gate derives from it what to
charge for, and the prose table is **generated** from it. When there were two, they diverged in three
places within one chain.

**6. Every boundary check has two directions, and the one that usually goes missing is the second.**
Charging only for "what I declared exists" lets through what exists and nobody declared, which is the
same defect seen from outside. And the corollary that runs through the whole kit: **green has to
prove it measured something.** A not-null test over a 0-row table returns 0 failures and passes.

## Measuring the result, by medium

The part that is not about process. What a gate measures depends on what the stage produced:

| Medium | You cannot verify it by | The gate measures |
|---|---|---|
| numbers in tables | reading the transformation code | the same expression run against the source and the target: the sum, the key count on the pair, the domain in both directions |
| pixels in a browser | typecheck and lint | DOM and canvas probes against a baseline measured the same way, plus a screenshot for what the probes cannot see |
| labels over free text | asserting on a handful of examples | a hand-read sample with a measured false positive rate, a third state for absence, a control for every filter |

Each one is a module in [`patterns/`](skills/handoff-gates/patterns), with the measured defect behind
every threshold, and both cases per check.

## Layout

```
skills/handoff-gates/
  SKILL.md        what the agent follows to build the system in your repository
  core/           copied unchanged into the target repo; never authored per project
  patterns/       result measurement by medium: tabular, rendered UI, extracted text
  diagram/        process diagrams from a JSON spec: validator, layout, SVG/PNG, transcript recipe
  example/        a four-stage chain that runs, plus its own gate command
  selftest.py     the four suites; green here means the kit is sound
DEVELOPMENT.md    the order the pieces were built in, and what each one cost
```

## License

MIT. See [LICENSE](LICENSE).
