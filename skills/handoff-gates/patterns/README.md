# Measuring the result

Three media, three modules, and one law common to all three.

A gate that reads the code proves the code compiles. What the next stage inherits is not the code, it
is the **result**: a number, a screen, a label. So the gate measures the result, in the medium where
it lives.

| Module | The work produces | You cannot verify it by | The gate measures |
|---|---|---|---|
| [`tabular.py`](tabular.py) | numbers in tables | reading the SQL or the model | the same expression against the source and the target: the sum, the key count on the pair, the domain in both directions, the test over a non-empty table |
| [`rendered_ui.py`](rendered_ui.py) | pixels in a browser | typecheck and lint | DOM and canvas probes for space, count and error, each against a baseline measured the same way |
| [`extracted_text.py`](extracted_text.py) | labels over natural language | asserting on a handful of examples | a hand-read sample with a measured false positive rate, a third state for absence, a control for every filter |

## The law

**Green has to prove it measured something.**

It is the same failure in all three media, and it is the one that hurts most because it looks like
success:

- a not-null test over a table with **0 rows** returns 0 failures and exits 0;
- an overflow probe over a page that **has not rendered yet** finds 0 culprits;
- a parser that matches **nothing** returns an empty list, and every check downstream of an empty list
  passes.

In each case the green *confirms* the defect instead of catching it. That is why `D8` measures the
rows of the table it tested, `U5` counts the components the design declared against the ones on
screen, and `X5` fails a run that extracted 0 of 3,415 items.

## The shape every module follows

Each check is a **pair of pure functions**: one builds the measurement (`sql_*`, `probe_*`), the other
interprets what came back (`read_*`). The split is not cosmetic. It is what lets
[`selftest.py`](selftest.py) exercise every threshold **with no database, no browser and no network**,
feeding the `read_*` side synthetic results.

A validator nobody has tested is exactly the category of thing this kit exists to remove, and the
split is what keeps this kit from being one.

## What to adapt, and what not to

Adapt the SQL dialect, the selectors, the sampling sizes. Those are local.

Do not adapt away:

- the **two directions** of every boundary check. Declared and not present, *and* present and not
  declared;
- the **known-bad plus negative control** in every new check;
- the **exception declared with an exact number and a reason**. A number that moves fails again; a
  number with no reason fails too, because a justification nobody can check is not a justification;
- the line `rendered_ui.py` draws out loud: **the probes do not see appearance.** Six visual defects
  passed a clean typecheck, lint at the baseline, an overflow probe with 0 culprits and a correct
  element count, and every one of them was found by a human looking at the screen.
