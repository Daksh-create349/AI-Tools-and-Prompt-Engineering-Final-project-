# CityCare sanitation routing and triage policy

Case Study 137, Variant B. This policy applies to invented sanitation complaints for the Indore academic prototype. **All departments, desks and officer queues named here and in the CSV are hypothetical units.** The CSV expresses proposed ownership for the prototype.

## Classification

Classify the service action supported by the complaint. Interpret meaning across languages, including mixed-language or transliterated text. Use positive descriptions and stated facts as evidence. Ignore negated, hypothetical and quoted background conditions when they do not describe the current incident. Preserve reported uncertainty and distinguish a symptom from its confirmed source. An odour alone, standing water of unknown origin or a bare demand for action may need clarification.

- Match one issue to the most specific applicable row in [routing_rules.csv](../data/routing_rules.csv). An AI-suggested label must match a CSV code and its classification rule, with a supporting phrase or faithful paraphrase. Unmapped, unsupported or equally plausible competing labels resolve to `unclassified`.
- A reported missed pickup or unemptied designated bin goes to collection. A reported dumped pile at an undesignated site goes to cleanup. Scattered litter without a reported pile or collection fault goes to street cleansing. Explicit discarded sharps or other qualifying hazardous waste takes precedence over a generic waste label for the same item.
- Use the identified asset to distinguish stormwater drains, sewer networks, septic systems and public toilet facilities. A public toilet with a dirty floor or faulty fixture stays with toilet operations. An identified upstream sewer or septic failure is classified by that source. If the source matters and remains unclear, use `unclassified`.
- Treat secondary symptoms as context when the main service issue is established. For example, rats around a named dumped pile support the hazard assessment of that dumping report. A distinct, independently described pest problem becomes its own issue.
- When one complaint clearly describes multiple independent issues, create one proposed ticket per issue, retain the shared complaint ID and assess each on its own evidence. Present the highest issue urgency as the complaint summary, using the reason from the earliest-described issue at that level when tied. If the issues cannot be distinguished, use one `unclassified` ticket for officer clarification.

These distinctions link the report to a specific service action and preserve uncertainty when the available text could send an officer to the wrong unit.

## Urgency decision

Evaluate from **critical** down to **low** and select the first supported level. Consider the reported immediacy, severity, exposure, spread and loss of essential access. The same criteria apply to every category, language and ward. Use the location only as evidence of a relevant condition, such as sewage spreading into an occupied classroom. A ward number, the language used, or emphasis such as “urgent” carries no urgency weight by itself.

| Level | Assign when |
| --- | --- |
| `critical` | The report describes an active or imminent threat of death, serious injury or widespread hazardous exposure. Examples include a person trapped in a manhole or sewage actively entering a drinking-water source in use. Treat a concrete report of such a threat as provisional critical even when details need immediate verification. |
| `high` | The report describes a current, substantial exposure or serious service disruption without a supported critical trigger. Examples include sewage spreading across a busy footpath, exposed sharps reachable by children, or closure of the only usable public toilet at an occupied facility with no reported alternative. |
| `medium` | The issue has a concrete but contained service impact, limited disruption, or evidence that it is recurring or worsening without substantial ongoing exposure. Examples include repeated missed collections with bagged waste accumulating or a blocked drain causing shallow ponding away from a public walkway. A report too vague to judge severity also receives provisional medium and goes to an officer, unless concrete facts support high or critical. |
| `low` | The report describes a localized nuisance or minor defect with limited impact and provides enough detail to assess it. Examples include a few wrappers at a park corner or one faulty stall where other stalls remain usable. Use this level only when the reported facts support routine handling. |

Critical and high distinguish immediate severe threats from substantial harm that warrants priority handling. Medium covers service failures that need attention and gives vague reports a reviewable provisional priority. Low permits ordinary queueing for clearly minor issues. Missing location alone leaves the supported urgency intact.

Every proposed and officer-confirmed urgency decision carries **one plain-text sentence on one line** in `urgency_reason`. Name the reported condition that triggered the level, using only details from that issue. For example, “The complaint reports sewage spreading across a busy footpath.” For provisional medium, tie the missing evidence to the report, such as “The complaint reports standing water but gives no detail about depth or public exposure.” Do not invent confirmation, injuries, affected population, duration, water quality or locations. A blank, multiline, unsupported or level-inconsistent reason requires correction and officer review before field routing or reply release. Concrete high or critical cues still reach the duty officer immediately.

## Sensitive cases

Set a sensitivity flag and identify the trigger when the text describes any of the following:

- Reported injury, death, entrapment, forced or unsafe sewer or septic work, or another credible threat of serious harm.
- Suspected drinking-water contamination, an illness cluster, or suspected infectious or chemical waste.
- An explicit exposure or safeguarding concern involving children, dependent people or occupants of a school, care facility or health facility.
- A named allegation of misconduct, discrimination, harassment or violence, or personal identifiers and sensitive health details.

Sensitivity controls review and visibility. It never raises or lowers urgency by itself. For example, a private allegation may require restricted handling while its sanitation impact remains low. Restrict the original text to authorized review and use only the minimum necessary redacted details in the working ticket or reply. In this synthetic pilot, unexpected real personal data must be withheld from model input. These checks protect residents and workers and let officers verify exceptional reports before acting.

## Deterministic routing and escalation

Look up `category_code` by exact match in the CSV for the **proposed department**. Determine the **current queue** by applying the following rules in order and taking the first match. Retain all applicable flags even when only one queue owns the ticket.

1. **Critical or high.** Send to the Sanitation Duty Officer immediately for critical and with priority for high. Include the proposed department, reported evidence, location status and remaining flags. The officer checks safety and coordinates the appropriate field or emergency handoff in the exercise. The prototype uses simulated handoffs.
2. **Sensitive.** Send remaining sensitive cases to the Restricted Officer Review Queue. When rule 1 also applies, the duty officer receives the case under restricted access.
3. **Unclassified, unresolved location or failed validation.** Send to the Central Sanitation Triage Desk. Keep the proposed department if the classification is supported. The desk requests the specific missing detail, resolves an ambiguous report or corrects unsupported fields and reruns the decision.
4. **All other cases.** Assign to the CSV department queue for routine officer review. A proposed owner is a routing decision, with field handoff and reply release subject to officer approval.

Use a reported location if it provides a dispatchable site, such as a usable address, uniquely identifiable facility or clear landmark and nearby reference. A missing ward is acceptable with a dispatchable site. Keep the ward unknown unless stated or resolved through a documented, unambiguous prototype lookup. Blank, conflicting and too-broad locations are unresolved. Preserve the resident’s wording, leave unresolved coordinates or ward fields blank, and request a landmark or address. High and critical reports are escalated without waiting for a better location.

Treat speculation and model-added details as unsupported. A resident’s concrete report can support provisional triage without independent confirmation. If an unsupported field is needed for a decision, clear it and apply the clarification path, or use the priority path when supported by the remaining evidence. An officer records any change to the route or urgency with its basis, approves the revised draft before release and retains the original decision for audit. Log the rule version, category and routing IDs, supported evidence, urgency and one-line reason, flags, proposed department, current queue and officer action. Use a synthetic case ID and omit unnecessary personal details.

The ordering gives active hazards priority while preserving confidentiality and helping officers resolve gaps before dispatch. The risk-based rationale draws on WHO sanitation safety planning. Category boundaries, urgency thresholds and review queues are prototype design choices. [WHO sanitation safety planning manual](https://www.who.int/publications/b/31358)
