# JoDiag – passiver Fahrtlogger (V0.1)

Development on a local workstation; mobile recording on a separately configured laptop. No proprietary
databases or private vehicle recordings are committed. The initial candidate
uses the existing serial/ELM transport and the existing candump import format.
It does not send Mode 01, UDS, KWP, ECU identification or scan requests.

## Windows
Open JoDiag and select **Diagnose → Fahrtlogger (passiv)**, or run from the
existing checkout:
    .\.venv\Scripts\python.exe -m jodiag.drive_logger_gui

Demo works without any adapter. Actual serial port selection is explicit.
The previously used vLinker FS USB at 115200 baud is the preferred *candidate*;
Bluetooth COM ports and BLE adapters are not automatically assumed compatible.
The first test is stationary, maximum 30 s, with a freshly powered idle adapter,
no other diagnostic software, and a secured laptop and cable. Select only the
correct port. The software requires all fixed setup commands including
ATCSM1 (silent monitor) and ATCFC0 (no automatic flow control) to be acknowledged.
It uses fixed protocol 6 (11-bit CAN, 500 kbit/s), no autodetection, no fallback.

**AT OK is not electrical evidence.** ELM-compatible adapters may implement
commands differently. Before a road test, independently verify this exact
adapter/firmware and complete setup on an isolated bench CAN bus with an
independent analyzer, including absence of ACK/error/diagnostic transmissions,
correct bitrate, stop and disconnect behavior. Document results locally.
Drive mode requires a private JSON qualification file matching the selected
port/baud and exact ATI/STDI/VTVERS replies from the stationary session.
This is operator-attested evidence, not proof by software. Do not mark the
qualification true from a successful software-only or stationary test.
No testing in motion until this has actually been established. Start/stop
while parked; no laptop operation by the driver. If the car reports a warning,
disconnect safely once parked and investigate. Do not use this as a safety system.

Qualification schema (values must be replaced with actual measured evidence;
the example intentionally cannot enable drive):
    {
      "schema": "jodiag.listen_only.operator.v1",
      "port": "COM99",
      "baud": 115200,
      "identity": {"ATI":"actual reply","STDI":"actual reply","VTVERS":"actual reply"},
      "protocol": "6",
      "independent_no_tx_observed": false,
      "evidence": "Actual independent bench report reference, not a software test."
    }

## Files and analysis
Default location private/drive-recordings/fahrt-<UTC timestamp>/.
session.json declares provenance. events.jsonl records adapter setup and
abnormal messages; can-0001.log etc. contain timestamped classic CAN frames
in existing candump format, each at most 50,000 frames. result.json records
the termination and confirmed adapter prompt, not a completeness guarantee.
Interrupted recordings are retained; result may be absent. The offline analyzer
streams files, reports frame counts, CAN IDs, and segment SHA256 hashes.
A segment may be loaded by the existing candump viewer or signal-profile
decoder; CAN IDs are not necessarily ECU IDs. Timestamps are host receive
times, not hardware timestamps; USB/Bluetooth buffering can skew them.
Adapter buffer overflow/unknown format/premature prompt ends the session
without blind reconnection. Missing frames are possible even without errors.
There is no assertion of complete vehicle traffic or verified Renault signals.
For later hardware, use a dedicated hardware-silent CAN interface with
hardware timestamps where available. Active ECU measurement reads remain
separate stationary workflows. All files remain private until deliberately
transferred to an authorized local analysis host; no automatic upload by this logger.

References:
- ELM327L datasheet, CSM and MA commands:
  https://www.elmelectronics.com/wp-content/uploads/2017/04/ELM327L_DSB.pdf
- vLinker FS USB product information (not proof of silent monitoring):
  https://www.vgatemall.com/products-detail/i-19/
