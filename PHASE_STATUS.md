# ANVAYA SAṂHATI — implementation status

## Smart Billing and Invoicing

### Tariff master and source-driven charge capture

- PASS — migration `b7012afe9941` applied to the existing PostgreSQL database. New tariff versions are branch-specific, effective-dated and audited. Demo rates are selectable draft presets in the tariff master. Unconfirmed units cannot be approved. No tariffs were approved or inserted into the live database during verification.
- PASS — completed lab results create idempotent charges using an applicable approved item tariff or the existing positive catalog price. Merely ordering a test no longer creates a new charge. Existing lab charges are retained. Pharmacy remains linked to stock movements. Reported imaging with an existing upload can use an approved modality tariff. Synthetic report-only studies are excluded.
- PASS — new tariff-backed line items retain the applied version and tax snapshot. Finalization locks charge additions and discounts on that invoice and changes the Morya PDF document title. Payments continue to settle an existing invoice.
- PASS — nine focused backend tests passed after adding coverage for tariff authorization, unconfirmed units, charge timing, idempotency, tax calculation and finalization. Earlier full suite returned 77 passed and four known MLOps failures on incomplete feature inputs. Frontend lint completed with warnings and production build passed.
- PASS — live Vite-proxied API returned correctly scoped existing invoices for ANV-000026 and ANV-000027. FastAPI restarted and the startup health checks passed. Browser acceptance of the new tariff UI was unavailable in the current session.
- INCOMPLETE — bed interval capture and partial-day policy, daily inpatient and discharge ledger, doctor/nursing/procedure source integration, refunds and reversals, hosted checkout and verified webhooks, and WhatsApp delivery. Online payment remains manual reconciliation or configured UPI instructions. No approved rates, refunds, provider transactions, or external messages were created.

### Morya document branding

- PASS — shared ReportLab letterhead uses the existing Morya logo asset, which matches the supplied emblem, and the supplied Sinhgad Road location, telephone and email. The repository reference image is byte-identical to the uploaded artwork. Invoice and receipt renders and both pages of a multipage template preview were visually checked.
- PASS — branded invoice statements, provisional estimates and completed-payment receipts. Added authenticated exports for verified lab results, completed radiology reports, completed discharge summaries and insurance claim statements, with download controls in the corresponding patient or operational views. Billing for pharmacy, lab and imaging line items uses the branded invoice statement.
- The supplied image does not show the complete Anudatta Commercial Complex footer address. `MORYA_LETTERHEAD_FOOTER_ADDRESS` holds that distinct address when supplied. Signatures and stamps are not automatically applied.
- INCOMPLETE — standalone refund/credit-note documents and a verified hosted gateway, dynamic payment QR and WhatsApp provider workflow. No payment was sent. No schema migration was required.

- PASS — PostgreSQL-backed searchable billing directory, date-filtered invoice and collection metrics, daily and payment-method charts, patient invoice detail, source references and payment history. Chrome opened itemized invoices for ANV-000026 and ANV-000027 after the API restart.
- PASS — invoice discount endpoint updates invoice and account balance in one transaction with a reason and audit entry. Noncash manual reconciliation requires an external settlement attestation and transaction reference. A repeated reference on the same invoice is rejected.
- PASS — source-linked charge capture checks for repeats under a PostgreSQL transaction lock. New pharmacy charges reference each stock movement and retain quantity. Existing legacy charge links were preserved. Staff reconciliation reports lab, pharmacy and imaging findings without posting adjustments.
- PASS — authenticated invoice statement and completed payment receipt PDF endpoints. The invoice preview was rendered and visually inspected. Frontend lint completed with existing warnings and production build passed. Full PostgreSQL suite returned 77 passed and four known MLOps gateway failures on incomplete feature inputs. The new billing workflow test passed.
- The supplied Google Pay and Kotak screenshots were copied byte-for-byte into the ignored, private `backend/billing_reference_assets/` directory. They are inactive references. Amount-specific UPI intents require `ANVAYA_UPI_MERCHANT_APPROVED=true`, `ANVAYA_UPI_MERCHANT_ID`, and `ANVAYA_UPI_MERCHANT_NAME` on the backend. Opening an intent confers no settlement status.
- BLOCKED — live UPI and hosted checkout require an authorized merchant and gateway. WhatsApp delivery requires an authorized Business provider and a verified consent workflow. No payment or external message was sent during verification.
- INCOMPLETE — full tariff coverage, automated and discharge reconciliation, final invoice issuance, secure share links, insurance settlement and analytics, refunds and credit notes, AI forecasting, and provider integration. No database migration or financial data rewrite was performed.

