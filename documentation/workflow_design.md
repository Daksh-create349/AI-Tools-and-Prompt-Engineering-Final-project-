# CityCare workflow and architecture

Case Study 137, Variant B. The application covers Indore’s synthetic sanitation pilot at a planning scale of 3,500 grievances per month. React and TypeScript provide the resident and officer screens. FastAPI runs the versioned prompt chain, applies routing rules and records officer decisions in SQLite. Department names and queues are hypothetical. Approved replies appear in local ticket tracking. Field handoff is simulated.

## Diagrams

| Diagram | Editable source | Vector | Image |
| --- | --- | --- | --- |
| README grievance flowchart | [Mermaid](diagrams/readme_workflow.mmd) | [SVG](diagrams/readme_workflow.svg) | [PNG](diagrams/readme_workflow.png) |
| Four-stage workflow | [Mermaid](diagrams/workflow.mmd) | [SVG](diagrams/workflow.svg) | [PNG](diagrams/workflow.png) |
| System architecture | [Mermaid](diagrams/system_architecture.mmd) | [SVG](diagrams/system_architecture.svg) | [PNG](diagrams/system_architecture.png) |

Rounded terminals mark the start and outcomes, rectangles show processes, diamonds show decisions, and hexagons show human review.

## Why each stage is needed

| Stage | Justification |
| --- | --- |
| 1. Synthetic grievances | Register a case ID for an invented English, Hindi or Hinglish complaint. The intake gate holds unreadable input or unexpected personal data before model processing. The case ID connects every later decision to the original input. |
| 2. Classification and extraction of location and issue | Capture the issue, reported location and supporting text so a reviewer can check the result. Preserve missing locations and use the unclassified fallback when the issue is unclear. Extract low, medium, high or critical urgency with a complaint-supported, one-line reason. Record the sensitivity trigger separately. |
| 3. Fairness and format checks | Check the response schema, label, reported location, quoted evidence and urgency reason before automated output can drive a handoff. Apply the same criteria across languages and wards. Use matched variants offline to check consistency. Concrete high or critical cues alert the duty officer before technical retries or location clarification. |
| 4. Routed ticket with officer-approved draft reply | Use the CSV category mapping and policy precedence to assign a proposed department and current queue. Validate the draft for facts, tone, format and AI disclosure. Keep the handoff and reply on hold until an officer approves the exact version and confirms the route. Audit rejected and returned versions alongside approvals. |

## Why an officer intervenes

| Human checkpoint | Justification |
| --- | --- |
| Duty officer priority review | A supported high or critical cue needs timely review, including when a location or result is incomplete. The officer can escalate the simulated safety handoff and preserve restricted access for sensitive material. |
| Assigned officer reviews the case and route | The restricted officer checks non-priority sensitive content. Central triage resolves unclassified cases, unresolved locations and failed checks. The department officer confirms ordinary assignments. Officers record the reason for any correction and revalidate the affected fields. Cases blocked by unresolved facts stay on hold. |
| Officer reviews the exact reply version | The officer checks the facts, tone, disclosure, supported urgency and proposed routing, then records approval or rejection. Approval applies only to the reviewed draft version. A returned or edited version has to pass the affected gates and obtain fresh approval. |

## Retry, routing and audit rules

- **Retry once per submission.** A repairable model timeout or invalid response can trigger one automated retry with validation feedback when available. Keep the complaint ID and record the attempt. Substantive missing facts go to an officer. A retry never delays a priority alert. Exhausted or unrepairable failures stay blocked from handoff until an officer resolves them. An officer-led resubmission is a new audited revision with no release authority from the earlier version.
- **Queue precedence.** Use duty review for high or critical, then restricted review for other sensitive cases, then central triage for unclassified, unresolved-location or failed-validation cases, then department review. Preserve all flags. Clear unsupported fields and keep any supported proposed department. When a complaint describes separate issues, keep a shared complaint ID and route each issue on its own evidence. See the [routing policy](routing_policy.md) and [routing table](../data/routing_rules.csv).
- **Audit by case and version.** Record the gate and attempt outcomes, model and prompt versions when used, route and rule version, urgency evidence and one-line reason, flags, officer action, review time and reply version. The SQLite event log preserves decisions and reasons for overrides.
- **Offline fairness review.** Join recorded predictions to the manifest and frozen reference labels locally. For the reported 60-case audit, the labels were AI-assisted and approved by the project owner. Compare matched variants by language and ward and record differences for review. Held-out reference labels stay outside prompts. See the [dataset review](dataset_review.md) and [fairness audit](validation_fairness_audit.md).
