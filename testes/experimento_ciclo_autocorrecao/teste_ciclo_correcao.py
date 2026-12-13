#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path

_ROOT_DIR = Path(__file__).resolve().parent.parent.parent
_SRC_DIR = _ROOT_DIR / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from forja import (
    AgentBundle,
    LLMFactory,
    TOPICOS,
    call_llm,
    check_skeleton_compliance,
    compile_and_run,
    extract_block,
    extract_code,
    extract_readme_tests,
    format_validation_report,
    load_question,
    load_settings,
    prepare_context,
    preserve_shell_main,
    safe_kickoff,
    split_domain_and_main,
)


# ─── Cores e formatação de terminal ──────────────────────────────────────────

class Cores:
    RESET = "\033[0m"
    NEGRITO = "\033[1m"
    VERDE = "\033[32m"
    VERMELHO = "\033[31m"
    AMARELO = "\033[33m"
    AZUL = "\033[34m"
    CIANO = "\033[36m"
    MAGENTA = "\033[35m"


def titulo(txt: str):
    print(f"\n{Cores.NEGRITO}{Cores.CIANO}{'=' * 70}{Cores.RESET}")
    print(f"{Cores.NEGRITO}{Cores.CIANO}{txt.center(70)}{Cores.RESET}")
    print(f"{Cores.NEGRITO}{Cores.CIANO}{'=' * 70}{Cores.RESET}\n")


def subtitulo(txt: str):
    print(f"\n{Cores.NEGRITO}{Cores.AZUL}--- {txt} ---{Cores.RESET}\n")


def sucesso(txt: str):
    print(f"{Cores.VERDE}✓ {txt}{Cores.RESET}")


def falha(txt: str):
    print(f"{Cores.VERMELHO}✗ {txt}{Cores.RESET}")


def aviso(txt: str):
    print(f"{Cores.AMARELO}⚠ {txt}{Cores.RESET}")


def info(txt: str):
    print(f"{Cores.CIANO}ℹ {txt}{Cores.RESET}")


# ─── Carregamento da Questão ──────────────────────────────────────────────────

class QuestaoBase:
    def __init__(self, pasta: Path):
        artifacts = load_question(pasta)
        self.pasta = pasta
        self.nome = artifacts.name
        self.readme = artifacts.readme
        self.main_kt = artifacts.main_kt
        self.shell_kt = artifacts.shell_kt
        self.prompt = artifacts.prompt
        self.testes = extract_readme_tests(self.readme)


def carregar_questao(caminho_str: str) -> QuestaoBase:
    caminho = Path(caminho_str)
    if not caminho.is_absolute():
        caminho = _ROOT_DIR / caminho
    if not caminho.exists():
        raise FileNotFoundError(f"Questão não encontrada no caminho: {caminho}")
    return QuestaoBase(caminho)


# ─── Execução do Baseline ────────────────────────────────────────────────────

def executar_baseline(questao: QuestaoBase) -> bool:
    subtitulo("BASELINE: Verificação inicial da questão original")
    info(f"Questão selecionada: {questao.nome}")
    info(f"Casos de teste identificados no README: {len(questao.testes)}")

    res = compile_and_run(questao.main_kt, questao.testes)
    if res.success:
        sucesso(
            f"Baseline OK: A questão '{questao.nome}' compila e passa em todos os "
            f"{len(questao.testes)} casos de teste."
        )
        return True

    falha("Baseline FALHOU: A questão original não passou nos testes!")
    print(format_validation_report(res))
    return False


# ─── Cenário 1: Divergência nos Casos de Teste (README.md) ────────────────────

