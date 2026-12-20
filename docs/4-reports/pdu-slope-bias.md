# Bias of the server slope in the C1 pilot

**Purpose:** explain the server slope of the C1 pilot, which is lower than the slope of its parts, and recommend a fix.
**Status:** 2026-12-20. Investigation done with stored files. No code changed. The calculation from the stored PDU samples is open (section 6).

## 1. Finding to explain

The slope k is the added power for one more bit, from a straight line through the loads of one deployment. The pilot gives k = 7.98 ± 0.72 nJ/bit for the server. The CPU packages and the DRAM together give 8.71 nJ/bit. The server feeds these parts, so its slope must be at least as large.

Conditions of every number here: job `j-20261219T161712Z`, kepler, OAI CU and OAI DU, 25 runs, 5 loads, PDU poll 5 s. Each interval is a 95 % t-interval over n = 5 deployments.

## 2. Integration rule of each path

| Path | Rule | Code |
|---|---|---|
| Collector counter | Hold: each interval gets the power of the reading at its start | `pdu_collector/collector.py:56` |
| Collector `/window` | Straight line on the counter at the two window edges | `agent/window.py:31-48` |
| Prometheus | None. It stores the counter with the poll time of the reading | `pdu_collector/api.py`, `exposition` |
| ETHOS | Straight line on the counter at the two edges | `execution/prometheus_energy.py`, `counter_amount` and `_at` |
| FOCOM | The same function as ETHOS | `focom/performance/energy.py`, `counter_amount` and `_at` |

So only the collector turns power into energy. Every path reads its counter, and every path gets the same error. The agreement between the paths cannot show this error.

## 3. Update rate of the PDU

| Fact | Evidence | State |
|---|---|---|
| The PDU has a new reading at each 5 s poll | 50 pilot windows: 0.197 to 0.215 samples each second, coverage 1.0. The collector drops a repeated PDU timestamp (`collector.py:54`) | Verified |
| The PDU measures each second | [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md), section 4, from vendor text | Assumed. The load check of [pdu-collector.md](../3-operations/pdu-collector.md), section 6.3, settles it |
| A reading is an average or has a delay | Not known | Assumed: no delay. The load check does not settle this |

## 4. Cause

The traffic window starts when the power rises, and it ends when the power falls. The 1 s CPU power shows this. The rise is in the first 2 s of the window. The fall is in its last second.

A 5 s interval that crosses a window edge mixes the two power levels. Hold loses 2.5 s of the added power at the start, on average. Trapezoid loses 1.25 s at the start and 1.25 s at the end. Both lose the same total, about 2.5 s of 60 s.

## 5. Size of the bias

The stored files have no single PDU reading, so this test uses a known signal. The 1 s CPU and DRAM power of the 25 runs was sampled every 5 s, at 50 different phases. Then each rule gave the window energy and the slope.

| Slope of CPU packages and DRAM (nJ/bit) | All loads | Without 1300 Mbit/s |
|---|---|---|
| From the 1 s energy | 8.76 ± 0.06 | 8.95 ± 0.06 |
| 5 s poll, hold | 8.45 ± 0.08 | 8.62 ± 0.05 |
| 5 s poll, trapezoid | 8.44 ± 0.07 | 8.63 ± 0.06 |
| 1 s poll, hold | 8.72 ± 0.07 | 8.91 ± 0.05 |
| 1 s poll, trapezoid | 8.72 ± 0.06 | 8.92 ± 0.06 |
| 5 s poll, hold, window cut by 5 s on each side: difference from the 1 s energy | -0.02 ± 0.02 | -0.02 ± 0.02 |

The 1 s value is 8.76 and not 8.71, because the capture files give the energy of each second at the window edges.

| Server slope (nJ/bit) | All loads | Without 1300 Mbit/s |
|---|---|---|
| Recorded, hold | 7.98 ± 0.72 | 8.34 ± 0.39 |
| Estimate with trapezoid | 7.97 ± 0.73 | 8.36 ± 0.38 |
| Estimate with the edge loss removed | 8.27 ± 0.75 | 8.67 ± 0.41 |
| Gap to the parts, recorded | -0.78 ± 0.74 | -0.61 ± 0.43 |
| Gap to the parts, both with the edge loss | -0.47 ± 0.74 | -0.27 ± 0.43 |

Results:

1. The 5 s poll removes 3.5 ± 0.3 % of the slope. That is about 40 % of the gap with all loads, and about 55 % without the saturated load.
2. The remaining gap is not different from zero, n = 5.
3. Trapezoid does not remove the bias. It only reduces the effect of the poll phase. The standard deviation over the phases falls from 0.16 to 0.06 nJ/bit.

The estimates for the server scale its recorded slope by the loss of the CPU and DRAM signal (assumed). Files: `~/o2-evidence/2026-12-20-pdu-slope/`, `simulate.py` and `simulate.txt`.

## 6. Recommendation

| Option | Effect on the slope | Place | Recommendation |
|---|---|---|---|
| A. Poll the PDU every 1 s | Loss falls from 3.5 % to about 0.4 % | Settings only, [pdu-collector.md](../3-operations/pdu-collector.md), section 6 | Yes, on 2026-12-23 |
| B. Cut the energy window by one poll interval on each side | Loss about 0 at 5 s | ETHOS, where it chooses the window. The energy functions and the 25 shared cases stay as they are | Yes, as a later ETHOS task. Cut the CPU window in the same way |
| C. Trapezoid in the collector | None | Collector only. No change in ETHOS or FOCOM | No |

Option B also works for the stored pilot data, because Prometheus keeps 365 days. Ravi can run this check. It reads Prometheus once and changes nothing:

**KVM**

```bash
cd ~/o2-evidence/2026-12-20-pdu-slope && python3 recompute.py fetch   # Expected: about 1000 samples saved
python3 recompute.py analyse | tee recompute.txt | tail -3   # Expected: three k values: hold near 7.98, trapezoid near the same value, and the cut window higher
```

## 7. Second fault found

A failed poll loses energy without a sign. The counter then adds 0 J for the time from the last good reading to the next one (`collector.py:56` and `:66`). ETHOS and FOCOM accept a gap of up to 3 intervals, so they read this as low power. In a test with constant 250 W and one failed poll, a window of 14 polls gave 214 W with no reason. The collector `/window` gave 250 W and the flag `low_coverage`.

The pilot is not affected: all 50 `/window` answers have coverage 1.0. The fault is TB63 in [tracker.md](../tracker.md).

## 8. References

- Pilot: `~/o2-evidence/2026-12-20-c1-repeat-pilot/`.
- Figure plan: `ravi-ethos-rApp-doc`, `docs/thesis/figure-plan.md`, section 3.
- Shared cases: `o2-focom-nfo`, `focom/tests/fixtures/energy_cases.json`.
