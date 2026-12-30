"""Tests validating all YAML configuration files under config/."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.profile import load_profile
from twinforge.utils import configure_logging
from twinforge.whatif import validate_levers


class TestConfigFiles(unittest.TestCase):
    def test_all_config_yamls_parse_and_validate(self) -> None:
        cfg_dir = ROOT / "config"
        yamls = sorted(cfg_dir.rglob("*.yaml"))
        self.assertEqual(len(yamls), 30)
        for yf in yamls:
            data = yaml.safe_load(yf.read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict, f"Invalid YAML mapping in {yf}")
            if yf.parent.name == "scenarios":
                if yf.name.startswith("whatif_"):
                    validate_levers(hours=data["hours"], **data["levers"])
                else:
                    self.assertIn("fault_type", data, f"Missing fault_type in {yf}")
                    self.assertIn("expected_component", data, f"Missing expected_component in {yf}")
                    self.assertIn("expected_lead_time_h", data, f"Missing expected_lead_time_h in {yf}")

        prof = load_profile(cfg_dir / "asset_profile.yaml")
        self.assertEqual(prof["asset_id"], "centrifugal_pump_01")
        logger = configure_logging(yaml_config=cfg_dir / "logging.yaml")
        self.assertEqual(logger.name, "twinforge")


if __name__ == "__main__":
    unittest.main()
