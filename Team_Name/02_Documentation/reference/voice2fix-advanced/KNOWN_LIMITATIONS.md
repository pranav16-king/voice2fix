# Known Limitations

- The vision path uses a configured vision-language provider and deterministic fallback, not trained municipal damage-detection or segmentation weights.
- No physical civic asset registry or PostGIS ward geometry is available.
- Policy hierarchy and officer availability/delegation are not fully dynamic.
- Exact repeated-image matching is not proof of duplicate grievance or fraud.
- Metadata-based editing hints are not authenticity proof.
- Vision feedback is collected for evaluation; no model training pipeline consumes it.
- Policy comparisons and replay do not cover a deterministic reconstruction of every historical case under every policy version.
- Internal audit verification has no external append-only anchor and cannot prove a tail was not deleted from a fully controlled database.
- Backend test execution is blocked in the current Python environment by missing `mongomock`.
- External database, vision, WhatsApp, email, Qdrant and media provider operations were not verified in a live staging environment.
