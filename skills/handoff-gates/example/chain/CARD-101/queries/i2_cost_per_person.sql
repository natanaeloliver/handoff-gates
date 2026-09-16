-- indicator: #2 Cost per person
-- stage: 1
-- formula: the total divided by the distinct count of people in the period
-- universe: permanent employment type, as a column
-- grain: one row per period
-- denominator: distinct count of person_key
-- filters: period
-- bands: up to 30 | 31 to 50 | over 50
-- caveat: the mean sits above the median; publish both
-- source[1]: source_entry
-- measured[1]: mean=4200.00 | median=3150.00 on 2026-08-06
select
    period
    , case
        when age < 31 then 'up to 30'
        when age <= 50 then '31 to 50'
        else 'over 50'
      end as band
    , avg(amount) as mean
    , count(distinct person_key) as people
from source_entry
where is_earning = 'Y'
  and in_universe = 'Y'
group by 1, 2
order by 1, 2
