# Boundary defect registry (example)

One place for the defects where **a stage should have delivered something and did not**. It exists
because the context file and the session log are WRITE memory: a human accumulates tacitly across
cards, an agent starts every card at zero.

**The measured number is mandatory.** A defect with no number does not get in, because without it
there is no way to tell whether it came back. `Source` is the stage that should have delivered;
`Found by` is the one that paid.

## What does NOT go here

- **platform traps and "how to use X"** -> they go in the document of the stage itself, which is
  where its common errors are centralized;
- **source inconsistency** (the origin data is what diverges) -> the audit tab of the dashboard
  itself, with both sides compared and a table of the diverging rows;
- **a defect internal to one stage** that the stage found and fixed before delivering: that is work,
  not a boundary.

## The four states

| State | Means | At the gate |
|---|---|---|
| `open` | not fixed yet | **blocks** the stage with the same source |
| `deferred` | it has no fix **inside the stage it blocks**, and the deferral is declared with a reason, an owner and a deadline | a warning while the deadline holds; **blocks again** with no deadline or an expired one |
| `fixed` | the data/code was repaired, but nothing prevents recurrence | listed, does not block |
| `documented` | it became an executable check | leaves the active table, goes to the history |

Only `documented` clears the row, and `documented` requires a check that exits non-zero. The only way
to shrink this file is to turn a defect into a check.

`deferred` was born after the other three, and because of a defect in the registry itself: the
blocking message said "fix it, or declare the deferral with a reason" and **there was no state in
which to declare it**, so the only options were fixing it or staying blocked. The case that exposed
the gap was a defect with no fix inside the stage it blocked, which therefore blocked every card at
that stage, including the ones with nothing to do with the chain that caused it. The deadline is what
stops `deferred` from becoming `open` wearing a resolved face:

```
| DEF-0xx | 3 | 4 | ... | ... | deferred | reason: <why it does not fit this stage>; owner: <who decides>; review by 2026-09-30 |
```

The row above is inside a code block **on purpose**: the parser ignores code blocks, and that
negative control exists because documenting the format once injected a real defect into the registry,
which then blocked an entire stage.

## When an ID is minted twice

IDs come from "highest + 1", so two sessions writing to the same checkout at the same time read the
same highest and mint the same number for different defects. There is no merge conflict to warn
anyone: it is one file on one disk. The gate fails **every** boundary while two rows share an ID,
whatever their state or source, and `python core/registry.py <this file>` runs the same check alone,
for a pre-commit hook or CI. Fenced blocks (backticks or tildes) are skipped, so documenting the format
never collides.

Resolving it:

1. the ID stays with the row that **code cites** (a check message, a self-test case, a docstring):
   renumbering that side changes what runs, renumbering the other only rewrites prose. If both or
   neither are cited, the one minted first keeps it;
2. renumber only after the sessions that wrote both rows are closed. Fixing citations in the files of
   a live session is writing over someone who is still writing;
3. record it below, so whoever finds the old citation can reconcile it.

## Active defects

| ID | Source | Found by | Defect | Measured number | State | Remedy |
|---|---|---|---|---|---|---|
| DEF-001 | 1 | 3 | the band cut was not settled in the requirement: every stage that needed one invented its own | 4 diverging derivations in the same chain | fixed | rule written in the method, **with no check**: nothing compares the materialized band against the one declared in the indicator contract |
| DEF-002 | 2 | 3 | a column promised by the stage 1 contract never reached the fact table | 44 missing columns in 7 tables | fixed | a check only on the stage 1 side; on the stage 2 side, nothing verifies the column exists in the fact table |
| DEF-003 | 2 | 2 | a model that builds empty in the environment where the pipeline runs: the test passes **empty**, which is the worst possible state | the chain accounts for 91.4% of the cost and is invisible to every integration check | open | the fix needs an architecture decision; mitigated with an environment guard, which makes the defect visible, not harmless |
| DEF-011 | 3 | 4 | a value divergence between the view and the aggregate, with no fix inside validation: it depends on a decision about the cut of the partial period | 2 indicators with a 0.8% difference | deferred | reason: the decision belongs to the analyst, not to the stage; owner: analysis; review by 2026-09-30 |

## History - defects with an executable check

They left the active table because there is a command that exits non-zero when the defect comes back.
**Do not delete them:** this is the index of what each check is there to prevent.

| ID | Source | Defect | The number that demonstrated it | The check that catches it today |
|---|---|---|---|---|
| DEF-004 | 2 | an aggregate that drops whoever has a measure but no entry | the old threshold, "fewer rows than the fact table", passed with the aggregate leaving keys behind | `D3` -- the aggregate reproduces **the sum and the key count** of the fact table |
| DEF-005 | 2 | a code typed as an integer collides, and the join duplicates | the published measure was inflated by 57.5% | `D6` -- a composite key measured **on the pair**, not column by column |
| DEF-006 | 2 | a null universe flag on the rows that weigh the most | the old threshold, "it must not come 100% null", passed with 7.2% of the value left out | `D2` -- **zero** nulls, with the summed measure of the null rows |
| DEF-007 | 2 | the same category is spelled differently across domains that are joined | a singular test with the wrong spelling returns 0 rows, which passes as approved | `D7` -- spelling compared across the domains that are joined |
| DEF-008 | 1 | the filters the business asked for never entered the field contract | 10 missing filters, found two stages later | `P3` -- a field contract with no filter section fails stage 1 |
| DEF-009 | 1 | the three analysis tracks were not run, and no command charged for them | two occurrences in 5 days, with the method already written between them | `P1`/`P3` over the self-delivery of tracks, with self-waiving as the known-bad case |
| DEF-010 | 2 | a contract promised by the prose and enforced by no code at all | 1 copy in the whole repository, in the folder of whoever should have received it | the single source of the contract: the prose is generated from the same structure the gate derives from |

## Renumbered IDs

Four columns on purpose: the parser only reads rows with six or more, so this log is never mistaken
for a defect.

| Minted twice | On | Kept by | The other became |
|---|---|---|---|
| DEF-007 | 2026-08-20 | the source 2 row, cited by the `D7` check | DEF-011 |
