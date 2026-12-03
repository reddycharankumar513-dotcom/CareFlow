"""Read-only operational handoff from the health assistant to real authorized tools."""

import re

from ai_engine.assistant import safety
from ai_engine.graphs.operations_graph import build_operations_graph

from app.services.operations import appointments_query, inventory_rows


def operational_reply(db, ctx, message):
    if safety({"message": message})["is_emergency"]:
        return None
    text = message.lower()
    appointment_intent = any(
        w in text for w in ["appointment", "doctor availability", "book a doctor", "consultation slot"]
    )
    stock_intent = any(w in text for w in ["pharmacy", "stock", "medicine availability", "inventory", "reorder"])
    notification_intent = "notification" in text or "alert" in text
    if not (appointment_intent or stock_intent or notification_intent):
        return None
    summaries = []
    links = []

    def skipped():
        return {"skipped": True, "summary": "Not requested or outside current permissions"}

    def appointment(_):
        if not appointment_intent:
            return skipped()
        if not ctx.can("appointments:read"):
            summaries.append("Your role does not have appointment access.")
            return skipped()
        appointments = db.scalars(appointments_query(ctx)).all()
        confirmed = sum(a.status == "confirmed" for a in appointments)
        summaries.append(
            f"There are {confirmed} confirmed appointments in your authorized view. Open Appointments to select a doctor, check live slots, and explicitly confirm a booking."
        )
        links.append({"label": "Open appointments and live slots", "href": "/appointments"})
        return {"confirmed": confirmed, "summary": "Live authorized appointment records checked"}

    def inventory(_):
        if not stock_intent:
            return skipped()
        if not ctx.can("pharmacy:read"):
            summaries.append("Your role does not have pharmacy access.")
            return skipped()
        rows = inventory_rows(db, ctx)
        stop = {
            "pharmacy",
            "stock",
            "medicine",
            "medicines",
            "availability",
            "inventory",
            "reorder",
            "check",
            "show",
            "what",
            "the",
            "for",
            "and",
            "please",
            "available",
            "have",
            "you",
            "how",
            "much",
            "there",
            "any",
            "of",
            "is",
        }
        tokens = [w for w in re.findall(r"[a-z0-9-]+", text) if len(w) >= 3 and w not in stop]
        matches = [
            r
            for r in rows
            if not tokens or any(w in f"{r['name']} {r['generic_name']} {r['sku']}".lower() for w in tokens)
        ]
        if not matches:
            summaries.append(
                "No matching medicine was found in your organization's catalogue. No medicine substitution or prescription has been made."
            )
        for row in matches[:8]:
            summaries.append(
                f"{row['name']} at {row['pharmacy']}: {row['available']} usable units; threshold {row['reorder_level']}; {row['expiring']} units expire within 60 days. Expired stock is excluded."
            )
            links.append(
                {
                    "label": f"View {row['name']} stock",
                    "href": f"/pharmacy?medicine={row['medicine_id']}&pharmacy={row['pharmacy_id']}",
                }
            )
        return {"matching_items": len(matches), "summary": "Usable batch stock checked; no stock was deducted"}

    def notification(_):
        if not notification_intent:
            return skipped()
        # Same audience and ownership filter as the notification center.
        from app.api.v1.operations import notices as list_all_notices

        unread = [notice for notice in list_all_notices(ctx, db) if notice["status"] == "unread"]
        summaries.append(f"You have {len(unread)} unread linked in-app notices. No external messages have been sent.")
        links.append({"label": "Open stock and appointment notifications", "href": "/notifications"})
        return {"unread": len(unread), "summary": "Only authorized notice audiences were read"}

    result = build_operations_graph(
        {
            "appointment": appointment,
            "inventory": inventory,
            "notification": notification,
            "procurement": lambda _: skipped(),
        }
    ).invoke({"task": "assistant_read_only"})
    return {
        "response": "\n\n".join(summaries),
        "selected_agent": "operations_supervisor",
        "links": links,
        "agent_trace": result["trace"],
        "sources": [],
        "is_emergency": False,
    }