## Longitudinal Patient Clinical Intelligence

### Doctor Dashboard summary upgrade

- PASS — the existing AI Clinical Summary tab now embeds the PostgreSQL-backed workspace. It adds 6- and 12-hour filters, vital statistics and long-gap breaks, a daily intake/output chart, lab parameter selection, and synthetic report-only labels.
- PASS — `POST /api/v1/clinical-ai/longitudinal-summary/{patient_id}` generated 12 source-linked highlights for ANV-000027 from live PostgreSQL. Local `gemma3:4b` reported 11,131 ms through the endpoint check and 3,863 ms during Chrome verification. Chrome showed the generated summary, source references, synthetic labels and vital charts in the Doctor Dashboard. Ollama selects references while the API renders the source excerpts.
- PASS — three focused tests covered authorization, missing patient, source resolution, invalid model output, model unavailability, fluid persistence and voice approval. Frontend lint completed with warnings. No schema migration or seed was required.
- INCOMPLETE — remaining browser scenarios and exhaustive filter checks, safe Celsius normalization for ambiguous legacy records, structured IV order classification, latest signed-note layout, complete task coverage and source-change caching.

### Seven-day synthetic population

Owner authorization superseded the earlier designation blocker. Batch `longitudinal-demo-28-v1` committed at 2026-12-04 23:19:31 IST for the 28 frozen patient IDs and eight active admissions. The audit manifest retains exact row ownership and per-patient counts. Each patient has seven doctor and seven nursing notes, seven MAR entries, and three CBC results. Twenty outpatient patients each received 14 observations. Among eight inpatients, four received 168 observations each and four received 28 each.

Generated 1,064 vitals, 84 CBC orders/results with 252 component values, 28 prescriptions, 196 MAR entries, 56 intake and 48 output observations, 14 report-only imaging studies, 196 doctor notes, 196 nursing notes, eight procedure events and 806 total timeline events. PostgreSQL checks found 124 seeded vitals in the last 24 hours, zero mismatched or out-of-window inpatient vital rows, and zero broken synthetic MAR/prescription links. Re-execution found the original batch without inserting another. Browser checks confirmed populated records for ANV-000027 and ANV-000003, including multiple vital readings, repeat labs and fluid balances. The API was restarted to load the fluid route.

From `backend`, inspect the per-patient manifest with `conda run -n blindspot python -m seed.longitudinal_demo verify --batch longitudinal-demo-28-v1`. To remove this batch, run `conda run -n blindspot python -m seed.longitudinal_demo rollback --batch longitudinal-demo-28-v1`. Rollback uses the manifest's exact IDs in reverse dependency order in one transaction. It was not executed against the populated database. Scenarios are demonstration assignments and are not individualized to every existing admission diagnosis. Full browser filter and imaging acceptance remains incomplete.

BLOCKED on patient designation. Read-only checks against local `anvaya_db` found 28 patients and eight active admissions. None of the 28 registration timeline entries carries the current seeder's synthetic-registration marker, and none of the patient addresses carries its synthetic-residency marker. The Phase 5 and Phase 6 seed audit entries describe operational demo records and do not identify individual synthetic patients. The workspace banner applies across the application. No seed batch was executed, and no clinical rows were inserted or modified.

| Workspace area | PostgreSQL source through existing API |
| --- | --- |
| Identity, admission, bed, conditions and allergies | Patient detail and care summary |
| Vitals | Patient vitals, with 24-hour, 48-hour, seven-day, admission and custom filters |
| Orders and administrations | Care summary prescriptions and separate MAR |
| Laboratory and repeat measurements | Care summary lab orders and structured results, grouped by test, component and unit |
| Imaging | Patient imaging studies and clinician review |
| Notes and events | Patient notes and timeline |
| Fluid observations | New admission-scoped intake/output API and migration `f117ce924db0` |

