# Decisions and open questions - CARD-101

The easiest artifact to skip is the one that costs the most when it is missing: it is what stops the
next card from rediscovering that a series measures data capture, or from reopening a model that was
already discarded.

## Decisions

| # | Decision | Reason | Who decided |
|---|---|---|---|
| 1 | the series closes on the second to last period | on the first day of a period the numerator is structurally zero, so every ratio lies | analyst |
| 2 | publish the mean **and** the median side by side | the mean sat above the median and on its own describes nobody | analyst |
| 3 | the universe enters as a column, never as a filter on the fact table | a universe filter applied to the fact table silently leaves part of the population out | team |

## Discards, with the number that decided them

| Item | Why not | What takes its place |
|---|---|---|
| I3, dispersion index | the smallest breakdown falls below the floor of ten people | a quartile composition, which exposes the difference with no model |

## Open questions

| # | Question | Who answers | What it blocks |
|---|---|---|---|
| 1 | does the branch filter use the branch of the entry or the branch of the person? | the business | the modelling of the matching filter field |
