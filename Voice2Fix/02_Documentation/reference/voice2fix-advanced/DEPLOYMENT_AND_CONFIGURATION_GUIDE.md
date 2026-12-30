# Deployment and Configuration Guide

Use the existing [repository setup guide](../../README-Voice2Fix-Complete-Solution.md) and [implementation guide](../implementation-and-operations.md). Do not copy secrets into source control.

For local API and web checks, configure `backend/.env` from `.env.example`, install the backend requirements and frontend dependencies, then run FastAPI and Vite as documented. The image feature requires the existing vision-provider configuration and OpenCV/Numpy dependencies. MongoDB is required for persistent records; Redis, Qdrant, Langfuse, Cloudinary, email and WhatsApp depend on the chosen deployment.

Before production: run tests using a disposable MongoDB-compatible test environment; verify `/health`; protect the admin-only audit-integrity route; review media access controls; configure storage retention; and validate provider availability. These steps were not completed as part of this change.
