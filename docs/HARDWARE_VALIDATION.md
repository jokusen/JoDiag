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
