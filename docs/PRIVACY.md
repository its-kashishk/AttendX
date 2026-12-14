# Privacy & Data Retention

- Biometric templates (embeddings) are sensitive. Stored as binary blobs, never exposed via public API, never logged.
- Raw webcam frames are processed in memory and are not stored by default. Original enrollment images are not retained; only the derived template is stored.
- Full video is not stored; CCTV processing uses sampled frames or a short-lived upload that is deleted right after processing (also on failure).
- Institutional authorization, notice, consent and legal review are required before using real student data.
- Manual attendance is always available as an alternative.
- Secrets live in `.env`, never in source.

## Face templates

- One template record holds an embedding plus its `model_version` and `embedding_dim`. Only templates matching the current model are used for matching.
- Enrollment requires at least three accepted images. Each image is validated independently and rejected crops never produce a template.
- Templates are never returned by the API. Deletion: `DELETE /api/students/{id}/face-templates` (admin, reason required, audited). Attendance records are kept.
- Upgrading the embedding model invalidates old templates; they are ignored and the student must be re-enrolled. `/api/recognition/status` reports how many templates are incompatible.

## Unknown-face events

The unknown-face review log is deliberately non-biometric:

| Stored | Never stored |
|---|---|
| status (`unknown` / `ambiguous`) | image, frame, crop or snapshot |
| best cosine score and threshold | embedding or template |
| quality / liveness labels | candidate student identity |
| detector / model version | free-text description of the person |
| sanitized camera source | credentials or URLs containing secrets |
| timestamp, optional session id | — |

Rules:

- Events are only written when recognition is tied to a faculty-owned session, or by explicit admin/faculty action.
- Duplicate detections within `UNKNOWN_FACE_COOLDOWN_SECONDS` (default 30) are coalesced.
- Events older than `UNKNOWN_FACE_RETENTION_DAYS` (default 30) are purged by `python -m app.cli purge-unknown-faces` or `DELETE /api/unknown-faces/purge` (admin).
- Staff can list, view aggregate stats and acknowledge events; students cannot access them.
- Events are a prompt for **human review only** and never create attendance.

## Retention (institutional policy required)

| Data | Proposed retention | Deletion trigger / method |
|---|---|---|
| Face templates | while enrolled | consent withdrawn, student leaves, model replaced → admin delete endpoint |
| Unknown-face events | 30 days (configurable) | CLI purge / admin endpoint |
| Uploaded videos | minutes (processing only) | automatic, already implemented |
| Attendance records | per academic policy (e.g. academic year + audit period) | admin export, then database maintenance |
| Audit log | longer than attendance; restricted access | archive/export; never edited |
| Backups | short rotation (e.g. 30 days) | delete old files in `backend\backups` |

Automated scheduling of retention jobs is left to institutional policy and operations.