- PASS — additive migration applied to the existing database. Fluid observations validate admission ownership and timestamps and create audit and timeline entries. Missing intake or output stays missing.
- PASS — focused PostgreSQL suite passed six tests, including fluid persistence, permission denial and invalid input checks. Full suite reported 75 passed and four MLOps gateway failures from incomplete feature inputs.
- PASS — frontend lint ran with warnings and the production build passed. The workspace is linked from Doctor Dashboard and Patient 360.
- INCOMPLETE — dedicated seven-day synthetic seed and rollback, legacy temperature-unit normalization, signed-note amendments, validated interaction checks, full investigation and procedure coverage, and browser acceptance verification. No new demo clinical records were inserted.

## Voice transcription quality and draft failures

- The shared browser request timed out at 10 seconds while the Ollama request could run for 90 seconds. The draft endpoint now has a 105-second client budget and reports transport, HTTP and parsing failures separately. The actual failure from the earlier consultation was not captured.
- Faster-whisper Small uses VAD, a minimum audio length and silence gate, deterministic decoding with beam size five, segment confidence checks, and session language lock after reliable automatic detection. Questionable ASR text remains in the transcript and is excluded from automatic live drafts. Speaker identity remains Unknown pending verification.
- PASS — frontend production build. BLOCKED — physical English, Hindi and Marathi recordings, background-media rejection, saved-consultation Ollama inference, and accuracy and latency measurements require verification.

## Voice audio transport repair

- PASS — production build includes WebSocket proxy configuration, an AudioWorklet, and independently decodable WAV chunks. The recorder waits for the authenticated backend ready message.
- BLOCKED — acceptance A–H require a spoken browser session. No physical microphone latency measurements were collected.
- BLOCKED — acceptance I–J still require a browser refresh and backend restart verification. Save draft edits and Reopen saved draft use the existing PostgreSQL transcript record.
- PASS — acceptance K is covered by the existing clinician approval regression.

## Two-window Voice Copilot

- PASS — local Ollama lists `gemma3:4b` and answered a smoke request in 357 ms server-reported time. This measurement excludes microphone capture and draft generation.
- PASS — frontend production build. The note panel requests generation from saved finalized segments, retains manual edits during refresh, and submits reviewed text through the existing approval endpoint.
- BLOCKED pending a spoken browser session — recording, live transcript timing, segment persistence, simultaneous note generation, incremental updates, manual edit retention, stop and review, approval visibility in Patient 360 and Doctor Dashboard, and restart persistence have not been verified as one consultation. Audio-to-transcript latency, queue delay and transcript-to-note latency were not measured.
- Generated revisions use the existing transcript JSON column. Manual edits are held in the workspace until approval. Requests are batched by the browser, with manual retry after a service failure.

Last verified: 3 December 2026

| Phase | Status | Evidence |
| --- | --- | --- |
| 1–4: foundation and clinical workflows | Substantially complete | PostgreSQL-backed organization, identity/RBAC, patients, encounters, admissions, beds, vitals, notes, events and audit are retained; the repaired browser forms now use their current API contracts. |
| 5: laboratory, pharmacy, billing | Complete / verified | Existing Phase 5 migration `f2b8fd2fe268`, workflow tests, stock locking and event charges retained. |
| 6: portal, structured laboratory, insurance, discharge | Complete / regression verified | Migrations `e15ec6a400f1` and `3b7d9b9c68ee`; structured component values, patient ownership checks, portal aggregate, policies/claims/preauthorization APIs, controlled discharge, events and audits. |
| 7: model-backed decision support | Complete / regression verified | Five explicit synthetic-data training pipelines, versioned joblib artifacts and JSON metadata, inference APIs, Patient 360/AI UI integration. |
| 8: multi-agent orchestrator | Implemented / regression verified | Agent catalog, DAG planner, approval gates, API sessions and Agent Canvas are present; consequential actions require server-side approval. |
| 9: operations intelligence | Implemented / regression verified | Digital Twin simulation and forecasting, MLOps registry/drift/feedback, and operational dashboards are present and covered by the backend suite. |
| 10: interoperability, consent and federated demonstration | Partially implemented / regression verified | FHIR facade is PostgreSQL-backed and patient-scoped. Federated learning is a clearly-labelled local demonstration. Consent now has a PostgreSQL-backed SHA-256 linked ledger migration; complete tamper/end-to-end verification remains required before it is represented as deployment-ready blockchain integrity. |
| 11: enterprise polish | In progress | Frontend pages fail closed instead of displaying fabricated operational or clinical records when APIs fail. |

