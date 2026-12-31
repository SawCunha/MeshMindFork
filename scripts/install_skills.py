#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Instala as skills e rules do MeshMind em um projeto, para Claude Code, OpenCode e Antigravity (agy).

Inspirado na arquitetura de instalação de SawCunha/game-production-skills (clean-room).

Uso:
  ./scripts/install_skills.sh [PASTA] --para claude,opencode,agy
  ./scripts/install_skills.sh [PASTA] --simular     # dry-run
  ./scripts/install_skills.sh [PASTA] --conferir    # verifica instalação e dependências
  ./scripts/install_skills.sh [PASTA] --remover     # desfaz a instalação
  ./scripts/install_skills.sh [PASTA] --install-deps --with-gltf-validator
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC_RULES = ROOT / ".agents" / "rules"
SRC_SKILLS = ROOT / ".agents" / "skills"
SETUP_ENV = ROOT / "scripts" / "setup_env.sh"

STATE_DIR_NAME = ".meshmind-skills"
INSTALL_JSON = "install.json"
PREVIOUS_DIR = "previous"

BEGIN_MARK = "<!-- meshmind-skills:inicio -->"
END_MARK = "<!-- meshmind-skills:fim -->"

AGENTS: dict[str, tuple[str, str, str, str]] = {
    # key: (label, skills_dir, rules_dir, instructions_file)
    "claude": ("Claude Code", ".claude/skills", ".claude/rules", "CLAUDE.md"),
    "opencode": ("OpenCode", ".agents/skills", ".opencode/rules", "AGENTS.md"),
    "agy": ("Antigravity (agy)", ".agents/skills", ".agents/rules", "AGENTS.md"),
}

_VERSION_FILE = ROOT / "VERSION"
VERSION = _VERSION_FILE.read_text(encoding="utf-8").strip() if _VERSION_FILE.is_file() else "0.1.0"


def parse_agents(text: str) -> list[str]:
    names = list(AGENTS) if text.strip() == "todos" else [x.strip().lower() for x in text.split(",") if x.strip()]
    unknown = set(names) - set(AGENTS)
    if not names or unknown:
        raise argparse.ArgumentTypeError(
            f"Use {', '.join(AGENTS)} ou todos (separados por vírgula). Inválido: {sorted(unknown)}"
        )
    return [k for k in AGENTS if k in names]


def detect_agents(target: pathlib.Path) -> list[str]:
    hints = {
        "claude": (".claude", "CLAUDE.md"),
        "opencode": (".opencode", "opencode.json", "opencode.jsonc"),
        "agy": (".agents", "GEMINI.md"),
    }
    found = [k for k in AGENTS if shutil.which(k) or any((target / h).exists() for h in hints[k])]
    return found or ["agy"]


def dir_digest(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    if path.is_file():
        h.update(path.read_bytes())
        return h.hexdigest()
    for item in sorted(p for p in path.rglob("*") if p.is_file()):
        h.update(str(item.relative_to(path)).encode())
        h.update(item.read_bytes())
    return h.hexdigest()


def check_frontmatter(path: pathlib.Path, required_keys: tuple[str, ...]) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"Frontmatter YAML ausente em {path}")
    header = "\n".join(lines[1:20])
    for key in required_keys:
        if not any(line.startswith(f"{key}:") for line in header.splitlines()):
            raise ValueError(f"Chave obrigatória '{key}:' ausente no frontmatter de {path}")


def list_source_rules() -> list[pathlib.Path]:
    if not SRC_RULES.is_dir():
        return []
    return sorted(p for p in SRC_RULES.glob("*.md") if p.is_file())


def list_source_skills() -> list[pathlib.Path]:
    if not SRC_SKILLS.is_dir():
        return []
    return sorted(p for p in SRC_SKILLS.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())


def build_instruction_block(skills: list[pathlib.Path]) -> str:
    skill_list = ", ".join(f"`{s.name}`" for s in skills)
    return (
        f"{BEGIN_MARK}\n"
        "## MeshMind skills\n"
        f"Skills disponíveis: {skill_list}.\n"
        "Antes de gerar, validar, reparar ou exportar assets 3D no Blender/Unity, carregue a skill correspondente.\n"
        "Núcleo **Apache-2.0**: nunca copie código GPL/AGPL/CC BY-SA para fora do worker isolado.\n"
        f"{END_MARK}\n"
    )


