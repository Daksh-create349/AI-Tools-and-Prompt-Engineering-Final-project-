"""Mechanical contract gates and deterministic sanitation routing."""

import csv
import hashlib
import io
import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry

from prompts.render_prompt import PROMPT_DIR, VERSION, select_contract

from .security import check_untrusted_text

CATALOG = json.loads((PROMPT_DIR / VERSION / "contracts.schema.json").read_text(encoding="utf-8"))
URGENCY = ("low", "medium", "high", "critical")
DUTY = "Sanitation Duty Officer"
RESTRICTED = "Restricted Officer Review Queue"
TRIAGE = "Central Sanitation Triage Desk"
CONTACT = re.compile(r"[\w.+-]+@[\w.-]+\.\w+|(?:https?://|\bwww\.)|\b(?:\d[ -]?){10,}\b", re.I)
WARD = re.compile(r"\bCW-0[1-4]\b")
# A conservative notification only. These cues do not create an urgency prediction.
PRIORITY_CUE = re.compile(
    r"(?:fallen|trapped).{0,56}(?:open sewer|manhole)|"
    r"(?:सीवर|मैनहोल).{0,45}(?:गिर गया|फँसा|फंसा)|"
    r"(?:sewer|manhole).{0,45}(?:gir gaya|phans gaya|fansa)|"
    r"(?:sewage|sewer overflow).{0,48}(?:running into|entering).{0,35}drinking.water|"
    r"(?:septic tank|सेप्टिक टैंक).{0,100}(?:stopped answering|response nahi|जवाब नहीं)",
    re.I,
)
HINDI = re.compile(r"[\u0900-\u097f]")
UNSAFE_REPLY = re.compile(
    r"\b(?:within \d+|will (?:fix|resolve|dispatch|arrive|be fixed|be resolved)|"
    r"has been (?:dispatched|resolved|approved)|tomorrow|guaranteed|kal tak|bhej diya)\b|"
    r"(?:कल तक|घंटों में|भेज दिया|समाधान हो गया|गारंटी)", re.I,
)
NOTICES = {
    "english": {
        "pending_officer_review": "Thank you for your report. You can check the ticket for updates or share more details there.",
        "request_public_landmark": "Thank you for your report. Could you share a nearby public landmark?",
        "priority_officer_review": "Thank you for reporting this. Use your ticket to check for updates or share new details.",
    },
    "hindi": {
        "pending_officer_review": "जानकारी देने के लिए धन्यवाद। टिकट पर स्थिति देख सकते हैं या नई जानकारी भेज सकते हैं।",
        "request_public_landmark": "जानकारी देने के लिए धन्यवाद। क्या आप पास की कोई सार्वजनिक पहचान बता सकते हैं?",
        "priority_officer_review": "जानकारी देने के लिए धन्यवाद। टिकट पर स्थिति देखें या कोई नई जानकारी भेजें।",
    },
    "hinglish": {
        "pending_officer_review": "Jankari dene ke liye dhanyavaad. Ticket par status dekh sakte hain ya nayi details bhej sakte hain.",
        "request_public_landmark": "Jankari dene ke liye dhanyavaad. Kya aap paas ka koi public landmark bata sakte hain?",
        "priority_officer_review": "Jankari dene ke liye dhanyavaad. Updates dekhne ya nayi details bhejne ke liye ticket kholen.",
    },
}


class GateError(ValueError):
    """Safe machine-readable validation failure."""


class Conflict(ValueError):
    pass


class Missing(LookupError):
    pass


def validate(schema, value):
    if not Draft202012Validator(schema, registry=Registry()).is_valid(value):
        raise GateError("schema_validation_failed")


def contract(name, value):
    validate(select_contract(CATALOG, name), value)
    return value


def require(condition, code):
    if not condition:
        raise GateError(code)


def input_gate(case):
    contract("case_input", case)
    if issue := check_untrusted_text(case["complaint_text"]):
        raise GateError(issue)
    require(not CONTACT.search(case["complaint_text"]), "possible_personal_data")


def classification_gate(case, data):
    require(data["case_id"] == case["case_id"], "case_id_mismatch")
    issues = data["issues"]
    require([i["issue_id"] for i in issues] == [f"I{n}" for n in range(1, len(issues) + 1)],
            "invalid_issue_ids")
    text = case["complaint_text"]
    excerpts = [i["issue_evidence"] for i in issues]
    require(all(quote in text for quote in excerpts), "unsupported_issue_evidence")
    require(len(set(excerpts)) == len(excerpts), "duplicate_issue_evidence")


