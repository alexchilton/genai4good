# Narrative proposal, draft 2 (Pristina transit)

Draft 1 written 2026-11-10 by the agent; draft 2 2026-11-27 (Tanmay's MiniCPM5-2B code agent, board 0.635, folded in). For Alex and Tanmay to correct.
Questions and limits: `docs/competition/proposal_questions.md`. Deadline: 13 December 2026, 23:59 EST, on the IEEE Funding Portal.
Character counts come from `docs/proposal/count.py` (run it after every edit; the portal counts characters, spaces included).
`[CHECK]` marks a fact the agent could not verify from the repo; the owner must confirm or replace it before pasting.
Diagram: `docs/proposal/architecture.png` (source `architecture.dot`): grey native GENIE.AI, blue customised, orange new.

## Administrative

| Field | Draft |
|---|---|
| Project/Team name | alex_zindis (our Zindi team name; a longer project title such as "Prishtina Route Evidence" is optional [CHECK]) |
| Primary applicant (Project Lead) | Alex Chilton, alex.chilton.berlin@gmail.com [CHECK: the email to use], country [CHECK] |
| Zindi ID | alexchilt (https://zindi.world/users/alexchilt) |
| Co-applicant | Tanmay Mohan (Zindi ID OrDant), tanmaymohan12@gmail.com (from his CV), India |
| Additional team members | none |
| Countries of all members | Tanmay: India; Alex: [CHECK] |

## A. Use Case Alignment (20%)

### City selection

Pristina, Kosovo: Transit Route Planning AI Assistant.

### Motivation

<!-- section: motivation 1500 -->
We picked Pristina because its use case says the gap is evidence synthesis, not data collection.
That is the problem we have spent the technical assessment solving.
Our Zindi solution answers city questions from structured sources: GTFS feeds, schedules, spreadsheets, GIS layers.
148 of its 600 Test questions are transport questions, and we built GTFS readers for routes, service days and transfers to answer them.
What we learned there applies directly to Gent's work.
A language model alone gets numbers wrong, and a planner cannot act on a wrong headway or a miscounted complaint.
So in our design the model never produces a number.
Python computes every figure from the source record, the model writes the summary from those figures, and a checker rejects any sentence whose numbers are not in the computed facts.
Every answer cites the record it came from, and when the data cannot settle a question the assistant says so.
Pristina has already digitised the hard part: the Public Transport Management Platform, GPS tracking, traffic monitoring and the IoT Hub.
We want to help make that data usable in one place, in Albanian, Serbian and English, for the people who review routes, and to see it reach residents like Fatlume in the new neighbourhoods on the city's edge.
<!-- end -->

### Solution overview and rationale, including target users

<!-- section: overview 1500 -->
Target users: mobility planners and authorised staff in Pristina's Mobility Department.
The assistant has three parts, matching the MVP one to one.
1. Evidence questions. A planner asks, for example, "How often does line 4 run past the new blocks in Mati 1 on weekday mornings, and how many complaints mention it since June?" in Albanian, Serbian or English.
The model turns the question into a short plan of typed operations (filter, headway, coverage, count).
The fact engine runs them on the route, schedule, GPS, traffic and complaint data, and the model writes the answer from the results.
2. Evidence summaries with source links. Every figure links to the dataset, record and time window it came from, so the planner can check it before acting.
3. Route-review flags. A scheduled job, with no language model, marks places where the evidence suggests a route no longer matches demand: stops whose scheduled and observed running times diverge, residential areas outside walking distance of a frequent stop, and clusters of complaints about one route.
Each flag shows its evidence and its threshold; it never proposes a change.
Planners make every decision.
Rationale: the city's data is largely structured, so the reliable way to answer is to compute, then explain.
Retrieval over text (GENIE.AI's native pipeline) handles the complaint text and later the planning documents.
<!-- end -->

## B. Impact Potential (25%)

### GenAI benefits

<!-- section: genai 1500 -->
A dashboard answers the questions someone thought of in advance.
Route reviews raise new ones every time: a new block opens, a road closes, complaints shift to another line.
Without GenAI each new question means a request to an analyst or hours across several systems.
GenAI does two things here that fixed tools cannot.
It turns a question asked in plain Albanian, Serbian or English into a precise query over the city's data, without the planner knowing the schema.
It also reads free-text resident complaints, groups them by theme and links them to stops and routes.
We keep it away from the one thing it does badly: arithmetic.
Figures come from computation, so a summary is as reliable as the data behind it.
For the city this means shorter route reviews and the same method applied every time, which is easier to audit.
Underserved new neighbourhoods are flagged sooner because the check runs on every data refresh, not when someone has time.
For residents it means routes that follow where people now live.
Everything runs on the municipality's own servers through GENIE.AI, so no resident data leaves the city.
<!-- end -->

### Innovation

<!-- section: innovation 1500 -->
Common assistants retrieve text and let the model summarise it.
That fails on transit data: a timetable cut into text chunks loses the structure needed to compute a headway, and models make arithmetic and counting errors.
Our approach differs in four ways.
1. Compute, then write. The model plans typed operations constrained by a JSON schema and writes from their results; it never generates a figure.
2. A checker on every answer. Each number in a draft must match a computed fact, or the sentence is removed or redrafted.
3. Honest abstention. When the sources do not establish an answer the assistant says what is missing, building on GENIE.AI's abstention guardrail.
4. Small and local. Our assessment solution runs one model of about 2.5 billion parameters (MiniCPM5-2B, Apache-2.0, fine-tuned with LoRA) on one GPU, within the challenge's model-call limit, so it fits modest municipal hardware and keeps a pilot cheap.
The flags run without a model at all, so they stay deterministic and easy to audit.
We add this as a fact-tool route inside GENIE.AI's ChatQnA, so the city keeps GENIE.AI's login, translation, retrieval and monitoring, and other GENIE.AI deployments can reuse the transit layer.
<!-- end -->

### Feasibility and sustainability

<!-- section: feasibility 1500 -->
Much of the core exists today.
Our Zindi solution already has the plan-execute-check-write loop, GTFS route and service-day readers, a sandboxed code agent for questions no reader covers, the number checker and a regression gate, all under the MIT licence.
Plan within the challenge timeline:
Sprint (Phase 2): agree the source list, access terms and the first 50 planner questions with expected answers with the Mobility Department; deploy GENIE.AI on a test server.
Prototype (Phase 3): connectors for schedules, GPS and complaints; the fact engine; the three flag types; Albanian and Serbian checks with planners; accuracy measured on the agreed questions.
Pilot (Phase 4): run beside real route reviews and measure the time spent assembling evidence before and after.
Main risks and mitigations: data access and quality (start with the GTFS feed and one complaint export, validate every load, show data freshness on each answer); Albanian and Serbian quality (test GENIE.AI's translation on planner questions in the sprint; keep source names untranslated); model errors (checker, abstention, evaluation gate in CI).
Sustainability: open-source code, standard formats (GTFS), one GPU server, no paid API.
Thresholds and source lists are configuration, so city staff can change them without code, and we will document and hand over the system.
<!-- end -->

## C. Team Capability (20%)

### About us

<!-- section: about 2000 -->
Alex Chilton [CHECK: one sentence on current role and employer, if employer rules allow naming it].
Alex builds on-premises LLM assistants in industry: retrieval over internal documents, vLLM serving, tool-calling agents and relevance filters that take the language model out of the hot path [CHECK].
Alex competes on Kaggle and other platforms in machine learning and optimisation, with medal-level public notebooks [CHECK: rank or medals to cite].
[CHECK: Alex's MSc or academic work, if relevant].
Tanmay Mohan studies computer science (B.Tech, Plaksha University, 2024-2028).
As a research intern at IIT Bombay and Tata Memorial Centre, Tanmay built a pipeline that turns a legacy hospital portal's records and PDF reports into structured text for more than 6,500 patients: rules first, an LLM fallback, schema validation and human review.
Tanmay placed 15th of 3,950 teams in Kaggle's Gemma 4 coding-agent competition, with an evaluation harness on vLLM that separates real gains from leaderboard noise, and has merged fixes in pandas, statsmodels and Valkey.
In this challenge Tanmay built the PDF table extraction, the fact modules for tree inventories, utility series and panel data, and a paraphrase test that checks whether our rules still hold when a question is asked differently.
Together we built the Zindi technical assessment solution: one small local model, more than twenty Python fact modules for file families such as GTFS, spreadsheets, GeoJSON, rasters, point clouds, IFC building models and scanned PDFs, a sandboxed code agent for the questions the modules cannot answer, a writer checked against computed facts, and a test suite that gates every change. It scored 0.635 on the public board.
We work in the open: every change is committed with its measured effect, and failed ideas are recorded with their numbers.
We are ready to work with the Mobility Department in the sprint, adapt to their sources and terms, and keep the planners' judgement at the centre of the tool.
<!-- end -->

### Technical portfolio

<!-- section: portfolio 250 -->
https://github.com/alexchilton/genai4good (our Zindi technical assessment solution, MIT licence) [CHECK: the repo is private today; it must be public before submission]
<!-- end -->

### CVs

One per member, PDF, at most 5 MB. Tanmay's CV: received 2026-11-24 (1 page, 46 KB; kept outside the repo). [CHECK: Alex's CV PDF to pick]

### Team roles

<!-- section: roles 2000 -->
Project Lead: Alex Chilton. Owns the plan, the contact with the Mobility Department and the delivery in each phase; chairs a short weekly review of progress and risks.
AI Engineer: Alex Chilton. Designs the plan-execute-check-write loop, the prompts and model choice, the integration into GENIE.AI's ChatQnA, and the abstention and checker rules.
Data Engineer: Tanmay Mohan. Builds and maintains the connectors for schedules, GPS, traffic and complaint data, the transit fact store, data validation and freshness, and the PII redaction of complaints.
QA Engineer: Tanmay Mohan. Owns the evaluation set of planner questions with expected answers, the regression gate that runs on every change, the paraphrase tests, and the Albanian and Serbian checks with the city's planners.
Both of us review each other's changes; no change ships without a passing gate.
<!-- end -->

## D. Solution Design (35%)

### System architecture diagram summary

<!-- section: diagram 500 -->
GENIE.AI (grey) provides login, gateway, web app, translation, text retrieval over ArangoDB and vLLM serving. We customise ChatQnA, dataprep and the web app (blue). A new transit evidence layer (orange) loads the city's route, GPS, traffic and complaint data, computes facts with typed operations, flags routes for review and checks every figure in an answer against those facts.
<!-- end -->

### High-level architecture

<!-- section: architecture 7000 -->
Components.
Native GENIE.AI: NGINX and Kong gateway with Keycloak single sign-on; the Node.js backend; ArangoDB for chunks, vectors and graphs; TEI embedding and reranker; vLLM serving; translation; OpenTelemetry with Grafana.
Customised GENIE.AI: ChatQnA gets a second route, the fact tool, beside its text retrieval route, and a planner prompt; dataprep gets a transit label taxonomy (route, stop, neighbourhood, complaint theme) for complaint text; the Vue web app gets a review-flag view and evidence links that open the source record.
New: connectors, PII redaction, the transit fact store, the fact engine, the flag job, the number and citation checker, and the evaluation gate.

Data pipeline and storage.
Connectors read the city's sources read-only on a schedule: route and schedule data (GTFS, or operator exports converted to GTFS), GPS vehicle positions, traffic counts from the Traffic Monitoring Platform and IoT Hub, and complaint and service-request exports.
Each load is validated (schema, ranges, time coverage), versioned and timestamped; a failed load keeps the previous version and is reported, never half-applied.
Complaints pass through PII redaction (names, phone numbers, addresses below street level) before anything is stored or indexed.
The stop and route network is stored as a graph in ArangoDB, which GENIE.AI already runs; time-indexed tables (scheduled and observed running times, traffic counts) sit beside it.
Complaint text is chunked, labelled and embedded by GENIE.AI's dataprep so it can be retrieved by meaning as well as by stop and route.

Models.
LLM: an Apache-2.0 model served by vLLM. Our assessment model, MiniCPM5-2B fine-tuned with LoRA on agent traces, is Apache-2.0 and can be used in the pilot; in the sprint we compare it with a larger Apache-2.0 model sized to the city's GPU on the agreed planner questions.
Embedding and reranker: GENIE.AI's defaults (bge-large-en-v1.5 and bge-reranker-v2-m3), on English text after GENIE.AI's translation step.
Translation: GENIE.AI's translation stage between Albanian or Serbian and English; route, stop and place names are protected from translation [CHECK: GENIE.AI's coverage of Albanian and Serbian, to test in the sprint].

Request flow.
1. The planner signs in through Keycloak; only the planner role can query the transit layer.
2. The question is translated to English if needed.
3. Plan: the model returns up to a few typed operations (for example: filter stops by neighbourhood, compute weekday headway by hour, count complaints by route and month). A JSON schema limits every field to values the fact store knows, so a plan cannot name a route, column or operation that does not exist.
4. Execute: the fact engine runs the plan in Python and returns numbered facts, each with its source, record and time window.
If the question needs complaint text, ChatQnA's native retrieval and reranking add the top passages.
If no typed operation covers the question, a code agent writes Python that runs in a separate sandboxed process with a time limit, fixed seeds and a frozen date; a value counts only if the code prints it.
5. Write: the model writes the answer from the numbered facts only.
6. Check: every number in the draft must match a fact; a sentence that fails is redrafted once, then removed. Every claim carries a link to its source record.
7. If the facts cannot answer the question, the assistant says what is missing (for example: no GPS data for that line before May) instead of guessing, using GENIE.AI's abstention setting.
8. The answer is translated back and shown with its evidence links.

Route-review flags.
A scheduled job, with no language model, recomputes the flags after each data load: stops where observed running times differ from the schedule beyond a threshold; residential areas (from address or building data the city supplies) beyond walking distance of a stop with a frequent service in the peak; and rising complaint clusters on one route or stop.
Thresholds are configuration agreed with the planners.
Each flag lists its evidence and threshold, and the planner can ask the assistant follow-up questions about it.

Design choices.
Compute, then write: transit questions are mostly about numbers, and models are unreliable at counting and arithmetic; computed facts make the answer as reliable as the data.
Typed plans first: the model chooses among operations, which keeps most execution safe and predictable; the sandboxed code agent covers the rest and its results pass the same checker.
Small local model: the reasoning lives in the fact engine, so a small model is enough to plan and write. This keeps hardware and running costs low for the city.
GENIE.AI as the base: the city gets single sign-on, translation, retrieval, monitoring and a maintained open-source platform; we add one tool route instead of a parallel system.

Accuracy and reliability.
In the sprint we agree with the Mobility Department on a set of real planner questions with expected answers and source records.
Every change runs this set in CI and must not lower accuracy; we report accuracy, abstention rate and checker interventions per release.
Temperature 0 and fixed seeds make answers repeatable.
Each answer shows data freshness, so a planner knows how current the evidence is.
We used the same method in the technical assessment: a regression gate on every change, with each result recorded.

Security.
Everything runs on the municipality's servers; no data goes to an outside API.
Access is through Keycloak roles; connectors have read-only credentials; complaint text is redacted before storage.
Every query, plan, fact and answer is logged for audit, with access to the log limited to administrators.
Model-written code runs only in the sandboxed worker, with read-only access to the fact store and no network access in the pilot deployment; every run is logged.

Stability.
Services run as containers under GENIE.AI's Docker Compose or Swarm deployment, with its health checks and OpenTelemetry traces for each step.
If the LLM is unavailable, the flags and their evidence remain available, because they do not need a model.
A failed data load keeps the last good version and raises an alert.
Model swaps need no code change: the model is a configuration value, and the evaluation gate measures any new model before it is used.
<!-- end -->