## Phase 6 delivered

- Reusable PostgreSQL lab-component catalog and persisted component values. CBC, LFT, KFT and Lipid Profile catalog definitions are seeded by `python -m seed.manage seed-phase6`; normal save is non-destructive and idempotent.
- Draft/complete structured results calculate flags server-side, create patient events and audit records, and are available through the existing lab and Patient 360 workflows.
- Patient-role server-side isolation for patient, encounters, admissions, vitals, notes, lab, pharmacy, billing, insurance and discharge routes. The portal exposes only the linked record.
- Insurance providers, policies, preauthorization, claims and normalized claim items with workflow-state audit/events.
- Controlled discharge initiation, clearance attestations, approval, final admission completion and transactional bed release to `CLEANING`.
- Frontend operational pages for lab entry, insurance policy registration, discharge workflow, patient portal and Patient 360 AI decision support.

## Phase 7 delivered

- Explicit training command: `python -m ml.training.train_models` from `backend`.
- Artifacts: patient deterioration risk, length of stay, readmission risk, bed occupancy and pharmacy demand at `backend/ml/models/*_v1.joblib`.
- Metadata: `backend/ml/metadata/*_v1.json`, including synthetic-data limitation, feature set, target, algorithm and held-out metric.
- APIs: `POST /api/v1/ai/patient-risk`, `POST /api/v1/ai/length-of-stay`, `POST /api/v1/ai/readmission-risk`, `GET /api/v1/ai/bed-forecast`, and `GET /api/v1/ai/pharmacy-demand`.
- Every clinical output carries: “AI-generated decision support. Not a diagnosis. Human review required.”

## Verification

