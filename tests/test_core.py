import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from henrydiag_diff.core import MAX_BYTES, SnapshotError, compare, read_snapshot

ROOT = Path(__file__).resolve().parents[1]
def fixture():
    return tuple(json.loads((ROOT / "examples" / f"{n}.json").read_text()) for n in ("before", "after"))

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.b, self.a = fixture()

    def reject(self, key, value, side="a"):
        obj = self.a if side == "a" else self.b
        obj[key] = value
        with self.assertRaises(SnapshotError):
            compare(self.b, self.a)

    def test_numeric(self):
        rows = {r["parameter"]:r for r in compare(self.b,self.a)["measurements"]}
        self.assertEqual(rows["RPM"]["delta"], -30)
        self.assertEqual(rows["COOLANT_TEMP"]["delta"], 1)
        self.assertIsNone(rows["MAP"]["delta"])

    def test_dtc_reported(self):
        d = compare(self.b,self.a)["dtc_changes"]
        self.assertEqual(d["no_longer_reported"], ["P0300"])
        self.assertEqual(d["still_reported"], ["P0420"])

    def test_dtc_unknown_never_empty_success(self):
        self.a["dtc"] = {"status":"no_response","codes":[]}
        d = compare(self.b,self.a)["dtc_changes"]
        self.assertIsNone(d["no_longer_reported"])
        self.assertIsNone(d["newly_reported"])

    def test_missing_parameter(self):
        self.a["parameters"].pop("RPM")
        self.assertIsNone(next(r for r in compare(self.b,self.a)["measurements"] if r["parameter"]=="RPM")["delta"])

    def test_new_parameter(self):
        self.a["parameters"]["SPEED"]={"status":"ok","unit":"km/h","value":0}
        self.assertIsNone(next(r for r in compare(self.b,self.a)["measurements"] if r["parameter"]=="SPEED")["delta"])

    def test_identifiers_excluded(self):
        s=json.dumps(compare(self.b,self.a))
        self.assertNotIn(self.b["vehicle_alias"], s)
        self.assertNotIn(self.b["ecu_alias"], s)
        self.assertNotIn(self.b["timestamp"],s)

    def test_source_mismatch(self): self.reject("source", "recorded")
    def test_condition_mismatch(self): self.reject("condition","idle")
    def test_vehicle_mismatch(self): self.reject("vehicle_alias","3"*32)
    def test_ecu_mismatch(self): self.reject("ecu_alias","3"*32)
    def test_protocol_mismatch(self): self.reject("protocol","ISO_15765_4")
    def test_stage_reversed(self): self.reject("stage","before")
    def test_time_reversed(self): self.reject("timestamp","2026-01-01T10:00:00Z")
    def test_time_naive(self): self.reject("timestamp","2027-01-01T10:15:00")
    def test_timezone_same_instant(self): self.reject("timestamp","2027-01-01T13:00:00+03:00")
    def test_timezone_valid(self):
        self.a["timestamp"]="2027-01-01T13:15:00+03:00"
        self.assertEqual(compare(self.b,self.a)["elapsed_seconds"],900)
    def test_date_invalid(self): self.reject("timestamp","2027-02-31T10:15:00Z")
    def test_source_as_list(self): self.reject("source",["simulated"])
    def test_schema_bool(self): self.reject("schema_version",True)
    def test_unknown_field(self): self.reject("vin", "not exported")
    def test_invalid_alias(self): self.reject("vehicle_alias","raw-identifier")
    def test_invalid_protocol(self): self.reject("protocol","SENSITIVE")
    def test_no_parameters(self): self.reject("parameters",{})
    def test_dtc_bad_code(self): self.reject("dtc",{"status":"reported","codes":["bad"]})
    def test_dtc_duplicates(self): self.reject("dtc",{"status":"reported","codes":["P0300","P0300"]})
    def test_dtc_unavailable_with_codes(self): self.reject("dtc",{"status":"unsupported","codes":["P0300"]})
    def test_dtc_nonlist(self): self.reject("dtc",{"status":"reported","codes":"P0300"})
    def test_dtc_huge_list(self): self.reject("dtc",{"status":"reported","codes":["P0300"]*257})

    def test_numeric_bad_types(self):
        for v in (True, "780", None, float("nan"), float("inf"), 10**1000):
            with self.subTest(value=type(v)):
                a=copy.deepcopy(self.a);a["parameters"]["RPM"]["value"]=v
                with self.assertRaises(SnapshotError):
                    compare(self.b,a)
    def test_unit_mismatch(self):
        self.a["parameters"]["RPM"]["unit"]="km/h"
        with self.assertRaises(SnapshotError): compare(self.b,self.a)
    def test_unavailable_not_null(self):
        self.a["parameters"]["RPM"]["status"]="no_response"
        with self.assertRaises(SnapshotError): compare(self.b,self.a)
    def test_unknown_parameter(self):
        self.a["parameters"]["VIN"]={"status":"ok","value":1,"unit":"rpm"}
        with self.assertRaises(SnapshotError): compare(self.b,self.a)
    def test_measurement_extra_field(self):
        self.a["parameters"]["RPM"]["comment"]="not processed"
        with self.assertRaises(SnapshotError): compare(self.b,self.a)
    def test_demo_cannot_claim_recorded(self):
        for rec in (self.b,self.a): rec["source"]="recorded"
        with self.assertRaises(SnapshotError): compare(self.b,self.a)

class InputTests(unittest.TestCase):
    def read_bytes(self,s):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test.json"
            p.write_bytes(s)
            return read_snapshot(p)
    def test_duplicate(self):
        with self.assertRaises(SnapshotError): self.read_bytes(b'{"source":"x","source":"y"}')
    def test_nonfinite_json(self):
        with self.assertRaises(SnapshotError): self.read_bytes(b'{"x":NaN}')
    def test_too_large(self):
        with self.assertRaises(SnapshotError): self.read_bytes(b' '* (MAX_BYTES+1))
    def test_invalid_utf8(self):
        with self.assertRaises(SnapshotError): self.read_bytes(b'\xff')
    def test_deep_recursion(self):
        with self.assertRaises(SnapshotError): self.read_bytes(b'['*5000+b']'*5000)
    def test_huge_integer_json(self):
        with self.assertRaises(SnapshotError): self.read_bytes(b'1'*6000)
    def test_read_valid(self):
        self.assertEqual(read_snapshot(ROOT/"examples"/"before.json")["stage"],"before")

class CLITests(unittest.TestCase):
    def run_cli(self,*args):
        return subprocess.run([sys.executable,"-B","-m","henrydiag_diff",*args],cwd=ROOT,capture_output=True,text=True,timeout=5)
    def test_expected(self):
        r=self.run_cli("examples/before.json","examples/after.json")
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads(r.stdout),json.loads((ROOT/"examples/expected.json").read_text()))
    def test_missing_file(self):
        r=self.run_cli("missing.json","examples/after.json")
        self.assertEqual(r.returncode,2)
        self.assertNotIn("missing.json",r.stderr)
        self.assertEqual(r.stdout,"")
    def test_reverse(self):
        r=self.run_cli("examples/after.json","examples/before.json")
        self.assertEqual(r.returncode,2)
        self.assertEqual(r.stdout,"")

if __name__=="__main__":unittest.main()
