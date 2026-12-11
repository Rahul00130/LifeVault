# LifeVault engineering instructions

Follow this file in every phase. LifeVault is a personal life management system for documents, bills, invoices, warranties, policies, certificates, assets, services, payments, subscriptions, and deadlines. The tagline is ?Secure Your Documents. Simplify Your Life.?

## Architecture and stack

- Keep a modular monolith. Frontend routes/pages compose layouts and reusable components. Features own domain UI, schemas validate inputs, services own network I/O, and shared theme and environment configuration are centralized. Keep public assets under frontend/public and tests under frontend/tests.
- Backend app/api/v1 owns HTTP contracts, core owns configuration and infrastructure, schemas own request and response validation, dependencies and middleware enforce cross-cutting controls, services own use cases, repositories own persistence and models represent domain records. Keep Alembic migrations, native scheduler and worker entry points, and tests in their designated directories. Only introduce modules with working entry points when their phase calls for them.
- Use React, strict TypeScript, Vite, Tailwind CSS, shadcn/ui, Framer Motion, Lucide React, React Router, TanStack Query, Zustand, React Hook Form, Zod and Recharts. Use Query for remote state and Zustand for cross-component client state.
- Use validated Python 3.12 or 3.14, FastAPI, Uvicorn, SQLAlchemy 2.x, Alembic, Pydantic, Pydantic Settings, Cryptography, Argon2-cffi, PyJWT, PyOTP and Pytest. Use native PostgreSQL, private local object storage and APScheduler with PostgreSQL-backed scheduling and job tracking. Keep optional Docker, Redis, Celery and S3/MinIO integrations outside native requirements. Introduce PaddleOCR or Tesseract, OpenCV, Pillow, PyMuPDF and Pandas in the document processing phase as needed. Choose compatible stable releases after inspecting the environment. Explain core stack changes before adopting them.
- Keep container assets and support scripts in infrastructure, PowerShell developer entry points in scripts, CI in .github/workflows and project plans and status in docs. Preserve local Git history and keep remote pushes explicitly authorized.

## Design system

- Use Blush Pink #FFF0F6, Soft Pink #FBCFE8, Rose Pink #EC4899, Deep Rose #BE185D, Royal Plum #581C87 and Dark Plum #180C24. Centralize design tokens for color, spacing and consistent component behavior.
- Build a premium futuristic SaaS UI with animated pink, rose and lavender gradients, subtle ambient glow, glass cards, soft shadows, polished borders, modern typography, gradient buttons, hover feedback and smooth transitions.
- Support responsive layouts, a collapsible sidebar and mobile navigation when product routes exist. Use Lucide iconography, light pink and dark plum themes, animated charts when real data exists, loading skeletons, empty, error and success states, accessible dialogs, and toast feedback.
- Support keyboard operation, visible focus, accessible color contrast and reduced motion. Keep animation restrained and avoid generic Bootstrap styling.

## Security baseline and planned controls

- Use server-side document encryption to allow authorized OCR. Describe the trust model accurately. Use library AES-256-GCM with per-document data keys, unique nonces per key, authenticated metadata where appropriate, envelope encryption with separate master key management, versioned keys and rotation. Use established libraries and algorithms.
- Use Argon2id, secure sessions, short-lived access tokens, refresh rotation and revocation, Secure HttpOnly cookies where appropriate and CSRF defenses on cookie-authenticated writes. Implement verification, recovery and two-factor authentication. Enforce RBAC and resource ownership on every lookup, sharing and download path. Prevent IDOR, SQL injection and XSS.
- Maintain restricted CORS and secure headers, rate limits and brute-force defenses. Validate file type and size, scan for malware before OCR or previews, sandbox PDF/image processing with resource limits, safely handle and dispose of temporary files, and authorize each download.
- Record redacted audit events, monitor security activity, encrypt backups and test recovery. Keep plaintext documents out of permanent storage and credentials, passwords, keys, request contents and private documents out of logs and Git. Never store plaintext passwords or hardcode production credentials. External AI or OCR requires explicit consent before receiving personal documents. Use synthetic fixtures only.
- Separate development and production configurations. Use narrowly scoped credentials and managed secrets in production. Keep .env, local databases, uploads, temporary OCR files, backups, encryption keys and sensitive test artifacts ignored.

## Engineering and verification

- No fake functionality, dummy production data, nonfunctional buttons, broken navigation, silent errors, unnecessary duplication, or bypasses that make tests pass. Reuse components, validate inputs on both sides, use real migrations, catch expected failures meaningfully and keep API errors safe.
- Obtain approval before destructive changes or system-wide installation. Inspect workspace, OS, installed interpreters/tools, service availability, relevant environment variable names and port usage. Continue independent work when prerequisites are missing and report actual limitations.
- Test implemented behavior end to end where possible. Verify dependency installation, type checking, lint, production build, backend tests, actual browser-to-API connectivity and endpoint responses. Validate Compose when available and check exclusions and staged/tracked files for secrets.
- Keep design, API, security, database, testing, setup and status docs current. Mark future modules planned until implemented and tested. Report implemented, tested, pending, blocked and known issues separately.
- Phase 01 scope is the welcome screen, health/readiness, infrastructure, developer workflow and documentation. Follow the roadmap for authentication, data models, actual encryption and OCR. Phase 01.5 scope adds Docker-free Windows setup, native PostgreSQL checks, local object storage, and the scheduler foundation. Start future schedulers in dedicated processes with durable idempotency and keep CPU work outside the API loop. Separate master keys from storage, using an OS-backed protected provider locally. Keep real documents out until their security controls are implemented and tested.

## Database phase

Phase 02 owns model definitions, Alembic, reference seeds, least-privilege roles and repository foundations. Business workflows and user-facing APIs follow in later phases. Never apply DDL during startup. Use separate connection secrets, UUID ownership constraints, exact numeric money and UTC dates. Downgrade and destructive database tests require an isolated disposable database. Record field sensitivity, retention, migration checks and acceptance outcomes alongside new models.
