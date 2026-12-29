# 0004: What a program record holds

Status: accepted

## Context
Curating real programs showed cases the fields in the spec cannot express.

## Decision
- `incentive_type` gains `bill_discount`, for CARE and FERA.
- An income rule holds one table per area. When the limit depends on the county, the engine says
  "qualifies" only under the lowest table and "over the limit" only above the highest.
- A rule may have a floor: FERA starts where CARE ends.
- `income_note` covers an income test with no published dollar table, and `location_note` a
  service area narrower than the ZIP list. Both give "may qualify", never "qualifies".
- A passed `deadline` shows a program as closed.
- `territory` takes 5-digit ZIP codes or 3-digit prefixes.

## Judgement calls in the data
- "Open" for EASE Home, MCE, CARE, FERA, ESA and GoGreen means the official page invites
  applications or interest. None of them prints an open or closed status with a date.
- The nine-county Bay Area is approximated by ZIP prefixes, which also let in some neighbors
  (for example Santa Cruz).

## Left out
- Golden State Rebates: its heat pump water heater page returned 404 and other sources disagree.
- Peninsula Clean Energy: its page redirects to a page that returned 404.
- Equitable Building Decarbonization: no status, income limit or way to apply was published.
- SVCE Full-Service: no reliable income limit or ZIP list.
- PG&E rebates page: lists no home efficiency rebate.