def update_instruction_file(path: pathlib.Path, block: str, *, dry_run: bool) -> str:
    if path.is_file():
        content = path.read_text(encoding="utf-8")
        if BEGIN_MARK in content and END_MARK in content:
            start = content.index(BEGIN_MARK)
            end = content.index(END_MARK) + len(END_MARK)
            updated = content[:start].rstrip() + "\n\n" + block + content[end:].lstrip()
            action = "atualizado"
        else:
            updated = content.rstrip() + "\n\n" + block
            action = "anexado"
    else:
        updated = block
        action = "criado"
    if not dry_run:
        path.write_text(updated, encoding="utf-8")
    return action


def remove_instruction_block(path: pathlib.Path, *, dry_run: bool) -> bool:
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if BEGIN_MARK not in content or END_MARK not in content:
        return False
    start = content.index(BEGIN_MARK)
    end = content.index(END_MARK) + len(END_MARK)
    cleaned = (content[:start].rstrip() + "\n\n" + content[end:].lstrip()).strip()
    if not dry_run:
        if cleaned:
            path.write_text(cleaned + "\n", encoding="utf-8")
        else:
            path.unlink()
    return True


def backup_if_modified(dest: pathlib.Path, prev_hash: str | None, state_dir: pathlib.Path, *, dry_run: bool) -> bool:
    if not dest.exists() or prev_hash is None:
        return False
    if dir_digest(dest) == prev_hash:
        return False
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = state_dir / PREVIOUS_DIR / f"{dest.name}.{stamp}"
    if not dry_run:
        backup.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_dir():
            shutil.copytree(dest, backup)
        else:
            shutil.copy2(dest, backup)
    return True


