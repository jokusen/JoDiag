"""Capability registry: implementation state is separate from hardware claims."""

PROFILES=(
    {"id":"elm_probe","name":"ELM / Vgate adapter probe","transport":"serial, explicit port","state":"physical_adapter_probe_verified",
     "readiness":"Adapter-only information commands verified on vLinker FS r2, USB, 115200 baud; vehicle connection unverified."},
    {"id":"elm_kwp","name":"ELM-compatible / KWP2000","transport":"serial, OBD","state":"physical_generic_kwp_fast_verified",
     "readiness":"Generic OBD ISO14230-4 FastInit verified on one Clio with vLinker FS; 5-baud, new PIDs and OEM requests not physically qualified."},
    {"id":"elm_can","name":"ELM-compatible / classic CAN","transport":"serial, OBD","state":"simulated_live_cli",
     "readiness":"Offline ISO-TP plus separate experimental 11-bit 500 kbit/s Mode 01/03 CLI and GUI; real hardware unverified."},
    {"id":"elm_tcp","name":"ELM-compatible / Wi-Fi TCP","transport":"explicit local IPv4 and port","state":"simulated_live_cli",
     "readiness":"Bounded TCP adapter probe and CAN CLI/GUI; actual adapter not qualified."},
    {"id":"elm_ble","name":"ELM-compatible / BLE","transport":"GATT, adapter-specific","state":"simulated_adapter_probe",
     "readiness":"Adapter-only BLE CLI/GUI with explicit TX/RX UUIDs; no vehicle requests or verified hardware."},
    {"id":"renault_std_a_ident","name":"Renault STD_A identity read","transport":"serial, selected local FastInit definition","state":"simulated_live_cli",
     "readiness":"One bounded 2180 read after FastInit; no extended session or retry. Actual hardware unverified."},
    {"id":"renault_ddt","name":"Renault DDT project inventory","transport":"local XML or ZIP","state":"offline_inventory",
     "readiness":"Project definition candidates only; not a live ECU scan."},
    {"id":"lpg_cbs","name":"CBS / Solaris","transport":"vendor-specific, unverified","state":"normalized_import",
     "readiness":"Identify ECU revision and documented service interface first."},
    {"id":"lpg_brc","name":"BRC","transport":"vendor-specific, unverified","state":"normalized_import",
     "readiness":"Identify exact ECU and matching interface/software first."},
    {"id":"lpg_kme","name":"KME","transport":"vendor-specific, unverified","state":"normalized_import",
     "readiness":"Protocol research and authorized recorded data required."},
    {"id":"lpg_stag","name":"AC STAG","transport":"vendor-specific, unverified","state":"normalized_import",
     "readiness":"Protocol research and authorized recorded data required."},
    {"id":"rdks","name":"JoRDKS","transport":"decoded JSON","state":"offline_import",
     "readiness":"Decoded records and collector JSONL archives supported; wheel assignment not automated."},
    {"id":"ev","name":"Zoe / EV decoded data","transport":"normalized local JSON","state":"offline_import",
     "readiness":"Explicit source, variant and units; no verified OEM ECU commands."},
    {"id":"jomeasure","name":"JoMeasure","transport":"proposed local JSON contract","state":"offline_import",
     "readiness":"Simulation and recorded data distinguished; no native exporter or hardware release."},
)
def profiles():
    return [{**p,"live_connection":False,"write_supported":False} for p in PROFILES]
