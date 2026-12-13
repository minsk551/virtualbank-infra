# Stage12 S2 measurement set

Status: MEASUREMENT_SET_COMPLETE_REVIEW_REQUIRED

T09 is not complete until reviewed before/after evidence and postmortem exist.

| Run | Target RPS | Started RPS | Successful RPS | New transfer TPS | Success ratio | Dropped |
|---|---:|---:|---:|---:|---:|---:|
|baseline20|20|20.000|20.000|4.000|1|0|
|ramp40|40|39.900|39.900|8.000|1|3|
|ramp100|100|99.967|99.967|19.967|1|0|
|peak200-trial1|200|200.000|199.987|39.987|0.9999333333333333|0|
|peak200-trial2|200|200.000|199.997|40.000|0.9999833333333333|0|
|peak200-trial3|200|200.000|200.000|40.000|1|0|

Reason: none

## Limits
- 20 unique customers/40 accounts, up to 200 concurrent requests; not 200 unique customers.
- 50/30/20 scheduled account/history/transfer mix; drops may alter actual mix.
- Rolling database without reset; report changing history size and cache warmth.
- CPU is a 200ms sample at about 10s intervals, not continuous saturation evidence.
- Before and after server comparison remains pending until a measured intervention is reviewed and rerun.
- Short tests do not prove the 30-minute SLO.
- Solid price unknown: unchanged allocation has zero incremental allocated resources, not proven zero actual bill.