- Live runtime repair (3 December 2026): verified active PostgreSQL process `postgres.exe` uses `database/pgdata` on 5432. The active FastAPI configuration is `postgres@127.0.0.1:5432/anvaya_db`; `/api/health`, administrator JWT login, `/auth/me`, and `/dashboard/summary` all return successfully. Vite now proxies `/api` to FastAPI port 8000 (not stale port 8010). Browser verification shows non-empty Command Center data: 56 beds, 28 patients, 8 active admissions, 9 encounters, laboratory/pharmacy/billing KPIs, ward chart, and timeline events.
- Demo login verification (3 December 2026): `admin@anvaya.demo`, `drsharma@anvaya.demo`, `nursepriya@anvaya.demo`, and `reception@anvaya.demo` authenticate using the documented demo password. The controlled `python -m seed.manage ensure-demo-accounts` command only inserts missing canonical demo accounts and does not overwrite existing users.
- Backend: `C:\Users\shlok\.conda\envs\blindspot\python.exe -m pytest -q` from `backend` — 72 passed on 2 December 2026, including Patient Care Summary propagation and FHIR no-fallback regression coverage.
- Backend: `C:\Users\shlok\.conda\envs\blindspot\python.exe -m pytest -q` from `backend` — 72 passed on 3 December 2026 after database/authentication repair.
- Frontend: `npm run build` from `frontend` — passed on 3 December 2026 after the Vite proxy repair.
- Frontend lint: `npm run lint` from `frontend` — completed with warnings only; no lint errors. Remaining warnings concern React effect structure and unused caught errors, not fabricated data or a type failure.
- ChestMNIST imaging (3 December 2026): the trained research artifact at `backend/ml/models/chestmnist_cnn_v1.pt` is exercised by upload and direct inference tests. Compatible PNG/JPEG chest X-rays are persisted with probability outputs, model metadata, limitations, Grad-CAM when generated, patient event, and mandatory radiologist-review wording. The repaired upload route no longer shadows its inference function. `tests/test_chestmnist_inference.py tests/test_clinical_ai.py` passed (6 tests); `npm run build` passed after the Imaging AI probability-display integration. CT/MRI have no compatible model or dataset in this repository and therefore remain stored/radiologist-review-only, not inferred.
- Voice review workflow (3 December 2026): text/live draft handling is consent-gated, remains `PENDING_REVIEW`, and creates a persisted clinical note, timeline event and integrity block only after authorized clinician approval. `tests/test_voice_workflow.py` passed (1 test); it intentionally stubs the optional local Ollama daemon while testing the deterministic validated fallback and approval boundary.
- Runtime cleanup (3 December 2026): removed a confirmed stale FastAPI reload tree on port 8010. Only the verified FastAPI instance on port 8000 remains listening; `GET /api/health` returned 200.
- Chest X-ray doctor findings integration (3 December 2026): additive migration `d52e9b8ca1f0` applied to the existing PostgreSQL database, adding SHA-256 content checksums, validated image metadata, and inference execution timestamps to persisted imaging studies. Compatible Chest X-ray upload automatically runs the existing local ChestMNIST inference, persists all 14 raw label scores and research limitation, produces a preliminary report, creates a patient timeline event, and prevents an exact same-patient duplicate image from creating another study. Doctor Dashboard and Patient 360 retrieve the same persisted record and report/review state. Finalization is restricted server-side to Doctor, Radiologist, or Super Admin; finalization creates a separate event/audit/integrity record. Focused backend tests passed (6); frontend production build passed. DICOM storage/signature validation is supported, but metadata identity parsing is explicitly unavailable because `pydicom` is not installed; such studies are never auto-associated from file metadata and require authorized verification. CT/MRI are not sent to the ChestMNIST model.
- System recovery evidence (4 December 2026): created a non-destructive PostgreSQL custom-format backup at `backend/backups/anvaya_db_20261204_204328.dump`; verified `anvaya_db`/`postgres` and Alembic head `d52e9b8ca1f0`. FastAPI is running on 8000 and `/api/health` returns 200; Vite remains on 5173. The login-page super-admin selector was reconciled to the actual existing `superadmin` username. The idempotent demo-account repair added only the missing `radiologist@anvaya.demo` user. Live `/auth/login` + `/auth/me` verification passed for Super Admin and Radiologist. Voice WebSocket CPU/GPU transcription and extraction now run in a worker thread so they do not block the ASGI event loop and unrelated login/dashboard requests.
- Recovery regression evidence (4 December 2026): `tests/test_auth.py tests/test_voice_workflow.py tests/test_chestmnist_inference.py tests/test_clinical_ai.py` — 12 passed. `npm run build` from `frontend` — passed. Authenticated `GET /api/v1/blockchain/verify` returned `VALID`, `chain_intact: true`, with two persisted PHI-free integrity blocks. This is a local PostgreSQL controlled hash chain, not a deployed external Fabric/Besu permissioned network.
- Real-time Voice Copilot (4 December 2026): the Doctor Dashboard now exposes a dedicated embedded Voice Copilot tab while retaining the compact assistant. Browser MediaRecorder chunks stream over the authenticated, patient-scoped WebSocket during recording; Whisper work, extraction, and ML routing are kept off the ASGI event loop. Finalized ASR segments are persisted incrementally in `voice_transcript_segments` with timestamps, language, speaker heuristic/confidence, patient, encounter, and recording clinician; the stop path waits for the final recorder chunk before sending finalize. Live recordings can be attached to the persisted transcript, replayed through an authorized endpoint, and deleted by the recording clinician/admin. `tests/test_voice_streaming.py` and `tests/test_voice_websocket.py` cover overlap deduplication, immediate partial events, final review state, and persisted segments; 3 voice-focused tests plus auth/workflow coverage passed. Frontend production build passed.
- Voice limitation: no local translation model is installed (`argos_translate` unavailable), so the UI preserves original text and explicitly reports that Hindi/Marathi translation is unsupported rather than relabeling English. Actual physical microphone/speech latency still requires a doctor speaking in a browser; automated WebSocket coverage uses a controlled ASR seam and is not claimed as microphone evidence.
- Live services: `http://127.0.0.1:8000/health` reports PostgreSQL healthy and the Vite server responds on port 5173. Authenticated manual end-to-end browser submission remains to be performed with an authorised local demo account.
- Demo schema: forward-migrated from `f2b8fd2fe268` to `3b7d9b9c68ee`; no reset or destructive database command was used.

## Command Center synthetic cohort · 5 December 2026

