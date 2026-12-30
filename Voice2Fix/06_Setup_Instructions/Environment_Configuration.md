# Environment configuration

Real values go in `01_Source_Code/Backend/.env`, which Git ignores. Never commit it or paste its contents into documents.
The full list of backend settings is in [`.env.example`](../01_Source_Code/Backend/.env.example).

| Purpose | Variables |
|---|---|
| App and security | `APP_ENV`, `JWT_SECRET`, `WEBHOOK_SIGNING_DEFAULT_SECRET`, `INTAKE_ENCRYPTION_KEY`, `PUBLIC_BASE_URL` |
| Database and search | `MONGODB_URI`, `VECTOR_DB`, `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION` |
| AI providers | `LLM_PROVIDER`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY` |
| Images and email | `CLOUDINARY_URL`, `BREVO_API_KEY`, `BREVO_SENDER_EMAIL` |
| Tracing | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` |

## Web app
`VITE_API_BASE_URL` sets the API address used by the app. `VITE_PROXY_TARGET` changes where the dev server forwards requests (default: port 8000).

## Mobile app
Pass the backend address at build time: `flutter run --dart-define=API_BASE_URL=http://<computer-ip>:8000`. A local `.env` stays in `01_Source_Code/Frontend/mobile/` and is ignored by Git.
