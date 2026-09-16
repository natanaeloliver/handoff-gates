# How this system was built, and what was learned

A record of the path, not of the result. The `README.md` says what the kit is; this file says **in
what order the pieces were born, what each one cost and what was discarded**, because that is what
lets someone recreate the system instead of copying it.

The reading rule: every section below is a round, and every round started with a **measured defect**,
not with an idea for an improvement. No piece of this kit was designed before the matching defect had
cost someone time.

---

## Round 0. The starting point: four defects no method caught

The origin system had a written method per stage: one for analysis, one for modelling, one for
validation, one for visualization. All good, all followed, and a complete chain still ended with four
defects, all measured:

1. **validation turned into a structure stage.** The card whose scope was to check values ended up
   retiring two malformed aggregates, creating five closed indicators that did not exist and
   propagating five filter columns. None of that is validation, and the card budgeted no hours for it;
2. **the structure was built at the wrong altitude.** Modelling implemented the contract faithfully
   and still produced four structural defects, among them the same rule materialized in four columns
   with different names, with zero divergences between them across the full history;
3. **the analysis complicated what was simple.** The request was an average by group; the delivery was
   a decomposition whose confidence interval was too wide to become a card. The statistical work never
   reached the screen;
4. **the analysis delivered the advanced fields and forgot the basic ones.** No filter field was
   recorded in the field contract, and therefore none reached extraction. The cost showed up two
   stages later.

**The diagnosis that opened the kit:** all four are **boundary** defects. Each method looked inward,
and the defect lived in the space between two of them. Improving the methods would not have helped.

**So, the first piece:** the list of artifacts that cross each boundary, with who writes them, who
consumes them and what happens if they are missing. It was written as a table in a document.

---

## Round 1. The table in prose held nothing

What the first chain after the table revealed: it is read, and it is not executed. A contract promised
in a table nobody checks is a promise, and a promise is not a gate.

Two pieces of evidence, and both became rules:

- **the model contract existed in the table and was enforced by no code at all.** Zero occurrences in
  the validator. The symptom was perfect: exactly **one** copy of it existed in the whole repository,
  and it sat in the folder of the stage that was supposed to **receive** it, written by the consumer.
  That is, the next stage produced the contract that should have been delivered to it;
- **two artifacts were enforced by the code and absent from the table.** Code demanding what the prose
  never promised, which is the same disease from the other side.

**Piece that was born:** `core/contract.py`, the single source. The prose became **command output**.
And the contract gained self-validation: an artifact with no consumer is work thrown away; an artifact
with no producer is the hole the next stage pays for; an artifact with no `if_missing` is a rule with
no defect to justify it, and nobody runs a rule like that.

**Discarded this round:** the idea of "reviewing both sources together on every change". Two sources
of truth diverge; it is only a question of when. The fix is not to review them, it is to delete one.

---

## Round 2. A checkbox is self-assessed, so it measures intention

The most expensive round, and the one that produced most of the kit. One validation stage handed
**11 items** back to the previous stage. Classified one by one against the method in force that day:

| Class | Count |
|---|---|
| had a written, in-force gate item, **not executed** | **6** |
| had an item, but with a **loose threshold** that passes with the defect present | 3 |
| had no item at all | 2 |

The case that closes the argument: the item that would have caught the most expensive defect entered
the method in a commit dated **before** the stage closed, and the intake contract was correct. Rule
written, contract correct, defect present, box ticked.

Two causes, and both became pieces:

**Cause A: the person ticking is the person who did the work, and ticking costs nothing.** Of the
thirty boxes in that stage's gate, the ones actually executed are the ones that demanded **a number**;
the rest were read, not run.

> Piece: the gate becomes a command that exits non-zero. Nothing that depends on someone ticking
> counts as a gate. `core/gate.py` and `core/gate_folder.py`.

**Cause B: a threshold in prose is worse than no threshold**, because it gives the impression of
coverage. Two thresholds that looked reasonable and approved the defect:

| Threshold in prose | Why it approves the defect |
|---|---|
| "the aggregate has fewer rows than the fact table" | an aggregate can have fewer rows precisely because it **lost** keys. Measured: 153 keys where the fact table returned 169, and the screen would publish "100% of one category" where the fact table returns three |
| "the universe flag must not come 100% null" | a flag that is 92.8% populated passes, and the null rows were exactly the ones carrying 7.2% of the value |

> Piece: `patterns/tabular.py`, with every threshold numeric and compared against the source, and each
> check carrying in its body the number that proved the previous threshold was loose.