def detect_missing_deps() -> dict[str, bool]:
    """Return mapping of dependency name -> True when missing."""
    py_bin = ROOT / ".venv" / "bin" / "python"
    missing: dict[str, bool] = {}
    if py_bin.is_file():
        res = subprocess.run(
            [
                str(py_bin),
                "-c",
                (
                    "import importlib.util, json, shutil\n"
                    "data = {p: importlib.util.find_spec(p) is None for p in ('trimesh','numpy','scipy','open3d','mcp')}\n"
                    "for t in ('blender','gltf-validator','sculta','npx'): data[t] = shutil.which(t) is None\n"
                    "print(json.dumps(data))"
                ),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return json.loads(res.stdout.strip())
    for pkg in ("trimesh", "numpy", "scipy", "open3d", "mcp"):
        missing[pkg] = importlib.util.find_spec(pkg) is None
    for tool in ("blender", "gltf-validator", "sculta", "npx"):
        missing[tool] = shutil.which(tool) is None
    return missing


def install_missing_dependencies(
    target: pathlib.Path,
    *,
    dry_run: bool,
    with_mcp: bool = False,
    with_open3d: bool = False,
    with_blender: bool = False,
    with_gltf_validator: bool = False,
) -> None:
    """Install missing core/QA dependencies automatically when possible."""
    missing = detect_missing_deps()
    need_python_qa = any(missing.get(k, True) for k in ("trimesh", "numpy", "scipy"))
    need_gltf = with_gltf_validator or (missing.get("gltf-validator", False) and not missing.get("npx", True))
    need_setup = need_python_qa or need_gltf or with_mcp or with_open3d or with_blender

    if not need_setup:
        print("==> Todas as dependências automáticas já estão instaladas.")
        return

    setup_cmd = [str(SETUP_ENV)]
    if with_mcp:
        setup_cmd.append("--with-mcp")
    if with_open3d:
        setup_cmd.append("--with-open3d")
    if with_blender:
        setup_cmd.append("--with-blender")
    if need_gltf:
        setup_cmd.append("--with-gltf-validator")

    print(f"==> Instalando dependências que faltam: {' '.join(setup_cmd)}")
    if not dry_run:
        if SETUP_ENV.is_file() and (ROOT / "pyproject.toml").is_file():
            res = subprocess.run(setup_cmd, check=False)
            if res.returncode != 0:
                print("    [AVISO] setup_env.sh retornou erro; verifique a saída acima.")
        else:
            print("    [AVISO] setup_env.sh/pyproject.toml não encontrado neste pacote.")

    still_missing = detect_missing_deps() if not dry_run else missing
    if still_missing.get("blender"):
        print("    [NOTA] Blender não encontrado: instale Blender 5.2+ LTS ou defina BLENDER_BIN.")
    if still_missing.get("sculta"):
        print("    [NOTA] sculta CLI opcional não encontrado (fallback: npx -y sculta-3d).")
def print_dependencies() -> None:
    print("==> Dependências das skills")
    py_bin = ROOT / ".venv" / "bin" / "python"
    if py_bin.is_file():
        res = subprocess.run(
            [
                str(py_bin),
                "-c",
                (
                    "import importlib.util, shutil, sys\n"
                    "def row(k, ok, d=''): print(f'    [{\"OK\" if ok else \"FALTA\"}] {k}' + (f' ({d})' if d else ''))\n"
                    "row('python', True, sys.version.split()[0])\n"
                    "for p in ('trimesh','numpy','scipy','open3d','mcp'): row(f'py:{p}', importlib.util.find_spec(p) is not None)\n"
                    "row('blender', shutil.which('blender') is not None, shutil.which('blender') or 'worker headless')\n"
                    "row('gltf-validator', shutil.which('gltf-validator') is not None, shutil.which('gltf-validator') or 'QA opcional')\n"
                    "row('sculta', shutil.which('sculta') is not None, shutil.which('sculta') or 'opcional; fallback npx -y sculta-3d')\n"
                    "row('npx', shutil.which('npx') is not None, shutil.which('npx') or 'opcional para sculta-3d')\n"
                ),
            ],
            check=False,
        )
        if res.returncode == 0:
            return
    for pkg in ("trimesh", "numpy", "scipy", "open3d", "mcp"):
        tag = "OK" if importlib.util.find_spec(pkg) is not None else "FALTA"
        print(f"    [{tag}] py:{pkg}")
    for tool in ("blender", "gltf-validator", "sculta", "npx"):
        found = shutil.which(tool)
        tag = "OK" if found else "FALTA"
        print(f"    [{tag}] {tool}" + (f" ({found})" if found else ""))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Instalador de skills e rules do MeshMind.")
    parser.add_argument("target", nargs="?", default=str(ROOT), help="Pasta do projeto destino.")
    parser.add_argument("--para", type=parse_agents, help="Agentes: claude, opencode, agy ou todos.")
    parser.add_argument("--simular", action="store_true", help="Mostra o que faria, sem alterar arquivos.")
    parser.add_argument("--conferir", action="store_true", help="Valida skills/rules e dependências.")
    parser.add_argument("--remover", action="store_true", help="Desfaz a instalação na pasta destino.")
    parser.add_argument("--sem-rules", action="store_true", help="Não copia as rules.")
    parser.add_argument("--com-rules", action="store_true", help="Força cópia das rules.")
    parser.add_argument("--sim", action="store_true", help="Modo não interativo.")
    parser.add_argument("--install-deps", action="store_true", help="Força execução de scripts/setup_env.sh.")
    parser.add_argument("--sem-deps", action="store_true", help="Não tenta instalar dependências automaticamente.")
    parser.add_argument("--with-mcp", action="store_true")
    parser.add_argument("--with-open3d", action="store_true")
    parser.add_argument("--with-blender", action="store_true")
    parser.add_argument("--with-gltf-validator", action="store_true")
    args = parser.parse_args(argv)

    target = pathlib.Path(args.target).resolve()
    state_dir = target / STATE_DIR_NAME
    state_file = state_dir / INSTALL_JSON

    rules = list_source_rules()
    skills = list_source_skills()

    print(f"==> MeshMind Skills Installer v{VERSION} (destino: {target})")
    for rule in rules:
        check_frontmatter(rule, ("description",))
    for skill in skills:
        check_frontmatter(skill / "SKILL.md", ("name", "description"))
    print(f"    Origem válida: {len(rules)} rule(s), {len(skills)} skill(s).")

    if args.conferir:
        if state_file.is_file():
            state = json.loads(state_file.read_text(encoding="utf-8"))
            print(f"    Instalação registrada: v{state.get('version')} para {', '.join(state.get('agents', []))}")
        else:
            print("    Nenhuma instalação externa registrada (.meshmind-skills/install.json ausente).")
        print_dependencies()
        return 0

    if not args.remover and not args.sem_deps:
        install_missing_dependencies(
            target,
            dry_run=args.simular,
            with_mcp=args.with_mcp,
            with_open3d=args.with_open3d,
            with_blender=args.with_blender,
            with_gltf_validator=args.with_gltf_validator,
        )

    prev_state: dict = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
    if args.remover:
        if not prev_state:
            print("    Nada para remover (.meshmind-skills/install.json não encontrado).")
            return 0
        for rel in prev_state.get("installed_paths", []):
            p = target / rel
            if p.exists():
                print(f"    [REMOVER] {rel}")
                if not args.simular:
                    shutil.rmtree(p) if p.is_dir() else p.unlink()
        for doc in prev_state.get("instruction_files", []):
            if remove_instruction_block(target / doc, dry_run=args.simular):
                print(f"    [LIMPO] bloco MeshMind em {doc}")
        if not args.simular and state_file.is_file():
            state_file.unlink()
        return 0

    chosen_agents = args.para or prev_state.get("agents") or detect_agents(target)
    include_rules = True if args.com_rules else (False if args.sem_rules else prev_state.get("include_rules", True))

    if target == ROOT and not args.para:
        print("    Modo workspace local (skills e rules já residem em .agents/).")
        print_dependencies()
        return 0

    print(f"    Agentes selecionados: {', '.join(chosen_agents)} | rules: {include_rules} | simular: {args.simular}")
    prev_hashes: dict[str, str] = prev_state.get("hashes", {})
    new_hashes: dict[str, str] = {}
    installed_paths: list[str] = []
    instruction_files: list[str] = []
    block = build_instruction_block(skills)

    seen_skills_dirs: set[str] = set()
    seen_rules_dirs: set[str] = set()
    seen_docs: set[str] = set()

    for agent_key in chosen_agents:
        _, skills_rel, rules_rel, doc_rel = AGENTS[agent_key]

        if skills_rel not in seen_skills_dirs:
            seen_skills_dirs.add(skills_rel)
            dest_root = target / skills_rel
            if not args.simular:
                dest_root.mkdir(parents=True, exist_ok=True)
            for skill in skills:
                dest = dest_root / skill.name
                rel = str(dest.relative_to(target))
                if dest.resolve() == skill.resolve():
                    print(f"    [ORIGEM] {rel}")
                    continue
                if backup_if_modified(dest, prev_hashes.get(rel), state_dir, dry_run=args.simular):
                    print(f"    [BACKUP] {rel} (editado localmente)")
                if not args.simular:
                    if dest.exists():
                        shutil.rmtree(dest)
                    shutil.copytree(skill, dest, ignore=shutil.ignore_patterns("__pycache__"))
                new_hashes[rel] = dir_digest(skill)
                installed_paths.append(rel)
                print(f"    [OK] skill -> {rel}")

        if include_rules and rules_rel not in seen_rules_dirs:
            seen_rules_dirs.add(rules_rel)
            dest_root = target / rules_rel
            if not args.simular:
                dest_root.mkdir(parents=True, exist_ok=True)
            for rule in rules:
                dest = dest_root / rule.name
                rel = str(dest.relative_to(target))
                if dest.resolve() == rule.resolve():
                    print(f"    [ORIGEM] {rel}")
                    continue
                if backup_if_modified(dest, prev_hashes.get(rel), state_dir, dry_run=args.simular):
                    print(f"    [BACKUP] {rel} (editado localmente)")
                if not args.simular:
                    shutil.copy2(rule, dest)
                new_hashes[rel] = dir_digest(rule)
                installed_paths.append(rel)
                print(f"    [OK] rule  -> {rel}")

        if doc_rel not in seen_docs:
            seen_docs.add(doc_rel)
            action = update_instruction_file(target / doc_rel, block, dry_run=args.simular)
            instruction_files.append(doc_rel)
            print(f"    [OK] {doc_rel} ({action})")

    if not args.simular:
        state_dir.mkdir(parents=True, exist_ok=True)
        state = {
            "version": VERSION,
            "agents": chosen_agents,
            "include_rules": include_rules,
            "installed_paths": installed_paths,
            "instruction_files": instruction_files,
            "hashes": new_hashes,
            "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        state_file.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    print_dependencies()
    print("==> Concluído.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
