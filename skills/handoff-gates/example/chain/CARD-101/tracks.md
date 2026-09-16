# Analysis tracks - CARD-101

Self-delivery: stage 1 owes this file **to itself**. No later stage would consume it, and that is why
it is charged at the close of the stage itself. The defect that produced it happened twice in five
days, with the rule already written between the two, and both times what made the stage happen was
the analyst asking.

Every track comes out **done**, with evidence that exists, or **waived**, with a reason, a
respondent, a date and the analyst's answer quoted. Self-waiving ("I decided not to research it and
considered it closed") does not count: it is a known-bad case in the validator's self-test.

## Track A - indicators: research outside, reproduce inside

**Done.** Search run on 2026-08-12, three references with source and year recorded in
`cost_research.md`. The external benchmark was reproduced with in-house data and the
incomparability was measured: their numerator includes a component ours does not have, and the
difference is worth 4.8% of the value.

The attempt to reproduce it paid off more than the comparison itself: it found a measure summed
without its type table, and without that the defect would have gone whole into stage 2.

## Track B - exploratory analysis of the computed data

**Done.** Five blocks, and two of them changed a conclusion that was already written:

- distribution: the mean is 34% above the median, the coefficient of variation is 107%, the p90/p10
  ratio is 257x;
- series: deflated and estimated, the trend has a confidence interval that contains zero;
- seasonality: the denominator varies by up to 60% in one month of the year, and the monthly ratio
  averages the seasonal effect out;
- concentration: the top ten account for 32%, and the actionable indicator is the per-person one;
- floor and reidentification: 77% of the cells in the filter cross-tab fall below the floor of ten.

## Track C - delivering both tracks is part of them

**Done.** In the same round: the report gained the statistics section and a corrected headline; the
indicator contract gained the mean and the median; the field contract gained the field the benchmark
reproduction proved was missing; this file gained the discard of the earlier reading.