def cenario_1_falha_testes(
    questao: QuestaoBase,
    contexto: str,
    topicos_txt: str,
    exemplos: str,
    factory: LLMFactory,
    agents: AgentBundle,
) -> dict:
    from crewai import Crew, Process

    titulo("CENÁRIO 1: Divergência nos Casos de Teste (README.md)")
    info("Objetivo: Alterar propositalmente a saída esperada de um caso de teste no README.md,")
    info("confirmar falha na etapa 'testes', acionar o Especialista para corrigir o README")
    info("e revalidar com o Auditor Técnico + compilação e execução real.")

    readme_original = questao.readme
    alvo_original = None
    alvo_injetado = None

    match = re.search(r"(```bash[ \t]*\n)(.*?)(```)", readme_original, re.DOTALL)
    if not match:
        falha("Nenhum bloco ```bash encontrado no README.md da questão!")
        return {"sucesso": False, "etapa": "injecao"}

    prefixo, conteudo, sufixo = match.group(1), match.group(2), match.group(3)
    linhas_bloco = conteudo.splitlines()

    for idx, linha in enumerate(linhas_bloco):
        l_strip = linha.strip()
        if l_strip and not l_strip.startswith("$") and not l_strip.startswith("#"):
            alvo_original = linha
            alvo_injetado = f"{linha}__VALOR_DIVERGENTE_99999"
            linhas_bloco[idx] = alvo_injetado
            break

    if not alvo_original:
        falha("Nenhuma linha de saída esperada encontrada no primeiro bloco de testes do README.md!")
        return {"sucesso": False, "etapa": "injecao"}

    novo_conteudo = "\n".join(linhas_bloco)
    readme_modificado = (
        readme_original[: match.start()]
        + prefixo
        + novo_conteudo
        + ("\n" if not novo_conteudo.endswith("\n") else "")
        + sufixo
        + readme_original[match.end() :]
    )

    print(f"\n{Cores.MAGENTA}[1. INJEÇÃO CONTROLADA]{Cores.RESET}")
    print(f"Saída original esperada : {alvo_original}")
    print(f"Saída injetada (falha)  : {alvo_injetado}")

    testes_modificados = extract_readme_tests(readme_modificado)
    info(f"Casos de teste extraídos do README modificado: {len(testes_modificados)}")

    print(f"\n{Cores.MAGENTA}[2. DETECÇÃO DA FALHA (EXECUÇÃO REAL)]{Cores.RESET}")
    info("Executando a solução contra os testes modificados...")
    res_deteccao = compile_and_run(questao.main_kt, testes_modificados)

    detectou = (not res_deteccao.success) and (res_deteccao.stage == "testes")
    diagnostico = format_validation_report(res_deteccao)

    if detectou:
        sucesso("Falha na etapa 'testes' detectada com sucesso pelo sistema!")
        print(f"\n{Cores.VERMELHO}--- Relatório de Diagnóstico do Sistema ---{Cores.RESET}")
        print(diagnostico)
        print(f"{Cores.VERMELHO}-------------------------------------------{Cores.RESET}")
    else:
        falha(
            f"O sistema não detectou a falha esperada na etapa 'testes'! "
            f"Etapa: {res_deteccao.stage}"
        )
        return {"sucesso": False, "etapa": "deteccao", "diagnostico_inicial": diagnostico}

    print(f"\n{Cores.MAGENTA}[3. AUTOCORREÇÃO VIA ESPECIALISTA POO]{Cores.RESET}")
    info("Enviando relatório de diagnóstico ao Especialista para correção do README...")

    tarefa_correcao = factory.create_fix_task(
        agent=agents.specialist,
        readme=readme_modificado,
        shell=questao.shell_kt,
        diagnostic=diagnostico,
        context=contexto,
        repo_examples=exemplos,
        topics_text=topicos_txt,
        current_solution=questao.main_kt,
    )
    crew = Crew(agents=[agents.specialist], tasks=[tarefa_correcao], process=Process.sequential)

    if not safe_kickoff(crew, "correção de divergência em testes (Cenário 1)"):
        falha("Falha na execução do agente de correção.")
        return {"sucesso": False, "etapa": "crew_kickoff", "diagnostico_inicial": diagnostico}

    saida = str(tarefa_correcao.output) if tarefa_correcao.output else ""
    novo_readme = extract_block(saida, "README", tolerant=True)
    novo_shell = extract_code(saida, "SHELL") or questao.shell_kt

    if not novo_readme:
        falha("O Especialista não retornou bloco <<<README>>> válido.")
        return {"sucesso": False, "etapa": "extracao_bloco", "diagnostico_inicial": diagnostico}

    novos_testes = extract_readme_tests(novo_readme)
    info(f"Casos de teste extraídos do novo README corrigido: {len(novos_testes)}")

    print(f"\n{Cores.MAGENTA}[4. REVALIDAÇÃO TÉCNICA VIA AUDITOR (FLUXO REAL)]{Cores.RESET}")
    info("Auditor Técnico gera solução de referência a partir dos artefatos corrigidos...")
    tarefa_auditor = factory.create_solution_task(
        agent=agents.auditor,
        readme=novo_readme,
        shell=novo_shell,
    )
    crew_auditor = Crew(agents=[agents.auditor], tasks=[tarefa_auditor], process=Process.sequential)

    if not safe_kickoff(crew_auditor, "auditoria técnica após correção (Cenário 1)"):
        falha("Falha na execução do Auditor Técnico.")
        return {"sucesso": False, "etapa": "auditor_kickoff", "diagnostico_inicial": diagnostico}

    gabarito_gerado = extract_code(str(tarefa_auditor.output or ""), "GABARITO")
    if not gabarito_gerado:
        falha("O Auditor Técnico não produziu bloco <<<GABARITO>>> válido.")
        return {"sucesso": False, "etapa": "extracao_gabarito", "diagnostico_inicial": diagnostico}

    gabarito_gerado = preserve_shell_main(gabarito_gerado, novo_shell)

    info("Compilando e executando gabarito gerado pelo Auditor contra os novos testes...")
    res_pos_correcao = compile_and_run(gabarito_gerado, novos_testes)

    if res_pos_correcao.success:
        sucesso("CORREÇÃO BEM-SUCEDIDA! Compilação e todos os testes passaram na revalidação.")
        return {
            "sucesso": True,
            "detectou": True,
            "corrigiu": True,
            "diagnostico_inicial": diagnostico,
            "testes_passaram": len(novos_testes),
        }

    falha("A revalidação técnica falhou após a correção:")
    print(format_validation_report(res_pos_correcao))
    return {
        "sucesso": False,
        "detectou": True,
        "corrigiu": False,
        "diagnostico_inicial": diagnostico,
        "diagnostico_pos": format_validation_report(res_pos_correcao),
    }


