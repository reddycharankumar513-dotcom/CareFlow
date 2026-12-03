from typing import Any, Dict

from ai_engine.agents.role_cards import AGENT_ROLE_CARDS
from ai_engine.guardrails.safety import detect_emergency, detect_prompt_injection, mask_pii_for_external_llm
from ai_engine.supervisor.state import CareFlowAgentState
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

_CHECKPOINTER = MemorySaver()


def _select_provider() -> str:
    # No provider is invoked by this deterministic implementation.
    return "deterministic_fallback"


def guardrail_node(state: CareFlowAgentState) -> Dict[str, Any]:
    msg = state["user_message"]
    inj, patterns = detect_prompt_injection(msg)
    is_emg = detect_emergency(msg)
    warnings = list(state.get("safety_warnings") or [])
    if inj:
        warnings.append(f"Prompt injection pattern blocked: {len(patterns)} rule(s) matched.")
    if is_emg:
        warnings.append("EMERGENCY_ESCALATION_TRIGGERED")
    return {
        "sanitized_message": mask_pii_for_external_llm(msg),
        "injection_detected": inj,
        "is_emergency": is_emg,
        "safety_warnings": warnings,
        "provider_used": _select_provider(),
    }


def route_after_guardrail(state: CareFlowAgentState) -> str:
    if state["injection_detected"]:
        return "compliance_block"
    if state["is_emergency"]:
        return "emergency_escalation"
    return "supervisor"


def compliance_block_node(state: CareFlowAgentState) -> Dict[str, Any]:
    return {
        "intent": "security_policy_violation",
        "selected_agent": "compliance",
        "routing_reason": "Prompt injection or privilege escalation attempt intercepted by guardrails.",
        "requires_approval": False,
        "final_response": (
            "Security Guardrail: Your request appears to contain instructions attempting to bypass CareFlow "
            "permissions or clinical safety boundaries. This attempt has been logged for compliance review."
        ),
    }


def emergency_escalation_node(state: CareFlowAgentState) -> Dict[str, Any]:
    lang = state.get("language", "en")
    banners = {
        "en": (
            "URGENT EMERGENCY ALERT: Your message mentions critical symptoms. Do NOT wait for routine chat — "
            "call 108 / RACC ICU Emergency Desk (+91-883-244-0108) or proceed to the nearest Emergency Room immediately. "
            "Emergency intake has been flagged for the duty doctor without any payment gate."
        ),
        "te": (
            "అత్యవసర హెచ్చరిక: మీ సందేశంలో అత్యవసర లక్షణాలు ఉన్నాయి. దయచేసి వెంటనే 108కు కాల్ చేయండి లేదా "
            "సమీపంలోని RACC ICU ఎమర్జెన్సీ విభాగానికి వెళ్లండి (+91-883-244-0108). డ్యూటీ డాక్టర్‌కు తక్షణ సమాచారం పంపబడింది."
        ),
        "hi": (
            "आपातकालीन चेतावनी: आपके संदेश में गंभीर लक्षण हैं। कृपया तुरंत 108 पर कॉल करें या "
            "नज़दीकी RACC ICU इमरजेंसी विभाग (+91-883-244-0108) में जाएँ। ड्यूटी डॉक्टर को तुरंत सूचित किया गया है।"
        ),
    }
    return {
        "intent": "emergency_escalation",
        "selected_agent": "emergency_coordination",
        "routing_reason": "Emergency red-flag keywords detected; bypassing routine flow for immediate escalation.",
        "requires_approval": False,
        "final_response": banners.get(lang, banners["en"]),
    }


