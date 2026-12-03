from typing import Any, Dict, List, Optional, TypedDict


class CareFlowAgentState(TypedDict):
    """
    Shared LangGraph State Contract with explicit field ownership:
    - Input/Context (owned by API caller / auth middleware): thread_id, organization_id, user_id, role_key, language, user_message
    - Guardrails (owned by guardrail_node): is_emergency, injection_detected, safety_warnings, sanitized_message
    - Routing (owned by supervisor_node): selected_agent, intent, routing_reason
    - RAG & Tools (owned by specialized agent node): citations, tool_results, draft_payload
    - HITL Approval (owned by approval_gate_node): requires_approval, approval_action_type, approval_request_id, approval_status
    - Output (owned by specialized agent / supervisor): final_response, provider_used
    """

    thread_id: str
    organization_id: str
    user_id: str
    role_key: str
    language: str
    user_message: str
    sanitized_message: str
    is_emergency: bool
    injection_detected: bool
    safety_warnings: List[str]
    intent: str
    selected_agent: str
    routing_reason: str
    citations: List[Dict[str, Any]]
    tool_results: Dict[str, Any]
    draft_payload: Optional[Dict[str, Any]]
    requires_approval: bool
    approval_action_type: Optional[str]
    approval_request_id: Optional[str]
    approval_status: Optional[str]
    provider_used: str
    final_response: str
