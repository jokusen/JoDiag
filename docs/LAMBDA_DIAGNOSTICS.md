# Lambda diagnostics: context before limits

## General zirconia switching sensors
HELLA technical guide:
https://www.hella.com/techworld/de/technik/sensoren-und-aktuatoren/lambdasonde-pruefen/

A warm pre-catalyst sensor in closed-loop operation alternates between
lean and rich. Indicative scope ranges are 0.1–0.9 V and 0.5–4 Hz at
about 2500 rpm; these are not universal thresholds for all sensor types.
The catalyst stores oxygen, so a downstream sensor normally varies less
than the upstream sensor. Load, temperature and RPM affect this behaviour.
A flat downstream value is not by itself a fault or proof of a good catalyst.
Cold sensors may remain near bias voltage. Wideband and titania sensors
have different signal characteristics.

Pico example scope procedure (vehicle-specific settings still required):
https://www.picoauto.com/library/automotive-guided-tests/sensors/oxygen/AGT-128-oxygen-zirconia-pre-and-post/

## Renault candidate-specific reference
Renault D4D/D4F workshop notes, 5NR injection, chapter 17-21 to 17-23:
https://studylib.es/doc/9558480/kangoo-clio2-engines-workshop-manual

PR009: lean 20 ± 50 mV, rich 840 ± 70 mV, usual excursion at least
500 mV during regulation. PR010: 600 ± 100 mV at steady speed with
closed loops, below 200 mV in deceleration; the stated rear-voltage
specification excludes D4F/712 with EOBD. These are source-specific
manufacturer parameters, not generic PID limits. Exact engine and
software version must be confirmed before applying them. The manual's
manufacturer-specific mixture corrections must not be conflated with
generic SAE fuel trims.

## Evidence and limitations
The 2026-12-19 Clio idle recording has four samples per O2 channel,
approximately six seconds apart, coolant 52–54 C. This is descriptive
only: cannot establish transition frequency or response time. The
rear slot is constant at 0.39 V; no failure criterion is applied.
Confirm actual sensor positions and type, fuel-system closed-loop
status and appropriate temperature/load before comparison. Use a scope
for dynamic tests; the focused OBD mode cannot guarantee scope bandwidth.

No automatic catalyst excitation, coding or actuator tests.
