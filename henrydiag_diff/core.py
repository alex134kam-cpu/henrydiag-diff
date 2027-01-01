"""Strict, dependency-free snapshot comparison. No hardware/network/database access."""
from __future__ import annotations

import datetime as dt
import json
import math
import re
from pathlib import Path

MAX_BYTES = 512 * 1024
CONDITIONS = {"engine_off", "idle", "warm_idle", "stationary_ignition_on"}
SOURCES = {"simulated", "recorded"}
STATUSES = {"ok", "unsupported", "no_response", "not_recorded"}
# Whitelist canonical SI/metric representations, never infer or convert units.
UNITS = {"RPM": "rpm", "SPEED": "km/h", "COOLANT_TEMP": "degC",
         "INTAKE_TEMP": "degC", "MAF": "g/s", "MAP": "kPa",
         "CONTROL_MODULE_VOLTAGE": "V", "THROTTLE_POS": "%",
         "ENGINE_LOAD": "%", "SHORT_FUEL_TRIM_1": "%", "LONG_FUEL_TRIM_1": "%",
         "SHORT_FUEL_TRIM_2": "%", "LONG_FUEL_TRIM_2": "%"}
ALIAS = re.compile(r"[a-f0-9]{32}\Z")
DTC = re.compile(r"[PCBU][0-3][0-9A-F]{3}\Z")
PROTOCOLS = {"DEMO", "SAE_J1850_PWM", "SAE_J1850_VPW", "ISO_9141_2", "ISO_14230_4", "ISO_15765_4", "SAE_J1939"}
STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})\Z")
NOTICE = ("Only observed exported values are compared. A missing code, a changed reading, "
          "or matching condition labels do not establish that a vehicle is safe or repaired. "
          "This is not a diagnosis and does not determine a repair.")

class SnapshotError(ValueError):
    """Invalid or non-comparable data; messages contain no user-supplied values."""

def need(test, message):
    if not test:
        raise SnapshotError(message)

def fields(value, expected, message):
    need(type(value) is dict and set(value) == expected, message)

def _unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        need(key not in out, "Duplicate JSON field.")
        out[key] = value
    return out

def _reject_constant(_):
    raise SnapshotError("Non-finite JSON value.")

def read_snapshot(path):
    try:
        # Bounded read avoids reading arbitrarily large exports into memory.
        with Path(path).open("rb") as file:
            data = file.read(MAX_BYTES + 1)
        need(len(data) <= MAX_BYTES, "Snapshot exceeds 512 KiB.")
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_pairs,
                           parse_constant=_reject_constant)
        validate(value)
        return value
    except SnapshotError:
        raise
    except (OSError, UnicodeError, ValueError, RecursionError):
        raise SnapshotError("Cannot read valid UTF-8 snapshot JSON.") from None

def _member(value, allowed):
    return type(value) is str and value in allowed

def validate(value):
    fields(value, {"schema_version", "source", "stage", "timestamp", "condition",
                   "vehicle_alias", "ecu_alias", "protocol", "parameters", "dtc"},
           "Unexpected or missing snapshot field.")
    need(type(value["schema_version"]) is int and value["schema_version"] == 1,
         "Unsupported schema version.")
    need(_member(value["source"], SOURCES), "Invalid source.")
    need(_member(value["stage"], {"before", "after"}), "Invalid stage.")
    need(_member(value["condition"], CONDITIONS), "Unsupported condition label.")
    for key in ("vehicle_alias", "ecu_alias"):
        need(type(value[key]) is str and ALIAS.fullmatch(value[key]) is not None,
             "Use a random local alias; never use VIN or an ECU serial.")
    need(_member(value["protocol"], PROTOCOLS),
         "Invalid protocol label.")
    need(value["protocol"] != "DEMO" or value["source"] == "simulated",
         "DEMO protocol only applies to simulated data.")
    stamp = value["timestamp"]
    need(type(stamp) is str and STAMP.fullmatch(stamp) is not None,
         "Expected an ISO-8601 timestamp with timezone.")
    try:
        at = dt.datetime.fromisoformat(stamp)
        at = at.astimezone(dt.timezone.utc)
    except (ValueError, OverflowError):
        raise SnapshotError("Invalid timestamp.") from None

    params = value["parameters"]
    need(type(params) is dict and bool(params) and set(params) <= set(UNITS),
         "Unknown parameter or empty parameter map.")
    for name, item in params.items():
        fields(item, {"status", "value", "unit"}, "Unexpected or missing measurement field.")
        need(_member(item["status"], STATUSES), "Invalid measurement status.")
        need(item["unit"] == UNITS[name], "Measurement unit must match canonical unit.")
        num = item["value"]
        if item["status"] == "ok":
            need(type(num) in (float, int) and -1e9 <= num <= 1e9 and math.isfinite(num),
                 "Measurement must be finite and bounded.")
        else:
            need(num is None, "Unavailable measurement must have a null value.")

    codes = value["dtc"]
    fields(codes, {"status", "codes"}, "Invalid DTC field.")
    need(_member(codes["status"], {"reported", "not_recorded", "no_response", "unsupported"}),
         "Invalid DTC status.")
    code_list = codes["codes"]
    need(type(code_list) is list and len(code_list) <= 256, "Invalid DTC list.")
    need(all(type(code) is str and DTC.fullmatch(code) is not None for code in code_list),
         "Invalid DTC code format.")
    need(len(code_list) == len(set(code_list)), "Duplicate DTC code.")
    need(codes["status"] == "reported" or not code_list, "Unavailable DTC list must be empty.")
    return at

def compare(before, after):
    """Compare two exports; never report identifiers or claim a repair succeeded."""
    b_at, a_at = validate(before), validate(after)
    need(before["stage"] == "before" and after["stage"] == "after" and b_at < a_at,
         "Snapshots must be in before/after chronological order.")
    for name in ("source", "condition", "vehicle_alias", "ecu_alias", "protocol"):
        need(before[name] == after[name], "Snapshots do not identify the same comparable context.")
    rows = []
    for name in sorted(set(before["parameters"]) | set(after["parameters"])):
        fallback = {"status": "not_recorded", "value": None, "unit": UNITS[name]}
        b = before["parameters"].get(name, fallback)
        a = after["parameters"].get(name, fallback)
        comparable = b["status"] == a["status"] == "ok"
        rows.append({"parameter": name, "unit": UNITS[name],
                     "before_status": b["status"], "before": b["value"],
                     "after_status": a["status"], "after": a["value"],
                     "delta": round(a["value"] - b["value"], 9) if comparable else None})
    b_codes, a_codes = before["dtc"], after["dtc"]
    reported = b_codes["status"] == a_codes["status"] == "reported"
    code_diff = {"before_status": b_codes["status"], "after_status": a_codes["status"],
                 "newly_reported": None, "no_longer_reported": None, "still_reported": None}
    if reported:
        b, a = set(b_codes["codes"]), set(a_codes["codes"])
        code_diff.update(newly_reported=sorted(a-b), no_longer_reported=sorted(b-a),
                         still_reported=sorted(a&b))
    return {"schema_version": 1, "source": before["source"],
            "elapsed_seconds": (a_at-b_at).total_seconds(),
            "condition": before["condition"], "measurements": rows,
            "dtc_changes": code_diff, "notice": NOTICE}
