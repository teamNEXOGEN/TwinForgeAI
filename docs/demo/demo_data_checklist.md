# Demo Data Readiness Checklist

- [x] `config/asset_profile.yaml` configured for `centrifugal_pump_01` (`9` components, `11` signals)
- [x] `models/` baseline fitted on healthy seeds `[1, 2, 3]` and validated on `seed = 101`
- [x] `mock/` standalone server (`mock/mock_server.js`) and JSON fixtures ready for frontend-only fallback
- [x] All `18` scenario YAML presets present in `config/scenarios/`
- [ ] Pre-generated CSV replay files exported under `data/replay/` (run `scripts/generate_pump_data.py` when ready)
- [ ] Pre-generated truth CSV files isolated under `data/truth/` (never read by pipeline)
- [ ] Verify `POST /api/reset` clears state cleanly before each demo pass