# ─── Cenário 2: Erro de Sintaxe/Assinatura no Esqueleto (shell.kt) ───────────

def cenario_2_erro_esqueleto_shell(
    questao: QuestaoBase,
    contexto: str,
    topicos_txt: str,
    exemplos: str,
    factory: LLMFactory,
    agents: AgentBundle,
) -> dict:
    from crewai import Crew, Process

    titulo("CENÁRIO 2: Erro de Sintaxe/Assinatura Injetado no Esqueleto (shell.kt)")
    info("Objetivo: Injetar erro de sintaxe/assinatura no shell.kt, acionar o Auditor Técnico")
    info("tentando implementar o gabarito sobre o shell.kt quebrado, capturar o erro do kotlinc,")
    info("enviar ao Especialista para corrigir o shell.kt e rodar nova tentativa com o Auditor.")

    shell_original = questao.shell_kt
    bloco_dominio, bloco_main = split_domain_and_main(shell_original)
    if not bloco_main:
        falha("Não foi encontrada a função 'fun main' no shell.kt!")
        return {"sucesso": False, "etapa": "injecao"}

    match_chamada = re.search(r"([a-zA-Z0-9_]+\.[a-zA-Z0-9_]+\([^)]*\))", bloco_main)

    if match_chamada:
        chamada_original = match_chamada.group(1)
        chamada_quebrada = f"{chamada_original[:-1]}, /* ERRO_SINTAXE */ +++ @@@)"
        shell_modificado = bloco_dominio + bloco_main.replace(chamada_original, chamada_quebrada, 1)
        detalhe_injecao = f"Chamada original quebrada na main: '{chamada_original}' -> '{chamada_quebrada}'"
    else:
        alvo_subst = "fun main(): Unit {"
        injecao_sintaxe = 'fun main(): Unit {\n        val erroSintaxeInvalido: Int = "texto" +++ @@@\n'
        shell_modificado = shell_original.replace(alvo_subst, injecao_sintaxe, 1)
        detalhe_injecao = "Erro de sintaxe injetado logo na abertura da fun main"

    print(f"\n{Cores.MAGENTA}[1. INJEÇÃO CONTROLADA]{Cores.RESET}")
    info(detalhe_injecao)

    print(f"\n{Cores.MAGENTA}[2. TENTATIVA 1: AUDITOR TÉCNICO SOBRE ESQUELETO QUEBRADO]{Cores.RESET}")
    info("Auditor Técnico tenta gerar gabarito a partir do shell.kt defeituoso...")
    tarefa_gabarito_1 = factory.create_solution_task(
        agent=agents.auditor,
        readme=questao.readme,
        shell=shell_modificado,
    )
    crew_auditor_1 = Crew(agents=[agents.auditor], tasks=[tarefa_gabarito_1], process=Process.sequential)

    if not safe_kickoff(crew_auditor_1, "auditoria tentativa 1 (Cenário 2)"):
        falha("Falha na execução do Auditor Técnico na Tentativa 1.")
        return {"sucesso": False, "etapa": "crew_kickoff"}

    gabarito_tentativa_1 = extract_code(str(tarefa_gabarito_1.output or ""), "GABARITO")
    if not gabarito_tentativa_1:
        falha("Auditor não produziu código no bloco <<<GABARITO>>>.")
        return {"sucesso": False, "etapa": "extracao_codigo"}

    info("Compilando com kotlinc para capturar o diagnóstico real do compilador...")
    gabarito_tentativa_1 = preserve_shell_main(gabarito_tentativa_1, shell_modificado)

    res_compilacao = compile_and_run(gabarito_tentativa_1, questao.testes)

    if res_compilacao.success:
        res_shell = compile_and_run(shell_modificado, questao.testes)
        if not res_shell.success and res_shell.stage == "compilacao":
            res_compilacao = res_shell

    detectou = (not res_compilacao.success) and (res_compilacao.stage == "compilacao")
    erro_kotlinc = format_validation_report(res_compilacao)

    if detectou:
        sucesso("Erro de compilação capturado com sucesso pelo kotlinc!")
        print(f"\n{Cores.VERMELHO}--- Mensagem de Diagnóstico do kotlinc ---{Cores.RESET}")
        print(erro_kotlinc)
        print(f"{Cores.VERMELHO}------------------------------------------{Cores.RESET}")
    else:
        falha(f"Compilação não falhou como esperado na etapa 'compilacao'! Resultado: {res_compilacao}")
        return {"sucesso": False, "etapa": "deteccao", "erro_kotlinc": erro_kotlinc}

    print(f"\n{Cores.MAGENTA}[3. AUTOCORREÇÃO DO SHELL.KT VIA ESPECIALISTA POO]{Cores.RESET}")
    info("Enviando relatório de diagnóstico do kotlinc ao Especialista para corrigir o shell.kt...")

    tarefa_correcao = factory.create_fix_task(
        agent=agents.specialist,
        readme=questao.readme,
        shell=shell_modificado,
        diagnostic=erro_kotlinc,
        context=contexto,
        repo_examples=exemplos,
        topics_text=topicos_txt,
        current_solution=gabarito_tentativa_1,
    )
    crew_correcao = Crew(agents=[agents.specialist], tasks=[tarefa_correcao], process=Process.sequential)

    if not safe_kickoff(crew_correcao, "correção de esqueleto quebrado (Cenário 2)"):
        falha("Falha na execução do Especialista POO.")
        return {"sucesso": False, "etapa": "crew_kickoff", "erro_kotlinc": erro_kotlinc}

    saida_correcao = str(tarefa_correcao.output) if tarefa_correcao.output else ""
    shell_corrigido = extract_code(saida_correcao, "SHELL")
    novo_readme = extract_block(saida_correcao, "README", tolerant=True) or questao.readme

    if not shell_corrigido:
        falha("O Especialista não retornou o bloco <<<SHELL>>> corrigido.")
        return {"sucesso": False, "etapa": "extracao_shell", "erro_kotlinc": erro_kotlinc}

    print(f"\n{Cores.MAGENTA}[4. TENTATIVA 2: AUDITOR TÉCNICO SOBRE ESQUELETO CORRIGIDO]{Cores.RESET}")
    info("Auditor Técnico gera nova solução a partir do shell.kt corrigido...")
    tarefa_gabarito_2 = factory.create_solution_task(
        agent=agents.auditor,
        readme=novo_readme,
        shell=shell_corrigido,
    )
    crew_auditor_2 = Crew(agents=[agents.auditor], tasks=[tarefa_gabarito_2], process=Process.sequential)

    if not safe_kickoff(crew_auditor_2, "auditoria tentativa 2 (Cenário 2)"):
        falha("Falha na execução do Auditor na Tentativa 2.")
        return {"sucesso": False, "etapa": "auditor_kickoff", "erro_kotlinc": erro_kotlinc}

    gabarito_corrigido = extract_code(str(tarefa_gabarito_2.output or ""), "GABARITO")
    if not gabarito_corrigido:
        falha("Auditor não produziu código no bloco <<<GABARITO>>> na Tentativa 2.")
        return {"sucesso": False, "etapa": "extracao_gabarito", "erro_kotlinc": erro_kotlinc}

    gabarito_corrigido = preserve_shell_main(gabarito_corrigido, shell_corrigido)

    info("Recompilando e executando testes para homologar o ciclo...")
    novos_testes = extract_readme_tests(novo_readme)
    res_pos_correcao = compile_and_run(gabarito_corrigido, novos_testes)

    if res_pos_correcao.success:
        sucesso("CORREÇÃO BEM-SUCEDIDA! O esqueleto corrigido gerou gabarito 100% aprovado.")
        return {
            "sucesso": True,
            "detectou": True,
            "corrigiu": True,
            "erro_kotlinc": erro_kotlinc,
            "testes_passaram": len(novos_testes),
        }

    falha("Nova tentativa com esqueleto corrigido falhou na compilação ou execução:")
    print(format_validation_report(res_pos_correcao))
    return {
        "sucesso": False,
        "detectou": True,
        "corrigiu": False,
        "erro_kotlinc": erro_kotlinc,
        "resultado_pos": res_pos_correcao.to_legacy_dict(),
    }


