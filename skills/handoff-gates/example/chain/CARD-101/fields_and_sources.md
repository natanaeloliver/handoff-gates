# Field contract - CARD-101

Four blocks, and the third one exists because of a measured defect.

## Measure fields

| Field | Where it already exists | Source | Desired type | Grain | Used by | Status |
|---|---|---|---|---|---|---|
| amount | fact_entry | source system, entry table | numeric | entry | I1, I2 | exists in the warehouse |

## Breakdown fields

| Field | Where it already exists | Source | Desired type | Grain | Used by | Status |
|---|---|---|---|---|---|---|
| department_code | dim_department | registry | string | department | I1, I2 | exists in the warehouse |

## Filter fields

Every filter the dashboard offers, **including the ones no chart uses today**. This section is
required and the gate charges for it: the filters the business asked for were not recorded in the
contract of an earlier chain, and therefore never reached extraction, which built the models without
them. The cost showed up two stages later.

| Field | Where it already exists | Source | Desired type | Grain | Status |
|---|---|---|---|---|---|
| period | fact_entry | derived from the entry date, truncated to the month | date | period | exists in the warehouse |
| cost_centre_code | lake | registry | string | cost centre | exists in the lake, still to propagate |
| branch_code | - | registry | string | branch | not extracted -- a domain of 9 values, 100% populated in the source |
| region_code | - | registry | string | region | not extracted -- no access on the extraction connection, permission request open |

The desired type is a decision of this stage, not of extraction: a code that never enters arithmetic
is a `string`, because an integer eats the leading zero and the join starts failing silently.

The last two rows show the **two** proofs the gate accepts for a field not yet extracted: the number
measured in the source, or the declaration that the source does not answer, with the reason. A row
that only says "not extracted" is indistinguishable from a guess, and that is how one chain found out
about two nonexistent tables only at the extraction stage.

## Key fields

| Field | Grain on the left side | Grain on the right side |
|---|---|---|
| person_key | one row per person-period | one row per person |
