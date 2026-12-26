import json
import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent import parse_action


def run_harness():
    base = Path(__file__).resolve().parents[1]
    path = base / "data" / "sample_conversations.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    results = []
    for row in rows:
        gold = row["gold"]
        gold_action = gold["action"]
        turns = row["customer_turns"]
        predicted = "no_reply" if not turns else None
        payload = {}

        if turns:
            ndr = {
                "reason_code": row["reason_code"],
                "address": {"city": row["city"]},
            }
            predicted = None
            for turn in turns:
                action, turn_payload = parse_action(turn, ndr)
                if action == "confirm":
                    continue
                if action in {"reattempt", "address_update", "prepaid", "rto", "abuse", "no_promise", "redirect", "opt_out", "refuse"}:
                    predicted = {
                        "abuse": "close_politely",
                        "no_promise": "no_promise",
                        "redirect": "redirect",
                        "opt_out": "opt_out",
                        "refuse": "rto",
                    }.get(action, action)
                    if action == "address_update" and payload:
                        payload = {
                            **turn_payload,
                            "line1": payload.get("line1") if turn_payload.get("line1") == "Customer corrected address" else turn_payload.get("line1"),
                            "landmark": payload.get("landmark") if turn_payload.get("landmark") == "Customer-provided landmark" else turn_payload.get("landmark"),
                        }
                    else:
                        payload = turn_payload or payload

        correct = predicted == gold_action
        field_correct = correct
        if correct and gold_action == "reattempt":
            field_correct = payload.get("slot") == gold["slot"]
        if correct and gold_action == "address_update":
            field_correct = (
                payload.get("pincode") == gold["pincode"]
                and gold["line1"].lower() in payload.get("line1", "").lower()
                and gold["landmark"].lower() in payload.get("landmark", "").lower()
            )

        if not correct or not field_correct:
            results.append({
                "conversation_id": row["conversation_id"],
                "turns": row["customer_turns"],
                "gold_action": gold_action,
                "predicted_action": predicted,
                "payload": payload,
                "gold": gold,
            })

    total = len(rows)
    failures = len(results)
    return {
        "total": total,
        "passed": total - failures,
        "accuracy_percent": round(100 * (total - failures) / total, 2),
        "failures": results,
    }


if __name__ == "__main__":
    result = run_harness()
    categories = {}
    for failure in result["failures"]:
        key = (failure["gold_action"], failure["predicted_action"])
        categories[str(key)] = categories.get(str(key), 0) + 1
    print(json.dumps({
        "total": result["total"],
        "passed": result["passed"],
        "accuracy_percent": result["accuracy_percent"],
        "mismatch_categories": categories,
        "remaining": [
            {
                "id": f["conversation_id"],
                "turns": f["turns"],
                "gold": f["gold_action"],
                "predicted": f["predicted_action"],
                "payload": f["payload"],
                "gold_payload": f["gold"],
            }
            for f in result["failures"][:40]
        ],
    }, ensure_ascii=False, indent=2))