`dashboard-demo-70-v1` added 70 explicitly labeled synthetic patients to local `anvaya_db`, 70 encounters, 70 patient conditions, 70 admissions, 64 completed discharges and 134 timeline events. The batch covers 29 November to 5 December 2026 in `Asia/Kolkata`. Six batch admissions are active. The database contains 98 patients and 14 active admissions overall.

| Branch | Added patients | Admissions | Discharges | Batch active | Available | Occupied | Cleaning | Maintenance |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CCH-BR2 | 24 | 24 | 22 | 2 | 7 | 2 | 1 | 0 |
| MMH-MAIN | 23 | 23 | 21 | 2 | 26 | 10 | 3 | 1 |
| WSC-BR3 | 23 | 23 | 21 | 2 | 4 | 2 | 0 | 0 |
| Total | 70 | 70 | 64 | 6 | 37 | 14 | 4 | 1 |

Reserved and isolation are zero. City Care and West Suburbs have no configured departments or branch-local doctors. Their demo stays use existing doctors across branches and leave the optional department unset.

### Database and API verification

- `SELECT current_database(), current_user` returned `anvaya_db` and `postgres`.
- Counting `patients.patient_id LIKE 'DEMO-DB70-%'` and its complement returned 70 and 28. The 14 original admissions and the `longitudinal-demo-28-v1` manifest were still present. Invoice and payment counts were 22 and 10.
- Joining the batch's `admissions` to `patients`, `encounters`, `beds` and `discharges` returned 70 admissions, 64 discharge rows, six active stays and zero mismatched patient, branch or discharge timestamps. Checking active admissions grouped by assigned bed returned zero duplicates. Joining overlapping admission intervals on the same bed returned zero matches involving the batch. The occupied beds matched their active admissions.
- Grouping `admitted_at` and `discharged_at` by local calendar date returned admissions `10, 10, 10, 10, 10, 10, 10` and discharges `8, 10, 10, 10, 10, 10, 6`, matching the live summary API. Administrator requests via the Vite proxy on 5173 returned the matching per-branch counts. The patient registry API returned 70 unique matching IDs. Rerunning the seed returned `existing_batch: true`.

### Tests and Chrome acceptance

- Five focused backend tests passed, covering seven-day aggregation, empty days, branch filters, bed counts and nonoverlap, authorization, patient and encounter relationships, duplicate prevention, and rollback in the isolated test database.
- The full backend suite returned 81 passed and four existing MLOps failures. The failing tests submit incomplete feature dictionaries and the inference gateway responds with HTTP 422. The scikit-learn runtime also emitted artifact version warnings.
- Frontend lint passed with existing warnings. Type-check and production build passed, with Vite's existing bundle-size warning.
- Chrome on the existing authenticated port-5174 tab displayed both chart series, all seven daily count pairs, and the reconciled donut with 56 beds. Selecting City Care updated the charts to 24 admissions, 22 discharges and 10 beds. Reload restored the all-branch view with 98 patients and 70/64 weekly activity. The patient registry showed labeled synthetic entries and found the first batch patient by exact ID. The live API also independently verified all three branch options through port 5173.

### Verify or roll back this batch

```powershell
Set-Location -LiteralPath 'B:\VS CODE\TY\EDAI\backend'
& 'C:\Users\shlok\.conda\envs\blindspot\python.exe' -m seed.dashboard_demo verify --batch dashboard-demo-70-v1
```

```powershell
Set-Location -LiteralPath 'B:\VS CODE\TY\EDAI\backend'
& 'C:\Users\shlok\.conda\envs\blindspot\python.exe' -m seed.dashboard_demo rollback --batch dashboard-demo-70-v1
```

The rollback checks for references from outside the manifest, restores beds still assigned to batch admissions, and removes generated rows in dependency order. It leaves an audit record and is safe to retry. The live batch remains seeded.

## Synthetic patient registry correction · 5 December 2026 · PASS

