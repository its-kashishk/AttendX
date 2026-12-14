# Shared Contracts

Defines the ML → Backend interface. Both sides must conform before integration.

- `ml_backend_contract.json` — JSON Schema for recognition result
- Score is cosine similarity ∈ [-1,1]; threshold default 0.42
- See `docs/CALIBRATION.md` for threshold tuning

Mock responses for parallel dev: `ml_engine/tests/mock_provider.py` generates valid contract objects without a camera.
