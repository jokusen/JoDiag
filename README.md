# JoDiag

**Licensing:** New own contributions follow the [reciprocal licensing policy](LICENSING.md); existing MIT releases and third-party rights remain intact.

Open-source vehicle diagnostic utilities, including Renault DDT index comparison, offline replay and an experimental, explicitly enabled read-only CAN OBD CLI. No ECU coding or write operations are implemented. Hardware qualification is pending.

## Local development

Python 3.11+; no third-party dependencies.

```sh
python3 -m unittest discover -s tests -v
python3 -m jodiag /path/to/ecu.zip --group Injection --ids 1 ABC 0001 0002 --project demo
```

Identifiers are examples, not vehicle data. Exact identifier matches are not proof of safe write compatibility. Project match is reported separately. Unknown translations remain unchanged. The tool does not extract or install archives.

## Roadmap

- Reconcile the existing Windows DDT4all translation preview and dictionary when the laptop is available.
- Private database catalog, multiple sources, provenance and compatibility checks.
- PyRen integration using lawfully obtained local databases.
- Read-only live data, JoRDKS and JoMeasure integration, JoData backups.
- No automatic ECU coding. No manufacturer files, vehicle identifiers or logs in this repository.

DDT4all and PyRen remain independent projects with their own licenses. Manufacturer databases are not included. The pre-transition code remains MIT licensed; new own contributions follow [LICENSING.md](LICENSING.md).

## DDT4all German preview

The optional preview imports DDT4all from an existing installation. It uses
a manually curated German dictionary and modifies display labels only, after
the original widget initialization. It does not change diagnostic requests,
button actions, values, units, or manufacturer database files.

Run with the Python environment of the DDT4all installation, from this repo:

```sh
python -m jodiag.ddt_preview --ddt-root "/path/to/DDT4ALL" --self-test
python -m jodiag.ddt_preview --ddt-root "/path/to/DDT4ALL"
```

The preview is partial and is not a safety boundary or a replacement for
checking the original labels. Unknown text is preserved. No expert-mode
or ECU coding functions are added.

## Offline desktop viewer

Run `python -m jodiag.gui` (Tkinter required). The viewer inventories local DDT XML indexes/ZIP archives, reports exact and approximate matches, measures display-translation coverage and imports decoded Renault-0435R JoRDKS JSON samples. It does not assign physical wheel positions, validate RF independently, launch diagnostic sessions or alter vehicle data. All file selection is local. Do not publish manufacturer databases or vehicle reports.

PyRen is an independent optional tool. Its CLIP mode requires a separately lawfully obtained database; no CLIP files are bundled. JoMeasure hardware integration awaits a verified interface specification.

## Recorded OBD responses and batch ECU identification

The offline viewer accepts a local JSON list of recorded ELM ISO14230 short
KWP frames with headers and checksums, for example:

```json
[{"command":"0105","response":"83 F1 7A 41 05 39 6D"}]
```

The example decodes coolant temperature to 17 °C. Only a small set of SAE
J1979 Mode 01 readouts and Mode 03 stored DTCs is supported. Positive and
negative responses are distinguished, and source addresses are retained.
Malformed frames, wrong PIDs and checksum failures are rejected. This importer is KWP-only; the separate CAN importer is described below. No adapter is opened.

The "ECU-Liste vergleichen" feature takes a local JSON list of arrays
`[group, diagVersion, supplier, software, version]` and checks all selected
XML indexes. Exact matches must also match the selected vehicle project.
An identifier match is not a write-compatibility guarantee.

The XML parser rejects DTDs in UTF-8 and UTF-16. These offline importers do
not install definitions, clear DTCs, start diagnostic sessions or alter
vehicle configuration.

## Private fleet and autogas data

JoDiag can load a local `private/fleet.json` (ignored by Git) with schema
`jodiag.fleet.v1` and a list of vehicle records. The GUI selects a vehicle
and, where available, its DDT project. Diagnostic routes are planning
metadata, not claims of hardware compatibility. No personal inventory is
shipped with this project.

LPG/CNG support begins with a normalized CSV importer. Required columns:
`time_s,fuel_mode`; optional columns include `rpm,petrol_injection_ms,
gas_injection_ms,gas_pressure_absolute_kpa,gas_pressure_differential_kpa,
manifold_pressure_absolute_kpa,gas_temperature_c,reducer_temperature_c,
battery_v,stft_pct,ltft_pct`. Fuel modes: petrol, lpg, cng, switching,
unknown. Empty optional values are missing, not zero. Source adapters
must explicitly establish units and pressure reference before conversion.
The viewer computes descriptive statistics per fuel mode, not calibration
advice. Vendor-specific communication and log conversion are not yet
implemented; use the appropriate manufacturer's interface and software.
No gas ECU writes or calibration functions are provided.

## CAN replay, diagrams and adapter probe

Classic CAN response logs use explicit three-digit (11-bit) or eight-digit
(29-bit) hexadecimal CAN identifiers and byte strings. Example:

```json
[{"command":"010C","frames":[{"id":"7E8","data":"04 41 0C 0C 80 00 00 00"}]}]
```

The example is synthetic and decodes to 800 rpm. The offline importer supports
ISO-TP normal addressing, single and multi-frame responses with per-CAN-ID
assembly, 12-bit payload lengths, consecutive-frame sequence checks and
padding removal. Use only response frames belonging to one recorded request
per transaction. Flow control, CAN FD, extended/mixed addressing, transmission
and timing verification are outside this implementation. CAN Mode 03 includes
a count byte; KWP Mode 03 keeps its separate decoding rules. UDS 0x22 responses
are retained as raw DID values without guessing OEM-specific scaling.

References:
- https://docs.kernel.org/networking/iso15765-2.html
- https://icanhack.nl/knowledge-base/diagnostics/obd-ii/

The GUI displays offline CAN, KWP and normalized LPG data as individual
unit-bearing curves. LPG uses recorded seconds; OBD without timestamps uses
request indices. Missing measurements are not replaced by zero. The
interface registry distinguishes implemented importers from planned hardware
support.

For a separate adapter-only test, using a local Python with pyserial installed,
close DDT4all and other serial applications first and verify the actual port.
For example (Windows, only if the adapter is on COM12):

```sh
python -m jodiag.elm_probe --port COM12 --baud 115200
```

Only ATI, STDI, VTVERS and ATRV are issued. The probe does not initialize a
vehicle session, transmit OBD requests, switch baud rates on the adapter,
or change its configuration. The returned voltage is adapter-reported.
The probe has been tested with a simulated serial transport; actual hardware
qualification is pending. No automatic adapter detection or ECU coding.

## Experimental live CAN (hardware not qualified)

The CLI and the experimental connection dialog share a bounded capture runner. Only explicitly selected
serial ports are opened. The first hardware check is still the adapter-only
probe above. Port listing requires pyserial; it does not open ports.

Windows: with Python 3.11+ (including the Python launcher and Tk), run from
the JoDiag checkout in PowerShell, subject to your normal script policy:

```powershell
.\scripts\install-windows.ps1
.\scripts\start-windows.ps1
.\.venv\Scripts\python.exe -m jodiag.live ports
```

The installer creates a local virtual environment, installs the pinned
serial dependency, runs unit tests and checks Tk. It is not a packaged EXE.
Linux: use a local virtual environment and
`python -m pip install -r requirements-live.txt`.

Only after an adapter-only test and confirmation that the vehicle uses
standard ISO 15765-4 11-bit 500 kbit/s CAN OBD, park securely, close other
diagnostic applications and use a dedicated adapter. Example, not a confirmed
vehicle or port:

```powershell
.\.venv\Scripts\python.exe -m jodiag.live read --port COM12 --baud 115200 --log private\first-test.jsonl --confirm-stationary-read
```

Create the private folder locally if needed. The command performs one
Mode 01 PID 00 discovery request. Optional `--pid 010C --samples 5`
requests five RPM samples only if advertised. The log is created exclusively
and flushed after each request; raw replies, decoded records, timestamps
and errors are kept locally. The offline GUI can open the JSONL and chart
values against elapsed monotonic time for new recordings; older recordings retain request indices. No log is uploaded. Adapter setup changes
adapter settings, not ECU configuration; disconnect/power-cycle the dedicated
adapter before using other software. Never use while driving.

Standard responses from 7E8–7EF are accepted; multi-frame Mode 03 is optional.
29-bit live CAN, manufacturer-specific KWP, UDS, DTC clearing, RDKS learning
and OEM-specific EV/gas data are not supported. No arbitrary commands or
automatic protocol search. Stop on errors or no data. Simulated tests are
not proof of compatibility with any adapter or vehicle.

Adapter formatting reference:
https://quantexlab.eu/en/develop/elm327.html

### Connection dialog

The desktop viewer now includes **Verbinden / prüfen**. Opening it does not
open any adapter. **Ports suchen** lists serial ports; select a verified port
or enter it manually. **Adapter prüfen** sends only adapter information
commands. The separate recording action requires explicit confirmation of
the stationary vehicle and supported CAN protocol, then a new local JSONL
file. Only advertised, selected Mode 01 PIDs are requested (1–20 rounds), with an optional one-shot Mode 03 request.
Stop prevents further requests once the current bounded exchange has ended;
it does not interrupt an in-flight serial transaction. The port is closed
when the worker finishes. The adapter-only check completes before its dialog
can be closed. An existing recording is never overwritten.

The GUI uses a worker thread for communication, while Tk updates stay on
the main thread. The recorded elapsed time uses a monotonic clock. Older
recordings without relative timestamps keep request indices; invalid mixed
or decreasing relative timestamps are rejected. No hardware qualification
is implied by the simulated GUI integration test.

### DTC reading, private reports and simultaneous charts

The optional CLI flag `--dtc` or the explicit checkbox in the connection
dialog requests stored generic OBD DTCs (Mode 03) once, after successful
discovery. Single-frame responses are the default. The separate experimental opt-in
allows adapter-managed ISO-TP flow control for the one-shot Mode 03 request.
Incomplete or invalid replies stop the capture; no partial list is treated as complete.
Offline multi-frame CAN decoding remains available. No Mode 04 or other
write service is implemented. A successful empty code list is different
from no response, a failed request, or an unqueried ECU.

The German glossary is a independently worded starter set of 58
standard codes, with general diagnostic checks, not a component failure
verdict. Unknown codes remain unknown. References for the glossary:
- https://kuttuning.com/en/dtc-codes
- https://www.mywerkzeug.de/tabellen/kfz-obd-codes/

