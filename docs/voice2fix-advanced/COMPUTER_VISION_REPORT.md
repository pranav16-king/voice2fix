# Computer Vision Report

## Implemented

- Shared triage for uploaded photos through mobile/chat, WhatsApp and post-registration ticket evidence.
- Existing configured vision-language provider prompt now requests multiple visible issues, exact registry category/subcategory, preliminary P1-P4 severity, emergency-risk uncertainty, visible objects, explanation and an inspection summary.
- OpenCV quality facts and exact attachment hash matching.
- Face and plate Haar-cascade blur before evidence is stored; EXIF is stripped from stored media.
- Human officer confirm/correct endpoint, persisted feedback, timeline and audit records.
- Existing before/after field verification remains in place.

## Limits

No YOLO/PyTorch model weights, labeled training set, segmentation model, bounding-box renderer, physical asset registry or PostGIS boundary service is present. Provider classification can fall back to non-semantic Pillow inspection. EXIF software hints do not prove manipulation. Officers retain responsibility for diagnosis, routing and closure.
