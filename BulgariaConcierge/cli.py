"""Command-line entry point.

    python cli.py                  # interactive chat loop
    python cli.py --run-tests      # run the 10 test prompts and print a summary
    python cli.py --offline ...    # use the scripted stand-in model (no API key)
    python cli.py --mermaid        # print the LangGraph as a Mermaid diagram
"""
from __future__ import annotations

import argparse
import json
import logging
import uuid
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-tests", action="store_true")
    ap.add_argument("--offline", action="store_true", help="scripted stand-in LLM (no API key needed)")
    ap.add_argument("--mermaid", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true", help="log every node transition / tool call to the console")
    a = ap.parse_args()

    logging.basicConfig(level=logging.INFO if a.verbose else logging.WARNING,
                        format="%(asctime)s %(name)s: %(message)s")
    for noisy in ("httpx", "httpx2", "mcp", "chromadb"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    from concierge.llm import llm_configured, set_llm_override
    if a.offline or not llm_configured():
        if not a.offline:
            print("No LLM configured in .env - using the offline scripted model.")
        from tests.scripted_llm import ScriptedChatModel
        set_llm_override(ScriptedChatModel())
    from concierge.graph import Concierge
    c = Concierge().setup()

    if a.mermaid:
        print(c.mermaid())
        return
    if a.run_tests:
        run_tests(c)
        return

    thread = uuid.uuid4().hex
    print(f"Bulgaria Travel Concierge (thread {thread[:8]}) - type 'exit' to quit")
    while True:
        try:
            q = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in {"exit", "quit", "bye"}:
            break
        if not q:
            continue
        r = c.chat(q, thread_id=thread)
        crit = r["critique"]
        badge = "blocked" if r["route"] == "blocked" else ("critique ✓" if crit and crit["pass"] else "critique ✗ (caveat)")
        print(f"\n[{r['route']} | {badge} | revisions {r['revision_count']} | tools {[o['tool'] for o in r['tool_outputs']]}]")
        print(f"Assistant: {r['answer']}")


def run_tests(c):
    cases = json.loads((Path(__file__).parent / "tests" / "test_prompts.json").read_text())
    rows = []
    for case in cases:
        thread = uuid.uuid4().hex
        turns = [(case["prompt"], case.get("inject_hallucination", False), case["expect"])]
        if "followup" in case:
            turns.append((case["followup"], False, case["followup_expect"]))
        for prompt, inject, exp in turns:
            r = c.chat(prompt, thread_id=thread, inject_hallucination=inject)
            crit = [e["passed"] for e in r["trace"] if e["kind"] == "critique"]
            rows.append((case["id"], case["category"][:38], exp["route"], r["route"], "→".join("✓" if x else "✗" for x in crit) or "-",
                         len(r["tool_outputs"])))
            print(f"\n=== #{case['id']} {case['category']}\nYou: {prompt}\nAssistant: {r['answer'][:700]}")
    print("\n#   category                                expected  got       critique  tools")
    for row in rows:
        ok = "✅" if row[2] == row[3] else "❌"
        print(f"{row[0]:<3} {row[1]:<39} {row[2]:<9} {row[3]:<9} {row[4]:<9} {row[5]:<5} {ok}")


if __name__ == "__main__":
    main()
