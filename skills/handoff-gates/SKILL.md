---
name: handoff-gates
description: Builds a staged workflow with executable quality gates at every handoff - a written contract between stages, one gate command per boundary that exits non-zero, a defect registry, and validators that measure the RESULT of the work (query against query, screenshot and DOM probes, hand-read samples) rather than only the code. Use when the user wants quality gates, stage gates, a validation system, a review pipeline, or when work keeps breaking at the handoff between stages, phases or agents.
---

# handoff-gates

Build, inside the user's repository, a staged workflow whose boundaries are enforced by a command
that exits non-zero.

You are not writing a checklist. The whole point of this skill is that checklists do not hold:
measured in the system this kit came from, out of the 11 times a validation stage handed work back to
the previous stage, **6 had a written, in-force gate item** and passed anyway. A box costs nothing to
tick. A command that exits 1 cannot be ticked.

## What you are building

| Layer | Who writes it | What it is |
|---|---|---|
| `core/` | **copied, never authored** | contract, gate, folder checks, defect registry, session close, assertions for one change, the planning stage |
| the domain | you, from the interview | the chain (`chain.py`), the gate wiring (`gate.py`), the validators |
| the registry | starts empty | one row per boundary defect, each with a measured number |

The core is generic and already tested (`python core/selftest.py`, 109 cases, 41 negative controls).
Do not rewrite it, do not "improve" it, do not translate it. Copy it. Everything specific to the
user's flow lives in the domain layer, which is small.

## Step 1. Interview the flow

Do not start writing files. Get these answers first, and if the user cannot answer one, that is the
finding, not a blocker to route around.

1. **What are the stages?** Names and order. Three to six is typical. If there is only one, there is
   no handoff and this skill is the wrong tool.
2. **What crosses each boundary?** For every artifact: the file, which stage writes it, which stages
   consume it, and **what happens if it is missing**. The last one is mandatory: an artifact with no
   stated cost is a rule nobody will run. Ask for the real incident, not a hypothetical.
3. **What does the work produce at the end of each stage?** Numbers in tables, pixels in a browser,
   labels over text, an API response, a file. This picks the pattern in step 4.
4. **What has actually gone wrong at a handoff?** With numbers, if they have them. These are the
   first rows of the defect registry and the justification for the first validators.
5. **One folder per stage, or one folder per item travelling through all stages?** Both are
   legitimate and the core serves both; the second needs `mark_per_stage=True`, otherwise the close
   of stage 1 answers for every later stage and every boundary after it passes for free.

When the flow comes from a conversation, a meeting or a transcript rather than from someone who can
answer these questions directly, model it first as a process spec and run it through
`diagram/bpmn.py` (the recipe is in `diagram/README.md`): every "if" becomes a gateway with a default
path, and every exit nobody mentioned goes in as `pending` instead of being invented or dropped. The
validator exits 1 on the modelling holes a talk usually leaves.

## Step 2. Copy the core

Copy this skill's `core/` directory into the user's repository, unchanged. A sensible location is
next to the scripts that will call it. Then run `python core/selftest.py` from the parent directory
of `core/` and confirm it is green **in the target repository**. That run is the first gate of the
installation: if it is red there, stop and fix the placement before writing anything else.

Copy the `patterns/` module your validators will import as well, and only that one: a flow producing
pixels does not need `tabular.py`. `core/` resolves its own imports from the directory above it, so
both packages sit side by side wherever you put them.

## Step 3. Write the chain

Copy `example/chain.py` and replace `NAMES` and `ARTIFACTS` with the answers from step 1. Nothing
else in that file changes.

Rules the core enforces, so you may as well follow them first time:

- every artifact needs `if_missing` filled in;
- an artifact nobody consumes is work thrown away; an artifact nobody writes is the hole the next
  stage pays for. The core reports both;
