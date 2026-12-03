# CareFlow multilingual assistant extension

## Implemented slice

The integrated web assistant is at `/assistant`, linked from the dashboard. The authenticated API is `/api/v1/assistant`; OpenAPI lists every route. It uses existing organization memberships and never accepts an organization in the request body. Conversation list, restore/export, message, and delete endpoints are scoped to both tenant and initiating user.

The LangGraph intake graph runs deterministic safety screening before consent checks, unsafe request handling, and symptom questions. It records only user-reported text, asks one question per turn, and creates no diagnosis, prescription, definitive triage class, or booking. English, Telugu and Hindi prompts are implemented; the other nine language registry entries use an explicitly labeled English fallback. Automatic script detection is approximate and cannot reliably distinguish shared scripts or transliteration. Clinical and native-speaker review remains required.

State, transcript, intake answers and request IDs are encrypted with Fernet and persisted in the existing `ai_workflows` table. No new table or migration is needed. This is application-level durable state at completed-turn boundaries, not native LangGraph checkpoint/resume at intermediate nodes. Revision compare-and-swap prevents lost writes; request IDs make retried completed turns idempotent. A conflict returns 409; reload the conversation before continuing. Provider calls and raw audio storage are disabled.

Without consent, messages are screened for urgent warning phrases but user message text is not persisted. Emergency metadata is retained encrypted and a metadata-only audit escalation event is committed. The response explicitly says no emergency service has been contacted. This prototype keyword screen is conservative, incomplete and not clinically validated. Routine symptom collection requires a new consented conversation. Delete a conversation to revoke its stored history. Audit records retain event metadata but no transcript.

## Setup

Set `ASSISTANT_TRANSCRIPT_KEY` in the backend environment (or backend `.env`). Generate it locally with:

```powershell
.venv/Scripts/python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep the key in a secret manager in deployment and back it up separately from the database. Missing or invalid keys fail closed with 503. Key rotation/multi-key decryption is not implemented; do not replace the key without migrating existing ciphertext.

Run the integrated backend and Next.js frontend using the main installation guide. Alternatively run the assistant-only API against the same database and identity configuration:

```powershell
uvicorn app.assistant_main:app --host 127.0.0.1 --port 8001
```

Point the web frontend's `NEXT_PUBLIC_API_URL` at the service's `/api/v1` endpoint when using that service. The assistant-only API exposes assistant and identity routes; hospital ERP operations remain in the main service.

## Retention

Retention can be chosen from 1 to 30 days at conversation creation (web default: 7 days). Expired conversations are immediately inaccessible. Schedule the following command daily in the backend container or task scheduler to physically delete them:

```powershell
python -m app.services.assistant_retention
```

This command is supplied but not automatically scheduled. Database backups require their own approved retention policy. Transcript exports intentionally download plaintext JSON to the user's device; the application does not cache transcripts in localStorage.

## Verification

Run `python -m pytest -q -p no:cacheprovider` from backend, and `npm run typecheck -- --incremental false` from frontend. Assistant tests cover encryption at rest, ownership/tenant boundaries, restart-independent state restore, consent, emergency priority, unsafe request refusal, language switching, idempotency, revision conflicts, retention deletion, and complete intake.

## Remaining extension work

- Actual model execution and provider failover; external processing authorization and contractual review.
- Full-duplex streaming speech, VAD, noise reduction, barge-in, transcript accuracy and network recovery.
- Native LangGraph persistent checkpoints and durable tool approvals/resume.
- Approved medical RAG with multilingual hybrid retrieval, embeddings and reviewed source versions.
- Report OCR, private file persistence, validated image quality processing and clinician report review.
- Doctor availability and patient-authorized booking from assistant tools.
- Domain-authorized public widget, short-lived session credentials and admin branding.
- Chromium Manifest V3 extension and secure authentication.
- Flutter assistant and push integration.
- Telephone and WhatsApp integrations with actual event-confirmed actions.
- Provider cost/latency analytics and clinical safety management console.
- Automated real-provider speech evaluations, PostgreSQL concurrency/RLS tests, native-language and clinician acceptance.

No claim of a complete production voice assistant or clinical readiness is made by this slice.

Emergency reference reviewed: NHS, When to call 999, https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-call-999/ (UK reference for warning signs; the application tells users to contact their local emergency service).

## Building alongside an existing dev server

To avoid two Next.js processes sharing generated output, verify the production build from `frontend/` with a dedicated output directory:

```powershell
$env:CAREFLOW_ISOLATED_BUILD = '1'
npm.cmd run build
```

That build writes `.next-verify`; use the same environment variable if serving that build. Normal builds keep the default `.next` directory.
