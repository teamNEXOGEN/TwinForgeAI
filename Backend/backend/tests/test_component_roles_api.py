"""API/adapter tests for primary/secondary/healthy component roles & multi-fault primaries."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.state import TwinState
from app.schemas.state_v2 import TwinStateV2
from app.services.twinforge_adapter import TwinForgeAdapter


class TestComponentRolesAPI(unittest.TestCase):
    def test_bearing_wear_one_primary_and_muted_secondaries_in_v1_and_v2(self) -> None:
        ad = TwinForgeAdapter(seed=42)
        ad.inject("bearing_wear", severity=1.0, onset_offset_h=0.0, seed=42)
        v2 = None
        v1 = None
        for _ in range(36):
            v1 = ad.step()
            v2 = ad.current_v2()
        assert v1 is not None and v2 is not None
        TwinState(**v1)
        TwinStateV2(**v2)

        comps = {c["id"]: c for c in v2["components"]}
        prim = [cid for cid, c in comps.items() if c["role"] == "primary"]
        sec = [cid for cid, c in comps.items() if c["role"] == "secondary"]
        self.assertEqual(prim, ["bearing"])
        self.assertTrue({"coupling", "shaft", "impeller"} <= set(sec))
        self.assertEqual(v2["diagnosis"]["primary_components"], ["bearing"])

        prim_alerts = [a for a in v1["alerts"] if a.get("role") == "primary"]
        sec_alerts = [a for a in v1["alerts"] if a.get("role") == "secondary"]
        self.assertEqual(len(prim_alerts), 1)
        self.assertGreaterEqual(len(sec_alerts), 3)
        self.assertTrue(all(a["level"] == "muted" for a in sec_alerts))

    def test_multi_fault_keeps_two_primaries_in_v2_and_v1(self) -> None:
        ad = TwinForgeAdapter(seed=42)
        ad.inject("multi_fault", severity=1.0, onset_offset_h=0.0, seed=42)
        v2 = None
        v1 = None
        for _ in range(44):
            v1 = ad.step()
            v2 = ad.current_v2()
        assert v1 is not None and v2 is not None
        TwinState(**v1)
        TwinStateV2(**v2)

        comps = {c["id"]: c for c in v2["components"]}
        prim = {cid for cid, c in comps.items() if c["role"] == "primary"}
        self.assertEqual(prim, {"bearing", "motor"})
        self.assertEqual(set(v2["diagnosis"]["primary_components"]), {"bearing", "motor"})

        prim_alerts = [a for a in v1["alerts"] if a.get("role") == "primary"]
        self.assertEqual(len(prim_alerts), 2)
        self.assertEqual({a["component"] for a in prim_alerts}, {"bearing", "motor"})


if __name__ == "__main__":
    unittest.main()