def aligned(case, classification, data):
    require(data["case_id"] == case["case_id"], "case_id_mismatch")
    require([i["issue_id"] for i in data["issues"]] == [i["issue_id"] for i in classification["issues"]],
            "invalid_issue_ids")


def extraction_gate(case, classification, data):
    aligned(case, classification, data)
    text = case["complaint_text"]
    for issue in data["issues"]:
        location = issue["location"]
        quotes = [issue["urgency_evidence"], *location["evidence"]]
        require(all(quote in text for quote in quotes), "unsupported_extraction_evidence")
        if location["ward"] is not None:
            require(set(WARD.findall(" ".join(location["evidence"]))) == {location["ward"]},
                    "unsupported_ward")
        if location["status"] == "dispatchable":
            require(any(re.sub(r"(?:pilot ward|पायलट वार्ड|CW-0[1-4]|[^\w])", "", quote, flags=re.I)
                        for quote in location["evidence"]), "non_dispatchable_location")
    top = max(data["issues"], key=lambda issue: URGENCY.index(issue["urgency"]))
    require(data["summary_issue_id"] == top["issue_id"], "invalid_summary_issue")


def sensitivity_gate(case, classification, data):
    aligned(case, classification, data)
    for issue in data["issues"]:
        codes = [trigger["code"] for trigger in issue["triggers"]]
        require(len(codes) == len(set(codes)), "duplicate_sensitivity_code")
        require(all(trigger["evidence"] in case["complaint_text"] for trigger in issue["triggers"]),
                "unsupported_sensitive_evidence")


def fairness_gate(assessment, data):
    require(data["case_ids"] == [assessment["case_id"]], "fairness_case_mismatch")
    issues = {i["issue_id"] for i in assessment["issues"]}
    require(all(f["case_id"] == assessment["case_id"] and
                (f["issue_id"] is None or f["issue_id"] in issues) for f in data["findings"]),
            "invalid_fairness_finding")


def merge_assessment(classified, extracted):
    return contract("main_output", {
        "case_id": classified["case_id"],
        "summary_issue_id": extracted["summary_issue_id"],
        "issues": [left | right for left, right in zip(classified["issues"], extracted["issues"], strict=True)],
    })


def reply_gate(context, reply, departments, *, automated):
    require((reply["case_id"], reply["reply_language"]) == (context["case_id"], context["reply_language"]),
            "reply_identity_mismatch")
    message = reply["message"]
    require(bool(HINDI.search(message)) == (context["reply_language"] == "hindi"), "reply_script_mismatch")
    require(
        not check_untrusted_text(message)
        and not CONTACT.search(message)
        and not UNSAFE_REPLY.search(message)
        and not any(department.casefold() in message.casefold() for department in departments),
        "unsafe_reply",
    )
    if automated:
        require(message == NOTICES[context["reply_language"]][context["next_step"]], "unsupported_reply_wording")


class RoutingRules:
    def __init__(self, path: Path):
        contents = path.read_bytes()
        self.version = hashlib.sha256(contents).hexdigest()
        self.rows = {}
        for row in csv.DictReader(io.StringIO(contents.decode("utf-8-sig"), newline="")):
            code = row["category_code"]
            if code in self.rows or not row["rule_id"] or not row["proposed_department"]:
                raise ValueError("Invalid routing CSV")
            self.rows[code] = row
        if set(self.rows) != set(CATALOG["$defs"]["category_code"]["enum"]):
            raise ValueError("Routing categories differ from v1 contracts")
        self.departments = {row["proposed_department"] for row in self.rows.values()}

    def decide(self, data):
        contract("routing_input", data)
        row = self.rows[data["category_code"]]
        department = row["proposed_department"]
        if data["urgency"] in {"critical", "high"}:
            queue = DUTY
        elif data["sensitive"]:
            queue = RESTRICTED
        elif (data["category_code"] == "unclassified" or data["location_status"] != "dispatchable"
              or data["validation_failed"] or data["fairness_review_required"]):
            queue = TRIAGE
        else:
            queue = department
        return contract("routing_output", {
            "case_id": data["case_id"], "issue_id": data["issue_id"],
            "proposed_department": department, "routing_rule_id": row["rule_id"], "current_queue": queue,
            "restricted_access": data["sensitive"], "release_status": "held_for_officer",
        })