**A side piece that turned out to be the most useful of all:** the **exception declared with an exact
number and a reason**. If the number moves, the exception fails again; a number with no reason fails
too. It is the only pattern that has held, and it reappears in three places in the kit (the null
threshold, the defect registry state, the decision declaration at session close).

---

## Round 3. One command per validator is still a checkbox

The gates became executable, and the defect came back one level up: there were **three to five commands
per boundary**, each with its own path convention, and nothing ran them as a set.

> **A command the agent has to remember to type is a checkbox with different syntax.**

> Piece: the single command, with one exit code. `core/gate.py`.

Four design decisions came out of this round, each from a real false positive or false negative:

1. **at intake, each artifact is looked for in the folder of whoever writes it**, discovered from the
   chain block. Looking for it "in the previous folder" reported a missing artifact that exists,
   because some artifacts are written by stage 1 and consumed by stage 3. The validator's first false
   positive;
2. **intake blocks on the contract, not on the contents of someone else's folder.** Whoever receives
   does not edit the folder of whoever delivered. Blocking there turns the gate into an obstacle, and
   an obstacle gets worked around, which is exactly how the checkbox died;
3. **the previous stage must have DECLARED its close**, not merely left the files in place. A file in
   place proves a file exists;
4. **the declaration is written by the command, never by hand.** While it was a manual step, a stage
   could be declared finished without any gate having run. Written by the command, declaring and
   checking become the same act.

**A blind spot that showed up later and became a permanent self-test case:** the chain block broken
across two lines. The parser stopped at the first line break and returned the chain without its tail;
the fallback treated a short map as "chain finished" and exited zero. Together they **silently**
switched off the very check that ends a stage. Both cases are in `core/selftest.py`, and the example
card has the block broken on purpose.

---

## Round 4. A bad validator is worse than none

On the first run of the validators against real data, **half the corrections were false positives**,
not false negatives. It is the most counterintuitive result of the whole process, and the most
important:

> A false positive is more expensive than a false negative, because it makes the agent **undo what was
> right**. And a validator that gets it wrong trains the agent to ignore it, which returns the system
> to the checkbox.

> Piece: the **self-test convention**. Every check enters with a known-bad case (the real defect, with
> the number from the time) **and** a negative control (the similar, legitimate case). Without the
> first, the check proves it compiles; without the second, it proves only that it rejects.

The negative controls in this kit are half its value, and three of them came from real false positives:

| Negative control | The false positive it prevents |
|---|---|
| an inflated grain when the **source** duplicates the same way | "fix the key" where the right answer is to document the caveat. The distinction only appears when both sides are measured |
| an unchecked box under "Next steps" | declared pending work treated as a block. Three false positives in a single card |
| a later phase marked `pending` in a status table | a contradiction where there is none: the stage closed and the card continues. The legend line itself enumerated the statuses and matched the pattern |

**And the kit earned its own case while it was being written.** The placeholder check rejected the
Portuguese word "todo" ("every") inside the sentence "todo filtro que o painel oferece", in a
perfectly legitimate field contract. Two lessons:

- an uppercase marker is compared case-**sensitively**, and a common word only counts when delimited
  (`<fill in>`);
- **what caught it was the worked example, not the self-test.** A self-test that only exercises pure
  functions does not prove the command works over realistic material. Hence `example/` being part of
  `selftest.py`, rather than documentation alone.

---

## Round 5. What the gate does not cover: memory between cards

With the gate executable, one defect kept coming back from one chain to the next. The cause was not
contractual:

> A context file and a session log are **write** memory. A human accumulates tacitly across cards; an
> agent starts every card at zero.

> Piece: `core/registry.py`, the boundary defect registry, with a mandatory measured number and three
> states.

Why three states and not two, which is the question that always comes up (the fourth came later, and
round 7 says why):

- `open` and `fixed` would be enough to track work. But "fixed" hides the difference that matters: the
  data was repaired **and nothing prevents recurrence**;
- `documented` is the only one that clears the row, and it requires **a check that exits non-zero**. A
  rule written in a method document does not count, and round 2 is the proof.

An intended and explicit consequence: **the only way to shrink the registry is to turn a defect into a
check.** Two rows of the origin registry were even **demoted** from the history back into the active
table when it became clear that the written remedy was prose, not a command: partial coverage sold as
total is worse than a declared gap.

The registry only worked once it was **read by the gate**, at both moments: at intake it shows the
defects sourced at N-1 (what the stage handing work to you has already failed to deliver); at close,
the ones sourced at N (what you have already let through). It is printed in the face of whoever is
about to repeat the defect, at the moment before repeating it. While it was just a file, it was one
more file nobody opened.

