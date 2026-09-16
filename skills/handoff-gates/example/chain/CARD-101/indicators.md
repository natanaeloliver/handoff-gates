# Indicator contract - CARD-101

One row per requested indicator. No indicator without a row, no row without a number or without
evidence of what was looked up.

## I1 - Total cost per period

- **formula:** sum of the amount measure where the earnings flag is true
- **grain:** one row per period
- **universe:** permanent employment type, declared as a column and never as a filter on the fact table
- **bands:** not applicable
- **query:** `queries/i1_total_cost.sql`
- **recommended chart:** a line, with the last closed period as the last point
- **reading caveat:** the last period is partial; the screen opens on the last closed one
- **required pair:** none
- **status:** approved, number measured

## I2 - Cost per person

- **formula:** total cost divided by the distinct count of people in the period
- **grain:** one row per period
- **universe:** the same as I1
- **bands:** up to 30 | 31 to 50 | over 50
- **query:** `queries/i2_cost_per_person.sql`
- **recommended chart:** a bar sorted by value, with the `n` beside it
- **reading caveat:** the mean sits above the median; publish both
- **status:** approved, number measured

## I3 - Dispersion index

- **status:** discarded, with a reason: the smallest breakdown falls below the publication floor, and
  the minimum cell would hold fewer than ten people. A discard with a number closes the subject; a
  discard with no number comes back in the next card as a fresh suggestion.
