"""Capability registry: implementation state is separate from hardware claims."""

PROFILES=(
    {"id":"elm_probe","name":"ELM / Vgate adapter probe","transport":"serial, explicit port","state":"simulated_adapter_probe",
     "readiness":"Adapter-only information commands; tests use simulated serial transport, real device test pending."},
    {"id":"elm_kwp","name":"ELM-compatible / KWP2000","transport":"serial, OBD","state":"offline_decoder",
     "readiness":"Recorded short KWP frames supported; live KWP not implemented in JoDiag."},
    {"id":"elm_can","name":"ELM-compatible / classic CAN","transport":"serial, OBD","state":"simulated_live_cli",
     "readiness":"Offline ISO-TP plus separate experimental 11-bit 500 kbit/s Mode 01 CLI; real hardware unverified."},
    {"id":"lpg_cbs","name":"CBS / Solaris","transport":"vendor-specific, unverified","state":"normalized_import",
     "readiness":"Identify ECU revision and documented service interface first."},
    {"id":"lpg_brc","name":"BRC","transport":"vendor-specific, unverified","state":"normalized_import",
     "readiness":"Identify exact ECU and matching interface/software first."},
    {"id":"lpg_kme","name":"KME","transport":"vendor-specific, unverified","state":"normalized_import",
     "readiness":"Protocol research and authorized recorded data required."},
    {"id":"lpg_stag","name":"AC STAG","transport":"vendor-specific, unverified","state":"normalized_import",
     "readiness":"Protocol research and authorized recorded data required."},
    {"id":"rdks","name":"JoRDKS","transport":"decoded JSON","state":"offline_import",
     "readiness":"Existing decoded records supported; wheel assignment not automated."},
    {"id":"jomeasure","name":"JoMeasure","transport":"not yet specified","state":"planned",
     "readiness":"No electrical connection or hardware release."},
)
def profiles():
    return [{**p,"live_connection":False,"write_supported":False} for p in PROFILES]
