# Bias of the server slope in the C1 pilot

**Purpose:** explain the server slope of the C1 pilot, which is lower than the slope of its parts, and recommend a fix.
**Status:** 2026-12-20. Investigation done. The result comes from the stored PDU samples. The window loss at the edges explains the gap. The integration rule did not change.

## 1. Finding to explain

The slope k is the added power for one more bit, from a straight line through the loads of one deployment. The pilot records k = 7.98 ± 0.72 nJ/bit for the server. The CPU packages and the DRAM together give 8.71 nJ/bit. The server feeds these parts, so its slope must be at least as large.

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
| The PDU measures each second | [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md), section 4, from vendor text | Verified on 2026-12-20: the load check gave 120 new readings in 120 polls ([pdu-collector.md](../3-operations/pdu-collector.md), section 6.2) |
| A reading has a delay | The first reading after a traffic start still shows the old power (section 4). A delay of 1 to 2 s fits the data (section 5.2) | Assumed. The 1 s samples at the traffic edges settle it |

## 4. Cause

The traffic window starts when the power rises, and it ends when the power falls. The 1 s CPU power shows this. The rise is in the first 2 s of the window. The fall is in its last second.

The PDU samples add two facts (`edges.txt`, all 25 runs):

| Fact | Evidence |
|---|---|
| The poll times were not random. In 18 of 25 runs a poll came 0.1 to 0.7 s after the traffic start | Time of the first poll after each start |
| That poll still read the old power | Loads from 300 Mbit/s: the reading 0 to 1 s after the start shows 5 % of the added power (16 runs). The reading 4 to 5 s after the start shows 95 % (4 runs) |

Hold then keeps the old power for 5 s more. So these windows lose about 5.5 s of 60 s at the start, and not 2.5 s.

## 5. Size of the bias

### 5.1 Result from the stored PDU samples

Ravi read the stored samples from Prometheus on 2026-12-20. Every number has n = 5 deployments, all five loads and a 5 s poll.

| Server slope k | nJ/bit | Gap to CPU packages and DRAM over the same time |
|---|---|---|
| Hold, as in production | 7.98 ± 0.73 | -0.78 ± 0.74 |
| Trapezoid | 8.29 ± 0.77 | -0.46 ± 0.79 |
| Hold, 5 s cut on each side | 8.68 ± 0.78 | -0.18 ± 0.79 |
| CPU packages and DRAM, recorded | 8.71 | |

The differences between the rules are much more precise than each value, because each deployment is its own control:

| Paired difference | nJ/bit |
|---|---|
| Trapezoid minus hold | +0.32 ± 0.07 |
| Hold with the cut window minus hold | +0.70 ± 0.09 |

Results:

1. The loss at the window edges explains the gap. With the cut window, the server slope (8.68) equals the slope of its parts (8.71) within the interval.
2. Trapezoid removes a part of the loss.
3. The interval of k stays at about ±0.8 nJ/bit. So the data cannot show a small extra slope, for example from the power supply.

The 1 s CPU capture gives 8.76 for the full window and 8.86 for the cut window. The gaps in the table use these values.

### 5.2 Test with a known signal

This test reads the 1 s CPU and DRAM power at the real poll times of the pilot, with a reading delay d. The loss is the difference from the 1 s energy, in nJ/bit.

| Rule | d = 0 s | d = 1 s | d = 2 s | d = 3 s | Server, section 5.1 |
|---|---|---|---|---|---|
| 5 s poll, hold | -0.43 ± 0.25 | -0.70 ± 0.09 | -0.76 ± 0.22 | -0.55 ± 0.15 | -0.78 ± 0.74 |
| 5 s poll, trapezoid | -0.21 ± 0.15 | -0.38 ± 0.12 | -0.42 ± 0.21 | -0.24 ± 0.13 | -0.46 ± 0.79 |
| 1 s poll, hold | -0.03 ± 0.02 | -0.16 ± 0.03 | -0.30 ± 0.03 | -0.45 ± 0.03 | Not measured |
| 1 s poll, hold, 5 s cut on each side | 0.00 ± 0.01 | -0.02 ± 0.02 | -0.02 ± 0.02 | -0.02 ± 0.02 | Not measured |

A delay of 1 to 2 s fits the server values best. The delay is an assumption: its cause can be the PDU, its averaging or the server power supply. A 1 s poll cannot remove such a delay. With it, a 1 s poll still loses about 2 to 3 % of k in a 60 s window.

