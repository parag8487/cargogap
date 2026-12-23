# Edge cases that were tested

A tool that shows a wrong figure is worse than one that shows none. So most of the testing here is about awkward input: terms that are missing, dates that can be read two ways, files that are broken, two people working at once, and a language model that makes things up. In almost every case the right answer is to stop, say what is wrong and say what would fix it.

Each row links to the test file that covers it. The tests are named after the behavior, so the matching one is easy to find in the file. The integration tests use a real PostgreSQL database. The browser tests drive the built application with its real server. The last section lists [what is not covered](#known-gaps).

## Money and time arithmetic

The sample cargo charges USD 20,000 a day on both sides. T is the moment the vessel gave notice of readiness (NOR), so T+12 means twelve hours later.

| Situation | What the application does | Test |
|---|---|---|
| Both contracts have the same rate, but their clocks start at different times | Charter USD 145,000.00, sale USD 120,000.00, gap USD 25,000.00 | [test_laytime](../backend/tests/unit/test_laytime.py) |
| Discharge starts before either waiting period ends (T+4) | Both clocks start with discharge and the gap is USD 0.00 | [test_laytime](../backend/tests/unit/test_laytime.py) |
| Discharge starts between the two (T+12) | The gap shrinks to USD 5,000.00 | [test_laytime](../backend/tests/unit/test_laytime.py) |
| Discharge finishes within the free time | A calculated USD 0.00, which is different from no figure | [test_laytime](../backend/tests/unit/test_laytime.py) |
| Only the charter side runs over its free time | USD 6,666.67 against USD 0.00 | [test_laytime](../backend/tests/unit/test_laytime.py) |
| An amount does not divide evenly into cents | Each side is rounded once, and the printed difference is the subtraction of the printed amounts. An exact half cent rounds up | [test_laytime](../backend/tests/unit/test_laytime.py) |
| The sale recovers more than the charter costs | The signed difference is negative and the exposure is zero. It is not called a profit, and the two sides are not called equal | [test_laytime](../backend/tests/unit/test_laytime.py), [test_explain](../backend/tests/unit/test_explain.py), [robustness](../tests/e2e/robustness.spec.ts) |
| The sale gives no recovery at all | The whole charter amount is uncovered, and the sale shows no amount instead of zero | [test_laytime](../backend/tests/unit/test_laytime.py) |
| The purchase agreement excludes demurrage | It is left out with its clause as evidence, not counted as zero | [test_laytime](../backend/tests/unit/test_laytime.py) |
| A rate of zero, a negative rate, or hours that are not a number | Refused when the reviewer tries to approve them | [test_review](../backend/tests/integration/test_review.py) |
| A very large amount is shown in the browser | It is formatted as text, so no digit is lost | [format.test](../frontend/src/lib/format.test.ts) |

## Missing, contradictory or unsupported terms

| Situation | What the application does | Test |
|---|---|---|
| The rate, the start rule or the late delay is missing | Blocked. The missing term is named and no figure is shown | [test_laytime](../backend/tests/unit/test_laytime.py) |
| It is not settled whether demurrage applies | Blocked until a clause is cited | [test_laytime](../backend/tests/unit/test_laytime.py) |
| One fixed start rule is recorded beside a separate delay for a late NOR | Blocked as contradictory, also when the two arrive in separate amendments, in either upload order | [test_versions](../backend/tests/unit/test_versions.py) |
| The purchase also provides demurrage, or the charter provides none | Blocked as outside the supported rules | [test_laytime](../backend/tests/unit/test_laytime.py) |
| The rate is not in US dollars | Blocked. Nothing is converted | [test_laytime](../backend/tests/unit/test_laytime.py) |
| An agreement names another cargo or port | Blocked, with a hint to check the upload | [test_documents](../backend/tests/integration/test_documents.py) |
| A clause counts bad weather at half rate | Flagged at its paragraph. It blocks until a reviewer records why it does not apply | [test_review](../backend/tests/integration/test_review.py), [review](../tests/e2e/review.spec.ts) |
| The start rule sits in general terms that were not supplied | No start rule is proposed, and the document is flagged and blocked | [test_patterns](../backend/tests/unit/test_patterns.py), [test_documents](../backend/tests/integration/test_documents.py) |
| Known wording for Sundays and holidays, pooled time, force majeure, several ports, part cargo or a claim deadline | Flagged by kind | [test_screening](../backend/tests/unit/test_screening.py) |
| A charterparty is filed as the sale agreement | Flagged as filed in the wrong place | [test_documents](../backend/tests/integration/test_documents.py) |
| A value has no evidence, or cites a different document | Refused at approval, and blocked by the engine | [test_review](../backend/tests/integration/test_review.py), [test_versions](../backend/tests/unit/test_versions.py) |
| A reviewer enters a value that is not in the cited paragraph | Allowed with a reason. It is marked as entered by a reviewer, with a warning that the value does not appear there | [test_review](../backend/tests/integration/test_review.py), [review](../tests/e2e/review.spec.ts) |

## Versions and amendments

| Situation | What the application does | Test |
|---|---|---|
| A draft amendment has approved terms | It still has no effect | [test_review](../backend/tests/integration/test_review.py) |
| A reviewer tries to accept a document that calls itself a draft | Refused, and the button is off in the interface | [test_review](../backend/tests/integration/test_review.py), [golden](../tests/e2e/golden.spec.ts) |
| A signed amendment is accepted after a result exists | The result is marked out of date. Recalculating adds a new result and keeps the first | [test_review](../backend/tests/integration/test_review.py), [golden](../tests/e2e/golden.spec.ts) |
| Two accepted amendments state different values | Blocked until one is rejected or replaces the other. The newer one does not win by itself | [test_review](../backend/tests/integration/test_review.py), [test_versions](../backend/tests/unit/test_versions.py) |
| Two accepted amendments state the same value | No conflict | [test_versions](../backend/tests/unit/test_versions.py) |
| Two versions of one agreement are both accepted | Blocked until one replaces the other | [test_versions](../backend/tests/unit/test_versions.py) |
| An accepted amendment belongs to a version that was replaced | Blocked, because the change would otherwise vanish without a word. It can be withdrawn and filed again under the new version | [test_versions](../backend/tests/unit/test_versions.py), [test_review](../backend/tests/integration/test_review.py) |
| A signed contract mentions the ship's draft, meaning its depth in the water | It is not mistaken for an unsigned draft | [test_screening](../backend/tests/unit/test_screening.py) |
| An amendment replaces a conditional start rule with a fixed one | Accepted. The old late delay is not treated as a contradiction | [test_versions](../backend/tests/unit/test_versions.py) |
| An amendment is uploaded before its agreement | Refused, with the order to follow | [test_documents](../backend/tests/integration/test_documents.py) |
| Acceptance cites a paragraph from another document | Refused | [test_review](../backend/tests/integration/test_review.py) |

## Port events and dates

| Situation | What the application does | Test |
|---|---|---|
| The time the hoses were disconnected is missing | Blocked. The missing event is named and no zero is shown | [test_laytime](../backend/tests/unit/test_laytime.py), [test_review](../backend/tests/integration/test_review.py) |
| NOR falls exactly on the opening or the closing minute of the agreed window | Both count as inside, to the last second of that minute. One minute later is late | [test_laytime](../backend/tests/unit/test_laytime.py) |
| NOR comes before the window opens | Blocked as unsupported | [test_laytime](../backend/tests/unit/test_laytime.py), [test_review](../backend/tests/integration/test_review.py) |
| Discharge starts before NOR | Blocked | [test_laytime](../backend/tests/unit/test_laytime.py) |
| Hoses are disconnected before discharge starts | The events cannot be confirmed. In a what-if, the problem replaces the figure | [test_review](../backend/tests/integration/test_review.py), [golden](../tests/e2e/golden.spec.ts) |
| NOR is disputed, or nobody has confirmed an assumption such as continuous time | Blocked until it is confirmed | [test_laytime](../backend/tests/unit/test_laytime.py) |
| No agreement depends on the window, and the window is missing | It is not asked for | [test_laytime](../backend/tests/unit/test_laytime.py) |
| A date can be read as day first or month first, or a time says only "LT" for local time | The file is refused and the entries are named | [test_review](../backend/tests/integration/test_review.py), [review](../tests/e2e/review.spec.ts) |
| A time has no offset, or the date does not exist, such as 30 February | Refused | [test_timestamps](../backend/tests/unit/test_timestamps.py) |
| A time has an offset such as +04:00 | Converted to UTC. The original text is kept beside it | [test_timestamps](../backend/tests/unit/test_timestamps.py), [test_review](../backend/tests/integration/test_review.py) |
| A reviewer changes the time zone of the times on the form | Every event stays at the same moment and only the shown times change. Offsets such as +05:30 are offered | [EventForms.test](../frontend/src/features/events/EventForms.test.tsx) |
| An event was recorded to the second, and only other events are corrected | Its seconds are kept | [EventForms.test](../frontend/src/features/events/EventForms.test.tsx) |
| The year is outside 2000 to 2100 | Refused as a typing mistake | [test_timestamps](../backend/tests/unit/test_timestamps.py) |
| A statement of facts lists an event twice or mixes two cargoes | Refused, and the entries are named | [test_awkward_input](../backend/tests/integration/test_awkward_input.py) |
| It was exported with old Macintosh line endings | Read normally | [test_awkward_input](../backend/tests/integration/test_awkward_input.py) |
| The statement of facts is for another cargo | Blocked | [test_review](../backend/tests/integration/test_review.py) |

## Uploads and hostile input

| Situation | What the application does | Test |
|---|---|---|
| The file is not a PDF, is cut short, has a password, or is a scan without text | Refused with that specific reason, and nothing is stored | [test_documents](../backend/tests/integration/test_documents.py), [test_pdf](../backend/tests/unit/test_pdf.py) |
| The PDF has too many pages or takes too long to read | Refused. A reading process that runs too long is stopped | [test_pdf](../backend/tests/unit/test_pdf.py) |
| The file is too large, or the request does not declare its size | Refused. A huge declared size is refused before the body is read | [test_documents](../backend/tests/integration/test_documents.py), [test_access](../backend/tests/integration/test_access.py) |
| The same file is uploaded twice to one case | Refused, naming the existing document | [test_documents](../backend/tests/integration/test_documents.py) |
| The contract states a clock time or an impossible number where a term is expected | The value is left out and the upload succeeds | [test_patterns](../backend/tests/unit/test_patterns.py) |
| A page is stored rotated | The highlight still covers the cited words | [test_pdf](../backend/tests/unit/test_pdf.py) |
| A stored PDF is missing or was altered | It is never shown | [test_documents](../backend/tests/integration/test_documents.py) |
| The file name contains a path such as `..\..\etc/passwd` | Only a plain display name is kept | [test_filenames](../backend/tests/unit/test_filenames.py), [test_documents](../backend/tests/integration/test_documents.py) |
| The contract contains orders for an AI reviewer | Treated as document text, flagged, and blocked | [test_screening](../backend/tests/unit/test_screening.py), [test_documents](../backend/tests/integration/test_documents.py) |
| A statement of facts has 20,000 nested brackets or the wrong shape | Refused as unusable, without a server error | [test_awkward_input](../backend/tests/integration/test_awkward_input.py) |
| A name contains invisible control characters | Refused, and the field is named | [test_awkward_input](../backend/tests/integration/test_awkward_input.py) |
| Someone asks for a document through another case, or for a case in another workspace | The answer is "not found" | [test_documents](../backend/tests/integration/test_documents.py), [test_access](../backend/tests/integration/test_access.py) |
| Another website sends a write, or the host name is unknown | Refused | [test_access](../backend/tests/integration/test_access.py) |
| Text for a CSV download begins like a spreadsheet formula | It is changed so that a spreadsheet shows it as text | [test_export](../backend/tests/integration/test_export.py) |

## Two people, retries and stale data

| Situation | What the application does | Test |
|---|---|---|
| Two approvals of the same document arrive at the same moment | One succeeds and the other is told that the case changed | [test_review](../backend/tests/integration/test_review.py) |
| Someone calculates from a page that is out of date | Refused, with a request to check the change first | [test_review](../backend/tests/integration/test_review.py) |
| Someone else changes the case while a reviewer is filling in a form | The form says so before anything is saved, and keeps what was typed. This covers terms, versions, events and decisions | [DocumentReview.test](../frontend/src/features/agreements/DocumentReview.test.tsx), [EventForms.test](../frontend/src/features/events/EventForms.test.tsx), [robustness](../tests/e2e/robustness.spec.ts) |
| A calculation is sent again, or nothing has changed | The existing result is returned and no copy is made | [test_review](../backend/tests/integration/test_review.py) |
| An old request is sent again after the inputs have changed | It returns its own earlier result | [test_review](../backend/tests/integration/test_review.py) |
| A decision was made while the case was blocked, and then the missing input arrives | The case is reopened | [test_review](../backend/tests/integration/test_review.py) |
| Someone accepts the risk of a result that is out of date | Refused | [test_review](../backend/tests/integration/test_review.py) |
| An input changes after a decision | The case is reopened and the old decision stays on record | [test_review](../backend/tests/integration/test_review.py) |
| A what-if scenario is run | The engine answers and nothing is saved | [test_sample_case](../backend/tests/integration/test_sample_case.py) |
| Three people load the sample at the same moment | Three separate cases with different names | [test_sample_case](../backend/tests/integration/test_sample_case.py) |
| Loading the sample fails halfway | No partial case or stray file is left, and nobody sees the case while it loads | [test_sample_case](../backend/tests/integration/test_sample_case.py) |
| The application restarts | The case is exactly as it was | [test_sample_case](../backend/tests/integration/test_sample_case.py) |
| The server stops in the middle of a reading | The next start marks that reading as failed | [test_restart](../backend/tests/integration/test_restart.py) |
| The calculation rules change in a new release | Results of the old rules are marked out of date and can be recalculated | [test_restart](../backend/tests/integration/test_restart.py) |

## The public demo

In guest mode every browser gets its own workspace, without a login.

| Situation | What the application does | Test |
|---|---|---|
| Two visitors use the demo, and one opens the other's link | Neither can see the other's cases or files | [test_guests](../backend/tests/integration/test_guests.py), [access](../tests/e2e/access.spec.ts) |
| A visitor comes back | Their work is still there | [test_guests](../backend/tests/integration/test_guests.py), [access](../tests/e2e/access.spec.ts) |
| The browser blocks cookies, or sends a forged one | Nothing is served, and the page says what to allow | [test_guests](../backend/tests/integration/test_guests.py) |
| A visitor keeps adding cases or files | Refused at a limit for each visitor, and at one for all visitors together | [test_guests](../backend/tests/integration/test_guests.py) |
| The host starts a new server with an empty disk | Uploaded documents are still there, because they are in the database | [test_guests](../backend/tests/integration/test_guests.py) |
| The server has just woken up and a visitor opens the sample | The sample's files are read in the background from the start, and the page does not wait for them | [test_guests](../backend/tests/integration/test_guests.py) |
| Nobody has touched a guest's work for a week | It is deleted with its files, also while nobody visits. Everybody else's work stays | [test_guests](../backend/tests/integration/test_guests.py) |
| The database does not answer, for example because it is still waking up | The server says so with a 503, and the page asks again by itself before it shows an error | [test_refusals](../backend/tests/integration/test_refusals.py), [robustness](../tests/e2e/robustness.spec.ts) |

## Language model failures and misbehavior

These tests replace the model with a scripted one, so that it can be made to fail on demand. They show how the application reacts. They do not show how well a real model reads, which is the subject of [evaluation.md](evaluation.md).

| Situation | What the application does | Test |
|---|---|---|
| The model quotes words that are not in the document | That value is dropped and the reviewer is told. The rest stays a proposal, and approved terms do not change | [test_live_extraction](../backend/tests/integration/test_live_extraction.py) |
| It cites a paragraph that does not exist | That value is dropped | [test_patterns](../backend/tests/unit/test_patterns.py) |
| It answers in free text instead of the required form | The run is recorded as failed and nothing is used | [test_live_extraction](../backend/tests/integration/test_live_extraction.py) |
| It describes a result with an amount of its own, such as "USD 25k", "26000 dollars" or "EUR 500" | The text is discarded | [test_live_extraction](../backend/tests/integration/test_live_extraction.py) |
| It raises a concern about the document | The concern blocks the calculation until a reviewer settles it. A later, different concern about the same paragraph blocks again | [test_live_extraction](../backend/tests/integration/test_live_extraction.py) |
| It never answers, or calls tools in a loop | Stopped by the time limit or the request limit | [test_live_extraction](../backend/tests/integration/test_live_extraction.py) |
| The key is wrong, the model name is unknown, or the provider is limiting requests or down | Each has its own message. The provider's reply is not passed on | [test_live_extraction](../backend/tests/integration/test_live_extraction.py) |
| The provider takes a long time to answer | No database transaction stays open meanwhile | [test_live_extraction](../backend/tests/integration/test_live_extraction.py) |
| A workspace, or everybody together, uses up the model calls for the hour | The next call is refused. Failed calls count too | [test_live_extraction](../backend/tests/integration/test_live_extraction.py) |
| A tool is asked for another case, another case's document or another workspace | Refused | [test_mcp_tools](../backend/tests/integration/test_mcp_tools.py) |
| No model is configured | The button is off and says why. Wording rules still work | [test_live_extraction](../backend/tests/integration/test_live_extraction.py), [review](../tests/e2e/review.spec.ts) |
| The machine has model keys that belong to other tools | They are ignored | [test_model_settings](../backend/tests/unit/test_model_settings.py) |
| Several readings run one after another and at the same time | All succeed, over real HTTP to a local stand-in for the provider | [test_provider_http](../backend/tests/integration/test_provider_http.py) |

## Mistakes, bad links and failures in the interface

| Situation | What the application does | Test |
|---|---|---|
| A reviewer mistypes an event time and presses save | Nothing is saved, and the box shows the expected form. The old time is not sent in its place | [robustness](../tests/e2e/robustness.spec.ts), [TimeInput.test](../frontend/src/components/TimeInput.test.tsx) |
| A what-if offset is absurd, such as 1e99 hours | Refused beside the box, and the last good figure stays | [robustness](../tests/e2e/robustness.spec.ts) |
| What-if is turned on while the server is still answering | The confirmed figure stays, without a flash of "No figure" | [robustness](../tests/e2e/robustness.spec.ts) |
| A link points to a case that does not exist or makes no sense | The page explains this and offers a way back | [robustness](../tests/e2e/robustness.spec.ts) |
| A reviewer leaves a document with unsaved terms | The terms are still there on return | [robustness](../tests/e2e/robustness.spec.ts) |
| A new proposal would replace terms that the reviewer typed | The reviewer is asked first | [DocumentReview.test](../frontend/src/features/agreements/DocumentReview.test.tsx), [review](../tests/e2e/review.spec.ts) |
| A proposed value does not appear in the paragraph cited for it | A warning stands under that field until the value or the citation is changed | [DocumentReview.test](../frontend/src/features/agreements/DocumentReview.test.tsx) |
| A reviewer looks at the evidence in the middle of writing a decision | The half-written decision is still there | [robustness](../tests/e2e/robustness.spec.ts) |
| A newer case appears while someone is working | The open case stays open | [robustness](../tests/e2e/robustness.spec.ts) |
| Terms have not been reviewed yet | The comparison says so. It never says that they agree | [comparison.test](../frontend/src/features/agreements/comparison.test.ts) |
| Two accepted versions of one agreement compete | The comparison names the conflict. It does not say that nothing was reviewed | [ComparisonMatrix.test](../frontend/src/features/agreements/ComparisonMatrix.test.tsx) |
| A result was calculated from older inputs | The note beside the figures says that it is out of date | [CaseBand.test](../frontend/src/features/cases/CaseBand.test.tsx) |
| A refresh in the background fails | The page stays as it was | [robustness](../tests/e2e/robustness.spec.ts) |
| The server is still waking up and its proxy answers with an error | The page asks again, and then shows an error with a retry button | [robustness](../tests/e2e/robustness.spec.ts), [App.test](../frontend/src/App.test.tsx) |
| A chosen file changes on disk before it is uploaded | The page asks for the file again | [robustness](../tests/e2e/robustness.spec.ts), [UploadDialog.test](../frontend/src/features/agreements/UploadDialog.test.tsx) |
| A download fails | The page says that it failed | [robustness](../tests/e2e/robustness.spec.ts) |
| An access token is wrong or contains characters that cannot be sent | The same clear refusal in both cases | [access](../tests/e2e/access.spec.ts), [robustness](../tests/e2e/robustness.spec.ts) |
| Part of the page crashes | An error page with a reload button replaces it | [ErrorBoundary.test](../frontend/src/components/ErrorBoundary.test.tsx) |
| The server hits an unexpected error | The reply keeps the usual format and shows no internal detail | [test_awkward_input](../backend/tests/integration/test_awkward_input.py) |

## Visitors who know nothing about shipping

| Situation | What the application does | Test |
|---|---|---|
| Somebody opens the demo for the first time | The introduction explains the problem with one worked example. Its figures are compared with what the server calculates | [guide](../tests/e2e/guide.spec.ts) |
| The hosted demo is asleep when they arrive | The front page is on another host and opens at once. It wakes the demo, keeps an early click until the demo answers, and says so if it stays silent | [FrontPage](../frontend/src/front/FrontPage.test.tsx), [front](../tests/e2e/front.spec.ts) |
| They want to start at once, or have seen the tour | Every step can be skipped, also with Escape. The tour starts by itself only once | [guide](../tests/e2e/guide.spec.ts), [App](../frontend/src/App.test.tsx) |
| The window is as narrow as 320 pixels | Every step of the tour, with its buttons, fits inside it | [guide](../tests/e2e/guide.spec.ts) |
| A visitor has no contract to upload | The sample brings a signed amendment, and one line names the next step until the gap is closed | [guide](../tests/e2e/guide.spec.ts) |
| No model is configured | The introduction says that the agents are switched off | [StartScreen](../frontend/src/features/cases/StartScreen.test.tsx) |

## Accessibility and small screens

| Situation | What was checked | Test |
|---|---|---|
| Seven screens, at 1440, 390 and 320 pixels wide | The axe scanner finds no violations of its WCAG A and AA rules, and the browser console stays quiet | [quality](../tests/e2e/quality.spec.ts) |
| The same screens at 320, 390 and 768 pixels | Nothing is cut off and the page does not scroll sideways | [quality](../tests/e2e/quality.spec.ts) |
| Very long names without a space | They fit at 320 and 1440 pixels | [quality](../tests/e2e/quality.spec.ts) |
| Working by keyboard | Tabs respond to arrow keys. A dialog takes the focus and gives it back when it closes | [quality](../tests/e2e/quality.spec.ts), [robustness](../tests/e2e/robustness.spec.ts) |
| A phone is turned on its side | The cited paragraph stays in view | [quality](../tests/e2e/quality.spec.ts) |
| A document has at least 20 pages | It can be paged at both widths without breaking the layout | [robustness](../tests/e2e/robustness.spec.ts) |

## Known gaps

**Not supported.** These block the calculation or need a person to notice them:

- More than one port, a part cargo, a currency other than US dollars, early arrival, or discharge before NOR.
- Time that is excluded or charged at a reduced rate, pooled time, force majeure and claim deadlines. Known wording is flagged. Wording the screening does not know may pass without a flag, so a person must read each document.
- Scanned documents. There is no text recognition.

**The agreed discharge window** decides whether the notice was on time, so it can decide the whole gap. It is entered with the port events. The application does not compare it with the window written in the sale agreement, so a reviewer has to.

**In the code, but without a test of its own:** the memory and processor limits on the PDF process, which apply on Linux only; and, when an API key has reached its limit, reporting that at once without waiting and showing it as a notice.

**Not tested at all:**

- Browsers other than Chromium, and real phones. Small screens are simulated by resizing the window.
- Use with a screen reader. An automated scanner finds only some accessibility problems.
- How well a real model resists instructions hidden in a document.
- Load, large numbers of cases, and restoring from a backup.
- Real contracts, and use by anyone outside the project. No demurrage specialist has reviewed the rules.
