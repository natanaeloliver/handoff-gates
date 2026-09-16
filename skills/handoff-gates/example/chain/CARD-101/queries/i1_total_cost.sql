-- indicator: #1 Total cost per period
-- stage: 1
-- formula: sum of amount where the earnings flag is true
-- universe: permanent employment type, as a column
-- grain: one row per period
-- denominator: -
-- filters: period
-- bands: -
-- caveat: the last period is partial; the screen opens on the last CLOSED one
-- source[1]: source_entry
-- measured[1]: total=8400000.00 | people=2000 on 2026-08-06
select
    period
    , sum(amount) as total
    , count(distinct person_key) as people
from source_entry
where is_earning = 'Y'
  and in_universe = 'Y'
group by 1
order by 1
