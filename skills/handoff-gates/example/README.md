# The example chain

A working chain of two cards, so the boundary command has something to run against. It is not an
illustration: `selftest.py` exercises it, and it was by running this example that the only real false
positive of the kit showed up (the placeholder check rejecting an ordinary word inside a legitimate
sentence).

```
CARD-101 (analysis)  ->  CARD-102 (extraction/model)  ->  CARD-103 (validation)  ->  CARD-104 (visualization)
```

Only the first two exist on disk. The last two appear in the chain declaration and have no folder, on
purpose: that is what lets the negative control "stage 3 cannot take in, because stage 2 has not
delivered" be exercised.

## What to run

Both paths come from environment variables, so the kit does not assume where the cards live:

```bash
export HANDOFF_GATES_ROOT=example/chain
export HANDOFF_GATES_REGISTRY=example/defect_registry.md
```

| Command | Must return |
|---|---|
| `python example/gate.py CARD-101 --stage 1` | **0**. Stage 1 delivered its five artifacts, the defect registry has nothing `open` sourced at stage 1, both queries have a valid header, every field pending extraction carries proof, and stage 2 could take in |
| `python example/gate.py CARD-102 --stage 2 --intake` | **0**. Stage 1 delivered **and declared its close**, and the four contracts stage 2 consumes are in the folder of whoever writes them |
| `python example/gate.py CARD-102 --stage 2` | **1**. Stage 2 has delivered nothing yet: the dictionary, the plan, the hypothesis log and the model declaration are missing, and there is no approved plan |
| `python example/gate.py CARD-103 --stage 3 --intake` | **1**. The folder does not exist, the chain is not read and the stage 2 contract is nowhere |

## A test written for one change

`change_test.py` is the read-only test a stage ships with a rule change, on a fictitious fixture:
reason code `R20` moves from `billing` to `account`, and `R99` has no destination yet (2 rows, the
rule owner has not decided).

```bash
python example/change_test.py --seed tickets.db   # writes the fixture
python example/change_test.py tickets.db          # exit 0
```

| Scenario | Must return |
|---|---|
| the intact fixture | **0**. `OK` for the universe and the two cases, `SKIPPED` for `R50` (optional, not in the data yet), `PENDING` for the 2 known `R99` rows, both references declared, the impact table, `TEST PASSED` |
| `python example/change_test.py nope.db` | **2**. `ABORTED: not found or empty: ['nope.db']`, before anything is read |
| one more `R99` row inserted | **1**. The exception was declared as 2 and measures 3: `FAILED`, `TEST FAILED (1)` |
| `delete from ticket` | **1**. Only the universe assertion runs and fails. Without it, "no other code without a destination" would pass with 0 of 0 |

And the check on the check: change `'R20': 'account'` to `'billing'` in `MAPPING` and case 1 must
turn `FAILED`. The four scenarios run inside `python selftest.py`.

## A stage that plans before it codes

`plan_stage.py` is a planning stage on a fictitious fixture: the requester's sheet says the average
handling time is 12.4 minutes. The log tries `mean over all tickets` (13.9), fixes a time zone error
inside the same rule (13.6, a `fix`, so it does not spend the budget), then tries `mean over closed
tickets only` (12.4, a match). The plan tables the request in the requester's numbering (1.1, 1.2,
2.0), puts the baseline first, measures the validation cost and carries the approval line.

```bash
python example/plan_stage.py --seed card   # writes the fixture
python example/plan_stage.py card          # exit 0
python core/plan.py card --stop            # the stop report, when the budget runs out with no match
```

| Scenario | Must return |
|---|---|
| the intact fixture | **0**. Two rules of a budget of 3, the second matches, the plan is approved and the code sits next to it |
| two more distinct rules appended (4 in all) | **1**. `H3`: the agent did not stop at rule 3, even though the fourth matched |
| the same log with `HANDOFF_GATES_MAX_HYPOTHESES=5` | **0**. The budget is per user |
| `HANDOFF_GATES_MAX_HYPOTHESES=zero` | **2**. `ABORTED`, naming the variable; never a silent fall back to 3 |
| three rules, none within the tolerance, no `stop_report.md` | **1**. `H4`: stop and hand the table back. After `--stop` the check during the stage is green, and the close stays red (`H5`) until the requester answers |
| the approval line removed, the code still there | **1**. `A1`: code before the plan was approved |

The six scenarios run inside `python selftest.py`.

## What each piece of the example demonstrates

| Piece | What it is there to show |
|---|---|
| `CARD-101/CONTEXT.md` | the four-field header, the `Closed:` declaration written by the command, and an open box under "Next steps" that does **not** block |
| `CARD-101/fields_and_sources.md` | the filter field section, required because of a measured defect; and the **two accepted proofs** for a field not yet extracted (a number measured in the source, or a declared reason the source does not answer) |
| `CARD-101/tracks.md` | self-delivery: the artifact a stage owes to itself, with every track declared done **with evidence** |
| `CARD-101/decisions_and_questions.md` | a discard with the number that decided it, which is what closes the subject for the next card |
| `CARD-101/queries/*.sql` | the accumulating header with `source[N]` and `measured[N]`, and a `case` whose labels match the declared `bands` |
| `CARD-102/CONTEXT.md` | the `Chain:` block **broken across two lines**, the blind spot that silently switched off the check that ends a stage |
| `defect_registry.md` | the four states, with an `open` sourced at stage 2 (which blocks the close of stage 2), a `deferred` with a reason, an owner and a deadline (warns, does not block, and blocks again once the date passes), a `fixed` that is only listed, and the history of the ones that became checks. The format's example row sits inside a code block, which the parser ignores on purpose |

## How to break it on purpose, to watch the gate fail

Each change below makes the command exit 1, and the message says which rule caught it:

1. delete `CARD-101/tracks.md` -> `P1`, with the contract's "if missing" printed alongside;
2. empty `CARD-101/decisions_and_questions.md` down to under 400 bytes -> `P1`, a header is not a delivery;
3. remove the `## Filter fields` line from `fields_and_sources.md` -> `P3`;
4. add a `-- source[2]` and a `-- measured[2]` with a different value to query I1, without writing
   `change[2]` -> `C4`. It is the central check of the accumulating header, and it needs two
   measurements to have anything to compare;
5. add `when age < 40 then '31 to 40'` to query I2 -> `Q3`, a label outside the declared bands;
6. change the state of `DEF-001` to `open` -> the intake of stage 2 starts blocking;
7. delete the `Closed:` line from `CARD-101/CONTEXT.md` -> the intake of stage 2 fails, even with
   every artifact in place;
8. remove `a domain of 9 values, 100% populated in the source` from the `branch_code` row in
   `fields_and_sources.md` -> the close of stage 1 fails: a field pending extraction with no measured
   number and no declared reason is indistinguishable from a guess (`FC1`);
9. remove the `review by ...` from the remedy of `DEF-011`, or replace the date with one already
   past -> `deferred WITH NO DEADLINE` comes back at every boundary sourced at stage 3. Deferring is
   a decision with an expiry, not an archive;
10. copy the `DEF-002` row changing only the defect text, keeping the ID -> **every** boundary starts
    failing, including the intake of stage 1: an ambiguous ID makes every citation from outside the
    file point at two defects.

The seventh is the one that tends to surprise, and the most important: an artifact in place proves a
file exists, not that the stage finished.