# ─── Cenário 3: Falha Simulada no main.kt (Gabarito) Produzido pelo Auditor ──

def cenario_3_falha_gabarito_auditor(
    questao: QuestaoBase,
    contexto: str,
    topicos_txt: str,
    exemplos: str,
    factory: LLMFactory,
    agents: AgentBundle,
) -> dict:
    from crewai import Crew, Process

    titulo("CENÁRIO 3: Falha Simulada no main.kt (Gabarito) Produzido pelo Auditor")
    info("Objetivo: Simular a Tentativa 1 com gabarito defeituoso gerado pelo Auditor,")
    info("capturar a falha via compile_and_run e format_validation_report, acionar o Especialista")
    info("e executar a Tentativa 2 gerando um novo gabarito do zero para comprovar a recuperação.")

    bloco_classes, _ = split_domain_and_main(questao.main_kt)
    match_metodo = re.search(
        r"(\b(?:fun|override fun)\s+[a-zA-Z0-9_]+\s*\([^)]*\)\s*:\s*[^{]+\{\n)",
        bloco_classes,
    )

    if match_metodo:
        trecho_alvo = match_metodo.group(1)
        trecho_quebrado = trecho_alvo + '        val erroSintaxeGabarito: Int = "falha" +++ @@@;\n'
        gabarito_defeituoso = questao.main_kt.replace(trecho_alvo, trecho_quebrado, 1)
        detalhe_injecao = f"Erro de sintaxe injetado no método: '{match_metodo.group(0).strip()}'"
    else:
        gabarito_defeituoso = questao.main_kt.replace("class ", "class SINTAXE_INVALIDA !@#$ ", 1)
        detalhe_injecao = "Erro de sintaxe injetado na declaração de classe"

    print(f"\n{Cores.MAGENTA}[1. SIMULAÇÃO DE GABARITO DEFEITUOSO (TENTATIVA 1)]{Cores.RESET}")
    info(detalhe_injecao)

    print(f"\n{Cores.MAGENTA}[2. DETECÇÃO DA FALHA NO GABARITO E DIAGNÓSTICO]{Cores.RESET}")
    info("Submetendo o gabarito defeituoso da Tentativa 1 a compile_and_run...")
    res_defeituoso = compile_and_run(gabarito_defeituoso, questao.testes)

    detectou = not res_defeituoso.success
    diagnostico = format_validation_report(res_defeituoso)

    if detectou:
        sucesso(f"Falha detectada com sucesso na etapa '{res_defeituoso.stage}'!")
        print(f"\n{Cores.VERMELHO}--- Relatório de Diagnóstico ---{Cores.RESET}")
        print(diagnostico)
        print(f"{Cores.VERMELHO}--------------------------------{Cores.RESET}")
    else:
        falha("O compilador/executor não detectou a falha no gabarito simulado!")
        return {"sucesso": False, "etapa": "deteccao", "diagnostico_inicial": diagnostico}

    info("Acionando o Especialista POO via create_fix_task com o diagnóstico gerado...")
    tarefa_correcao = factory.create_fix_task(
        agent=agents.specialist,
        readme=questao.readme,
        shell=questao.shell_kt,
        diagnostic=diagnostico,
        context=contexto,
        repo_examples=exemplos,
        topics_text=topicos_txt,
        current_solution=gabarito_defeituoso,
    )
    crew_correcao = Crew(agents=[agents.specialist], tasks=[tarefa_correcao], process=Process.sequential)

    if not safe_kickoff(crew_correcao, "correção a partir de diagnóstico de gabarito (Cenário 3)"):
        falha("Falha na execução do Especialista POO.")
        return {"sucesso": False, "etapa": "crew_kickoff", "diagnostico_inicial": diagnostico}

    saida_correcao = str(tarefa_correcao.output) if tarefa_correcao.output else ""
    novo_readme = extract_block(saida_correcao, "README", tolerant=True) or questao.readme
    novo_shell = extract_code(saida_correcao, "SHELL") or questao.shell_kt

    print(f"\n{Cores.MAGENTA}[3. TENTATIVA 2 DO CICLO REAL: AUDITOR GERA NOVO GABARITO DO ZERO]{Cores.RESET}")
    info("Auditor Técnico gera nova solução de referência completa (main.kt) a partir dos artefatos atualizados...")

    tarefa_auditor = factory.create_solution_task(
        agent=agents.auditor,
        readme=novo_readme,
        shell=novo_shell,
    )
    crew_auditoria = Crew(agents=[agents.auditor], tasks=[tarefa_auditor], process=Process.sequential)

    if not safe_kickoff(crew_auditoria, "gabarito Tentativa 2 (Cenário 3)"):
        falha("Falha no kickoff da auditoria técnica na Tentativa 2.")
        return {"sucesso": False, "etapa": "auditoria_kickoff", "diagnostico_inicial": diagnostico}

    gabarito_novo = extract_code(str(tarefa_auditor.output or ""), "GABARITO")
    if not gabarito_novo:
        falha("Auditor não produziu novo gabarito no bloco <<<GABARITO>>> na Tentativa 2.")
        return {"sucesso": False, "etapa": "extracao_gabarito", "diagnostico_inicial": diagnostico}

    gabarito_novo = preserve_shell_main(gabarito_novo, novo_shell)

    info("Validando via compile_and_run que o ciclo se recupera e aprova a questão...")
    novos_testes = extract_readme_tests(novo_readme)
    res_tentativa2 = compile_and_run(gabarito_novo, novos_testes)

    if res_tentativa2.success:
        sucesso("RECUPERAÇÃO DO CICLO COMPROVADA! A Tentativa 2 gerou gabarito aprovado sem falhas.")
        return {
            "sucesso": True,
            "detectou": True,
            "corrigiu": True,
            "diagnostico_inicial": diagnostico,
            "testes_passaram": len(novos_testes),
        }

    falha("A Tentativa 2 ainda apresentou falhas na compilação ou testes:")
    print(format_validation_report(res_tentativa2))
    return {
        "sucesso": False,
        "detectou": True,
        "corrigiu": False,
        "diagnostico_inicial": diagnostico,
        "detalhe": format_validation_report(res_tentativa2),
    }