**Diagnosebericht speichern** associates the last loaded OBD data with an
explicitly selected and confirmed local fleet record, then writes a new
JSON report under ignored `private/reports/<vehicle-id>/`. The report
contains decoded transactions, DTC observations and per-channel statistics.
It is not a full scan, does not identify the vehicle automatically and is
not uploaded. LPG reports and automatic JoData backups remain future work.

**Messwertvergleich** displays up to four selected channels on an aligned
time or request-index axis. Each panel keeps its own unit and value scale;
missing observations break curves. No interpolation or resampling.

### Renault, JoRDKS and vendor CSV preparation

**Renault-Projektübersicht** lists definition candidates by ECU group,
protocol and identifier count for the selected project in local DDT XML/ZIP
indexes. For example, a locally configured x10 project can be selected;
this is not proof of which ECUs are installed in a particular Zoe.
Database SHA-256 fingerprints are included. No database or ECU command
is copied into this repository.

**RDKS-Archiv importieren** reads collector JSONL events, individual decoded
JSON records or flightlog JSONL exports. It separates event counts, receiver
status counters, decoded sensor models and validated numeric Renault-0435R
samples. Counter plots use archive event indices, not a fabricated sampling
frequency, and break at observed counter decreases or uptime decreases.
Receiver counters are not physical tire measurements. No wheel assignment,
sensor learning, RF decoding validation or ECU access is performed.

**Autogas-CSV zuordnen** takes a local CSV and an explicit JSON mapping.
See `examples/lpg-mapping.example.json` for a synthetic mapping (not a
verified vendor format). Source columns, fuel modes, time units, decimal
separator and pressure reference must be confirmed from the original
software or documentation. Bar/mbar conversion never changes absolute
pressure into differential pressure. Missing values remain missing.
No live CBS/Solaris, BRC, KME or STAG protocol is implemented yet.

Wi-Fi TCP and BLE have separate experimental interface registry entries.
TCP supports the same bounded CAN CLI as serial; BLE only supports an
adapter-information probe. No hardware qualification has occurred.

### Explicit WLAN/TCP and BLE adapters

The network CLI is also accessible via the common connection dialog (Serial, WLAN/TCP, BLE):

```sh
python -m jodiag.network --help
python -m jodiag.network tcp-probe --help
python -m jodiag.network tcp-read --help
python -m jodiag.network ble-probe --help
```

TCP requires an explicitly verified local IPv4 address and TCP port of an
ELM-compatible adapter. There is no network scan or automatic discovery.
The adapter-only probe must be explicitly confirmed; the CAN capture also
requires the stationary-vehicle/protocol confirmation. All existing
CAN request allowlists, sample bounds, and exclusive log creation apply.
Only use a trusted isolated adapter network; this raw TCP transport has
no encryption or server authentication.

BLE is optional: install `requirements-ble.txt` in the local virtual
environment if the verified adapter needs it. On Windows/Linux the probe
requires an explicitly verified BLE MAC address, UART-style TX and RX
characteristic UUIDs, and the adapter's documented write mode. No generic
UUID defaults or automatic device selection. Only ATI, STDI, VTVERS and
ATRV are sent, with bounded notification data and deadlines. No BLE vehicle
capture or BLE ECU commands are implemented. The backend is tested with
a fake GATT client, not physical hardware. API reference:
https://bleak.readthedocs.io/en/stable/api/client.html

### Diagnostic history and collector warnings

**Diagnosehistorie** lists saved local reports for the selected vehicle
and compares the last two reports when their source types match.
Only ECUs with unambiguous successful stored-code observations in both
reports are compared. A code missing from a later observation does not
prove a repair or a cleared fault. Invalid reports are listed separately.
No report is modified.

JoRDKS archive summaries now include fixed categories for collector
timeouts, routing failures, unreachable networks, connection refusal and
other errors. Raw warning strings and private endpoints are not included
in the category summary. These warnings describe the collector path,
not independently verified sensor failures.

### Experimental multi-frame Mode 03

The default remains single-frame. Explicitly select stored-code reading
and the additional multi-frame checkbox, or pass `--dtc --multiframe-dtc`
to either serial or TCP capture. The adapter temporarily enables automatic
ISO-TP flow control using ATCFC1. JoDiag itself does not construct
flow-control CAN frames. After receiving a complete adapter prompt it
requests ATCFC0 again, then validates and reassembles the received frames.
Only Mode 03 with standard 11-bit response IDs is accepted in this mode.
Wrong sequence numbers, truncated responses and duplicate completed ECU
responses are rejected. A transport failure stops the session; after
a failed session disconnect/power-cycle the adapter before reuse.
Raw replies and the selected mode are kept in the local recording.

The ELM327 formatting and automatic flow-control behavior is documented
at https://scandoc.de/en/develop/elm327.html .
Actual clone/adapter behavior is not yet qualified. This is not a full
manufacturer-specific fault scan.

The common connection dialog now offers explicit local TCP and BLE
settings without automatic network/device discovery. Serial and TCP
allow bounded capture; BLE allows only the adapter-information probe.
No settings are saved or connected automatically.

### Zoe / EV and JoMeasure offline interchange