- an artifact a stage owes **to itself** is legitimate but must be `self_delivered=True`, never
  inferred. It is charged at the close of the stage that writes it, because no later stage would ask
  for it;
- an artifact edited in place by several stages lists all of them in `writes`. Assigning it to one
  stage is what licenses every stage to make its own copy;
- an artifact that is a **fixed-shape record** rather than prose (a few declared numbers, a small
  JSON) gets its own `min_bytes`. The general floor of 400 bytes exists for prose, where size is the
  only cheap measure of "has content"; charged against a complete record it is a false positive, and
  it makes the agent pad the file to pass the gate. Measured twice, in two different flows: a
  complete record of 380 bytes and a hand-read sample of 341.

Run `python chain.py` to have the contract check itself before any real work item exists. Then
generate the prose table with `python chain.py --table` and paste it into the method document. **Never
hand-write that table.** When the list lived in two places, they diverged in three spots within one
chain.

If the user wants a picture of the chain, derive it the same way: `python chain.py --diagram
chain-v1.json` writes a diagram spec from the contract, and `python diagram/bpmn.py chain-v1.json`
validates it and draws the SVG (`--png` for a 300 dpi PNG, which needs a Chromium-based browser on
the machine). Copy `diagram/` only if this is wanted; it is standard library only.

## Step 4. Wire the validators that measure the result

This is the step that separates this system from "write more tests", and it is the one to spend time
on. Read the pattern that matches the medium from step 1:

- **`patterns/tabular.py`** - the work produces numbers in tables. Run the same expression against
  the source and against the target and compare what comes back: the sum, the key count on the pair,
  the domain in both directions. Reading the transformation code proves nothing.
- **`patterns/rendered_ui.py`** - the work produces pixels. DOM and canvas probes for space, count
  and error, each against a baseline measured the same way on something already in production. And
  the boundary stated out loud: the probes do not see appearance, so a visual change is not done
  without a screenshot and a stated verdict on it. Running these needs a browser the agent can drive
  (a Chrome DevTools MCP server or equivalent); if the user has none, say so before wiring the
  pattern, because the checks are unrunnable without one.
- **`patterns/extracted_text.py`** - the work produces labels over free text. A hand-read sample with
  a measured false positive rate, a third state for absence, and a control for every filter.

Wire them into `extras` in your `gate.py`, as `example/gate.py` does. The core already defines the
two moments; the domain only says what to measure.

Two rules that are not obvious and cost real time when you get them wrong:

- **at intake, what sits in the folder of whoever delivered is informational; it blocks at the close
  of whoever can fix it.** A gate that blocks someone with no way to fix the problem gets worked
  around, and a gate that gets worked around is worse than no gate;
- **do not invent thresholds.** Every threshold in the patterns replaces one that passed with the
  defect present, and carries the number that proved the old one was loose. If the user has no
  measured defect for a check yet, that check does not exist yet. The registry starts empty and the
  first defect creates the first validator.

### A test written for one change

When a stage changes a rule (a mapping, a filter, a formula), it ships a read-only test for that
change, built on `core/assertions.py` (`example/change_test.py` is the worked case). Two-state tests
hide the worst outcome: a filter that matched nothing, and an assertion that "no row is wrong" passing
because there were no rows. The rules the module enforces:

- **three states per concrete case.** Matched and right is `OK`, matched and wrong is `FAILED`,
  matched nothing is `FAILED` for a required case and `SKIPPED` for one that may not exist yet. Never
  `OK`;
- **assertion zero is "the universe is not empty"**, and when it fails the test stops there. A run
  that never asserts its universe fails the verdict;
- **pre-flight before any read.** Every file the test opens must exist and be non-empty, or it aborts
  with exit 2 naming the file. Includes, imports and even opening a database (which creates an empty
  file on a wrong path) fail silently or far from the cause;
- **a known exception is `PENDING` with an exact number and a reason.** It passes only while the
  measured count equals the declared one; if it moves either way it is `FAILED`, because either a new
  case appeared or someone fixed it and the declaration went stale. No reason, no exception;
