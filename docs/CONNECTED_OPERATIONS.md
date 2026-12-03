# Connected appointments, pharmacy stock and operational agents

## Reference extraction

Reviewed the public interactive demo at https://bharat-healthconnect.vercel.app/ on 3 December 2026. Direct browser inspection covered the landing page, doctor directory, appointment form and pharmacy inventory. The site labels its data simulated; its certification and interoperability badges are reference-site claims, not verified capabilities or claims about CareFlow.

| Observed reference feature | CareFlow implementation in this change |
| --- | --- |
| Doctor/specialty search and consultation fee filter | `/appointments`: tenant doctor search and maximum fee |
| Clinic date, available slots, consultation type, reason and explicit confirmation | Live slots derived from configured schedules; 20-minute slots; future dates; IST display and UTC persistence; booking rechecks under doctor write lock |
| Appointment register | Book, reschedule and cancel; queue cancellation and linked notices; patient views limited to own records |
| Pharmacy formulary search by brand, generic, SKU, barcode or batch | `/pharmacy`: searchable inventory and keyboard-scanner barcode input |
| Available stock, thresholds, suggested reorder | Non-expired batch totals; configurable thresholds; target of three times the threshold (operational policy, not medical advice) |
| Batch expiry and low-stock alerts | In-app notices with links to medicine/pharmacy; scan deduplication, acknowledgement and automatic resolution on recovery |
| Stock receipt and physical count adjustment | Transactional receipts, request IDs, optimistic physical counts and audit reasons |
| QR medicine labels and stock ledger | Tenant-scoped batch QR images, print page and append-only transaction view |
| Stock deduction | Existing FEFO dispensing connected to alerts; prescription-required medicines must match an approved prescription's exact medicine name and remaining quantity; no substitution |
| Reorder action | Procurement agent drafts an internal review request; different authorized staff member approves/rejects; no supplier purchase or dispatch is performed |
| Notifications | `/notifications`: audience/owner-filtered, deep-linked in-app notices with 15-second polling |
| AI assistant entry | `/assistant`: consented stock/appointment/notification queries hand off to read-only operational agents and return live results with action links; emergency screening precedes operational routing |
| Multiple healthcare portals | Existing roles retained; new tools and actions check permissions on the server |

Other visible reference features include hospital discovery, specialty/symptom search, diagnostics catalogue and sample tracking, patient records/payments, emergency resources and provider language filters. These were inventoried as reference features; this change does not implement nationwide provider search, validate ABHA/ABDM, deploy video calls, or extend diagnostics/payment integrations. Symptoms are not used for an autonomous clinical classification.

## Multi-agent execution

`ai_engine/graphs/operations_graph.py` defines a typed LangGraph state and five role cards: supervisor, appointment, inventory, notification and procurement. Each specialist invokes a scoped deterministic tool; unrequested or unauthorized specialists explicitly skip work. Current mode is `deterministic_tools`, not an external LLM. There are no model-generated stock calculations or direct model database commands.

`POST /api/v1/operations/agents/run` supports overview, live slot discovery, inventory scans and replenishment drafts. Successful results and per-agent traces are stored in `ai_workflows` and `ai_agent_logs`. Failures roll back the whole transaction. Internal replenishment decisions are persisted separately in `reorder_requests`; a staff reviewer, never the agent, records approval. Native LangGraph intermediate-node checkpoints and external model routing remain separate future work.

## Notification lifecycle

Creating a booking records a generic in-app notice; no clinical reason or patient name is placed in its preview. Dispensing, receipts, physical counts and threshold updates call the shared inventory scan inside their transaction. A manual scan or the stock-agent workflow also refreshes alerts. The same `(organization, pharmacy, medicine, condition)` event key is updated instead of duplicated. Acknowledgement is shared by the authorized operational team. Resolved stock alerts reopen if the condition returns. No SMS, WhatsApp, email or push delivery is claimed.

Inventory can change because time passes even without transactions. Schedule `python -m app.services.operations_scan` daily to refresh date-based expiry alerts for active tenants. The command is provided; scheduling it in a host scheduler remains an operator step. The UI polls notices and stock every 15 seconds.

## Setup and verification

The local backend at `127.0.0.1:8010` creates missing tables in development. For a migrated deployment, run `alembic upgrade head`; revision `0002_connected_operations` creates the two operations tables and PostgreSQL tenant RLS policies. Existing deployments should apply migrations with an appropriate migration role, not the runtime role.

Start the existing Next.js frontend at port 3000. Routes: `/appointments`, `/pharmacy`, `/notifications`, `/agents`, `/assistant`. New links appear in the dashboard and assistant.

Use synthetic staff accounts from the login directory. Pharmacists can receive/count/dispense stock and prepare requests. A hospital administrator or owner can review requests prepared by a different person. Patients can view/book/cancel their own appointments and read permitted medicine availability, but cannot mutate inventory or read staff stock notices.

Automated integration coverage lives in `backend/tests/test_connected_operations.py`: booking overlap, slot release after rescheduling/cancellation, UTC/IST consistency, stock-notice deduplication, receipt replay, physical-count conflicts, alert recovery, QR labels, tenant/patient boundaries, procurement permission gates, persisted graph traces, assistant handoff and emergency precedence. PostgreSQL concurrent runtime verification and independent security/clinical acceptance remain pending.

## Delivery verification result

Full backend suite: 26 passed. Final connected-operation suite: 8 passed after the last two cases were added. TypeScript and changed-file Ruff checks passed. The isolated Next.js production build generated all 11 pages successfully. Browser checks confirmed live stock data, deduplicated scan notifications and medicine deep links, a synthetic appointment booking and cancellation, and the persisted multi-agent run trace. One upstream LangGraph pending-deprecation warning remains.

Additional observed reference details not implemented here: medicine category filters and per-batch supplier columns, camera-based QR scanning, published doctor languages/ratings, and provider accreditation verification. Keyboard-scanner input and generated batch labels are supported.

## Integration with the original CareFlow workspace

The original hospital dashboard and new modules now use `WorkspaceShell`: one permission-aware sidebar, organization selector, unread notification badge, sign-out action and shared light/dark theme. Existing ERP tabs are addressable at `/dashboard?section=erp`, `icu_er`, `pharmacy_lab`, `billing`, `ai` and `platform`. The `pharmacy_lab` section preserves the diagnostic catalogue and links to the canonical full pharmacy module.

The original patient register links directly to `/appointments?patient=<id>`. The clinical approval workspace links to operational agents, the health assistant and replenishment reviews. Existing clinical draft/approval controls remain available.

Legacy `notifications` and new operational notices are merged by the existing `/operations/notices` API without copying records. Ownership/audience filters remain enforced, and acknowledgements update the original record. Queued external-message delivery states are preserved. The assistant reads the same merged unread count.

All original dashboard query caches now include the organization and signed-in user, matching connected modules. Patient profile records and appointment-picker summaries have distinct query keys because their response contracts differ. New stock/appointment mutations invalidate the same scoped namespace; the original dashboard polls its KPIs every 15 seconds. Today's appointment totals use IST clinic-day boundaries and exclude cancellations/no-shows. Inventory KPIs use the same per-pharmacy thresholds and expiry conditions as the stock alert scan.

Integration tests are in `backend/tests/test_project_integration.py`. The backend suite passed all 31 tests, including legacy notification interoperability, ownership boundaries, acknowledgement persistence and aligned dashboard counters. Frontend TypeScript passed. Interactive browser attachment was unavailable during this integration review; live HTTP and production-build checks are recorded in the delivery report.
