#!/usr/bin/env python3
"""LLM council: three models answer, each ranks the others' answers without names, a chairman decides.
Usage: council "your question"   (or pipe it in). Key: OPENROUTER_API_KEY in .env next to this file."""
import json
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MEMBERS = ["openai/gpt-6.2-sol-pro", "google/gemini-4-neon", "x-ai/grok-4.7"]
CHAIR = "anthropic/claude-opus-5.5"
HERE = Path(__file__).resolve().parent
spent = []


def key() -> str:
    env = HERE / ".env"
    lines = env.read_text().splitlines() if env.exists() else []
    k = next((l.split("=", 1)[1].strip() for l in lines if l.startswith("OPENROUTER_API_KEY=")), "")
    return k or os.getenv("OPENROUTER_API_KEY") or sys.exit(f"No key: put OPENROUTER_API_KEY=... in {env}")


def ask(model: str, prompt: str) -> str:
    body = {"model": model, "usage": {"include": True},
            "messages": [{"role": "system", "content": (HERE / "background.txt").read_text()},
                         {"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
                                 {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            out = json.load(r)
        spent.append(out.get("usage", {}).get("cost") or 0)
        return out["choices"][0]["message"]["content"]
    except Exception as e:   # one model failing shouldn't sink the others
        print(f"  {model} failed: {e}", file=sys.stderr)
        return ""


def council(question: str) -> str:
    with ThreadPoolExecutor() as pool:
        print("Asking the members…", file=sys.stderr)
        answers = [(m, a) for m, a in zip(MEMBERS, pool.map(lambda m: ask(m, question), MEMBERS)) if a]
        if not answers:
            sys.exit("No member answered.")
        blind = "\n\n".join(f"### Answer {chr(65 + i)}\n{a}" for i, (_, a) in enumerate(answers))
        print("They're reviewing each other…", file=sys.stderr)
        review = f"Question:\n{question}\n\n{blind}\n\nRank these answers best first and say briefly what each gets wrong."
        reviews = "\n\n".join(r for r in pool.map(lambda m: ask(m, review), [m for m, _ in answers]) if r)
    print("Chairman deciding…", file=sys.stderr)
    final = ask(CHAIR, f"Question:\n{question}\n\n{blind}\n\n### Reviews\n{reviews}\n\n"
                       "You chair this council. Give one final answer in plain English, then one line each on where "
                       "the members disagreed and what you rejected.")
    who = ", ".join(f"{chr(65 + i)} = {m}" for i, (m, _) in enumerate(answers))
    log = HERE / "last.md"
    log.write_text(f"# {question}\n\n{who}\n\n{blind}\n\n## Reviews\n\n{reviews}\n\n## Final\n\n{final}\n")
    return f"{final}\n\n({who}. Cost ${sum(spent):.2f}. Everything: {log})"


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or ("" if sys.stdin.isatty() else sys.stdin.read())
    if not q.strip():
        sys.exit('Usage: council "your question"')
    KEY = key()
    print(council(q.strip()))