**An exit rule that travels with the registry:** when a defect becomes a check, the paragraph that
described it **leaves the method**. What stays is the check, which runs, and the history row, which
explains why. What cannot happen is both: that is how one method document became the largest in the
shop, read end to end in every session, with much of it describing defects a command already caught on
its own.

---

## Round 6. Two axes, not one

The boundary gate validates the contract between stages. It does not validate the **end of the
session**, which applies to every card, including those with no chain at all.

Measured case: a card declared its close while its own Current Status said "under review, report still
to be regenerated", and the session log had no entry for the day. The boundary gate passed green on
the first two and does not look at the third, because none of them is a contract between stages.

> Piece: `core/close.py`, and it is domain-agnostic by construction.

The pattern that makes it work is the same as the declared exception: **the mechanical checks the
script decides on its own; the ones that depend on a human decision it does not decide and does not
execute, it requires the answer to be declared.** Both answers pass ("hours logged" and "not logging,
because the card is still in validation"); silence does not.

And an accepted limit: the script queries no external system. A known and accepted consequence is that
a declaration can be wrong. What it prevents is the **absence** of the decision, which is the failure
mode that was actually happening.

---

## Round 7. The gate that blocks people who cannot fix the problem

With both axes running, the next defect was not about coverage: it was about **who receives the
block**. Three cases, all measured, and the pattern only appeared with the three side by side:

1. a boundary defect with no fix **inside the stage it blocked** (it depended on an architecture
   decision) froze every card at that stage, including cards with nothing to do with the chain that
   caused it. And the blocking message already said "fix it, **or declare the deferral with a
   reason**" -- except there was no state in which to declare it. The release valve was written in the
   prose and did not exist in the code;
2. a table promoted to production by copy failed the gate of whoever was **receiving** the table.
   Whoever receives promotes nothing: validation was being blocked by the previous stage's debt;
3. and the silliest of the three: **documenting the format of the new state injected a real defect
   into the registry.** The example row, inside a code block, was read by the parser as an `open`
   defect and started blocking an entire stage.

> Piece: the `deferred` state, **with a mandatory deadline** (`review by YYYY-MM-DD`), plus the
> declared copy that becomes a warning instead of an error. And, on the parser's side, a code block
> stopped being data.

The general rule the three cases teach, and it holds for any validator:

> **A gate should only block whoever can fix the problem.** When the item is not fixable there, the
> gate does not give up on it: it requires the **declaration** with a reason, an owner and a deadline,
> and blocks again once the deadline passes. Blocking people who cannot fix the problem turns the gate
> into an obstacle, and an obstacle gets worked around -- which is exactly how the checkbox died in
> round 2.

Without the deadline, `deferred` would be `open` wearing a resolved face, which is why a deferral with
no date, or with an expired one, blocks again: deferring is a decision with an expiry, not an archive.
It is the same pattern as the declared exception of round 2 (an exact number plus a reason), applied
to time.

**Two new checks came out of this round, and both have two directions:**

- **declared vs executed.** The stage declares which tests it created; the gate runs the suite and
  checks both ways. Declared and did not run means a wrong name or a deleted test; ran without being
  declared means the card does not know what it has. And the leg that closes the hole: **a test that
  passes empty passes** -- not-null over 0 rows returns 0 failures and exits green, so the gate
  measures the rows of the table it tested and fails a suite that ran no test at all;
- **read vs declared.** The query header declared a *smaller* scope than what was measured, and
  nothing reported it, because everything that was declared did appear in the SQL. The other direction
  was missing.

The second one charged the usual price: **14 false positives on the first sweep against real
queries**, and not one false negative. Six were catalog queries (`information_schema` is not a data
source), one was the word `from` **inside a function** (`extract(month from date)`), and the rest were
CTEs or temporary tables treated as sources. All of them became negative controls, which is the only
known way for a new validator not to train the agent to ignore it.

**And the registry ID became a check.** Two parallel sessions on the same checkout read the same
`max(id)` and mint the same number -- it happened twice in two days. It is an error and not a warning
because the ID is the only way to cite a defect from outside the file: an ambiguous ID makes every
citation point at two defects at once. The check runs at **every** boundary, including the intake of
the first stage, because the ambiguity belongs to the file, not to the boundary being crossed.

---

## Round 8. The gate measures the result, in the medium where it lives

The last round, and the one that generalized the kit past its origin. Everything up to here validates
the **boundary**. What it did not say is what a validator should actually measure, and the answer only
became visible with three flows side by side, each producing a different kind of output.

**A tabular flow.** The result is a number in a table, and the gate compares the same expression run
against the source and against the target. That is `patterns/tabular.py`, and rounds 2 and 7 already
built it.

**A frontend flow.** The result is pixels. The bottleneck is not writing the code: it is that **the
analyst sees the dashboard and the agent does not**, so every visual adjustment costs a full round
trip. Instrumentation replaces most of the asking -- DOM geometry, an ink sweep over the canvas, an
overflow probe, the console. But the measured limit is the whole lesson: **six visual defects passed a
clean typecheck, lint at the baseline, an overflow probe with 0 culprits and a correct element count**,
and every one was found by a human looking at the screen. The probes measure space, count and error.
They do not measure appearance.

The probe also produced two false positives immediately, and both are in `patterns/rendered_ui.py` as
negative controls: a charting library's tooltip, invisible and parked at its last coordinate, inflating
`scrollWidth` on a 442px card to 587; and the application shell forcing `scrollWidth` 713 in *any* view
at 500px. The definitive proof in both cases was the same one this kit uses everywhere: **measure the
same thing on something already in production.** 0 culprits inside `main` against 131 in the reference
view, at the same viewport.

**A text extraction flow.** The result is a judgement over natural language, where there is no
aggregate to compare and no pixel to look at. Asserting on five hand-picked strings proves nothing
about the three thousand the rule will meet. What replaces it is a **hand-read sample with a measured
false positive rate**: 6 of the first 14 items read by hand were false positives. That is not a reason
to stop; it is the number the next round has to beat. And the defect that gave the module its first
check: a plain-text read compared against a length measured over HTML, which rejected a legitimate read
of 5,025 characters against 6,982 -- not a short read, a comparison between two different units.

> Piece: `patterns/`, three modules, each check split into a measurement function and a reading
> function, so `patterns/selftest.py` exercises every threshold with no database, no browser and no
> network.

The law common to the three, and it is round 4 seen from another angle:

> **Green has to prove it measured something.** A not-null test over 0 rows, an overflow probe over a
> page that has not rendered, a parser that matched nothing: in all three the green *confirms* the
> defect instead of catching it.

---

## What was discarded, and why

Recorded so it does not come back as a fresh suggestion. A discard with no reason comes back; a
discard with a reason closes the subject.

| Discarded | Why |
|---|---|
| reviewing both sources of the contract together | two sources of truth diverge; the fix is to delete one, not to synchronize them |
| opening a new card for a structural defect found at the next stage | a rule written, in force, and **never executed even once**. The card moves the hours around; what prevents the repetition is the registry naming the source |
| a per-round retrospective file | the learning that counts is the one that became a **rule** or a **check**. A retro in a separate file only duplicates it. The review stays mandatory, but the deliverable is the diff of the method |
| copying the validator into the card folder | the two copies diverge within days, and the same trap was paid for twice on two dashboards. A new tool goes into the library |
| blocking, at intake, on the contents of the deliverer's folder | whoever receives cannot fix it. A gate that becomes an obstacle gets worked around |
| a close gate that queries an external system | sessions get closed with no network. It charges for the declaration and prints the command to verify it |
| reading a versioned test-suite result instead of running the suite | a stored result is a claim about the past: it survives a commit without surviving "does this still hold for today's code?". Running it now is measurement, and it is what the rest of the gate already does |
| leaving the indirect test selection flag implicit | with the implicit default, the same declaration runs a different set of tests depending on the version, and the reproducibility that justifies the design disappears |

---

## How to recreate this from scratch, in the order that worked

If it had to be done again, this is the order, and it is not the order of the system's org chart:

1. **measure the boundary defects of a real chain.** Without them, every piece below becomes a style
   preference, and a style preference does not survive the first tight sprint;
2. **write the artifact list as a data structure**, not as a table, and generate the table from it. It
   is the cheapest step and the one that prevents the most expensive divergence;
3. **turn the loosest gate you have into a command with an exit code**, starting with the items that
   already demanded a number. They are the only ones that were already being executed;
4. **write the self-test alongside the first check, with a negative control from the start.** Later is
   too late: the validator will already have produced the false positive that teaches the agent to
   ignore it;
5. **merge the commands into one**, with one exit code, before adding the sixth validator;
6. **open the defect registry empty** and feed it by cost, with a mandatory number;
7. **close the second axis** (session close) only once the first one is running, because it depends on
   the same declaration pattern and becomes obvious afterwards;
8. **only then ask what each validator measures.** The medium decides: a number, a pixel or a label.
   Getting here before step 3 produces a catalogue of good intentions with nothing enforcing them.

The sign that the system is working is not the gate going green: it is the **defect registry
shrinking**, because shrinking means a defect became a check.
