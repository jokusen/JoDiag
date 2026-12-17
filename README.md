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
