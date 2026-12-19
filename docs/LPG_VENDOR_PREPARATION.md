# LPG vendor acquisition plan (offline only)

Official references reviewed:
- KME NEVO-SKY: https://nevo-sky.kme.eu/index_en.html
- KME software and manuals: https://kme.eu/kme/de/zum-downloaden/
- BRC product families: https://brc.it/de/produkte/
- BRC Sequent 32 OBD: https://brc.it/en/kit/sequent-32-obd-en/

KME documents a diagnostic/oscilloscope function for NEVO-SKY. BRC
documents multiple distinct Sequent ECU families. Neither fact provides
a verified wire protocol for the actual installed ECU.

For each of CBS/Solaris, BRC, KME and STAG, record the exact controller
model, hardware and firmware revision, original service software/version,
documented adapter type and connector pinout. Acquire a permitted
read-only export with sample times and confirmed units, including
pressure reference and fuel mode. Preserve the original privately and
create a mapping using jodiag.lpg.mapping.v1. Check converted values
against the original application's display before accepting a profile.

No vendor-specific mapping is qualified yet. Do not infer electrical
levels from connector shape or reuse a different model's protocol.
No calibration, firmware update, or live gas ECU commands are included.
