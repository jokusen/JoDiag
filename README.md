# JoDiag

Open-source offline vehicle diagnostic utilities, starting with Renault DDT index comparison and a presentation-only translation library. No vehicle communication or write operations in this release.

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

DDT4all and PyRen remain independent projects with their own licenses. Manufacturer databases are not included. This code is MIT licensed.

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