The new **Zoe / EV Messdaten** importer accepts the independent
`jodiag.ev.v1` JSON contract. CanZE is a useful reference for the
measurement categories (https://github.com/fesch/CanZE); two native log formats are supported separately as described below. Explicit source, vehicle variant,
recorded/simulation status, current and power sign conventions, and
units are required. No CAN IDs, OEM scaling or cell count are guessed.
An observed partial cell-voltage spread is marked partial; the
whole-set spread chart only contains complete declared cell sets.
No battery health/safety verdict is made from the measurements.

**JoMeasure-Datei** imports the proposed `jodiag.measure.v1` format.
Simulation and recorded data are distinct; calibration is only a
source claim, not independently validated. A native JoMeasure exporter
or hardware transport has not been implemented. JoMeasure's hardware
release gate is unaffected. Both example JSON files contain synthetic data.

**Bericht druckbar exportieren** creates a self-contained HTML copy
of a selected local OBD report. Open it locally in a browser to print
or use its PDF printing feature. Existing files are not overwritten;
no external assets or uploads. The JSON remains the original report.

The German glossary now has 58 entries (see also
https://amecu.de/obd-fehlercodes/ and
https://www.ghostdiag.de/pages/fehlercodes). These are general
definitions and checks, not OEM-specific diagnoses.

Vendor LPG acquisition requirements are documented in
`docs/LPG_VENDOR_PREPARATION.md`; no actual vendor protocol or
hardware release is claimed.

### Native CanZE logs and offline diagnostic simulator

Reviewed upstream source at revision
`e9554a6081187b034ff79d032e2eaeb94c1206b1`:
- https://github.com/fesch/CanZE/blob/e9554a6081187b034ff79d032e2eaeb94c1206b1/app/src/main/java/lu/fisch/canze/classes/FieldLogger.java
- https://github.com/fesch/CanZE/blob/e9554a6081187b034ff79d032e2eaeb94c1206b1/app/src/main/java/lu/fisch/canze/classes/DataLogger.java
- https://github.com/fesch/CanZE/blob/e9554a6081187b034ff79d032e2eaeb94c1206b1/app/src/main/java/lu/fisch/canze/actors/Field.java
- https://github.com/fesch/CanZE/blob/e9554a6081187b034ff79d032e2eaeb94c1206b1/app/src/main/res/values/strings.xml

**CanZE-Feldprotokoll** accepts the native FieldLogger header
Datetime,SID,Name,Value,Unit and the upstream 17-digit local time
format. Unquoted commas in values or labels are ambiguous and rejected.
Series are separated by SID, label and reported unit. Missing/non-numeric
values are not zeros. The phone-local clock is relative, not assigned
an invented timezone. A backward clock jump requires a split log.
Reported units are not independently validated (e.g. miles-mode caveats).

**CanZE-Fahrprotokoll** accepts the headerless 13-column semicolon
DataLogger layout. Relative time uses the shifted epoch field
(256 ms per tick). Source strings are preserved. Only values with
explicit printed units are graphed, including the current stored
in the upstream variable named var_dcPwr. The separate dcPwr variable
can represent different quantities and is deliberately not graphed.
Repeated cached values are not proof of fresh synchronous measurements.
Neither format reconstructs simultaneous cell snapshots, issues OEM
requests, or identifies a vehicle automatically. Tests use synthetic
source-format fixtures, not a customer's real log or every app version.

**Diagnose-Simulation (offline)** or
`python -m jodiag.simulator` runs eleven deterministic scenarios through
the actual capture runner, parser and replay path, using an in-memory
transport and disposable temporary recordings. Only simulation summaries
remain; no simulated capture is attached to a vehicle report. Scenarios
cover normal data, multiple ECUs, multi-frame DTCs, no data, negative
response, wrong PID, truncation, adapter setup rejection, unsupported
PID, disconnect and cancellation. The simulator never opens a physical
adapter or network socket.

Additional general DTC definitions were checked against:
https://www.scangauge2.de/en/obdii ,
https://www.ghostdiag.de/pages/fehlercodes and
https://www.202tech.com/howto/enginecodes2.html .
German descriptions and general check suggestions are independently
worded. Unknown and OEM-specific codes still require appropriate data.

### Offline quality lab: variant catalogs, virtual vehicles and test evidence

**CanZE-Signalkatalog** reads a user-selected original CanZE field
definition CSV and a deliberately selected variant (Q210, R240, Q90,
R90 or X10PH2). Variant bit masks and SID construction were checked
against upstream revision e9554a6081187b034ff79d032e2eaeb94c1206b1:
- https://github.com/fesch/CanZE/blob/e9554a6081187b034ff79d032e2eaeb94c1206b1/app/src/main/java/lu/fisch/canze/activities/MainActivity.java
- https://github.com/fesch/CanZE/blob/e9554a6081187b034ff79d032e2eaeb94c1206b1/app/src/main/java/lu/fisch/canze/actors/Field.java
- https://github.com/fesch/CanZE/blob/e9554a6081187b034ff79d032e2eaeb94c1206b1/app/src/main/java/lu/fisch/canze/actors/Fields.java

Only named, unit-bearing metadata candidates for passive and paired
read-data fields are exposed; session control, clearing and programming
definitions are excluded, as are virtual fields. The original source
file and its SHA-256 are identified; ambiguity and skipped rows are
reported. No request commands, live OEM compatibility or actual
installed ECU identity are established. Numeric scaling remains source-defined. Catalogs remain local.
The Python matching helper compares exact SID/name/unit metadata;
it is not a decoder.

**Hersteller-Fehlercode** accepts a local JSON catalog
(`examples/oem-dtc.example.json` is synthetic). A matching manufacturer,
variant, ECU and software revision must be entered independently.
Unknown and mismatched codes stay unknown. Source definitions are not
independently verified and never replace generic OBD definitions.

**Messwertprüfung** checks a selected series for explicit missing
samples and optional user-defined minimum, maximum, per-pair step and
constant-run rules. Limits are not default vehicle fault thresholds;
constant readings can be normal. Missing samples break comparisons.
No fault or safety verdict is inferred.

**Diagnose-Simulation (offline)** now offers 16 deterministic scenarios:
the previous eleven communications tests, three changing petrol-engine
models, a synthetic EV cell-observation case and a synthetic RDKS
collector-reset case. Optional graphs carry the SIMULATION prefix.
Simulated values cannot become an OBD vehicle report through this GUI.
The models are intentionally generic; no real vehicle digital twin,
battery thresholds or calibrated electrical model is claimed.

**Testbericht speichern / Testberichte vergleichen** records
scenario outcomes, simulation suite ID, software version and SHA-256
fingerprint of the Python package. Files are created exclusively;
comparison identifies regressions, improvements and changed scenario
coverage, not a hardware release. CLI:

```sh
python -m jodiag.test_report --out private/simulation-report.json
python -m jodiag.test_report --compare private/simulation-report.json
```

The Linux GitHub workflow now runs GUI tests under Xvfb and publishes
synthetic simulation JSON artifacts with 14-day retention. Private
vehicle reports and user catalogs are not included. Native JoMeasure
export and OEM live diagnosis are still pending.

### Offline Renault decoder, adapter quality and diagnosis workspace

**Renault Offline-Dekodierung** takes an explicitly selected CanZE CSV,
variant and local `jodiag.renault.payloads.v1` JSON recording. The input
contains `variant`, `kind` (simulation or recorded), `source`, and
`samples` with `time_s`, CAN `id`, `kind` (passive or
reassembled_read_response) and space-separated hex `payload`.
Passive inputs must be classic CAN (up to 8 bytes); already reassembled
read replies must include their response service/identifier prefix.
No CAN requests are constructed or sent. No automatic ECU identity
or ISO-TP reassembly is assumed for this input format.

Numeric decoding follows the selected source's MSB-first inclusive bit
positions, signed/unsigned field flag and (raw - offset) * resolution.
The upstream all-ones unavailable rule (width >= 5) is retained.
Short payloads, ambiguous definitions and unsupported types are not
silently converted into readings. Source revision e9554a6:
https://github.com/fesch/CanZE/blob/e9554a6081187b034ff79d032e2eaeb94c1206b1/app/src/main/java/lu/fisch/canze/actors/Message.java
and Field.java/MainActivity.java referenced above.
No actual Zoe recordings or cross-tool measured reference values are
qualified; upstream definition files were tested with synthetic bytes.

The common workspace is now organized into five tabs: Diagnose,
Messwerte, Fahrzeugsysteme, Datenbanken and QualityLab. Existing import
and report functions remain available. **Diagnoseassistent** uses
loaded OBD observations to present communication problems, known
generic checks, missing measurements and unknown-code follow-ups.
It does not declare components defective or execute any diagnostic
commands. No OBD capture means no inferred fault-free state.

QualityLab includes six additional simulated adapter cases:
fragmented and bytewise replies, unavailable voltage, malformed
voltage, oversized response and disconnect. All use the actual
adapter-only probe; the combined report suite now has 22 scenarios.
These are generic synthetic traits, not verified products.

### Physical adapter milestone and combined simulation matrix

See [hardware validation](docs/HARDWARE_VALIDATION.md) for the actual
Windows/vLinker FS USB-only probe on the tested commit. This does not
qualify vehicle communication. The capability registry distinguishes
this adapter-only milestone from unverified live CAN.

QualityLab cross-tests three changing virtual vehicle models with
three simulated serial traits (bytewise, fragmented command echo,
and full-sized chunks). The nine additional combinations reuse the
actual capture/replay path and check missing values and injected
measurement anomalies. Total scenario count: 31.

### Experimental generic KWP2000 (ISO 14230-4)

The serial connection dialog now offers a manually chosen FastInit
(protocol 5) or 5-baud initialization (protocol 4), in addition to
fixed CAN. No automatic protocol fallback is performed.
The adapter receives only fixed setup/close commands and whitelisted
standard OBD reads (0100, advertised supported Mode 01 PIDs, optional
one-shot 03). Initialisation is handled by the adapter. Periodic
wakeup messages are disabled with ATSW00 and the protocol is closed
with ATPC, including on failure or cancellation. The short response
header, destination, length and checksum are verified; extended KWP
headers and manufacturer-specific addressing/services are not supported.
An ECU source address is observed, not a verified software identity.

Example first discovery, only at a stationary vehicle with suitable
battery supply and deliberate confirmation:
```sh
python -m jodiag.kwp_live --port COM12 --baud 115200 --protocol fast --log private/discovery.jsonl --confirm-stationary-read
```
For the slow alternative select `--protocol slow` in a separate
deliberate test. Do not retry automatically. Read-only generic OBD
can differ from Renault-specific diagnostic sessions. A failed
initialisation does not establish that an ECU is defective.
Reference: https://www.scandoc.org/en/develop/elm327.html
(ELM protocol 4/5, TP, PC, SW and initiation commands).
Seven added synthetic KWP scenarios exercise both initialization
selections, faults and cancellation. Total QualityLab: 38 scenarios.
Real KWP vehicle communication is not yet qualified.

### KWP vehicle milestone and extended motor measurements

Six additional generic PIDs support calculated load, short and long
fuel trim (bank 1), spark advance and O2 sensor voltage slots 1/2.
O2-associated fuel trim is displayed separately; FF is unavailable,
not a measured 99.2%. No physical sensor position is inferred.
Scaling reference: https://www.csselectronics.com/pages/obd2-pid-table-on-board-diagnostics-j1979
and https://www.dashlogic.com/docs/technical/obdii_pids .
New PIDs have synthetic CAN/KWP tests, not yet vehicle validation.

The KWP address candidate matcher uses local DDT XML definitions
(selected files or explicitly named ZIP entries via Python) and the
source addresses in a replayed KWP discovery. The project is chosen
explicitly. Address agreement does not verify ECU identity, software
revision, session compatibility or permissions. No local DDT data is
bundled. See docs/HARDWARE_VALIDATION.md for the real FastInit result.

### Focused KWP and lambda review

CLI FastInit supports a deliberately selected physical address with
`--target 7A`, checking that returned source addresses match.
`--focused` accepts one or two selected supported PIDs, at most 20
rounds, no DTC read, with a 100 ms inter-request pause instead of 300 ms.
This reduces intentional delay, not adapter response latency.
The selected target still has to answer discovery; failure stops the
capture without fallback. AT header reference:
https://www.scandoc.org/en/develop/elm327.html .
Targeted and focused modes are simulated, not hardware qualified.

The offline STD_A 21 80 decoder validates a recorded short KWP frame
and extracts candidate identity fields. Actual layout is checked
against the local PyRen readECUIds implementation and selected DDT
identification request. No OEM session or identification command is
transmitted. Exact software identity remains unverified.

The new Lambda-Auswertung view summarizes each signal separately,
shows sampling gaps, and only assigns sensor roles after explicit
confirmation. References and limitations: docs/LAMBDA_DIAGNOSTICS.md.

### Diagnostic knowledge and operating context

The offline Diagnosewissen catalog currently includes four source-scoped
cards: narrowband oxygen sensors/catalyst, fuel control, coolant
temperature and intake air temperature. Each card separates general
expected behaviour, applicable conditions and suggested checks from
vehicle-specific limits. With a loaded OBD recording the catalog filters
by observed PIDs. No automatic component verdict is produced.

Mode 01 PID 03 (fuel system status, both bytes) and PID 13 (two-bank
oxygen sensor presence map) are now available via CAN and KWP decoding
and the existing read-only capture paths, only when advertised by the
ECU. They are categorical observations, not chart numbers. A reserved
or unreported value remains unknown. Lambda review distinguishes
normal closed loop, closed loop with sensor fault and open loop; the
state observations are asynchronous and do not establish the control
state at every oxygen-sensor sample. The sensor presence map does not
independently establish physical catalyst placement. Existing recordings
without these PIDs retain unknown context. Physical verification pending.

Reference: https://www.dashlogic.com/docs/technical/obdii_pids
(Mode 01 PIDs 03 and 13). Further source links are included per card.

### Extended knowledge and external measurement comparison

The diagnostic catalog now has 13 general, source-scoped cards, including
MAP/MAF, throttle, ignition, fuel delivery, low-voltage electrical
diagnosis, ABS, transmission, LPG and EV/BMS. Cards distinguish expected
behaviour, operating conditions, inspection options and sources. The
full catalog is available even when a generic OBD log cannot cover a
system; matched PID cards are merely relevant suggestions. Listing a
PID in a card is not a claim that the capture path supports it.
No universal limits, automatic component verdict or additional OEM
vehicle communication were introduced.

For a real timed OBD recording, the OBD + Messgerät vergleichen dialog
loads an external recording under the proposed jodiag.measure.v1
format. The user must confirm that both are recordings of the same
experiment and identify a common event on both time axes. Separate
channel plots retain original values, units and missing samples.
Only one manually supplied offset is applied; clock drift and
synchronization are not verified. Simulation and recorded data may
not be mixed, and calibration status is retained. The API also supports
purely simulated comparisons. JoMeasure's native export and electrical
hardware are not qualified; this file interchange is a proposal, not
permission to attach JoMeasure to a vehicle or high-voltage system.

### Private workshop cases and before/after comparison

The Diagnose tab now includes Werkstattakte anlegen/bearbeiten and
Vorher / Nachher. Select a vehicle and optionally select knowledge
topics to generate a checklist with source references and operating
conditions. Record observations, inconclusive checks, actual work
performed and before/after report evidence. Report links store the
filename and SHA-256, not a copy of the report; retain the originals.
Each save creates a new local JSON revision under private/workshop.
Select the latest revision deliberately; there is no multi-user merge
or automatic repair certification.

Before/after comparison requires the same vehicle, source type,
protocol and target, chronological report creation order, and manual
confirmation of comparable operating conditions. Report creation
time is not necessarily capture time. Numerical comparisons are
descriptive min/max/mean differences, excluding missing or invalid
channels; DTC comparisons use observed responses only. No absence
of a DTC or numerical difference is a proof of repair success.
No ECU commands are involved. No new vehicle data is published.

### Scope-aware reference profiles and targeted GUI

The reference profile format jodiag.reference.v1 permits local,
source-documented numeric ranges with an exact manually associated
project, ECU address, four ECU identity fields and KWP protocol.
It also requires RPM and coolant ranges, an explicit flag for requiring
normal closed loop (false means not required), sample counts, maximum
sampling gap and manual confirmation of the other operating conditions.
Missing context, sparse samples, mismatched source or target block the
comparison. The result is a descriptive observation, not a component
verdict. Session-wide asynchronous state does not establish simultaneous
operating conditions. The example profile is synthetic and cannot be
used with recorded data. No verified Clio-specific numeric profile is
bundled. The actual manufacturer reference must be provided locally.

The offline Renault identification dialog checks recorded STD_A frames
and compares the four decoded identifiers against a selected DDT index
and group/project. ASCII supplier encoding is required for matching;
unknown encodings and ambiguous matches are not silently resolved.
An exact database match does not establish vehicle identity, physical
compatibility or write permissions. No OEM requests are transmitted.

The serial connection dialog now exposes the previously CLI-only
physical FastInit target and focused capture options. Validation rejects
incompatible protocol, missing target and excessive PIDs. Hardware
validation of these two modes remains pending.

Eight new synthetic reference scenarios cover in-range, out-of-range,
cold, open loop, missing data, sparse sampling, unconfirmed conditions
and wrong target. Total QualityLab scenarios: 46.

### Prepared Renault identification and next-test planning

The experimental CLI module jodiag.renault_ident_live accepts only a
selected local DDT XML or named ZIP entry that declares the requested
project/address, 10400 baud FastInit and a 2180 identification request
with a minimum 26-byte response. It selects a physical target, performs
FastInit and sends at most one fixed identification read. No session
fallback, arbitrary command, security access, VIN request, coding or
actuation is implemented. Unsupported init responses or negative
responses stop the session. ATPC is attempted on all session exit paths;
a close failure is surfaced. Evidence is written exclusively to a new
local JSONL file. The result is a candidate identity, not automatic
variant qualification. Do not assume the default session supports 2180.
The real adapter and ECU path remain unverified.

References: https://www.scandoc.org/en/develop/elm327.html and
https://gitlab.com/py_ren/pyren/-/blob/pyren3/pyren3/mod_elm.py .
Nine synthetic session scenarios now cover identity success, refusal,
wrong source, checksum failure, init failure, no data, missing local
definition, cancellation and close failure. QualityLab total: 55.

Prüfplan aus Aufzeichnung generates an offline plan per observed ECU
from the last successful discovery, supported live paths, already read
PIDs, and knowledge cards. A data gap is not treated as a defect.
It never starts vehicle communication. The plan is limited to the
loaded recording; it does not assert a complete ECU inventory.

### Local DDT offline measurement and fault definitions

The database tab provides DDT-Messwertdefinitionen,
DDT-Fehlercode nachschlagen and ECU-Projektabdeckung. The importer
selects a single local XML or exact ZIP member, keeps a SHA-256 source
fingerprint, and extracts only unique fixed 21xx response definitions
(excluding identification/VIN). Initial numeric support is restricted to
byte-aligned 8/16/24/32-bit scaled fields with explicit field or request-container endian, unit and
known scaling attributes. PyRen mod_ddt_data.py/mod_ddt_ecu.py were
consulted locally for defaults and the (raw*step+offset)/divide formula.
Bit-packed, repeated, ambiguous and unsupported layouts are skipped,
not guessed. The decoder accepts an explicitly supplied reassembled
response payload and provenance; no transport or live OEM request is
implemented here. DTC lookup reads explicitly selected local DTC/status
enumerations and preserves the original language and raw value. This
is a candidate definition, not an actual fault memory observation.

Project coverage combines local index candidates with observed KWP
addresses, distinguishing database possibilities from ECU observations.
No proprietary definitions, private logs or actual VINs are bundled.
The recent physical Clio tests are documented in HARDWARE_VALIDATION.md;
exact software versions remain unmatched in both local indexes.

### Extended DDT offline interpretation and evidence

The decoder now supports big-endian packed fields up to 32 bits,
single-byte little-endian bit fields, and aligned multi-byte fields.
It retains raw values and enumerations; unknown states remain unknown.
Multi-byte little-endian packed layouts, variable/repeated responses,
unrecognized scaling and ambiguous prefixes remain unsupported.
A curated French/German exact-name glossary associates selected
measurement names with knowledge cards without changing source values.
It is not a full translation database.

DDT-Fehlerantwort offline accepts an explicitly supplied KWP 57 payload
only when the selected local ReadDTC definition describes the supported
count/16-bit code/8-bit status triplet layout. Truncation and excess
records are rejected; a smaller record count is reported without
claiming complete memory coverage. No live DTC reading or pagination.
A separate offline ECU review queue distinguishes previous observations
from candidate equipment. No automatic scanning is implemented.

Workshop cases can link a private candidate analysis by filename and
SHA-256 after manual association; it is not counted as a measurement,
performed repair or verified diagnosis. Seven additional synthetic DDT
scenarios cover packed data, unknown enumeration, truncation and DTC
record counts. Exact ECU revision compatibility remains unconfirmed.

### Identity-gated OEM read preparation

OEM-Leseprüfung vorbereiten in the database tab performs an offline
preflight. The experimental jodiag.renault_reads CLI can additionally
perform a bounded stationary read session with explicit confirmation.
The previous completed identification recording must match all four
AutoIdent fields of the explicitly selected local definition exactly.
A mismatch blocks before opening a transport. The selected ECU is
identified again in-session; changed identity stops before further reads.
At most three supported, unambiguous fixed 21xx definitions and one
optional fixed DTC read are permitted. No automatic retry, session
fallback, arbitrary service, coding, clearing, or actuation. The
definition hash is checked before each read. Frame source, checksum,
length and response prefix are validated. DTC count mismatch is
retained as incomplete evidence, with no pagination. Exact match is
necessary but does not prove hardware compatibility.

No actual OEM measurements or DTC sessions have been tested. The
existing Clio recordings have unmatched revisions and are expected
to block. The GUI only prepares the preflight; actual capture remains
an experimental explicit CLI action. Twelve new synthetic end-to-end
scenarios cover valid reads and blocked/failing communication. German
exact-name glossary now covers 54 entries; unknowns remain original.

### Renault source deduplication and layout comparison

DDT-Quellen vergleichen compares exact ECU identifiers across local
indexes and reports duplicate index hashes. ECU-Projektabdeckung counts
identical index content only once, while retaining the source names.
Distinct index hashes alone do not prove independent provenance.
DDT-Layouts vergleichen checks the supported numeric/enum subset:
response prefix, minimum length, field offsets, widths, endian,
scaling, units and enumeration contents. Identical layout or file hashes
do not establish compatibility of an unmatched software revision.
The exact-identity live gate is unchanged.

Renault-specific functions have their own tab and share the visible
database filter. The curated glossary now has 90 exact entries.
Four additional synthetic multi-ECU scenarios exercise isolated sessions
on a virtual bus: normal, wrong responder, missing ECU and revision
mismatch. Total QualityLab scenarios: 78.

Further source references:
- https://github.com/cedricp/ddt4all (open-source diagnostic application)
- https://gitlab.com/py_ren/pyren (Renault diagnostic application; CLIP/DDT
  data are separate and must be obtained legitimately)

No manufacturer databases are bundled or fetched from unofficial
archives. Exact missing revisions remain unverified.

### Manufacturer-independent offline capture and evidence exchange

- **candump-Aufzeichnung** imports timestamped classic CAN logs in
  `(seconds) interface ID#hexbytes` format. CAN FD, remote/error
  frames and unsupported formats are rejected, not silently discarded.
  Inventory is per bus/ID. Explicitly selected response IDs can be
  reassembled as normal-addressed ISO-TP. Sequence, gaps, missing
  and overlapping frames are checked separately per ID. No request
  pairing is inferred, and no live CAN traffic is generated.
- **CAN-Signalprofil anwenden** uses local jodiag.signals.v1 definitions
  with explicit manufacturer/variant/revision/source/bus association,
  passive frame or explicit reassembled 61xx/62xxxx response prefix,
  bit layout, signedness, scale, unit and invalid raw codes. Multi-byte
  little-endian packed fields remain unsupported. Simulation profiles
  cannot be used with recorded captures. Missing or short fields
  remain missing; unobserved frames do not establish an expected
  sampling cadence. An example profile is synthetic.
- **Messgeräte-CSV importieren** maps explicit columns, decimal-point
  numbers, delimiter and time unit (s, ms, us) into the proposed
  jodiag.measure.v1 exchange format. A local JSON export can then be
  opened in the existing manually aligned OBD comparison. This is
  external-file integration, not native JoMeasure firmware support,
  electrical qualification or verified synchronization.
- **Privates Belegpaket erstellen / Belegpaket prüfen** produces a
  local ZIP with explicitly selected files and a SHA-256 manifest.
  Verification checks content, names, size and completeness; no
  extraction, overwrite or upload. The package is unencrypted and
  must stay in private storage. This is an interchange candidate for
  JoData, not evidence that JoData imported, encrypted, backed up or
  externally restored the data. Existing JoData queue is unchanged.

Six new synthetic stream scenarios cover interleaved responses,
sequence errors, incomplete data, timeout and independent buses.
The existing live read paths and Renault exact-identity gate are
unchanged. No additional manufacturer's live support is claimed.

### Common offline datasets and isolated recovery check

Datensatz vereinheitlichen converts selected local OBD JSONL
recordings, external measurement JSON or EV JSON into
`jodiag.dataset.v1`, with source SHA-256, explicit provenance,
original channel units/time axes, missing samples and source context.
The derived file is not a replacement for raw evidence.
Datensatz öffnen loads the derived channels for plotting.
Datensatz-Regelprüfung applies local `jodiag.dataset_rules.v1`
observation criteria to exact channel/unit/axis matches, only after
manual applicability confirmation. Sparse, incomplete or duplicate
timestamps block the comparison. The example is synthetic; it is
not an OEM reference. OBD provenance is asserted by the operator
because older recording formats do not independently establish it.

The OBD/external measurement comparison now optionally accepts two
manually matched events, estimating a linear time-scale correction.
Both events must be chronological and within both recordings; a
scale outside 0.95–1.05 is rejected as a precaution. No original
values are altered and no interpolation is performed. This does
not verify actual clock drift or hardware synchronization.

Belegpaket-Restore testen verifies and reconstructs all contents in
a new temporary local directory under generated filenames, then
re-reads each size and hash. Original files are not replaced. This
is a byte-content restore test, not a reconstruction of original
paths or an external backup. JoData's production queue and cloud
encryption remain unchanged. Six synthetic end-to-end dataset
scenarios were added (90 QualityLab scenarios total).

### UDS/KWP and industrial diagnostics (offline)

UDS / KWP Antwort prüfen interprets explicitly associated request/response
payloads: UDS single DID read and 19/02 DTC status list, KWP local-ID read,
and negative responses. Unsupported status bits remain unknown. No DTC
format conversion or complete-memory claim is made. Reference:
https://uds.readthedocs.io/en/stable/pages/knowledge_base/service.html

J1939 / Nutzfahrzeuge offline processes a selected classic CAN capture
bus as J1939, with source-address/PGN inventory, EEC1 SPN 190 engine
speed, DM1 lamp/status/DTC records and passive broadcast BAM transport.
Legacy conversion-method DTCs retain raw bytes without guessed SPNs.
Incomplete/invalid BAM is flagged. No addressed transport, live capture,
ISOBUS protocol implementation or complete SAE J1939 catalog.
References: https://www.csselectronics.com/pages/j1939-explained-simple-intro-tutorial
and https://www.csselectronics.com/pages/j1939-73-dm1-diagnostic-message-dtc
and https://canlogger.csselectronics.com/tools-docs/decoders_txt/transportprotocol/j1939tp.html .

Geführte Diagnose groups evidence gaps and manual inspection steps from
existing OBD observations. Lokales Fachwissen öffnen supports independent
source-documented local cards (jodiag.knowledge.v1) selected by exact
manually associated manufacturer/variant/ECU/revision. Simulated content
cannot be used in a real-data context. The synthetic example is not an
OEM specification. No automatic diagnosis or live requests.
Seven additional synthetic protocol scenarios bring QualityLab to 97.

### Modern desktop workspace

The desktop now opens on a Start page with a consistent light theme,
dark side navigation, prominent explicit connection control, vehicle
selection and four local-data status cards. Eight sections separate
everyday diagnostics, measurement work, workshop cases, specialized
vehicle systems, databases, Renault and QualityLab. The function
finder searches section and action names (Ctrl+F); selecting an action
never bypasses its existing confirmation dialog. The Renault database
filter is only shown on its relevant pages. Hide the action area to
give results more space, particularly on smaller displays.

Results have a structured, expandable German-labelled view, a channel
table with last valid/minimum/maximum values, point counts and missing
values, and the original JSON. Double-click a measurement row to open
its chart or a leaf result to view its full text; Ctrl+C copies selected
result rows. The structured view is intentionally bounded to 1500
nodes, while the original JSON remains accessible. The status cards
describe local data, not a confirmed active vehicle connection.
The connection dialog uses a compact two-column parameter selection;
all existing read-only controls and confirmation requirements remain.
No new runtime UI dependency has been introduced.

J1939 offline decoding now includes eight selected SPNs: engine speed,
relative torque, load, coolant temperature, oil pressure, supply voltage,
fuel level and engine operating hours. Field layout and scaling reference:
DynaGen J1939 Reference Manual 9M02-9252-A201, p. 23,
https://www.cattron.com/wp-content/uploads/dynagen-tough-series-J1939-reference-manual-en.pdf
Out-of-range/reserved values remain missing. This is a limited passive
decoder, not a complete SAE catalog, ISOBUS implementation, live
qualification or a manufacturer-specific component specification.
QualityLab includes a synthetic industrial warmup with missing values.

### Automatic vehicle identification (experimental)

The primary Start-page action **Fahrzeug automatisch erkennen** opens
a compact serial-adapter dialog. A unique vLinker/known USB chipset
candidate is preselected (the port must be checked); otherwise select
a port manually. Press Erkennen to confirm the parked, ignition-on,
engine-off vehicle. There is no vehicle access on opening the dialog.
Adapter supply indication must be 11.8–15.0 V before vehicle requests.
The ELM adapter searches for an OBD protocol using a standard 0100
read. Only KWP2000 and ISO 15765-4 CAN (11/29 bit) replies are currently
interpreted. A single 0902 VIN read is attempted; CAN ISO-TP and
numbered KWP fragments are checked for length, sequence/source and,
where present, checksum. Conflicting VINs, malformed/incomplete data,
and unknown responses do not establish an identity. There is no
retry, OEM VIN fallback, coding, actuator command or automatic full
ECU scan. The session is closed using ATPC. Physical testing is pending.
Reference: https://www.scandoc.org/en/develop/elm327.html and
https://m0agx.eu/reading-obd2-data-without-elm327-part-2-k-line.html

The 17-character VIN is shown locally, not sent to an Internet service.
An exact known VIN or explicitly confirmed private VIN-to-vehicle
association selects an existing fleet entry. On first recognition,
a previously selected vehicle can be linked after checking the actual
VIN at the vehicle; private/vin-links.json is not tracked by Git.
Unknown VINs do not magically establish model, engine or year.
Existing displayed diagnostic data is cleared on new identity result to
avoid carrying measurements from a different vehicle. Original saved
recordings are unchanged. Standard VIN availability varies by vehicle,
particularly older models. The new path is only simulated so far.

### Experimental Renault VIN fallback

If standard OBD returns no VIN on KWP FastInit, the identification
dialog offers an opt-in Renault alternative when a private
renault-vin-profile.json is available. The profile is prepared from
completed earlier STD_A identity recordings and explicitly selected
local XML definitions. Only ECUs observed in the current discovery
are eligible, maximum two. Each physical session checks adapter
voltage, re-reads identity, requires an exact match to the enrolled
observed identifiers, then sends one fixed 2181 read. The local
definition must describe the 17-byte VIN and two-byte CRC layout,
with unchanged source hash. The parser validates response source,
frame checksum, length, VIN syntax and CRC-16/X-25. Conflicting VINs
do not establish a vehicle identity. CRC convention checked against
local PyRen mod_utils.py; real ECU response remains untested.

This narrowly scoped experimental VIN fallback is not permission
to use unmatched database revisions for other OEM measurements,
fault reads or writes. The existing exact-revision gate is unchanged.
No automatic fallback for unregistered vehicles, no full ECU scan.
The recognition result includes an observed-ECU overview and explicitly
marks unqueried fault memories. Local fleet and VIN associations stay
private. First standard auto-detection physically worked on Clio with
two KWP FastInit responders; standard VIN was unavailable.

The Renault VIN fallback now includes explicit protocol close, fixed
protocol verification, 5.5-second idle interval, and voltage recheck
before FastInit. It returns stage-specific diagnostics and a local
trace; VIN data is not included in the stage trace. No retry or
fallback to a different address/protocol is attempted on initialization
failure. The change addresses a suspected session-transition issue
observed on a real Clio, but the root cause and fix are not yet
physically confirmed. A failed subsequent session prevents automatic
vehicle association from partial results.

### JoDiag visual identity

The original editable logo is jodiag/assets/jodiag.svg: a vehicle
outline and turquoise measurement pulse on a navy rounded square.
PNG variants and a multi-resolution Windows ICO are committed.
scripts/build-icon.py regenerates raster assets (Pillow is a build-only
dependency). The application loads the sidebar and window icons with
Tk's existing PNG support; no new runtime dependency. On Windows,
scripts/set-windows-icon.ps1 updates the icon of an existing verified
JoDiag desktop shortcut without changing its target or arguments.

### iCarsoft history import (offline)

Werkstatt / iCarsoft-Bericht importieren reads selected user-owned
history reports with the observed APP_PARAM, DIAG_PARAM, VEH_INFO,
and DTC_REPORT sections and per-file single-byte encoding. Vehicle
fields, original fault codes, descriptions, status and declared/parsed
counts are preserved. Filename VIN and report VIN are compared when
available. No diagnostic bus requests, automatic vehicle association,
OEM code reinterpretation or assertion of a complete fault scan.
The source stays local; the included tests use synthetic data only.
Other tester formats, firmware and raw communication logs are not
supported by this importer.

### Renault SCN log VIN evidence

Werkstatt / iCarsoft FIN-Protokoll prüfen accepts a selected local
SCN binary log and a reference history report. It searches only
for the known VIN byte pattern and nearby matching KWP read/response
frames. Frame checksums, VIN CRC and source address are validated.
This narrowly scoped analysis does not decode all record boundaries
or timestamps, nor independently establish request pairing. It sends
no requests and does not automatically enroll or identify a vehicle.
Original data stays private; output omits the VIN. Synthetic tests only
are included in the repository.

### Experimental Clio ABS VIN alternative

A separate private Clio x65 ABS profile can be prepared from an
explicit local DDT definition, previously observed four identifiers
matching exactly one AutoIdent, and the checksum-validated external
SCN VIN evidence plus its matching history report. The user must
opt in at recognition time. This profile takes priority over the
older two-ECU profile, which remains unchanged on disk. A fixed
KWP FastInit standard discovery with exactly the two enrolled
generic responders is required before addressing ABS 01, which
does not participate in emissions discovery. One fresh STD_A read
must match all four identifiers before the single VIN read.
The result must match the private reference VIN and its CRC;
otherwise no automatic identity is established. Source hashes
are revalidated before opening the targeted session. This is a
vehicle-specific experimental path, not a general Renault scanner.
No new write services, retry sequences, actuation or fault clearing.
The external log confirms a valid ABS VIN frame, but the live JoDiag
ABS session remains untested. All public test data are synthetic.

### Comparing iCarsoft reports and Renault VIN payloads

Werkstatt / iCarsoft-Berichte vergleichen compares two chronologically
ordered history reports of the same VIN, brand and diagnostic package
version. Raw system/code/status/description pairs are retained, including
entries reported in only one report. A missing entry does not prove a
repair or that a complete scan was performed. The comparison omits the VIN.

The SCN evidence reader also reports CRC-verified 6181 VIN payloads with
nearby 2181 service bytes when no complete KWP frame is available.
These payload-only findings are explicitly separate from the existing
KWP-frame candidates. They do not identify a CAN address, transport,
record chronology or a live VIN source. The Clio ABS enrollment gate
continues to require complete KWP-frame evidence. No vehicle requests
are generated by either offline analysis.

### Renault SCN communication container (experimental, offline)

Werkstatt / iCarsoft SCN-Kommunikation untersuchen reads the observed
Renault SCN container with a 256-byte header, zero/key-preserving
byte transformation, big-endian record lengths, consecutive record
numbers, raw timestamp ticks and typed records. Truncated or
non-sequential containers are rejected. The derived result omits the
device serial number, UID and VIN itself.

Adjacent request/response records are inspected for checksum-valid
physical short KWP frames or candidate 11-bit CAN identifiers and
PCI-like single/assembled diagnostic payloads. Service echoes and
VIN CRCs are checked; a separately selected history report can
confirm VIN equality. Unsupported envelopes and empty response
records are retained as such. Configuration ID candidates are
reported separately. Timestamp units, full CAN wire framing and
all other record semantics remain unverified. No automatic replay,
ECU enrollment, hardware access, or diagnostic command execution.
Only synthetic fixtures are included in the repository.

### Source-separated ECU catalog and address review

Datenbanken / Offene ECU-Referenzen prüfen imports a selected local
file matching a pinned reference revision and SHA-256 from
`jodiag/assets/reference_sources.json`. The catalog retains provenance,
scope and license information. Optional SCN address comparison matches
exact request/response pairs within the explicitly chosen source scope;
names are candidates, not verified ECU software identities. Different
scope catalogs cannot be merged. The program does not infer a CAN
address from OBDb special headers, missing reply addresses or DDT
logical addresses. OBDb metadata is limited to read selectors and
signal IDs; no scaling decoder or live command execution is introduced.
Local DDT index candidates can be normalized via the Python API.

Reference files are obtained separately; their contents are not
bundled in this repository. CanZE program license is
GPL-3.0-or-later; individual data rights are not independently
established. OBDb data: CC BY-SA 4.0, attribution to
[OBDb](https://github.com/OBDb), with share-alike for redistributed
adaptations. OBDb asks product developers to contact its maintainers
before launch. Keep source data and derivatives separately licensed.
The OBDb Zoe default signalset is not a verified Phase 1 configuration.

### OBDb offline signal decoding

Datenbanken / OBDb-Messwert offline prüfen loads a pinned external
OBDb signalset and normalizes numeric fields and enumerations.
Select exact request/response identifiers, a read selector, a
reassembled response and explicit provenance. The positive response
echo is removed before MSB-first bit extraction. Signed integer
fields and source scaling are supported. Null thresholds are evaluated
on the scaled value; range violations are flagged without clamping.
Little-endian and unsupported formats are excluded, short payloads
produce missing values, and unknown enumeration values remain unknown.
The implementation is based on the public Pelican format and command
handbook, not an independent hardware qualification:

- https://pelican.clutch.engineering/handbook/obd/extended-pids/format
- https://pelican.clutch.engineering/handbook/obd/extended-pids/command

Special abbreviated headers and missing reply IDs are retained as
unresolved metadata, not guessed CAN addresses. Source filters and
session-related metadata are retained but not interpreted as
compatibility or executed. No automatic request generation, adapter
access or vehicle scan. Original OBDb data remain external under
CC BY-SA 4.0, credited to https://github.com/OBDb.

### Guided ECU scan preparation and virtual whole-vehicle scan

Diagnose / Steuergerätescan vorbereiten converts an offline ECU address
comparison into a bounded review queue. Named candidates require exact
ECU identity and read-definition verification; conflicting or unmapped
addresses require additional source review. It does not execute requests
or create a live scan recipe.

Diagnose / Virtueller Gesamtscan exercises the complete diagnostic
workflow against an isolated in-memory model, with five Clio-like and
fifteen Zoe-like ECU address pairs. Generic discovery uses the existing
adapter simulator and production response parsers. Individual synthetic
sessions exercise VIN checks, ECU revision matching, KWP/ISO-TP payloads,
DTC decoding and measurement decoding. All identities, fault codes,
signal selectors and measurement values are synthetic fixtures, never
OEM-validated definitions or instructions for use on a vehicle.

An isolated ECU failure can yield a partial simulation; conflicting VINs,
cancellation and unconfirmed session closure prevent vehicle association
and stop further targeted sessions. Low simulated voltage blocks discovery.
The results explicitly prohibit live scan authorization and report zero
hardware requests. A virtual session close is a simulation, not hardware
qualification. The existing QualityLab now includes eleven additional
end-to-end scan scenarios. Original private tester recordings and derived
vehicle-specific review files are not included in this repository.

### Dynamic synthetic fault review

Diagnose / Dynamische Fehlersimulation and QualityLab provide fifteen
deterministic scenarios on a shared synthetic time grid, covering
warm idle/elevated-speed fuel correction patterns, disagreement with
a reference temperature, load-dependent cell voltage spread and
recovery, charge power disagreement, temperature-associated charging
limits, tire pressure decline, RF reception gaps and wheel assignment
conflicts. The existing EV and RDKS validators are reused.

The evaluator works on signal values, not the scenario's expected
outcome. Missing samples and unmet conditions restrict the conclusions.
Every finding contains observations and suggested follow-up checks,
not a verified component fault. All thresholds and measurements are
invented test parameters. Four cell channels are a simplified fixture,
not a complete physical battery pack; charge and SOC samples are not a
validated electrochemical model. RF reception and wheel assignment
states are simulated, not decoded physical radio traffic.

Only explicit synchronized simulation fixtures are accepted. No OEM
limits, hardware access, commands or real vehicle qualification.
Plots are marked SIMULATION; a normal simulated result means only
that the configured test rules did not produce an observation.

### Explainable hypothesis review and synthetic repeat checks

Diagnose / Hypothesen prüfen (Simulation) starts from a dynamic
synthetic observation and compares alternative explanations using
a transparent finite prediction table. Five models cover mixture
correction, temperature disagreement, charging power, cell spread
and TPMS. Additional simulated test outcomes can be entered
interactively. The evaluator preserves supporting, contradictory
and unknown evidence. Duplicate observations do not increase
weight. Conflicting results for one test block ranking until reviewed.
The open "other or combined cause" hypothesis cannot be excluded.

The next-test ranking counts pairs of remaining hypotheses with
different known predictions, divided by an illustrative effort weight.
It is a deterministic discrimination score, not a probability,
validated information-gain estimate, or automated workshop instruction.
Unknown predictions contribute no separation. All rules and effort
weights are synthetic and are not licensed OEM fault trees.

Diagnose / Wiederholungsprüfung (Simulation) compares distinct
synthetic samples under explicitly confirmed matching control
conditions. Missing data, changed control channels and identical
samples prevent comparison. Disappearance of a pattern in a repeat
is reported as an observation, never as a verified repair.

The twelve additional QualityLab scenarios exercise the workflow.
These tools accept simulation evidence only, make no vehicle requests
and do not certify a failed component or a safe vehicle.

### Private source-scoped knowledge index

Datenbanken / Wissensindex durchsuchen and Wissensindex bearbeiten
provide a versioned local reference index. The starting index uses
the existing thirteen general knowledge cards and three pinned data
catalog references; these are all initially unreviewed. A selected
local document can be linked by filename, SHA-256, page/section and
rights note, with a manually entered summary and exact manufacturer,
variant, ECU and software revision. Selected workshop cases are
linked by fingerprint without copying private notes or vehicle names.
The original file remains separate and can be checked against its
stored fingerprint through the Python API.

Reference review and withdrawal append revisions, linked by a hash
of the preceding entry. Old index files are never overwritten by the
editor. This detects accidental changes in a revision chain, not
malicious rewriting of the entire index. Exact-scope search requires
all four matching fields, general notes require separate opt-in,
and simulated material is excluded from recorded-data searches.
A manual review is an assertion, not an independent verification
of OEM compatibility. No PDF text extraction, external document
redistribution or automatic repair verdict is performed.

Keep generated indexes and source documents in private local storage;
the repository contains only the implementation, pre-existing reference
metadata and synthetic test fixtures.

### Private PDF review and diagnostic reading context

Datenbanken / PDF-Fundstellen prüfen indexes physical PDF page
numbers and keyword excerpts (troubleshooting, circuits, power,
protection, measurement and safety). Local Poppler pdfinfo and
pdftotext are optional dependencies, already available on the Linux
development host; install them separately on other systems.
The importer takes a bounded snapshot and fingerprint, uses timeouts,
and flags pages with little extractable text for visual review.
It does not perform OCR, interpret schematic connections, validate
tables or promote extracted instructions automatically. The Python
API can create an unreviewed knowledge card only after explicit
manual confirmation of the original page and unchanged file hash.
Keep PDFs and generated excerpts in private storage.

Datenbanken / Fachwissen zur Fehlersuche retrieves advisory
references by topic (including audio amplifier repair), exact
user-asserted scope or opted-in general context. The hypothesis
simulation can optionally attach simulation-only reading context.
References never change evidence, hypothesis scores or test rankings.
Real reference material remains separate from synthetic evidence.

### Experimental Zoe UCH VIN alternative

An explicitly selected, locally enrolled Zoe UCH FIN read uses the
previously observed 745/765 CAN pair, a unique exact BCM95 definition
and matching historical tester identity/VIN evidence. It bypasses generic
emissions discovery only when selected. The live read checks adapter
voltage, exact ECU identifiers, VIN syntax, CRC and the local reference.
Session end and adapter close must both succeed before accepting identity.
No VIN is returned on disagreement or failed closure. This is a fixed
VIN-only path, not a scan of all ECUs, and does not write configuration.
Profiles and historical recordings stay private. Hardware validation of
the new integrated function is still required.

The offline KWP DTC decoder also supports the observed ABS split-status
triplet definition. It validates all seven field offsets and sizes and
preserves the raw status byte, historical/current flags and selected
standard or specific fault enumeration. The interpretation follows the
local XML Big-endian layout; it does not establish a complete fault
memory or a component diagnosis. Live ABS fault-memory testing remains
separate. ABS wheel-speed and system-status names have curated German
translations.

### Clio X65: guided identification of six known ECUs

The identification dialog offers an opt-in, read-only Clio scan when the
locally enrolled ABS reference exists. It checks generic KWP discovery,
then reads the ABS VIN and compares its CRC and private reference before
visiting the five other known physical addresses. It uses a fresh bounded
session and voltage checks per target; missing ECU responses remain
explicit, and invalid sources, low voltage or failed closure stop the scan.
Identification candidates do not authorize any additional measurement,
fault-memory read or write. Exact local index matches are rechecked in the
XML; nonprintable supplier bytes are preserved without conversion. The
private scan report records all planned targets and separates successful
communication from exact definition matches. Six known addresses do not
prove full vehicle coverage. Integrated live testing remains separate.

### Clio compatibility evidence review

The offline review in the diagnosis area accepts a private recorded Clio
scan and the enrolled historical iCarsoft SCN reference. It checks matching
raw identification fields, validates adjacent checksum-checked historical
KWP request/response pairs, and tests candidate DDT layouts without
transmitting anything. Identical archive indexes and identical definition
files are not treated as independent confirmations. Layout signatures
include scaling and enumeration metadata. Unknown enums, missing layouts,
and negative responses stay visible. A successful candidate decode does
not establish actual signal meaning or full revision compatibility.
Private logs and third-party database files are not included in this repo.

### iCarsoft user exports (multi-brand, offline)

JoDiag can import individual history reports and folders of reports, including
observed formats with optional VIN fields and the additional Check_INFO and
RULE_INFO sections (reported but not interpreted). Strict VIN enrollment still
uses the original strict parser. Batch reports are deduplicated by content hash
and can be saved as private versioned corpora. The historical DTC observation
index retains brand, package revision, model, ECU, raw code, description and
source hash; it is not an authoritative fault-code definition database.

The export viewer accepts the observed CSV and Base64/zlib/JSON data stream,
DTC and combined-display recordings. Numeric measurements retain their source
units, time and missing values; text states remain text. Empty chunks and
record-count differences are explicit. Display records remain recorded text,
not automatically interpreted fault codes or verified ECU identities. No
proprietary database extraction, vehicle requests or write permissions occur.

### Persistent private diagnostic observation store

The multi-brand observation store uses a versioned local SQLite database
under private/. It retains report provenance, unverified reported-VIN groups,
scoped historical error observations and imported recordings separately.
Re-importing the same reports or recordings is idempotent. Searches require
manufacturer and raw code; ECU and version filters are optional. No observed
code meaning becomes authoritative and no read/write permission is granted.
The SQLite backup API produces an integrity-checked independent snapshot.
GUI entries: Diagnosewissen aktualisieren and Historische Fehlercodes suchen.

### Historical vehicle grouping and cross-source context

Existing local FIN links can associate historical report groups with fleet
entries when the report counts, filename VIN and group fingerprint agree.
Missing, inconsistent or conflicting identities stay unassigned. No new FIN
link or fleet record is created from an imported report. The source overview
reopens pinned CanZE and OBDb source files by content hash, keeping their
scope, revision and license notes separate from historical observations.
Reference availability is shown per computer; matching metadata is not
verified compatibility or a grant to transmit.

### Multi-brand reference expansion and fleet reconciliation

The pinned reference catalog includes additional OBDb defaults for Volkswagen,
Ford, BMW, Mercedes-Benz, Jeep, Toyota, Nissan, Honda and Hyundai. Defaults
remain unresolved vehicle-generation candidates. Files without supported
ordinary CAN address pairs are explicitly reported rather than mapped by
assumption. Source licenses and pinned revisions are retained; the external
source data stays local. OBDb asks products using its data to contact the
project before launch. The fleet merge helper preserves more specific names,
conservative confidence and the union of existing diagnostic backends; other
nonempty field conflicts block reconciliation. Existing explicit FIN links can
be merged only without collisions. Checked replacement retains the original
file and requires its reviewed fingerprint. No historical FIN enrollment.

### Shared offline diagnostic response core

The virtual full-vehicle scan uses a common response validator for physical
short KWP frames and classic normal-addressing ISO-TP (explicit 11/29-bit
CAN identifiers). The validator checks the source, service/selector, frame
integrity, unique response, and nonempty data; pending and negative replies
remain distinct. Only bounded read selectors are accepted. This is not a
general live communication backend or a vehicle-specific decoder.

The offline recorded-communication viewer rechecks read-only transactions
in supported Renault iCarsoft SCN recordings. Tester-assembled CAN payloads
remain explicitly separate from actual ISO-TP frames and require matching
recorded address-configuration candidates. Unclassified or unsupported
transactions stay unresolved; write and session services are excluded.
The result omits payload values (including VINs), keeps source hashes and
record numbers, and never opens hardware or transmits a request.

### Special CAN addressing and multi-brand simulation

The source overview separately classifies explicit 11-bit extended-address
metadata and 29-bit normal-fixed DA candidates. It records any assumed
priority/tester fields and does not infer a response extended-address byte.
These entries do not become executable scan routes. The offline core can
validate extended-address response frames with an explicitly supplied byte.
Fourteen new synthetic regression cases cover BMW-style and Honda-style
addressing; these are transport fixtures, not OEM ECU compatibility tests.
Optional pinned CanZE metadata can identify candidate address-pair matches in
historical Zoe SCN data without promoting unconfirmed sources to confirmed ones.

### Scoped function registry and measurement evidence

Pinned source functions are grouped by source, scope and address format, with
unresolved metadata retained separately. Historical system names remain
separate from reference address groups. Neither a reference nor a historical
observation authorizes live communication. The recording-quality view checks
available numeric channels for missing samples and extrema, without inventing
manufacturer limits. Workshop cases may attach a validated JoMeasure-format
file by hash with explicit operator association; simulation, recorded data and
calibration provenance stay distinct. No automatic repair verification.

### Unified standard OBD session and evidence-guided fault review

The experimental fixed-protocol runner supports ELM protocol numbers 4–9 in
the simulated transport: KWP slow/fast and classical CAN with 11/29-bit IDs
at 250/500 kbit/s. The connection dialog exposes the three additional CAN
variants; previous live paths remain available. No vehicle requests are sent
until the operator confirms the stationary read. Adapter-reported voltage,
explicit protocol (no auto fallback), discovery, advertised PIDs, sources,
bounded reads and session close are checked. Only completed recordings with
matching protocol/voltage evidence are accepted by the new replay reader.
The ELM command reference is https://www.scandoc.org/de/develop/elm327.html .
Hardware qualification and manufacturer-specific live services are not implied.

The fault review groups generic OBD evidence by ECU and code, proposes
candidate causes for selected standard DTCs, and retains missing conditions
and an open other/combined alternative. It does not interpret OEM raw codes
as generic OBD DTCs. Historical descriptions stay in their exact source
scope. The optional manual evidence viewer accepts a JSON array with objects
containing candidate, outcome (supports/contradicts/unknown), source_sha256,
conditions and note. Conflicting checks remain visible; even supported
candidates are not verified repairs. Source hashes are operator references,
not an independent authenticity or calibration proof.

### Follow-up checks and private repair experience

The evidence viewer prioritizes conflicting manual checks, missing context
and independent verification. Priorities are qualitative, not probabilities.
The repair-result view requires two exact, hash-linked reports in the same
case, a recorded repair entry between attachments, comparable ECU/protocol
scope and an operator-documented symptom outcome. Report summaries are
recomputed from their stored transactions. Results are saved by content hash
and searchable by vehicle and code; they remain case-specific candidates,
not automatically confirmed repairs or transferable OEM knowledge.
The reviewed document reference view returns advisory entries only, with
their original source locators. It does not reconstruct schematic topology.
The existing Renault KWP exact-identity read runner now checks adapter voltage
before and after setup, fixed protocol, and a quiet interval before FastInit.
No new OEM command or address is enabled by these checks.

### Extended standard OBD2 inventory

The serial connection dialog offers a separate OBD2 inventory with bounded
Mode 01 bitmap pages 00–E0 and optional Mode 02 freeze frame 00. Every page
is requested only if a responding ECU advertised the continuation bit.
Live and freeze PID maps remain separate, as do missing or negative replies
and actual observations. Up to eight numeric PIDs can be explicitly selected
from 25 supported numeric definitions (including twelve new definitions).
The snapshot reader rechecks the raw recorded request sequence, voltage
evidence and protocol, and rejects incomplete or simulation recordings.
The automatic identification result also shows advertised first-page PIDs
by responding address without additional requests. These are standard
emissions-related responders, not a complete manufacturer ECU scan.
Reference: https://x-engineer.org/obd-diagnostic-service-mode-02-request-powertrain-freeze-frame-data/
and https://imatrixsys.com/tutorials/pages/OBD-01-fundamentals.html .
Six protocol fixtures are simulated; hardware validation remains pending.

### Emissions fault status and readiness

The inventory dialog now offers a separate opt-in for Mode 03 (confirmed),
07 (pending) and 0A (permanent, CAN only), and advertised Mode 01 PIDs 01
and 41. The same read-only stationary session guards apply. Each discovered
responder retains independent results, including missing and negative
responses, which are never interpreted as an empty fault list.
Readiness distinguishes spark and compression ignition; PID 41 enabled
flags are not support flags and are correlated with PID 01 of the same ECU.
Unmapped/reserved monitor bits are retained, not assigned a meaning.
The monitor snapshot is not a pass/fail emissions inspection or proof of
repair. This implementation deliberately rejects ambiguous repeated KWP
responses; multi-message KWP DTC sets remain unqualified. Existing
inventory captures remain readable without new requests; the optional
health flag is recorded and replayed. Six additional simulated scenarios
cover the fixed protocols 4–9. No hardware qualification is implied.
References: https://icanhack.nl/knowledge-base/diagnostics/obd-ii/
and https://www.dashlogic.com/docs/technical/obdii_pids .

### Advanced standard monitor and vehicle information inventory

The optional advanced inventory reads Mode 06 monitor support pages and
up to twelve advertised test IDs; CAN records retain MID, TID, UASID,
raw value and both limits. Only UASID 24 has a qualified numeric comparison
in this implementation; all others retain raw values without a pass/fail
claim. Legacy KWP Mode 06 retains the component and limit-type bits and
raw data. Mode 05 uses advertised PID 13 sensor positions on KWP only,
discovers test IDs per sensor, and decodes standard TIDs 01–0A. Other
test IDs remain raw. At most twelve oxygen result requests are sent;
deferred IDs are visible. PID 1D sensor layouts are not yet covered.
Mode 09 inventories advertised information types and reads VIN, calibration
IDs, CVNs, ECU names and performance counter data. Legacy segmented
responses require ordered, four-byte segments; advertised message counts
are cross-checked when available. Legacy IPT payloads remain raw and CAN
IPT counters are not yet assigned to individual monitor names. Reported
VIN syntax is checked but does not establish vehicle identity.
Raw transactions are retained in the private capture, never published.
The new opt-in is replayed with the original scope; older captures remain
compatible. Six synthetic scenarios cover protocols 4–9.
References: https://icanhack.nl/knowledge-base/diagnostics/obd-ii/
and https://charm.li/Land%20Rover/2008/LR3%20%28LA%29%20V8-4.4L/Repair%20and%20Diagnosis/Powertrain%20Management/Computers%20and%20Control%20Systems/Testing%20and%20Inspection/Monitors%2C%20Trips%2C%20Drive%20Cycles%20and%20Readiness%20Codes/On%20Board%20Monitoring/Mode%20%2406%20Data/
Hardware qualification is pending; no write, erase or active tests are enabled.

### OBD2 workshop overview and measurement recommendations

Diagnose / OBD2-Diagnoseübersicht opens a completed private inventory in a
separate graphical view, by responding address. Confirmed, pending and
permanent DTCs retain distinct response states; missing replies are not
empty fault lists. Readiness, vehicle info and observed numeric values
are available in the details. Live and freeze values are separate.
Generic DTC contexts reuse the existing curated glossary, knowledge cards
and fault hypotheses. Recommendations are not OEM commands or component
verdicts. The optional automatic selection in the connection dialog
requires the fault-status option and selects at most eight advertised
numeric PIDs, ranked by relevant code and responder counts, then baseline
context. Selection is deterministic and replayed from raw responses.
The printable local HTML report excludes VIN and raw payloads; a SHA-256
fingerprint links it to the original capture. The before/after view
requires distinct completed captures, matching protocol, explicit same
vehicle and comparable operating-condition confirmation; conflicting
reported VINs are rejected. Only jointly observed fault categories and
matching live channels are compared; no repair is automatically verified.
Six further synthetic QualityLab scenarios exercise automatic selection.
No real vehicle tests or manufacturer-specific commands are added here.

### Manufacturer workbench (offline)

Werkstatt / Herstellerdiagnose – Quellenübersicht groups existing private
historical reports, pinned CanZE/OBDb references, local DDT indexes and
JoRDKS archives in one navigable view. Vehicle system categories are
navigation hints, never identity or compatibility mappings. Historical
manufacturer/version/model/vehicle group and raw DTC descriptions remain
separate; conflicting descriptions remain visible. Missing vehicle keys
are not merged. DDT identity review uses an existing completed KWP identity
recording and four exact AutoIdent fields, explicitly scoped by project,
function and logical address; even exact candidates are not live approval.
JoRDKS receiver-ring appearances are separate from standalone decoded
samples, since snapshots may repeat telegrams. No wheel assignment, sensor
programming or live OEM commands are added. Data stays in local sources;
only code and synthetic test fixtures are published.

### Manufacturer replay, EV workshop and RDKS history

Fahrzeugsysteme / OEM-Aufzeichnung auswerten accepts a bounded
`jodiag.oem_recording.v1` JSON with explicit kind, scope and paired
transactions. Each transaction has protocol (uds/kwp), transport
(can_normal/can_extended/kwp_short), request (space-separated hex) and
response_id. CAN records have frames (id,data); extended addressing also
requires address_byte. KWP records have frame including header/checksum.
The replay supports UDS 22, 19/01, 19/02 and 19/0A and KWP 21.
For ordinary 11-bit CAN an explicitly selected pinned OBDb source and an
exact unique request_id/response_id/selector pair permit candidate signal
decoding. Variant compatibility and source filters are not verified.
No bus access, writes, clearing, or active routines are implemented.
The manufacturer view lists normalized-field coverage and ambiguous pairs
and provides a DDT project-specific offline variant review plan.
EV-Batterie und Ladeverlauf analyzes normalized EV records, complete cell
sets, repeated extrema, temperature observations and approximate energy
from known-sign power samples. Intervals exceeding 30 s are excluded by
default. This is not a capacity, SOH or HV safety assessment.
RDKS-Sensorhistorie groups standalone samples and receiver ring appearances
separately by sensor ID, retains source hashes and snapshot times, and can
save operator-confirmed wheel positions for a named wheel set. No automatic
wheel or vehicle assignment, no programming. Seven new simulated
QualityLab cases exercise these offline paths.
Protocol references: https://uds.readthedocs.io/en/stable/pages/knowledge_base/service.html
and https://docs.kernel.org/6.15/networking/iso15765-2.html .

### Integrated workshop flow

Start / Integrierter Diagnoseablauf combines a selected local vehicle,
existing workshop case, optional completed OBD inventory, OEM transaction
recordings, JoMeasure interchange files and optional DDT project indexes.
Local FIN matches suggest backend and pinned reference candidates only;
conflicting local FIN links block identification. Historical iCarsoft
groups are included only through existing matching local identities;
previous repairs remain scoped by vehicle, ECU and code, and their
originals are not automatically reverified. A prioritized review queue
retains missing responses, simulation provenance and missing evidence.
The operator can save selected recordings and measurements as hash-linked
evidence in a new case revision, without overwriting the original.
JoMeasure support uses the proposed jodiag.measure.v1 exchange format;
no physical instrument or native export integration is claimed.
Six synthetic end-to-end scenarios test the offline workflow.
No automatic OEM scans, repair verdicts or vehicle requests are added.

### Virtual workshop and local regression gate

QualityLab / Virtuelle Werkstatt runs ten deterministic synthetic scenarios
with two independent OBD responders, virtual JoMeasure readings, case links
and synthetic hypothesis discrimination. Includes shared supply evidence,
temperature disagreement, mixture-pattern ambiguity, missing or conflicting
evidence, unexpected addresses and disconnects. All values and thresholds
are invented test fixtures, not a physical digital twin or OEM limits.
No hardware, private vehicle corpus or programming is involved.

Run a one-shot local regression gate with:
```sh
python -m jodiag.local_regression --out private/quality-runs/new-run
```
The output folder must be new. It retains the unittest log, two complete
QualityLab reports and a summary with source/test fingerprint and repeat
comparison. Optionally compare to a prior QualityLab report using
`--baseline path/to/quality-2.json`. A failing test, removed/regressed
baseline scenario, inconsistent repeat results or source change fails the
gate. Repeatability means matching scenario outcomes, not identical
timestamps. On Linux the runner uses xvfb-run when available. It is not
a scheduled service, does not modify source files and performs no upload.

### Configurable cross-domain test matrix

QualityLab / Virtuelle Werkstatt / Kombinationsmatrix executes a full
factorial matrix of 576 deterministic synthetic configurations:
two CAN protocols, two or three responders, supply state, temperature
signal state, communication state (normal/missing/negative), independent
reference state (available/missing/conflicting), speed state and RF
reception state. Each configuration exercises the existing OBD inventory
and workbench decoder, JoMeasure interchange parser, synthetic hypothesis
review and JoRDKS archive-history reader. No actual RF transmissions,
physical instrument or ECU network is simulated at the electrical level.
Each scenario records individual assertions and a stable configuration ID.
Coverage lists missing, failed, duplicate and invalid configurations plus
141 pairwise parameter combinations. This measures the declared synthetic
matrix, not code coverage or real-vehicle compatibility. The local
regression gate requires full matrix coverage as well as previous tests.

### Seeded exploration and virtual repair checks

QualityLab / Virtuelle Werkstatt / Exploration adds 128 reproducible
seeded measurement and protocol stress cases, plus 25 synthetic
before/after comparisons across five fault models. An independent index
oracle checks missing values, exact limits, steps and constant runs.
Malformed, duplicate, foreign and pending replies must not be accepted.
Each seed records its generated configuration and SHA-256; failed
assertions receive a deterministic severity priority. These are software
test priorities, not vehicle safety classifications.

Explore a fresh bounded seed range outside the fixed corpus:
```sh
python -m jodiag.exploration_lab --start 128 --count 128 --out private/exploration-128.json
```
The report contains all configurations and failed checks. Seed novelty is
checked against the permanent corpus and within the current run; separate
runs are not automatically persisted as a global novelty database.
The local regression gate now checks the entire fixed exploration corpus.
`scripts/local-development-check.sh` provides a fixed one-shot entry point
for local development automation, with nonzero failure exit and private
reports. Existing JoTasks production allowlist and service were not changed.
The worker must be separately qualified before adding this job type.

### Persistent development cycle (local)
```sh
python3 -m jodiag.development_store --db private/development.sqlite3 --count 64
python3 -m jodiag.development_store --db private/development.sqlite3 --status
```
The database records synthetic configuration fingerprints, revision-scoped
outcomes and immutable failed observations. Identical reports are
idempotent. Subsequent success does not erase earlier failure evidence.
New seeds prioritize underrepresented combinations of protocol mutation,
communication state and independent reference state. Shared project tags
refer to JoDiag's interface tests, not independent JoMeasure or JoRDKS
hardware or software test suites. The comparison helper checks scenario
regressions between distinct source revisions; full unit tests and manual
promotion remain required. Run one cycle at a time; no daemon is installed.

### Development rollout readiness
```sh
python3 -m jodiag.development_release
```
On a separately configured local host this queries the protected managed JoTasks owner's resource
observation and independent host-receipt reader. It is an informational
preflight, never a grant or an installer. Use the paired backup options
to create an exclusive, verified SQLite backup. See
integrations/managed-owner-plan.md for the dedicated profile contract and
rollout gates. The historical patch is not suitable for the managed owner.
Development cycles reserve a SQLite writer before selecting new seeds;
bounded historical failure replays are kept as additional revision-scoped
observations, never as automatic failure closure.

## Passive drive logger (experimental)

Use `python -m jodiag.drive_logger_gui` or Diagnose → Fahrtlogger (passiv).
Offline demo and stationary adapter qualification first; no live driving
without independently documented electrical listen-only evidence.
See [the logger guide](docs/PASSIVE_DRIVE_LOGGER.md).

## KWP2000 long-duration recording and private reference analysis

The existing experimental KWP recorder, segmented storage, archive
verification/recovery, restricted LAN recording transfer, and offline
scheduling/event/reference analysis now form one repository source release.
Start with an adapter-free rehearsal:

```sh
python -m jodiag.kwp_long_logger rehearse private/hour-rehearsal
python -m jodiag.kwp_long_logger analyze private/hour-rehearsal
```

This is virtual time, not vehicle access. See the [complete guide](docs/KWP_LONG_LOGGER.md)
and [acceptance checklist](docs/DRIVE_ACCEPTANCE.md) for mode boundaries,
private export handling and the independent qualification requirement.
No public-road qualification or vehicle-state modification is implied.
