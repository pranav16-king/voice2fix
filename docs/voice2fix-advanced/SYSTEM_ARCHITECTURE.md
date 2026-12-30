# System Architecture

```mermaid
flowchart TD
  C[Mobile / Web / WhatsApp / Voice] --> I[Authenticated intake and saved draft]
  I --> S[Input safety and validation]
  S --> V[Vision-language triage on filtered image]
  S --> P[Text, voice transcript and category policy]
  V --> R[Provisional findings, quality and reuse signals]
  P --> D[Department and jurisdiction route]
  R --> H[Officer review and correction]
  D --> O[Ticket and accountable queue/owner]
  O --> W[Work orders and dependencies]
  W --> E[Evidence and before/after verification]
  E --> C2[Citizen confirm or dispute]
  C2 --> A[Audit, recurrence, impact and bottleneck analytics]
  O --> X[Configured SLA escalation]
  H --> A
```

MongoDB is the system-of-record document store. Redis, Qdrant, Langfuse, Cloudinary, email and WhatsApp integrations are optional/configuration-dependent. The computer-vision path uses existing VLM providers with OpenCV preprocessing and quality/privacy checks; it does not currently include trained detector weights or segmentation models.
