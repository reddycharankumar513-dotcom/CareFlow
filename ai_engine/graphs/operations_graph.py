"""Operational specialists execute authorized deterministic tools; no model claims."""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

ROLE_CARDS = [
    {
        "key": "supervisor",
        "responsibility": "Route typed operational requests and consolidate verified tool results",
        "tools": ["route"],
        "reads": ["request intent"],
        "writes": ["run trace"],
        "approval": "Cannot approve clinical or purchase actions",
        "prohibited": ["arbitrary SQL", "permission overrides"],
        "on_error": "Abort and roll back transaction",
    },
    {
        "key": "appointment",
        "responsibility": "Read schedules and calculate live available slots",
        "tools": ["appointment_summary", "find_slots"],
        "reads": ["authorized appointments", "doctor schedules"],
        "writes": [],
        "approval": "Bookings require explicit form confirmation",
        "prohibited": ["invented availability", "autonomous booking"],
        "on_error": "Return a clear conflict or unavailable schedule",
    },
    {
        "key": "inventory",
        "responsibility": "Aggregate usable batch stock and detect threshold and expiry conditions",
        "tools": ["inventory_summary"],
        "reads": ["tenant medicines and batches"],
        "writes": [],
        "approval": "Stock mutations require pharmacist permission and explicit confirmation",
        "prohibited": ["prescribing", "automatic substitutions"],
        "on_error": "Abort without changing stock",
    },
    {
        "key": "notification",
        "responsibility": "Create and resolve deduplicated linked in-app stock notices",
        "tools": ["scan_inventory"],
        "reads": ["inventory conditions"],
        "writes": ["tenant stock notices"],
        "approval": "No external messages are sent",
        "prohibited": ["unconfirmed delivery claims", "PHI in previews"],
        "on_error": "Roll back notice changes",
    },
    {
        "key": "procurement",
        "responsibility": "Suggest replenishment quantities and create review requests",
        "tools": ["draft_reorder"],
        "reads": ["usable stock and reorder thresholds"],
        "writes": ["pending review request"],
        "approval": "Separate authorized staff review is mandatory",
        "prohibited": ["supplier dispatch", "purchases", "financial commitments"],
        "on_error": "Retain no partial draft",
    },
]


class OperationsState(TypedDict, total=False):
    task: str  # owned by API
    result: dict  # tool nodes, no patient records
    trace: list[dict]  # supervisor and specialists


def build_operations_graph(tools):
    def supervisor(state):
        return {
            "result": {},
            "trace": [
                {"agent": "supervisor", "status": "routed", "detail": state["task"]}
            ],
        }

    def node(name):
        def execute(state):
            result = tools[name](state["task"])
            return {
                "result": {**state.get("result", {}), name: result},
                "trace": [
                    *state.get("trace", []),
                    {
                        "agent": name,
                        "status": "skipped" if result.get("skipped") else "completed",
                        "detail": result.get("summary", "Verified tool execution"),
                    },
                ],
            }

        return execute

    g = StateGraph(OperationsState)
    g.add_node("supervisor", supervisor)
    for name in ["appointment", "inventory", "notification", "procurement"]:
        g.add_node(name, node(name))
    g.add_edge(START, "supervisor")
    g.add_edge("supervisor", "appointment")
    g.add_edge("appointment", "inventory")
    g.add_edge("inventory", "notification")
    g.add_edge("notification", "procurement")
    g.add_edge("procurement", END)
    return g.compile()
