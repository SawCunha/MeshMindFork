"""Mede qual skill o Claude Code escolhe para cada pedido de triggers.json.

  python tests/skill-evals/run_triggers.py [--runs 3] [--holdout] [--model sonnet]

Usa o comando `claude`, com a sua conta, e gasta tokens. Não roda no CI. Cada pedido abre uma
sessão nova em uma pasta vazia, só com as skills do MeshMind, e para assim que a escolha aparece.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parent.parent / ".agents/skills"


def chosen(query: str, project: str, model: str | None) -> str | None:
    """Primeira skill do MeshMind carregada; None se a sessão terminar sem nenhuma."""
    command = ["claude", "-p", query, "--output-format", "stream-json", "--verbose", "--max-turns", "3",
               "--setting-sources", "project", "--strict-mcp-config", "--allowedTools", "Skill"]
    if model:
        command += ["--model", model]
    done = False
    with subprocess.Popen(command, cwd=project, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, encoding="utf-8") as process:
        for line in process.stdout or ():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "result":
                # Chegar ao limite de turnos também é uma resposta: nenhuma skill foi carregada.
                done = not event.get("is_error") or event.get("subtype") == "error_max_turns"
            if event.get("type") != "assistant":
                continue
            for block in event["message"]["content"]:
                name = str(block.get("input", {}).get("skill", "")) if block.get("name") == "Skill" else ""
                if name.startswith("meshmind-"):
                    process.kill()
                    return name
    if not done:
        raise RuntimeError("o claude parou sem responder; confira o login com `claude -p oi`")
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Mede o disparo das skills do MeshMind.")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--holdout", action="store_true", help="Só os pedidos guardados para a conferência final.")
    parser.add_argument("--model")
    args = parser.parse_args()

    cases = [c for c in json.loads((HERE / "triggers.json").read_text(encoding="utf-8")) if c["holdout"] == args.holdout]
    with tempfile.TemporaryDirectory() as project:
        shutil.copytree(SKILLS, Path(project) / ".claude/skills")
        with ThreadPoolExecutor(4) as pool:
            jobs = [[pool.submit(chosen, c["query"], project, args.model) for _ in range(args.runs)] for c in cases]
            answers = [[job.result() for job in row] for row in jobs]

    right = 0
    for case, got in zip(cases, answers):
        hits = sum(g == case["skill"] for g in got)
        right += hits
        print(f"{hits}/{args.runs}  {case['skill'] or 'nenhuma':20} {case['query'][:70]}")
        if hits < args.runs:
            print(f"      escolheu: {', '.join(str(g or 'nenhuma') for g in got)}")
    total = len(cases) * args.runs
    print(f"\n{right}/{total} certos ({right / total:.0%})")
    return 0 if right >= 0.9 * total else 1


if __name__ == "__main__":
    raise SystemExit(main())
