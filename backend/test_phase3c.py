"""End-to-end test for Phase 3C. The server must be running.

Run from the backend folder:  python test_phase3c.py
Takes a few minutes: every question type calls the local LLM.
"""

import time

import httpx

BASE = "http://127.0.0.1:8000"
client = httpx.Client(base_url=BASE, timeout=900)
failures = 0


def safe(text: str) -> str:
    return str(text).encode("ascii", "replace").decode()


def check(ok: bool, message: str) -> bool:
    global failures
    print(("[OK]   " if ok else "[FAIL] ") + message)
    if not ok:
        failures += 1
    return ok


def call(method: str, path: str, **kwargs) -> httpx.Response:
    response = client.request(method, path, **kwargs)
    if response.status_code >= 400:
        print(f"       {method} {path} -> {response.status_code}: {safe(response.text[:300])}")
    return response


def main() -> None:
    try:
        r = call("GET", "/api/documents")
    except httpx.ConnectError:
        print("[FAIL] Cannot reach the server. Start uvicorn first.")
        return
    docs = [d for d in r.json()["documents"] if d["status"] == "ready"]
    if not check(bool(docs), "found a ready document to generate from"):
        return
    doc = docs[0]
    print(f"       using document #{doc['id']}: {safe(doc['original_name'])}\n")

    plan = [
        ("mcq", 3), ("true_false", 2), ("short", 1), ("long", 1),
        ("fill_blank", 2), ("important", 2), ("flashcard", 3),
    ]
    ids: dict[str, list[int]] = {}
    for qtype, count in plan:
        start = time.time()
        r = call(
            "POST", "/api/questions/generate",
            json={"document_id": doc["id"], "question_type": qtype,
                  "count": count, "difficulty": "medium"},
        )
        if r.status_code != 200:
            check(False, f"generate {qtype}")
            continue
        questions = r.json()["questions"]
        check(len(questions) > 0, f"{qtype}: generated {len(questions)}/{count} in {time.time() - start:.0f}s")
        ids[qtype] = [q["id"] for q in questions]
        if questions:
            print("       e.g.", safe(questions[0]["question_text"][:110]))
        if qtype == "mcq":
            for q in questions:
                good = len(q["options"]) == 4 and sum(o["is_correct"] for o in q["options"]) == 1
                check(good, f"MCQ #{q['id']} has 4 options and exactly one correct answer")

    saveable = [i for t, lst in ids.items() if t != "flashcard" for i in lst]
    if saveable:
        r = call("POST", "/api/questions/save-batch", json={"question_ids": saveable})
        check(r.status_code == 200 and r.json()["saved"] == len(saveable), f"saved {len(saveable)} questions")

    r = call("GET", "/api/questions", params={"scope": "saved", "limit": 1000})
    saved = r.json()["questions"]
    check(len(saved) >= len(saveable), f"question bank lists {len(saved)} saved questions")
    r = call("GET", "/api/questions", params={"scope": "saved", "type": "mcq"})
    check(all(q["question_type"] == "mcq" for q in r.json()["questions"]), "filter by type works")
    r = call("GET", "/api/questions/topics")
    check(r.status_code == 200, f"topics: {[t['topic'] for t in r.json()['topics']]}")

    if ids.get("mcq"):
        r = call("POST", f"/api/questions/{ids['mcq'][0]}/regenerate")
        check(r.status_code == 200 and len(r.json()["options"]) == 4, "regenerate one MCQ")

    gradable = ids.get("mcq", []) + ids.get("true_false", [])
    if len(gradable) >= 2:
        r = call("POST", "/api/quizzes", json={"title": "Test quiz", "question_ids": gradable})
        if check(r.status_code == 200, "created quiz from saved questions"):
            quiz_id = r.json()["id"]
            r = call("GET", f"/api/quizzes/{quiz_id}")
            quiz = r.json()
            leaked = any("is_correct" in o for q in quiz["questions"] for o in q["options"])
            check(not leaked, "quiz payload does not reveal correct answers")

            bank = call("GET", "/api/questions", params={"scope": "saved", "limit": 1000}).json()["questions"]
            correct = {q["id"]: next(o["label"] for o in q["options"] if o["is_correct"]) for q in bank
                       if q["options"]}
            answers = []
            for i, q in enumerate(quiz["questions"]):
                label = correct[q["id"]]
                if i == len(quiz["questions"]) - 1:  # answer the last one wrong on purpose
                    label = next(o["label"] for o in q["options"] if o["label"] != label)
                answers.append({"question_id": q["id"], "selected_label": label,
                                "marked_for_review": i == 0})
            r = call("POST", f"/api/quizzes/{quiz_id}/submit", json={"answers": answers})
            result = r.json()
            expected = len(quiz["questions"]) - 1
            check(result.get("score") == expected,
                  f"quiz scored {result.get('score')}/{result.get('total')} (expected {expected})")
            check(all("explanation" in item for item in result.get("items", [])), "review includes explanations")
            r = call("GET", "/api/attempts")
            check(len(r.json()["attempts"]) >= 1, "attempt history stored")
    else:
        check(False, "not enough MCQ/True-False questions to build a quiz")

    r = call("GET", "/api/flashcards")
    cards = r.json()
    check(cards["stats"]["total"] >= len(ids.get("flashcard", [])), f"flashcards stored: {cards['stats']}")
    if cards["flashcards"]:
        card_id = cards["flashcards"][0]["id"]
        r = call("PUT", f"/api/flashcards/{card_id}/status", json={"status": "understood"})
        check(r.status_code == 200 and r.json()["status"] == "understood", "marked a card as understood")
        r = call("GET", "/api/flashcards")
        check(r.json()["stats"]["understood"] >= 1, "flashcard stats updated")
        call("POST", "/api/flashcards/reset")

    if ids.get("important"):
        qid = ids["important"][0]
        r = call("DELETE", f"/api/questions/{qid}")
        check(r.status_code == 200, "deleted a question")

    r = call("GET", "/api/dashboard")
    d = r.json()
    print(f"\n       dashboard: documents={d['documents']}, questions={d['questions']}, "
          f"attempts={d['attempts']}, flashcards={d['flashcards']}")
    check(d["documents"]["total"] >= 1 and d["questions"]["total"] >= 1 and d["attempts"]["total"] >= 1,
          "dashboard shows real data")

    print("\n" + ("ALL CHECKS PASSED" if failures == 0 else f"{failures} CHECK(S) FAILED"))


if __name__ == "__main__":
    main()