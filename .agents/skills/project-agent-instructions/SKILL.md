---
name: project-agent-instructions
description: Mandatory production-only engineering standards for all Voice2Fix agents. Strictly zero hardcoded business data, zero fake/demo records, zero placeholder transcripts or fake statistics, zero fake GPS coordinates, and real DB/API/LLM/STT execution with honest error and empty states.
---

# PROJECT AGENT INSTRUCTIONS

## 1. Core Rule
This project must use real, production-oriented implementation only.

Never add:
- Hardcoded business data
- Fake users
- Demo accounts
- Mock API responses
- Dummy database records
- Sample production records
- Placeholder statistics
- Fake GPS coordinates
- Fake locations
- Fake prices
- Fake measurements
- Fake authentication results
- Hardcoded tokens, API keys, passwords, secrets, or credentials
- Static lists that should come from the backend/database
- Artificial success/failure responses

If required data does not exist yet, implement the proper data flow and clearly identify the missing dependency instead of inventing data.

---

## 2. No Hardcoded Data
Never do this:
```dart
final users = [
  {"name": "John", "id": 1},
  {"name": "Demo User", "id": 2},
];
```
or:
```python
return {
    "status": "success",
    "users": 10
}
```
or:
```dart
final latitude = 19.8762;
final longitude = 75.3433;
```

Instead:
`UI -> API -> Service -> Backend -> Database -> Real Response -> UI`

Every dynamic value must have a legitimate source.

---

## 3. Data Source Rules
Before implementing any feature, determine where its data should come from.

**Priority:**
1. Existing backend API
2. Existing database
3. Existing authenticated user/session
4. Device APIs/sensors
5. External APIs configured through environment variables
6. User input
7. Computed data derived from real data

Do not create a fake source simply because the real source is not yet available.
If the required backend/API/database functionality does not exist:
- Identify the missing API/schema/service.
- Implement the required architecture if appropriate.
- Do not return fake data.
- Do not silently substitute demo data.

---

## 4. Environment Variables
All environment-specific values must come from configuration.

Never hardcode:
- API keys
- JWT secrets
- Database URLs
- Cloudinary credentials
- Firebase credentials
- Third-party API keys
- OAuth secrets
- Passwords
- Encryption keys
- Service URLs when environment-dependent

Use appropriate configuration mechanisms such as `.env`, `.env.example`, environment configuration, secret manager, or CI/CD secrets. `.env.example` may contain variable names and safe placeholders, never real credentials. Never commit actual secrets.

---

## 5. Backend Rules
For FastAPI/backend development:
- Use real database models and real database queries.
- Use proper validation with Pydantic, authentication, authorization, and HTTP status codes.
- Handle database errors correctly; do not silently swallow exceptions or return fake successful responses.
- Do not bypass database persistence or expose secrets/internal errors to clients.
- If an endpoint requires unavailable data or service dependencies, return an appropriate HTTP error or empty state per the API contract.

---

## 6. Database Rules
The database is the source of truth for persistent application data. Do not maintain duplicate fake data inside Dart, React, Python, JSON, constants, services, controllers, providers, or widgets. Use proper models, schemas, foreign keys, constraints, indexes, migrations, transactions, and relationships.

---

## 7. Frontend Rules
Frontend code must consume real application state (`Provider / State -> Repository -> API -> Backend -> Database`).
The UI must support proper states: Loading, Success, Empty, Error, Unauthorized, Offline, Retry. An empty state is preferable to fake content.

---

## 8. API Integration
Reuse existing APIs/services, follow existing API conventions, verify request/response schemas, handle auth and errors properly, avoid duplicate endpoints, and never return static fake JSON.

---

## 9. Authentication
Never hardcode user ID, email, password, JWT, access/refresh token, role, or permissions. Validate auth and RBAC on the backend.

---

## 10. Location / GPS
Never hardcode geographic coordinates. Use device GPS, user-selected location, backend-provided location, or configured geolocation services. If location permission is denied, show a proper permission/error state without substituting a random location.

---

## 11. External Services
Use configured integrations for maps, cloud storage, AI/STT APIs, email, notifications, and analytics. Never simulate successful external operations unless confirmed.

---

## 12. AI / ML Features
AI-generated output must be based on actual user input, real application context, and real data. If speech-to-text or a model cannot process input or is unavailable, represent the missing/failed state explicitly and never fabricate transcripts, observations, or model results.

---

## 13. Error Handling
Log the real error, handle it appropriately, return a meaningful HTTP/domain error, and display an actionable error/retry state on the frontend. Never catch exceptions only to return synthetic success.

---

## 14. Loading / Empty States
Use Loading skeletons, Empty states (`"No records available yet."`), Error + Retry states, Unauthorized states, and Offline states instead of fabricated sample data.

---

## 15. Existing Code First
Inspect architecture, routes, state management, API contracts, models, and config before editing. Reuse existing components and services.

---

## 16. Do Not Guess
If unknown, inspect code, config, DB/API, and project files instead of guessing or fabricating values.

---

## 17. Production Quality
Ensure security, performance, scalability, validation, accessibility, maintainability, logging, testing, DB integrity, API consistency, auth/RBAC, and offline handling.

---

## 18. No Temporary Implementations
Do not leave `TODO: replace with real API`, fake data, mock responses, temporary users, coordinates, or tokens connected to production flows.

---

## 19. Testing
Controlled fixtures/mocks belong strictly inside `test/` / `tests/` infrastructure and must never leak into production flows or `.env`.

---

## 20. UI/UX
UI must represent actual state across Loading, Empty, Error, Success, Offline, Permission Denied, and Authentication Required.

---

## 21. Code Changes
Understand -> Inspect -> Design -> Implement -> Integrate -> Validate -> Test. Avoid unrelated changes or duplicate modules.

---

## 22. Dependency Rules
Check existing project dependencies first before adding anything new.

---

## 23. Security Rules
Never expose or log API keys, passwords, JWT secrets, DB credentials, or private tokens. Validate all inputs and use ORM parameterized queries.

---

## 24. Final Verification
Verify Data (zero fake/hardcoded data), Backend (real DB & validation), Frontend (real API & states), Security (no leaked secrets), and Architecture (no duplication/broken deps).

---

## 25. Absolute Rule
**NEVER fabricate data to make the application look functional.**
If real data or a dependency is unavailable, show the real empty/loading/error state or implement the real service rather than inventing data.