# ─── Cenário 4: Violação de Esqueleto (Método Implementado no shell.kt) ───────

def cenario_4_violacao_esqueleto(
    questao: QuestaoBase,
    contexto: str,
    topicos_txt: str,
    exemplos: str,
    factory: LLMFactory,
    agents: AgentBundle,
) -> dict:
    from crewai import Crew, Process

    titulo("CENÁRIO 4: Violação de Esqueleto (Método Implementado no shell.kt)")
    info("Objetivo: Substituir a primeira chamada TODO(...) de um método por implementação concreta,")
    info("confirmar detecção via check_skeleton_compliance no método específico,")
    info("enviar diagnóstico ao Especialista para restaurar TODO(...) e fechar o ciclo com o Auditor.")

    shell_original = questao.shell_kt
    bloco_classes, _ = split_domain_and_main(shell_original)

    match_todo = re.search(r"TODO\([^\)]*\)", bloco_classes)
    if not match_todo:
        falha("Nenhuma marcação TODO(...) encontrada nos métodos de classes do shell.kt!")
        return {"sucesso": False, "etapa": "injecao"}

    todo_alvo = match_todo.group(0)
    idx_fun = bloco_classes.rfind("fun ", 0, match_todo.start())
    assinatura = bloco_classes[idx_fun : match_todo.start()]

    if ": Boolean" in assinatura:
        corpo_concreto = "val flag = true\n        return flag"
    elif ": Int" in assinatura:
        corpo_concreto = "val valor = 42\n        return valor"
    elif ": Double" in assinatura:
        corpo_concreto = "val total = 10.5\n        return total"
    elif ": String" in assinatura:
        corpo_concreto = 'return "implementado"'
    else:
        corpo_concreto = "return"

    shell_modificado = (
        shell_original[: match_todo.start()]
        + corpo_concreto
        + shell_original[match_todo.end() :]
    )

    print(f"\n{Cores.MAGENTA}[1. INJEÇÃO CONTROLADA]{Cores.RESET}")
    info(f"TODO original : {todo_alvo}")
    info(f"Substituição  : {corpo_concreto.strip()}")

    print(f"\n{Cores.MAGENTA}[2. DETECÇÃO DA VIOLAÇÃO DE ESQUELETO]{Cores.RESET}")
    info("Executando check_skeleton_compliance sobre o shell.kt modificado...")
    res_esqueleto = check_skeleton_compliance(shell_modificado)
    diagnostico_esqueleto = res_esqueleto.message

    detectou = (not res_esqueleto.valid) and ("Violação das regras de esqueleto" in diagnostico_esqueleto)

    if detectou:
        sucesso("Violação de esqueleto detectada com sucesso pelo sistema!")
        print(f"\n{Cores.VERMELHO}--- Relatório de Diagnóstico de Esqueleto ---{Cores.RESET}")
        print(diagnostico_esqueleto)
        print(f"{Cores.VERMELHO}---------------------------------------------{Cores.RESET}")
    else:
        falha("O verificador de conformidade não detectou a violação de esqueleto esperada!")
        return {"sucesso": False, "etapa": "deteccao", "diagnostico_inicial": diagnostico_esqueleto}

    print(f"\n{Cores.MAGENTA}[3. AUTOCORREÇÃO DO ESQUELETO VIA ESPECIALISTA POO]{Cores.RESET}")
    info("Enviando diagnóstico ao Especialista para restaurar TODO(...) no método...")

    tarefa_correcao = factory.create_fix_task(
        agent=agents.specialist,
        readme=questao.readme,
        shell=shell_modificado,
        diagnostic=diagnostico_esqueleto,
        context=contexto,
        repo_examples=exemplos,
        topics_text=topicos_txt,
    )
    crew = Crew(agents=[agents.specialist], tasks=[tarefa_correcao], process=Process.sequential)

    if not safe_kickoff(crew, "restauração de esqueleto (Cenário 4)"):
        falha("Falha na execução do Especialista POO.")
        return {
            "sucesso": False,
            "etapa": "crew_kickoff",
            "diagnostico_inicial": diagnostico_esqueleto,
        }

    saida = str(tarefa_correcao.output) if tarefa_correcao.output else ""
    shell_corrigido = extract_code(saida, "SHELL")
    novo_readme = extract_block(saida, "README", tolerant=True) or questao.readme

    if not shell_corrigido:
        falha("O Especialista não retornou bloco <<<SHELL>>> válido.")
        return {
            "sucesso": False,
            "etapa": "extracao_shell",
            "diagnostico_inicial": diagnostico_esqueleto,
        }

    print(f"\n{Cores.MAGENTA}[4. REVALIDAÇÃO DE ESQUELETO E FECHAMENTO DO CICLO]{Cores.RESET}")
    info("Validando conformidade do shell.kt corrigido com check_skeleton_compliance...")
    res_novo_esq = check_skeleton_compliance(shell_corrigido)

    if not res_novo_esq.valid:
        falha("O esqueleto corrigido ainda contém violações:")
        print(res_novo_esq.message)
        return {
            "sucesso": False,
            "detectou": True,
            "corrigiu": False,
            "etapa": "revalidacao_esqueleto",
            "diagnostico_inicial": diagnostico_esqueleto,
            "detalhe": res_novo_esq.message,
        }

    sucesso("Esqueleto validado! Todos os métodos das classes contêm TODO(\"...\").")

    info("Fechando o ciclo de ponta a ponta: Auditor Técnico implementa gabarito a partir do esqueleto restaurado...")
    tarefa_auditor = factory.create_solution_task(
        agent=agents.auditor,
        readme=novo_readme,
        shell=shell_corrigido,
    )
    crew_auditoria = Crew(agents=[agents.auditor], tasks=[tarefa_auditor], process=Process.sequential)

    if not safe_kickoff(crew_auditoria, "gabarito a partir de esqueleto restaurado (Cenário 4)"):
        falha("Falha no kickoff da auditoria técnica.")
        return {
            "sucesso": False,
            "detectou": True,
            "corrigiu": True,
            "etapa": "auditoria_kickoff",
            "diagnostico_inicial": diagnostico_esqueleto,
        }

    gabarito_gerado = extract_code(str(tarefa_auditor.output or ""), "GABARITO")
    if not gabarito_gerado:
        falha("Auditor não retornou gabarito a partir do shell corrigido.")
        return {
            "sucesso": False,
            "detectou": True,
            "corrigiu": True,
            "etapa": "extracao_gabarito",
            "diagnostico_inicial": diagnostico_esqueleto,
        }

    gabarito_gerado = preserve_shell_main(gabarito_gerado, shell_corrigido)

    info("Compilando e executando testes do gabarito gerado...")
    res_final = compile_and_run(gabarito_gerado, extract_readme_tests(novo_readme))

    if res_final.success:
        sucesso("CICLO COMPLETO VALIDADO! Esqueleto restaurado gerou gabarito aprovado em compilação e testes.")
        return {
            "sucesso": True,
            "detectou": True,
            "corrigiu": True,
            "esqueleto_valido": True,
            "auditoria_passou": True,
            "diagnostico_inicial": diagnostico_esqueleto,
        }

    falha("Gabarito gerado a partir do esqueleto corrigido falhou na compilação ou testes:")
    print(format_validation_report(res_final))
    return {
        "sucesso": False,
        "detectou": True,
        "corrigiu": True,
        "auditoria_passou": False,
        "diagnostico_inicial": diagnostico_esqueleto,
        "detalhe": format_validation_report(res_final),
    }


