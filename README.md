# HenryDiag Diff — offline OBD snapshot comparison

**v0.1.0 — initial release.** A small, dependency-free Python CLI for comparing two
exported OBD diagnostic snapshots before and after a repair. It checks that the
snapshots describe the same locally identified vehicle/ECU, source, measurement
condition and protocol, then computes differences only where values were actually
reported. DTC changes are observations, not fault diagnoses or proof of a successful
repair.

This project is inspired by the before/after comparison in the Henry Tech AutoDiag
0.2 workshop prototype. It deliberately does not include that application's databases,
customer records, hardware drivers, business logic, or integrations. The new
standalone implementation is designed to run offline without an OBD adapter.
The examples are fabricated training data, not a real vehicle test.

## Quick start

Python 3.11+ (validated on Python 3.12.16 for Linux and Windows; other versions not yet verified).
No network service, paid account, third-party Python package, or installation needed.
Run from the extracted project directory.

Linux/macOS:
```sh
python3 -B -m henrydiag_diff examples/before.json examples/after.json
python3 -B -m unittest discover -s tests -v
```

Windows:
```powershell
py -3 -B -m henrydiag_diff examples/before.json examples/after.json
py -3 -B -m unittest discover -s tests -v
```

Use a pair of local JSON exports conforming to the schema below. The CLI writes JSON
to standard output. Redirect output to a **new** file if desired. A refused comparison
returns exit code 2 with no report. A successful comparison returns exit code 0.
The fixture output in `examples/expected.json` is a deterministic demo.

## Snapshot format (schema version 1)

All fields are required; unknown fields are rejected. The complete examples in the
`examples/` folder are the reference format. Current release accepts only a curated
set of measurements and does not automatically ingest arbitrary vehicle scanner
files. You must export/adapt your data explicitly; never insert real VINs, addresses,
names, registration numbers, serial numbers, or customer notes into the snapshot.

- `source`: `simulated` or `recorded`; never mix. This is a label asserted by the caller,
  not proof that data came from hardware.
- `stage`: `before` or `after`.
- `timestamp`: ISO-8601 with timezone (e.g. `2027-01-01T10:00:00Z`).
- `condition`: `engine_off`, `idle`, `warm_idle`, `stationary_ignition_on`.
  Equal labels do not establish equal actual measurement conditions.
- `vehicle_alias`, `ecu_alias`: random local 32-lowercase-hex identifiers; generate
  random aliases offline, e.g. `python3 -c "import secrets; print(secrets.token_hex(16))"`.
  Reuse matching aliases within a comparison only after independently establishing
  that both measurements belong to the same vehicle and ECU. Do not hash a VIN into
  an alias or share the mapping. The tool does not verify physical identity.
- `protocol`: `SAE_J1850_PWM`, `SAE_J1850_VPW`, `ISO_9141_2`, `ISO_14230_4`,
  `ISO_15765_4`, `SAE_J1939`, or `DEMO` for simulated examples only.
- `parameters`: one or more whitelisted keys with `status`, `value`, `unit`.
  Use `ok` with a finite numeric value; otherwise use `unsupported`, `no_response`,
  or `not_recorded` with JSON null. Values share canonical units; no conversion
  is attempted. The numeric bound is input validation, not a safe operating range.
- `dtc`: `{"status":"reported","codes":["P0300"]}` or one of `not_recorded`,
  `no_response`, `unsupported` with an empty list. "Reported" only describes
  the set actually exported by your scanner; it does not mean all ECUs were scanned.

Supported parameter keys and units:

| Key | Unit |
|---|---|
| RPM | rpm |
| SPEED | km/h |
| COOLANT_TEMP, INTAKE_TEMP | degC |
| MAP | kPa |
| MAF | g/s |
| CONTROL_MODULE_VOLTAGE | V |
| THROTTLE_POS, ENGINE_LOAD | % |
| SHORT_FUEL_TRIM_1, LONG_FUEL_TRIM_1, SHORT_FUEL_TRIM_2, LONG_FUEL_TRIM_2 | % |

## Safety and privacy

No serial ports, diagnostic commands, ECU writes, DTC clearing, actuation,
network requests, or automatic decision making. No repair procedure or code
definition is inferred. A disappeared DTC is shown only as **no longer reported**;
if either DTC set is unavailable, differences are null, not empty.
Do not use the report to determine roadworthiness, and obtain a professional
assessment for actual vehicle faults. Use only material you are authorised to process.

Results omit the input aliases, timestamps and protocol label; readings and DTCs
may still be sensitive or identifying in context, so do not treat them as anonymised.
The tool does not store or upload anything; stdout is controlled by the caller.
Max input size 512 KiB, duplicate JSON fields and unknown fields rejected, no eval.
Use ordinary regular JSON files; do not pipe special devices as filenames.

## Status and next steps

- Initial release: strict loader and comparison, 44 passing automated tests on
  Linux and Windows Python 3.12.16, deterministic sample output.
- Not verified: real vehicle scanner export, hardware capture,
  other Python versions, external contributors/adoption.
- Future contributions: documented adapters generating this minimal format,
  additional safe units with tests, bilingual output and CI for supported platforms.
- Please report issues with **synthetic** fixtures only. Do not upload live vehicle
  data, raw logs, secrets or customer data. See SECURITY.md.

Licensed under MIT; see `LICENSE`.