- **the test prints its impact**: `before -> after | rows | value`, which is what the decision maker
  reads and what shows side effects no assertion covered;
- **one verdict line and an exit code.** `TEST PASSED` or `TEST FAILED (n)`, non-zero on any
  `FAILED`, so the gate stops without anyone reading the log. `SKIPPED` and `PENDING` do not fail but
  stay visible;
- **"no reference exists" is a deliverable, declared per item.** Each validated item names what it was
  checked against, or carries `no reference: <reason>`. An item with neither fails.

Order the tests by what they prove. First, a **value baseline against the primary source**, on a
closed and fixed period, over the same universe as the reference query, with a declared tolerance:
it is the only level that tests the rule itself. Second, any column that still repeats the rule by
hand, compared against the central implementation. Third, shape: unique grain, components adding up
to the total, consistency between tables. A table can pass every shape test with the wrong rule.

In SQL, a count that must always return a row is `count(*)` or `coalesce(sum(...), 0)` over the whole
table: `sum` over zero rows is null, and the `if` that reads it passes on exactly the path that should
fail. A baseline written as "passes when it returns no rows" uses a `left join` from the reference and
flags `target is null`; an inner join would return nothing when the period vanished, and pass.

Not every test needs this. A unit test of a pure function with fixed input in the test itself cannot
have an empty universe, and a value that is recomputed on every load with no history cannot hold a
fixed baseline: test its shape and date the published number instead. An exact-number exception does
not fit a count that moves by nature; use a monitor with a ceiling there.

### A stage that plans before it codes

When a stage has to reproduce a number the requester already has (a sheet, a report, a figure quoted
in the meeting), it runs on a budget of hypotheses and gets its plan approved before any code, built on
`core/plan.py` (`example/plan_stage.py` is the worked case). Declare `implementation_plan.md` and
`hypotheses.md` in the chain under the stage that writes them, and wire `plan.check_folder(folder,
closing=True)` into the `close` extras of that stage, as `example/gate.py` does for stage 2. During the
stage, `python core/plan.py <card folder>` is the stop condition: wire it where it runs without anyone
remembering it (a pre-commit hook, the session close). The rules, in order:

1. **read the whole request, not a summary of it written by someone else, and table it item by
   item.** The `Requested items` table of the plan follows the requester's own numbering with the
   section as prefix (`1.1`, `2.0`), never a numbering of its own, so the requester can check item by
   item. Every row carries what was measured, where that number came from and the proposed fix
   (`A2`);
2. **at most N business rules against the reference.** Every attempt is a row of `hypotheses.md`,
   `| # | Rule | Kind | Obtained | Reference |`, under a declared `Tolerance:` (exact when absent).
   `Kind` is `rule` for a new or changed logic and `fix` for a programming error inside a rule already
   tried: a fix does not spend the budget, a change of logic does. An attempt that says neither fails
   (`H1`), and so does a `fix` of a rule not tried before it (`H2`), because that is how a change of
   logic gets spent without being counted. A rule past N fails even when it matches (`H3`): landing on
   the number at the fifth rule is fitting, not reproducing. After N rules with no match the agent
   stops and runs `python core/plan.py <card folder> --stop`, which writes `stop_report.md` from the
   log (rule, number obtained, reference, difference); with no report, or one that misses a rule tried,
   the check fails (`H4`). The report goes to the requester at once, and their answer goes into the log
   as `**Requester answered:** <date> <answer>`, which opens a new budget (an answer line with no
   answer is `H6`). With no reference at all, the log says `no reference: <reason>` instead;
