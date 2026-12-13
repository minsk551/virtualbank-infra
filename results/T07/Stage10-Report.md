# Stage10 bounded execution report

Status: STAGE10_SHORT_MEASUREMENT_COMPLETE
Elapsed: 420.922 seconds

30-minute SLO: NOT MEASURED (explicit user time limit).

| Run | Seconds | Success RPS | Transfer TPS | Success ratio | Dropped |
|---|---:|---:|---:|---:|---:|
|business-trial1|40|20.000|4.000|1.00000|0|
|business-trial2|40|20.000|4.000|1.00000|0|
|business-trial3|40|20.000|4.000|1.00000|0|
|cache-off-trial1|30|20.000|0.000|1.00000|0|
|cache-on-trial1|30|20.000|0.000|1.00000|0|
|cache-on-trial2|30|20.000|0.000|1.00000|0|
|cache-off-trial2|30|20.000|0.000|1.00000|0|
|cache-off-trial3|30|20.000|0.000|1.00000|0|
|cache-on-trial3|30|20.000|0.000|1.00000|0|

| Run | Operation | p50 ms | p95 ms | p99 ms |
|---|---|---:|---:|---:|
|business-trial1|accounts|16.15|21.48|29.55|
|business-trial1|history|18.22|23.04|33.12|
|business-trial1|transfer|39.26|46.84|70.18|
|business-trial2|accounts|15.99|20.57|24.00|
|business-trial2|history|19.48|25.82|31.57|
|business-trial2|transfer|39.79|46.83|50.59|
|business-trial3|accounts|15.89|21.82|49.48|
|business-trial3|history|19.42|23.48|183.00|
|business-trial3|transfer|39.27|47.83|54.05|
|cache-off-trial1|products|13.16|18.56|54.79|
|cache-on-trial1|products|14.96|18.54|20.91|
|cache-on-trial2|products|14.60|24.00|101.16|
|cache-off-trial2|products|13.33|21.07|41.51|
|cache-off-trial3|products|13.13|17.41|25.83|
|cache-on-trial3|products|14.94|18.22|22.21|

## Cache comparison
```json
{
  "off_trial_p95_mean_ms": 19.01146666666803,
  "on_trial_p95_mean_ms": 20.255699999998495,
  "p95_reduction_fraction": -0.06544646739496018,
  "same_product_set_sha256": "f7c827b2e9c053750a0f6a4a79a22a85cf430eb2e9e44ab82ed32b1dac71a6f5",
  "note": "Mean of trial p95 values, not pooled p95. Cache hit is response-level, not DB-query count."
}
```

## Resource and bottleneck observations
```json
{
  "resources": {
    "db1": {
      "samples": 38,
      "cpu_peak_pct": 7.499999999999996,
      "memory_peak_bytes": 623235072
    },
    "db2": {
      "samples": 38,
      "cpu_peak_pct": 2.500000000000002,
      "memory_peak_bytes": 565817344
    },
    "app1": {
      "samples": 38,
      "cpu_peak_pct": 35.89743589743589,
      "memory_peak_bytes": 644689920
    },
    "app2": {
      "samples": 38,
      "cpu_peak_pct": 47.61904761904761,
      "memory_peak_bytes": 662274048
    },
    "ops1": {
      "samples": 38,
      "cpu_peak_pct": 2.500000000000002,
      "memory_peak_bytes": 675991552
    },
    "edge1": {
      "samples": 38,
      "cpu_peak_pct": 9.523809523809524,
      "memory_peak_bytes": 418897920
    }
  },
  "database": {
    "connections_peak": 6,
    "waiting_locks_peak": 0,
    "replication_lag_peak_bytes": 0,
    "db_sync_all_samples": true
  },
  "assessment": {
    "highest_sampled_host_cpu_node": "app2",
    "cpu_peak_pct": 47.61904761904761,
    "connection_utilization_peak": 0.06,
    "conclusion": "Use short sampled peaks and per-operation p95 as indicators only; saturation/causality not established at 20 requests/s. No unsupported tuning or capacity claim."
  }
}
```

## Limits
- Short trials; not a 30-minute or monthly SLO demonstration.
- Rolling operational dataset; no reset/restore between trials.
- 20 customers/40 accounts, intra-customer alternating 1 KRW transfers; not representative of 10000 customers.
- Existing two-app route only; single-app comparison deferred to S1.
- No deliberate cold-cache invalidation; first observed response and warmup recorded.
- No k6: Node engine uses explicit CA without changing Windows certificate trust.

No S1/S2, Terraform apply/destroy, production reset or credential disclosure.