def supervisor_node(state: CareFlowAgentState) -> Dict[str, Any]:
    text = state["user_message"].lower()
    if any(k in text for k in ["discharge", "clinical note", "soap", "summary", "prescri"]):
        agent, intent = "clinical_documentation", "clinical_documentation_draft"
    elif any(k in text for k in ["icu", "ventilator", "spo2", "nursing task", "handover"]):
        agent, intent = "icu_workflow", "icu_operations_summary"
    elif any(k in text for k in ["medicine", "pharmacy", "batch", "expiry", "stock"]):
        agent, intent = "pharmacy", "pharmacy_inventory_check"
    elif any(k in text for k in ["bill", "invoice", "payment", "gst", "discount", "razorpay"]):
        agent, intent = "billing", "billing_and_invoice"
    elif any(k in text for k in ["insurance", "claim", "preauth", "cashless"]):
        agent, intent = "insurance", "insurance_claim_support"
    elif any(k in text for k in ["lab", "test", "cbc", "troponin", "sample", "report"]):
        agent, intent = "diagnostic", "diagnostic_status"
    elif any(k in text for k in ["appointment", "book", "doctor slot", "queue", "token"]):
        agent, intent = "appointment", "appointment_assistance"
    elif any(k in text for k in ["supplier", "purchase order", "quotation", "procure"]):
        agent, intent = "procurement", "procurement_workflow"
    elif any(k in text for k in ["shift", "leave", "attendance", "payroll", "hr"]):
        agent, intent = "hr", "hr_operations"
    elif any(k in text for k in ["analytics", "revenue", "occupancy", "kpi"]):
        agent, intent = "analytics", "operational_analytics"
    elif any(k in text for k in ["audit", "compliance", "consent", "security"]):
        agent, intent = "compliance", "compliance_review"
    else:
        agent, intent = "patient_support", "general_support_and_faq"

    return {
        "intent": intent,
        "selected_agent": agent,
        "routing_reason": f"Supervisor routed intent '{intent}' to '{agent}' agent.",
    }


def specialist_agent_node(state: CareFlowAgentState) -> Dict[str, Any]:
    agent_key = state["selected_agent"]
    card = AGENT_ROLE_CARDS[agent_key]
    citations = state.get("citations") or []
    tool_results = state.get("tool_results") or {}
    lang = state.get("language", "en")

    requires_approval = agent_key in {"clinical_documentation", "billing", "insurance", "procurement", "pharmacy"} and any(
        w in state["user_message"].lower()
        for w in ["draft", "create", "submit", "approve", "discount", "order", "discharge", "claim"]
    )
    approval_action = f"{agent_key}.human_review" if requires_approval else None

    citation_note = ""
    if citations:
        titles = ", ".join(c["title"] for c in citations)
        citation_note = f" Citations: [{titles}]."

    disclaimer = ""
    if agent_key in {"clinical_documentation", "patient_support", "diagnostic", "icu_workflow"}:
        disclaimer = " [Safety Notice: AI output is informational/draft only and is NOT a confirmed diagnosis or medical order.]"

    lang_prefix = {"en": "", "te": "[తెలుగు సహాయకుడు] ", "hi": "[हिंदी सहायक] "}.get(lang, "")

    response = (
        f"{lang_prefix}{card.title} processed your request under role '{state['role_key']}'. "
        f"Context snapshot: {tool_results.get('summary', 'Ready')}.{citation_note}{disclaimer}"
    )
    if requires_approval:
        response += f" Action '{approval_action}' has been paused at the Human-in-the-Loop approval gate."

    return {
        "requires_approval": requires_approval,
        "approval_action_type": approval_action,
        "approval_status": "pending" if requires_approval else "not_required",
        "final_response": response,
    }


def build_careflow_graph():
    builder = StateGraph(CareFlowAgentState)
    builder.add_node("guardrail", guardrail_node)
    builder.add_node("compliance_block", compliance_block_node)
    builder.add_node("emergency_escalation", emergency_escalation_node)
    builder.add_node("supervisor", supervisor_node)
    builder.add_node("specialist_agent", specialist_agent_node)

    builder.add_edge(START, "guardrail")
    builder.add_conditional_edges(
        "guardrail",
        route_after_guardrail,
        {
            "compliance_block": "compliance_block",
            "emergency_escalation": "emergency_escalation",
            "supervisor": "supervisor",
        },
    )
    builder.add_edge("compliance_block", END)
    builder.add_edge("emergency_escalation", END)
    builder.add_edge("supervisor", "specialist_agent")
    builder.add_edge("specialist_agent", END)
    return builder.compile(checkpointer=_CHECKPOINTER)


CAREFLOW_GRAPH = build_careflow_graph()
