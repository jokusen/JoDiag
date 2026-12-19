# Physical validation

## 2026-12-19: Windows and vLinker FS USB

Tested release: Git commit `62ebf154379ddc3f343665d0b729ac79e55b1bed`.

- Windows Python 3.11.9, Tk 8.6: 167 unit tests passed.
- Separate GUI startup: five tabs, 30 actions; a teardown-only Tk warning
  occurred in the automated test run.
- QualityLab: 22/22 scenarios passed.
- pyserial 3.5 and optional bleak 3.0.2 installed; dependency check passed.
- Physical USB probe at 115200 baud returned:
  - ATI: ELM327 v2.3
  - STDI: vLinker FS r2
  - VTVERS: MIC3322 V2.3.04
  - ATRV: --.-V (no numerical reading)
- Adapter was connected to USB only, not a vehicle.
- Zero vehicle requests sent. No ECU communication, voltage accuracy,
  vehicle protocol, BLE connection or coding function was qualified.

Evidence applies only to the tested hardware and software revision.
The machine name, device address and serial number are deliberately omitted.

## 2026-12-19: first stationary Clio test

Tested release: `62ebf154379ddc3f343665d0b729ac79e55b1bed`.

- Same USB adapter, vehicle connected; ignition on, engine off.
- Adapter reported 11.9 V (not independently calibrated).
- One generic CAN 0100 discovery with fixed 11-bit / 500 kbit/s:
  adapter returned CAN ERROR, no ECU response decoded.
- Capture stopped, local raw recording saved. No further vehicle
  request, clearing or coding performed.
- Local pre-existing database comparison suggests KWP2000 FastInit;
  engine ECU candidate differs in software revision. Neither this
  candidate nor actual KWP communication is verified by this test.

## 2026-12-19: successful KWP2000 FastInit on Clio

Tested release: `8e08953258f49f75f9495eaf67c5a49d376b2a55`.

Two stationary sessions (discovery, then bounded baseline) completed
with adapter protocol close. Both source addresses returned valid
short KWP frames and checksums. The baseline contained six requests
and twelve successful responses: discovery, stored generic DTCs,
MIL/count, coolant temperature, engine speed and vehicle speed.
Both addresses reported zero stored generic codes, MIL off, coolant
39 C, 0 rpm and 0 km/h. This does not qualify all ECUs or manufacturer
DTCs. Raw files remain private. No 5-baud or OEM session was tested.

## 2026-12-19: additional generic KWP reads while running

Tested release: `fc3733df329acd494bc5667c5e1e594a2b28f39c`.
Adapter voltage 14.3 V while running; not independently calibrated.
Four rounds of nine PIDs plus discovery, 37 requests, 54 positive
responses, 20 negative NRC 12 replies from the non-advertising ECU.
All requests completed and protocol closed. Six additional generic
PIDs read on real hardware. 15 numeric channels, about 23 seconds.
No OEM identification read, targeted header, focused pacing, 5-baud,
or catalyst diagnosis physically tested. See LAMBDA_DIAGNOSTICS.md.

## 2026-12-19: physical target, STD_A and focused capture

Release `1779b59`, stationary Clio, engine off. Adapter indicated 12.1 V.
Targeted generic discovery returned only the selected ECU. Two separate
STD_A identification reads completed FastInit, received valid short
frames and closed successfully. Both identities matched the previously
recorded identifier tuples, but neither exact software revision occurs
in either of the two locally inspected DDT indexes. No OEM definition
compatibility claim is made. Additional generic context reads (including
fuel control status and O2 presence map) succeeded. Focused one-channel
capture returned eight samples; mean request-start interval 0.359 s,
maximum 0.422 s, approximately 2.78 samples/s. This is not oscilloscope
bandwidth or a sensor response-time test. Raw identification frames and
vehicle reports remain private.

## 2026-12-19: automatic identification and Renault VIN transition

Standard discovery with automatic adapter protocol selection physically
identified KWP FastInit and two generic OBD responders. Standard VIN read
returned no usable VIN. A subsequent experimental targeted Renault VIN
session (release f19d279) did not confirm FastInit; no OEM identity or VIN
request was transmitted in that session. Original result recorded only
the init status, not the adapter's detailed reply, so the cause is unknown.

The recovery candidate explicitly closes the previous protocol, restores
adapter defaults, selects fixed protocol 5, disables periodic wakeup,
checks the selected protocol, waits 5.5 seconds and rechecks adapter
voltage before one FastInit attempt. The interval is a conservative
engineering choice based on the nominal KWP P3 maximum of 5 seconds,
not a verified requirement for this ECU. Each stage is recorded with
adapter response or error. No automatic retry or alternative command is
issued after failure. The original identity and CRC gates remain in
place. Partial successful VIN reads cannot establish a vehicle match
if a subsequent session fails. This transition has only been simulated.
References: https://www.scandoc.org/en/develop/elm327.html and
https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX%3A32002R1360

## 2026-12-19: Renault VIN transition retest

The a1b7b6e recovery candidate successfully reinitialized the targeted
engine ECU after standard automatic discovery. Adapter voltage was
11.9 V before and after the idle interval. FastInit reported BUS INIT:
OK, and the STD_A identifiers matched the earlier observed values.
The fixed VIN read returned a structurally valid response frame with
the expected prefix and length, but the first VIN field byte was FF,
which is not ASCII. The full field contents were not retained, so
whether the whole field is erased cannot be established. The session
closed successfully. No usable VIN, second ECU VIN result or actual
vehicle association was obtained.

The next candidate classifies structurally valid blank/erased or
invalid-character VIN fields without interpreting them as a VIN.
A separately enrolled observed ECU can then be checked after a clean
session close. CRC or framing errors still fail closed. No retry or
write is added. This behavior is simulated only.