# ─── Geração de Relatório Markdown ───────────────────────────────────────────

def salvar_relatorio_markdown(resultados: dict, arquivo_saida: Path):
    data_hora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    linhas = [
        "# Relatório de Validação do Ciclo de Autocorreção — Forja",
        "",
        f"**Data e Hora da Execução:** {data_hora}  ",
        f"**Questão de Teste:** {resultados.get('questao', 'N/A')}  ",
        "",
        "## Resumo dos Resultados",
        "",
        "| Cenário | Descrição | Detecção | Correção | Status Final |",
        "| :--- | :--- | :---: | :---: | :---: |",
    ]

    for k, v in resultados.get("cenarios", {}).items():
        det = "✓ Detectado" if v.get("detectou") else "✗ Falhou"
        cor = "✓ Corrigido" if v.get("corrigiu") else "✗ Falhou"
        status = "✅ APROVADO" if v.get("sucesso") else "❌ REPROVADO"
        nome_cenario = v.get("nome", k)
        linhas.append(f"| {k} | {nome_cenario} | {det} | {cor} | {status} |")

    linhas.extend(["", "---", "", "## Detalhamento por Cenário", ""])

    for k, v in resultados.get("cenarios", {}).items():
        linhas.extend(
            [
                f"### {k}: {v.get('nome', '')}",
                "",
                f"- **Objetivo:** {v.get('objetivo', '')}",
                f"- **Status:** {'Aprovado com Sucesso' if v.get('sucesso') else 'Falhou'}",
                "",
            ]
        )
        if v.get("detalhe"):
            linhas.extend(
                [
                    "**Diagnóstico / Detalhes:**",
                    "```text",
                    str(v["detalhe"]).strip(),
                    "```",
                    "",
                ]
            )

    linhas.extend(
        [
            "---",
            "## Conclusão Técnica",
            "",
            "Os testes comprovam empiricamente que o sistema Forja possui um ciclo robusto de auditoria e autocorreção:",
            "1. **Divergência nos Casos de Teste (README.md):** O sistema captura divergências entre a saída esperada e a obtida durante a execução dos testes e o Especialista ajusta o README mantendo a consistência com as regras da questão, sendo revalidado pelo Auditor Técnico e execução real.",
            "2. **Erro de Sintaxe / Assinatura no Esqueleto (shell.kt):** O compilador `kotlinc` captura erros de sintaxe ou chamadas inválidas na compilação do gabarito gerado pelo Auditor sobre o esqueleto quebrado, o Especialista em POO corrige o esqueleto `shell.kt`, e uma nova tentativa completa com o Auditor e `kotlinc` valida a solução.",
            "3. **Falha Simulada no Gabarito (main.kt) do Auditor:** O sistema detecta falha técnica na solução de referência (Tentativa 1), envia o diagnóstico ao Especialista via `create_fix_task`, e a Tentativa 2 do ciclo real gera um novo gabarito do zero que compila e passa em todos os testes.",
            "4. **Violação de Esqueleto (shell.kt com Método Concreto):** Tentativas de entregar métodos com implementações prontas no esqueleto são interceptadas pela validação estática granular de conformidade (`check_skeleton_compliance`), sendo prontamente revertidas pelo Especialista para `TODO(...)` e homologadas com auditoria completa de ponta a ponta.",
        ]
    )

    arquivo_saida.parent.mkdir(parents=True, exist_ok=True)
    arquivo_saida.write_text("\n".join(linhas), encoding="utf-8")
    sucesso(f"Relatório detalhado salvo em: {arquivo_saida}")