3. **a written plan, approved before any code.** `implementation_plan.md` declares the rules, the
   tables and columns, who reads them downstream, the tests with the value baseline first (`A3`) and
   the measured cost of the validation (`A4`). It carries `**Plan approved:** <date> by <name>`, written
   by the person who approved it, never by the agent and never by the gate. Code next to a plan with no
   approval fails (`A1`), and so does the close with no approval, or with a last round that did not
   match the reference (`H5`). The check sees that code exists, not when it was written: it does not
   prove the order, it prevents code standing next to a plan nobody approved;
4. **the return to the requester goes out after the implementation.** A `reply.md` before the plan is
   approved and the code exists fails (`A5`), unless it is a question that blocks a phase,
   `Blocking question (phase: <phase>): ...`, which goes out the moment it blocks.

N is set per user by `HANDOFF_GATES_MAX_HYPOTHESES`, default 3. The environment wins; otherwise the
value is read from a `.env` file in the directory the command runs from, normally the project root
(`HANDOFF_GATES_MAX_HYPOTHESES=5`; a standard library parser, no dependency). A value that is not a
whole number of at least 1 aborts with exit 2, naming the variable and where it came from. It never
falls back to 3 in silence: a budget nobody knows was ignored is no budget.

## Step 5. Every check ships with two cases

A new check enters with a **known-bad** case (the real defect that made it exist) and a **negative
control** marked `(-)` (the similar, legitimate case). Both, or neither.

This is not diligence. On the first run of the original validators against real data, **half the
corrections were false positives**, not false negatives -- and a false positive is the more expensive
of the two, because it makes the agent undo what was right. A validator with no negative control
trains the user to ignore it, and an ignored validator is a checkbox with different syntax.

Copy the runner from `core/selftest.py` or `patterns/selftest.py`. It has no dependencies.

A check that has never failed proves nothing. When you write one, run it once with the condition
inverted or the data tampered with, and watch it report `FAILED`, before trusting its green.

## Step 6. Start the registry, and verify

Copy `example/defect_registry.md`, delete the example rows, keep the four states and the format. Then
put in the defects from question 4 of the interview, each with its measured number. A defect with no
number does not get in: without it there is no telling whether it came back.

IDs are minted as "highest + 1", so two sessions on the same checkout can mint the same one. The gate
already fails every boundary while an ID is duplicated; also wire `python core/registry.py
<registry.md>` where it runs without anyone remembering it (a pre-commit hook, the session close, CI).
The tie-break and the renumbering log are described in the example registry.

Verify the installation, in this order, and report what each one returned:

1. `python core/selftest.py` - green in the target repository;
2. `python <domain>/selftest.py` - your new checks, with both cases each;
3. `python chain.py` - the contract checks itself;
4. the gate against a **real** work item, at intake and at close;
5. break one thing on purpose - delete a contract artifact - and confirm the gate exits 1 and names
   the rule that caught it.

Step 5 is the one people skip and the one that matters: a gate nobody has seen fail is a gate nobody
knows is wired.

## What not to do

- do not write a checklist, a markdown "definition of done", or a gate the agent has to remember to
  run. Three to five commands per boundary is the same defect one level up: one boundary, one
  command, one exit code;
- do not let the gate write a green verdict the work has not earned. The close declaration is
  **written by the command**, only when everything is green. While it was a manual line, a stage
  could be declared finished without any gate having run;
- do not build a checking layer bigger than the flow it checks. The core is ~1,550 lines and the
  domain layer of the reference chain is under 500. If your domain layer is larger than that, you are
  probably encoding preferences instead of measured defects;
- do not translate or restructure the core to match the user's house style. It is the one part that
  stays identical across installations, which is what makes it maintainable.

## Where the rest is

- `example/` - a four-stage chain that runs: `python example/gate.py CARD-101 --stage 1` and the
  three other commands, with the exit code each one must return in `example/README.md`;
- `patterns/` - the three media, with the measured defect behind every threshold;
- `../../DEVELOPMENT.md` - the order the pieces were built in and what each one cost. Read it when
  the question is *why is it like this*, not *how do I use it*.