- Correction `dashboard-demo-70-v1-registry-correction-v1` updated only the 70 existing `patients` rows `DEMO-DB70-001` through `DEMO-DB70-070`. Audit record `b196ee8e-7fbb-4023-ab9e-5330da13b70c` contains the exact row UUIDs and previous and corrected values. The pre-change backup is `backend/backups/dashboard-demo-70-v1-registry-20261205.json`.
- PostgreSQL returned 70 unique patient IDs, full names and synthetic contact identifiers, ages 19–83, zero missing required demographic fields, and zero duplicate synthetic contacts. Rerunning the correction modified zero rows. The other 28 patient rows and the batch's related records matched their pre-change fingerprints. The original longitudinal seed manifest remains present.
- Before and after, the cohort had 70 patients, 70 linked encounters, 70 admissions, 64 discharges, six active admissions, 70 conditions across 16 clinical scenarios, and 134 timeline events. Every cohort patient has an inpatient admission on record. Registry status is Discharged for 64 and Admitted for six. No cohort patient required conversion from outpatient. Valid registration timestamps were preserved and span 29 November–4 December; admissions and discharges span 29 November–5 December in Asia/Kolkata.
- Chrome displayed names, blood groups, demo-contact identifiers, synthetic markers and dates such as `29 Nov 2026`. Searching for Vedant Jagtap returned `DEMO-DB70-001`. City Care retained the row; Admitted excluded it and Discharged restored it. The patient ID opened the matching Patient 360 record and showed its existing completed encounter. Command Center displayed 98 patients, 70 admissions, 64 discharges and 56 beds, with 14 occupied.
- The authenticated live API on port 5173 verified the combined registration-date, branch and mobile filters with admission-date sorting. Nine focused backend tests passed, including exact correction rollback in the isolated database, admission workflows and patient-to-encounter relationships. Frontend lint, type-check and production build passed with existing warnings.

```powershell
Set-Location -LiteralPath 'B:\VS CODE\TY\EDAI\backend'
& 'C:\Users\shlok\.conda\envs\blindspot\python.exe' -m seed.dashboard_demo_correction verify --batch dashboard-demo-70-v1
```

To restore only the pre-correction demographics, use the following command. It aborts if a corrected patient has since been edited. The original cohort and clinical records remain in place.

```powershell
Set-Location -LiteralPath 'B:\VS CODE\TY\EDAI\backend'
& 'C:\Users\shlok\.conda\envs\blindspot\python.exe' -m seed.dashboard_demo_correction rollback --batch dashboard-demo-70-v1
```

## Six-patient Doctor Dashboard and billing verification — 2026-12-05

Applied batch `doctor-queue-demo-six-v1` to local `anvaya_db` after verifying the backup `backend/backups/anvaya_db_doctor_billing_20261205_041958.dump`. Migration head `819246ecf607` was retained. Running the seed again returned the existing batch. Before/after whole-table fingerprints matched for patients, invoices, invoice items and payments.

Changes for this pass span `backend/seed/doctor_queue_demo.py`, `backend/app/api/v1/clinical.py`, `frontend/src/pages/DoctorDashboard.tsx`, `frontend/src/App.tsx`, `backend/app/api/v1/billing.py`, `backend/app/services/billing_documents.py`, `backend/app/services/morya_documents.py` and `backend/tests/test_doctor_queue_demo.py`.

The live administrator queue returned 068 critical (MICU-03), 070 and 069 serious, then 067, 066 and 065 stable. Six distinct progress notes, eighteen vital observations, six unsigned lab results and six held medication records were persisted. The transfer closed Roshni's prior allocation. Chrome login and queue rendering succeeded and all six individual Patient 360 pages showed their expected identifier. The detail, care-summary, timeline and billing directory APIs returned successfully for each. Billing showed zero outstanding for each account.

Six local overview requests through Vite had median latency 135.5 ms before and 27 ms after. Post-change samples were 75, 55, 26, 25, 28 and 26 ms. Chrome measured 387 ms to the first visible queue and 181 ms on repeat navigation. No pre-change browser paint measurement was captured.

Verification on the isolated PostgreSQL test database yielded 94 passed and 38 warnings. Frontend lint exited successfully with warnings. TypeScript and the Vite production build passed. The main frontend bundle still triggers the size warning.

Billing remains blocked for these six accounts. All 39 tariff presets were drafts at inspection. There was no authorized dispensing or sufficient recorded ICU activity to support a five-lakh invoice. No invoice IDs or six downloadable invoice PDFs exist for this batch. Posted payments and issued invoices were preserved. The revised renderer includes synthetic watermarking, admission context where recorded, payment history and unsigned signatory/stamp areas. The six requested issued PDFs cannot be visually verified until qualifying charges exist.
