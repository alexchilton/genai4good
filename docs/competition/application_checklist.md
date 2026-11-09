# What our application still needs (Pristina transit)

Written 2026-11-09 from the files in this folder: Official Rules, FAQ, info slides, landing page, the Pristina use case and the GENIE.AI docs (`genie/`).
Deadline for everything: **13 December 2026, 23:59 EST**. Incomplete or late applications are not reviewed.

## 1. The two required parts

| Part | Where | State |
|---|---|---|
| Technical assessment | Zindi | in progress: v28 0.4719 scored; v31-v33 candidates; 2 final submissions to select |
| Narrative proposal | IEEE Funding Portal, https://www.grantinterface.com/Home/Logon?urlkey=ieeecorporate | **not started** |

The proposal questions are visible only inside the portal: create an account, Apply, find "GenAI for Good Challenge", then Preview.
Nobody has done this yet, so the questions are not in this repo. Step 1 is to open Preview and save the questions here.

## 2. Facts the proposal must contain (from the rules and FAQ)

- **Every team member's first and last name and email**; at least two members, all 18+, informal team (no company), one team per person (Rules 7, 8).
- **One use case**: Pristina, Transit Route Planning AI Assistant (Rules 6, 7).
- **Built on GENIE.AI**, "required for all teams" (FAQ; landing page): an on-premises RAG assistant (OPEA microservices; embedding, ArangoDB retrieval, reranker, LLM, translation; vLLM/TEI serving; Vue front end). Other tools are allowed if their licences qualify.
- **Licences**: our code is released under Apache 2.0; incorporated code, models and data must be Apache 2.0, MIT or similar permissive, non-copyleft (Rules 9; FAQ "What is considered open-source?"). Closed-source parts only with a stated justification.

## 3. What the panel scores (the same four criteria in every phase)

| Criterion | Weight | What it asks | What we can point to |
|---|---|---|---|
| Technical Approach | 35% | feasibility, method, appropriate use of data and technology | the Zindi pipeline: Python computes facts from GTFS/NeTEx/tables, a small local model writes, every number checked, evidence cited, refusals when data is missing; the Zindi score |
| Impact Potential | 25% | value of deployment; responsible, inclusive, open-source design | route-review time; underserved new neighbourhoods; human-in-the-loop (the use case's own MVP); Albanian/Serbian/English |
| Use Case Alignment | 20% | understanding of Pristina's problem | the MVP list in the use-case brief, one to one: evidence retrieval over routes, schedules, traffic and complaints; summaries with source links; route-review flags; planners decide |
| Team Capability | 20% | expertise, experience, readiness to work with the city | Alex (industry ML/AI engineering), the teammate and their professor (academic transport work), GENIE.AI/vLLM experience |

## 4. Open questions for us (not answered by any saved document)

1. **The model's licence.** `qwen2.5:3b` (and so `qwen2.5-3b-trim`) is under the **Qwen Research License**, not Apache/MIT (checked on its Hugging Face card, 2026-11-09).
   The Zindi rules allow "openly available pretrained models" whose weights keep their own licence, so the assessment is fine; but a city pilot under a research-only licence conflicts with the challenge's open-source requirement.
   Apache-2.0 options under 3B: Qwen3-1.7B, Qwen2.5-1.5B-Instruct. Larger Apache models (e.g. the Qwen3 family) are possible for the prototype, which has no 3B limit.
   The proposal should name an Apache-licensed model for the prototype.
2. **Who writes the proposal**, and who is the team leader (awards go to individuals or the team leader).
3. **The professor's role**: a team member (then listed with name and email, and on no other team) or an outside adviser.
4. **Employer rules**: Rules section 4 asks entrants to check their employer's policies on participating.
5. The live Q&A on **19 November, 11:00 ET** (Zoom registration: https://ieee.zoom.us/webinar/register/WN_OeAlpfPnSLSmPu1P7SjckA) can answer 1 and 3.

## 5. After 13 December

Zindi top 100 to panel; up to 20 semi-finalists notified in early February 2027 (slides; the Zindi page says before 28 February).
Semi-finalists do workshops and a revised proposal; 9 finalists get USD 10,000 each for a prototype; 3 winners get up to USD 30,000 each to pilot through 31 December 2027.