An earlier test used random poll times and no delay. It gave a loss of 3.5 %, and the same loss for trapezoid. The stored samples replace its estimates. Its output stays in `simulate.txt`.

## 6. Recommendation

| Option | Effect on the slope | Place | Recommendation |
|---|---|---|---|
| A. Poll the PDU every 1 s | The loss falls from about 9 % to 2 or 3 % with a delay of 1 to 2 s, and to 0.4 % without a delay (calculated) | Settings only, [pdu-collector.md](../3-operations/pdu-collector.md), section 6 | Yes, first. Done on 2026-12-20 |
| B. Cut the energy window on each side | At 5 s: the gap falls to -0.18 ± 0.79 | ETHOS, where it chooses the window. The energy functions and the 25 shared cases stay as they are | Decide after the 1 s result. Cut the CPU window in the same way |
| C. Trapezoid in the collector | It removes 0.32 ± 0.07 of the gap of 0.78 | Collector only. No change in ETHOS or FOCOM | No: A and B remove more |

The 1 s result must show the delay: compare the PDU samples with the 1 s CPU power at the traffic edges. Then decide option B.

Files in `~/o2-evidence/2026-12-20-pdu-slope/`: `recompute.txt` (the three slopes), `edges.txt` (paired differences, edges, delay test) and `pdu-samples.json` (the stored samples).

## 7. Second fault found: a failed poll

### 7.1 Cause

After a failed poll, the collector forgot the last power. The next reading then added 0 J for the whole gap. The counter in `/metrics` stayed flat over the gap, with no sign.

| Reader | What it saw | Result |
|---|---|---|
| ETHOS and FOCOM | No sample for the failed poll, in the energy series and in the connected series. The connected value stays 1. The gap is accepted up to 3 intervals. Coverage is always 1.0, and the samples count is lower | Energy too low, no reason |
| Collector `/window` | The gap is not covered | Correct power, lower coverage. `low_coverage` below 0.95 |

### 7.2 Fix

The counter now holds the last power over a gap, as it does between two polls (`pdu_collector/collector.py`, `Outlet.gap`). `/window` is unchanged: it still leaves the gap out. The fix is not deployed.

Constant 250 W, window 60 s, read with the real functions of ETHOS and FOCOM (calculated, `~/o2-evidence/2026-12-20-tb63-failed-poll/readers.txt`):

| Failed polls in a row | Poll 5 s, before | Poll 5 s, fixed | Poll 1 s, before | Poll 1 s, fixed |
|---|---|---|---|---|
| 1 | 208.3 W | 250.0 W | 241.7 W | 250.0 W |
| 2 | 187.5 W | 250.0 W | 237.5 W | 250.0 W |
| 3 | Refused | Refused | Refused | Refused |
| 1, with the 4 s timeout | 208.3 W | 250.0 W | Refused | Refused |

The held energy is an estimate. Its error is the power change during the gap. The sign of a failed poll is `poll_errors_total`, the lower samples count and the `/window` coverage.

**Gap rule.** The collector has no limit of its own, so the reader alone decides which gap is too long. The fix stays correct if the rule counts seconds and not intervals. At a 1 s poll the present rule accepts 3 s. One timeout takes 4 s, so it makes the window not usable. Ravi decided on 2026-12-20: a gap is more than 15 s without a sample. This rule accepts the timeout, with held energy for about 5 s. It is in work in ETHOS and FOCOM.

### 7.3 Open part in ETHOS and FOCOM

A restart of the collector sets the counter to 0, and the first reading adds 0 J. ETHOS and FOCOM take the reset as normal and accept a gap of up to 3 intervals. In the same test they read 229.2 W at a 5 s poll and 245.8 W at a 1 s poll, with no reason (TB65).

The collector cannot fix this, because it has no data from before the restart. Ravi decided on 2026-12-20: a counter reset inside a window refuses that level and flags the run. The change is in `_without_resets` and `counter_amount`, in both copies, and it is in work. The shared case "counter reset inside the window" then changes too. A quality flag for a window with fewer samples than its length needs is a second, optional change.

The pilot is not affected: all 50 `/window` answers have coverage 1.0.

## 8. References

- Pilot: `~/o2-evidence/2026-12-20-c1-repeat-pilot/`.
- Figure plan: `ravi-ethos-rApp-doc`, `docs/thesis/figure-plan.md`, section 3.
- Shared cases: `o2-focom-nfo`, `focom/tests/fixtures/energy_cases.json`.