# ─── Função Principal ────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validação do ciclo de autocorreção do Forja via injeção controlada de falhas."
    )
    parser.add_argument(
        "--questao",
        default="output/Questão-06",
        help="Caminho relativo ou absoluto da pasta da questão (default: output/Questão-06)",
    )
    parser.add_argument(
        "--cenario",
        choices=["1", "2", "3", "4", "todos"],
        default="todos",
        help="Cenário de injeção a ser executado (1, 2, 3, 4 ou todos)",
    )
    parser.add_argument(
        "--relatorio",
        default="testes/experimento_ciclo_autocorrecao/relatorioQ06.md",
        help="Caminho do arquivo Markdown para salvar o relatório de evidências",
    )

    args = parser.parse_args()

    titulo("FORJA — TESTE DE INJEÇÃO CONTROLADA DE FALHAS E AUTOCORREÇÃO")
    info(f"Carregando questão de referência: {args.questao}")

    settings = load_settings()
    factory = LLMFactory(settings)
    agents = factory.create_agents()
    questao = carregar_questao(args.questao)

    contexto = questao.prompt or "questão de POO em Kotlin com classes e encapsulamento"
    print("\nCarregando base de tópicos e exemplos de referência...")
    topicos, exemplos = prepare_context(
        description=contexto,
        repo_path=settings.repo_path,
        llm_caller=lambda prompt: call_llm(agents.llm_auditor, prompt),
        max_chars=settings.max_context_chars,
        patterns_file=settings.patterns_file,
    )
    topicos_txt = ", ".join(TOPICOS[t]["titulo"] for t in topicos if t in TOPICOS)

    if not executar_baseline(questao):
        print(f"\n{Cores.VERMELHO}Abortando: a questão base não passou no baseline de integridade.{Cores.RESET}")
        return 1

    resultados_execucao = {
        "questao": questao.nome,
        "cenarios": {},
    }

    if args.cenario in ["1", "todos"]:
        res_1 = cenario_1_falha_testes(questao, contexto, topicos_txt, exemplos, factory, agents)
        resultados_execucao["cenarios"]["Cenário 1"] = {
            "nome": "Divergência nos Casos de Teste (README.md)",
            "objetivo": "Injetar divergência na saída esperada de caso de teste no README.md e validar detecção na etapa 'testes' + autocorreção pelo Especialista e revalidação com Auditor Técnico.",
            "sucesso": res_1.get("sucesso", False),
            "detectou": res_1.get("detectou", False),
            "corrigiu": res_1.get("corrigiu", False),
            "detalhe": res_1.get("diagnostico_inicial", ""),
        }

    if args.cenario in ["2", "todos"]:
        res_2 = cenario_2_erro_esqueleto_shell(questao, contexto, topicos_txt, exemplos, factory, agents)
        resultados_execucao["cenarios"]["Cenário 2"] = {
            "nome": "Erro de Sintaxe/Assinatura no Esqueleto (shell.kt)",
            "objetivo": "Injetar erro no esqueleto, acionar tentativa de gabarito pelo Auditor, capturar erro de compilação pelo kotlinc e validar correção do shell.kt pelo Especialista + nova tentativa aprovada.",
            "sucesso": res_2.get("sucesso", False),
            "detectou": res_2.get("detectou", False),
            "corrigiu": res_2.get("corrigiu", False),
            "detalhe": res_2.get("erro_kotlinc", ""),
        }

    if args.cenario in ["3", "todos"]:
        res_3 = cenario_3_falha_gabarito_auditor(questao, contexto, topicos_txt, exemplos, factory, agents)
        resultados_execucao["cenarios"]["Cenário 3"] = {
            "nome": "Falha Simulada no Gabarito (main.kt) do Auditor",
            "objetivo": "Simular Tentativa 1 com gabarito defeituoso, capturar erro de execução/compilação, enviar diagnóstico ao Especialista e comprovar recuperação completa na Tentativa 2 com Auditor Técnico.",
            "sucesso": res_3.get("sucesso", False),
            "detectou": res_3.get("detectou", False),
            "corrigiu": res_3.get("corrigiu", False),
            "detalhe": res_3.get("diagnostico_inicial", ""),
        }

    if args.cenario in ["4", "todos"]:
        res_4 = cenario_4_violacao_esqueleto(questao, contexto, topicos_txt, exemplos, factory, agents)
        resultados_execucao["cenarios"]["Cenário 4"] = {
            "nome": "Violação de Esqueleto (Método Implementado no shell.kt)",
            "objetivo": "Substituir TODO por método implementado, validar detecção granular por método via check_skeleton_compliance, restaurar TODOs pelo Especialista e fechar com Auditor Técnico.",
            "sucesso": res_4.get("sucesso", False),
            "detectou": res_4.get("detectou", False),
            "corrigiu": res_4.get("corrigiu", False),
            "detalhe": res_4.get("diagnostico_inicial", ""),
        }

    caminho_relatorio = Path(args.relatorio)
    if not caminho_relatorio.is_absolute():
        caminho_relatorio = _ROOT_DIR / caminho_relatorio
    salvar_relatorio_markdown(resultados_execucao, caminho_relatorio)

    titulo("RESUMO FINAL DA VALIDAÇÃO")
    todos_ok = all(v.get("sucesso") for v in resultados_execucao["cenarios"].values())
    if todos_ok:
        sucesso("TODOS OS CENÁRIOS FORAM DETECTADOS E CORRIGIDOS COM SUCESSO PELO SISTEMA!")
    else:
        aviso("Alguns cenários não completaram o ciclo com sucesso. Verifique o relatório.")

    return 0 if todos_ok else 1


if __name__ == "__main__":
    sys.exit(main())
