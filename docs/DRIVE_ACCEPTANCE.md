# Practical JoDiag endurance and CSV acceptance

Current priority: real reference data and communication evidence before
additional algorithms. No real vehicle action from the development host.

## CSV handoff (offline)

Keep the original exports private. Use an already authorized file transfer
when both hosts are online; verify SHA-256 on both ends before reviewing.
Do not use the restricted recording receiver for arbitrary CSV files.
Run the combined review on explicitly selected sources, after association
with the same fleet vehicle and condition epoch:

    python3 -m jodiag.reference_handoff --vehicle <fleet-id> --epoch current-unverified --csv <original-1.csv> --csv <original-2.csv> --confirm-association

Save stdout to a new private report if desired. The review reuses the
existing importer, both latency models, event review, pattern grouping
and baseline builder. An unconfirmed label/unit mapping blocks the
dependent analysis for that file, not its basic import summary. Check
source hashes, frame counts, channel coverage, timestamps and mapping
status before interpreting findings. Duplicate exact files are skipped.
No automatic enrollment, no healthy-reference claim, no new live queries.
The full pipeline has been checked with a disposable CSV fixture, not the
historical originals.

## First real endurance session

1. Confirm the laptop has the reviewed revision, the correct vLinker FS
   adapter and no other diagnostic application connected. Start locally.
2. Secure the vehicle against rolling, ensure suitable power, ventilation
   and supervision. Motor operation only outdoors. Keep the laptop awake
   and stop if anything is abnormal. No driving during this test.
3. Open JoDiag Fahrtlogger, Clio/KWP2000, select
   "Dauertest (Stand, bis 60 min)". Verify 1200 s, ECU 7A, preparation
   profile and segmented storage. Confirm locally and start.
4. Retain the complete recording, including result, events and all
   segments. Review status, duration, request outcomes, actual intervals,
   voltage observations and confirmed closure. If stopped early or an
   error occurs, preserve the evidence and investigate; do not retry
   automatically.
5. The existing LAN sync handles finalized recorded sessions. Verify
   the source identity and central receipt, then analyze the central
   copy. No new key, receiver permissions or transfer service needed.
6. A successful 20-minute stationary session demonstrates operation
   under those conditions only. It does not qualify public-road logging.
   Review that result before deciding the next hardware test.

The original short movement scope and all live profiles are unchanged.

## After the first successful endurance run

The first 20-minute real stationary run completed on 24 December 2026:
1224 successful requests including discovery, 115 accepted voltage
observations, three verified measurement segments, confirmed closure.
Laptop and central source keys matched; the existing sync receipt
confirmed all six archive files. The stationary test is accepted for
the observed setup, not as moving or public-road qualification.

The measured offline comparison can be reproduced with:
    python3 -m jodiag.measured_schedule <private-endurance-session>

The model uses per-channel observed median and 95th-percentile reply
times, measured voltage query times, and the 10th-percentile/median
response-to-next-command gaps as timing proxies. Those gaps also
include waiting, not an isolated measurement of storage cost.
For this run, median PID response 219 ms, empirical p95 234 ms,
minimum observed command gap 515 ms. No shortening of the existing
500-ms live minimum pause. Four profiles were compared under two
timing assumptions. The balanced candidate improves speed/RPM
sampling slightly at the expense of other measurements. Baseline
remains the live profile for the first movement evaluation, to avoid
changing two variables in one practical test. No live code changes.
Historical adaptive/event replay still has a separate unresolved
Windows/Linux numerical reproducibility difference.

The next hardware candidate is the existing experimental 60-second
movement test, ONLY on a permitted closed nonpublic site, after the
adapter/vehicle suitability has been established. The manufacturer
support inquiry remains unresolved; a successful stand recording is
not proof of suitability while moving. No public-road authorization
is inferred. No additional stand endurance run is required solely
to repeat this result. The driver must not operate or view the laptop;
a passenger handles the secured equipment. The software's sampled
speed cutoff is not a physical speed limiter. Do not start if any
precondition is not met. On unexpected behavior stop safely and
preserve the recording, without automatic retry.
