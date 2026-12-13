"""Interface de linha de comando do Forja (modo interativo, flags e subcomandos)."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from forja.config import ForjaSettings, load_settings
from forja.llm.factory import LLMFactory, call_llm
from forja.pipeline import ForjaPipeline
from forja.repository import prepare_context
from forja.storage import sanitize_question_name
from forja.topics import detect_topics, load_topics_raw, resolve_prerequisites
from forja.validation.kotlin_runner import format_validation_report


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(levelname)s | %(message)s",
    )


def _cmd_topics(args: argparse.Namespace, settings: ForjaSettings) -> int:
    catalog = load_topics_raw(settings.topics_file)

    if args.detect:
        llm_caller = None
        if args.use_llm:
            factory = LLMFactory(settings)
            llm = factory.create_llm(settings.models.auditor)
            llm_caller = lambda prompt: call_llm(llm, prompt)  # noqa: E731

        detected = detect_topics(
            args.detect,
            llm_caller=llm_caller,
            hybrid=args.hybrid,
            catalog=catalog,
        )
        prereqs = resolve_prerequisites(detected, catalog)
        print("Tópicos detectados:", ", ".join(detected) if detected else "(nenhum)")
        if prereqs:
            print("Pré-requisitos transitivos:", ", ".join(prereqs))
        return 0

    print("=== Catálogo de Tópicos POO ===\n")
    for tid, entry in catalog.items():
        prereqs = resolve_prerequisites([tid], catalog)
        req_str = f" | pré-requisitos: {', '.join(prereqs)}" if prereqs else ""
        print(f"- {tid}: {entry['titulo']}{req_str}")
    return 0


def _cmd_validate(args: argparse.Namespace, settings: ForjaSettings) -> int:
    pipeline = ForjaPipeline(settings=settings, verbose=args.verbose)
    result = pipeline.validate_directory(args.path)

    print(f"=== Validação Offline: {result['name']} ===\n")

    readme_lint = result["readme_lint"]
    print(f"[{'OK' if readme_lint.valid else 'FAIL'}] README.md ({readme_lint.test_count} testes)")
    for issue in readme_lint.issues:
        print(f"    - {issue}")

    skeleton_check = result["skeleton_check"]
    print(f"[{'OK' if skeleton_check.valid else 'FAIL'}] Esqueleto (shell.kt)")
    if not skeleton_check.valid:
        print(f"    - {skeleton_check.message}")

    shell_compile = result["shell_compile"]
    print(f"[{'OK' if shell_compile.success else 'FAIL'}] Compilação de shell.kt")
    if not shell_compile.success:
        print(f"    - {format_validation_report(shell_compile)}")

    main_has_print = result["main_has_domain_println"]
    print(f"[{'FAIL' if main_has_print else 'OK'}] Domínio de main.kt sem print/println")

    main_exec = result["main_execution"]
    print(f"[{'OK' if main_exec.success else 'FAIL'}] Compilação e testes de main.kt")
    if not main_exec.success:
        print(f"    {format_validation_report(main_exec)}")

    print("\nResultado geral:", "APROVADA" if result["valid"] else "REPROVADA")
    return 0 if result["valid"] else 1


def _cmd_generate(args: argparse.Namespace, settings: ForjaSettings) -> int:
    pipeline = ForjaPipeline(settings=settings, verbose=args.verbose)
    safe_name = sanitize_question_name(args.name)
    report = pipeline.generate(
        description=args.prompt,
        question_name=safe_name,
        topics=args.topics or None,
        output_dir=Path(args.output) if args.output else settings.output_dir,
        activity_type=args.activity_type,
        hybrid_detection=args.hybrid,
    )
    _print_report_summary(report)
    return 0 if report.approved else 1


def _cmd_fix(args: argparse.Namespace, settings: ForjaSettings) -> int:
    pipeline = ForjaPipeline(settings=settings, verbose=args.verbose)
    report = pipeline.fix_directory(args.path, topics=args.topics or None)
    _print_report_summary(report)
    return 0 if report.approved else 1


def _cmd_interactive(settings: ForjaSettings, *, verbose: bool = False) -> int:
    catalog = load_topics_raw(settings.topics_file)

    print("=== Gerador de Questões POO (Kotlin) ===\n")
    print("Tópicos disponíveis:", ", ".join(catalog.keys()), "\n")

    description = input(
        "Descreva a questão (ex: '3 classes, com encapsulamento, mapas e exceções, no contexto de biblioteca'):\n> "
    ).strip()
    raw_name = input("Nome da pasta de saída: ").strip()
    question_name = sanitize_question_name(raw_name, default="questao")

    print("\nAnalisando tópicos e carregando exemplos do repositório...")
    factory = LLMFactory(settings)
    llm_auditor = factory.create_llm(settings.models.auditor)
    topics, examples = prepare_context(
        description=description,
        repo_path=settings.repo_path,
        llm_caller=lambda prompt: call_llm(llm_auditor, prompt),
        max_chars=settings.max_context_chars,
        patterns_file=settings.patterns_file,
        catalog=catalog,
    )
    prereqs = resolve_prerequisites(topics, catalog)
    print("Tópicos selecionados:", ", ".join(catalog[t]["titulo"] for t in topics))
    if prereqs:
        print("Pré-requisitos transitivos:", ", ".join(catalog[t]["titulo"] for t in prereqs))

    confirm = input("\nContinuar com esses tópicos? [S/n] ").strip().lower()
    if confirm == "n":
        return 0

    pipeline = ForjaPipeline(settings=settings, factory=factory, verbose=verbose)
    report = pipeline.generate(
        description=description,
        question_name=question_name,
        topics=topics,
        examples=examples,
        output_dir=settings.output_dir,
    )
    _print_report_summary(report)
    return 0 if report.approved else 1


def _print_report_summary(report) -> None:
    status = (
        "APROVADA na auditoria técnica"
        if report.approved
        else f"NÃO validada após {report.attempts_used} tentativas (recomenda-se revisão manual)"
    )
    print(f"\nStatus final da questão: {status}")
    if report.paths:
        print(f"Pasta: {report.paths.folder}")
    print(f"Tempo total: {report.elapsed_seconds}s | Pass@1: {report.pass_at_1}")
    print(
        f"Custo estimado: ${report.costs.cost_usd:.6f} USD "
        f"({report.costs.total_tokens} tokens)"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="forja",
        description="Forja — Gerador e validador de questões de POO em Kotlin para o repositório arcade.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Ativa logs detalhados (nível DEBUG).",
    )
    parser.add_argument(
        "--config",
        dest="config_file",
        default=None,
        help="Caminho opcional para arquivo TOML de configuração.",
    )

    subparsers = parser.add_subparsers(dest="command")

    # forja generate
    gen = subparsers.add_parser("generate", help="Gera uma nova questão em modo não-interativo.")
    gen.add_argument("--prompt", required=True, help="Descrição em linguagem natural da questão.")
    gen.add_argument("--name", required=True, help="Nome da pasta de saída da questão.")
    gen.add_argument("--topics", nargs="*", default=None, help="IDs de tópicos fixados manualmente.")
    gen.add_argument("--type", dest="activity_type", default=None, help="Tipo da atividade (TRAIN, INFO, CHALLENGE).")
    gen.add_argument("--output", default=None, help="Diretório base de saída.")
    gen.add_argument("--hybrid", action="store_true", help="Ativa detecção híbrida (palavras-chave + LLM).")

    # forja validate
    val = subparsers.add_parser("validate", help="Revalida offline uma questão existente no disco.")
    val.add_argument("path", help="Caminho para a pasta da questão.")

    # forja fix
    fix = subparsers.add_parser("fix", help="Executa o ciclo de auditoria e autocorreção em uma questão existente.")
    fix.add_argument("path", help="Caminho para a pasta da questão.")
    fix.add_argument("--topics", nargs="*", default=None, help="IDs de tópicos opcionais.")

    # forja topics
    top = subparsers.add_parser("topics", help="Lista tópicos disponíveis ou testa detecção em um texto.")
    top.add_argument("--detect", default=None, help="Texto de descrição para testar detecção de tópicos.")
    top.add_argument("--use-llm", action="store_true", help="Permite fallback/refinamento via LLM na detecção.")
    top.add_argument("--hybrid", action="store_true", help="Usa modo híbrido na detecção (requer --use-llm).")

    # forja gui
    gui = subparsers.add_parser("gui", help="Inicia a interface gráfica web local do Forja.")
    gui.add_argument("--host", default="127.0.0.1", help="Endereço de escuta (padrão: 127.0.0.1).")
    gui.add_argument("--port", type=int, default=8000, help="Porta HTTP local (padrão: 8000).")
    gui.add_argument("--no-browser", action="store_true", help="Não abre o navegador automaticamente.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _configure_logging(args.verbose)

    if args.command == "gui":
        from forja.web import run_server

        run_server(host=args.host, port=args.port, open_browser=not args.no_browser)
        return 0

    settings = load_settings(toml_file=args.config_file)

    if args.command == "topics":
        return _cmd_topics(args, settings)
    if args.command == "validate":
        return _cmd_validate(args, settings)
    if args.command == "generate":
        return _cmd_generate(args, settings)
    if args.command == "fix":
        return _cmd_fix(args, settings)

    return _cmd_interactive(settings, verbose=args.verbose)


if __name__ == "__main__":
    sys.exit(main())
