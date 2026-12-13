<p align="center">
  <img src="logo.jpeg" alt="Logo Forja" width="180" />
</p>

# Forja

Gerador e auditor automático de questões de Programação Orientada a Objetos (POO) em Kotlin para o repositório [arcade](https://github.com/qxcodepoo/arcade.git) do professor David Sena Oliveira.

Você descreve em linguagem natural a questão desejada (contexto, classes, regras e tópicos de POO) pela **interface gráfica web** ou pela **CLI**. O sistema analisa o pedido, resolve pré-requisitos transitivos de POO, consulta padrões e exemplos do repositório `arcade` e gera a estrutura completa da questão: `README.md` (front matter, enunciado, regras, diagrama Mermaid, guia passo a passo e casos de teste `#TEST_CASE`), `src/kt/shell.kt` (esqueleto com `TODO(...)` para o estudante), `src/kt/main.kt` (solução completa compilada e validada pelo auditor), `metadata.json` (modelos, tokens, custos e resultado) e `assets/` para a capa.

---

## Como funciona

O pipeline coordena três agentes via CrewAI + LiteLLM, integrado a validação estática, compilação real (`kotlinc`) e execução isolada (`java`):

1. **Designer Instrucional de TI**: analisa a descrição do professor e os tópicos de POO detectados, elaborando história, regras de negócio, comandos do shell e casos de teste.
2. **Especialista em POO Kotlin**: gera o `README.md` padronizado e o esqueleto `shell.kt` (classes apenas com `TODO(...)` e função `main` completa).
3. **Validação estática e compilação *fail-fast***: antes de acionar o auditor, o Forja verifica front matter, seções obrigatórias, diagrama Mermaid, quantidade mínima de testes, conformidade de `TODO(...)` no esqueleto, ausência de `print`/`println` no domínio e compila `shell.kt` com `kotlinc`.
4. **Auditor Técnico de Qualidade**: implementa a solução de referência (`main.kt`) preservando exatamente a `main` do esqueleto. O sistema compila e executa todos os `#TEST_CASE` do `README.md`.

Se houver erro de compilação, violação estrutural ou divergência de saída, um diagnóstico detalhado (incluindo o código numerado) é gerado e enviado para correção até o limite configurável de tentativas. Caso uma questão atinja o limite sem aprovação total, você pode abrir a questão na **Biblioteca & Auditoria** (ou via `forja fix`) e rodar novamente o ciclo de auditoria para corrigi-la.

---

## Tópicos de POO suportados

O catálogo em [`data/topicos.json`](data/topicos.json) identifica automaticamente os tópicos necessários a partir da descrição (ou permite seleção manual) e resolve **pré-requisitos transitivos** automaticamente:

- `classes_objetos` — Classes e Objetos
- `encapsulamento_invariantes` — Encapsulamento e Invariantes
- `agregacao_delegacao` — Agregação e Delegação
- `desafios_agregacao_estados` — Desafios de agregação e estados
- `colecoes_lineares` — Coleções lineares
- `posicoes_fixas_ausencia` — Posições fixas e ausência
- `excecoes` — Exceções
- `mapas` — Mapas
- `indices_redundancia` — Índices e Redundância
- `polimorfismo` — Polimorfismo

O sistema consulta exemplos reais na pasta `base` do repositório `arcade` e utiliza o cache de padrões em [`data/padroes.json`](data/padroes.json) para manter aderência às convenções do repositório (classes de domínio puras sem `println`, mensagens em inglês na `main`, comandos prefixados com `$` nos testes e tipagem explícita em Kotlin).

---

## Requisitos

- **Python 3.12+**
- **uv** (recomendado) ou `pip`
- **Java JDK 17+** (`javac` e `java` no `PATH`)
- **Compilador Kotlin CLI** (`kotlinc` no `PATH`, necessário para compilação e auditoria)

No Arch Linux:

```bash
sudo pacman -S jdk-openjdk kotlin
```

No Ubuntu / Debian:

```bash
sudo apt update
sudo apt install default-jdk
```

Para instalar o `kotlinc` via SDKMAN:

```bash
sdk install kotlin
```

---

## Instalação

Clone o repositório e instale as dependências:

```bash
git clone https://github.com/marquinvitor/Forja.git
cd Forja
uv sync
```

> Alternativa com `venv` e `pip`:
> ```bash
> python3 -m venv .venv
> source .venv/bin/activate
> pip install -e .
> ```

### Configuração inicial (`.env`)

Copie o arquivo de exemplo (ou configure as chaves diretamente pela interface gráfica na aba **Modelos & Chaves**):

```bash
cp .env.example .env
```

Exemplo de `.env`:

```ini
# Informe apenas as chaves dos provedores que pretende utilizar
GEMINI_API_KEY=sua_chave_gemini_aqui
# OPENAI_API_KEY=sua_chave_openai_aqui
# ANTHROPIC_API_KEY=sua_chave_anthropic_aqui
# GROQ_API_KEY=sua_chave_groq_aqui
# OPENROUTER_API_KEY=sua_chave_openrouter_aqui
# DEEPSEEK_API_KEY=sua_chave_deepseek_aqui

CAMINHO_REPO=/home/seu-usuario/arcade/base
OUTPUT_DIR=/home/seu-usuario/Forja/output
```

---

## Uso pela Interface Gráfica (Recomendado)

O Forja possui uma interface gráfica web local pensada para o fluxo de trabalho de professores. Para iniciá-la:

```bash
uv run forja gui
```

Ou diretamente pelo ambiente virtual:

```bash
.venv/bin/forja gui
```

A aplicação abrirá automaticamente em **`http://127.0.0.1:8000`**.

Opções de inicialização:
- Definir outra porta: `uv run forja gui --port 8080`
- Subir sem abrir o navegador automaticamente: `uv run forja gui --no-browser`
- Encerrar o servidor: `Ctrl+C` no terminal

### Guia das abas da interface

#### 1. Nova questão
- Escreva a descrição em linguagem natural da atividade, escolha o nome da pasta de saída e o tipo (`[TRAIN]`, `[INFO]` ou `[CHALLENGE]`).
- Os **tópicos de POO** são detectados automaticamente conforme você digita (com indicação dos pré-requisitos transitivos), e podem ser ajustados clicando nos chips.
- Defina o **Máx. tentativas de auditoria** desejado para aquela geração.
- Clique em **Gerar questão** e acompanhe no **Diário da execução** cada etapa ao vivo (preparação, geração, compilação de `shell.kt`, auditoria, testes e eventuais correções), além do resumo final de tempo, tokens e custo estimado em USD.

#### 2. Biblioteca & Auditoria
- Lista todas as questões presentes na pasta de saída (`output/`), com filtros por **Todas**, **Com erro** e **Aprovadas** e busca por nome/tema.
- Ao abrir uma questão, você tem 5 abas de inspeção:
  - **Diagnóstico**: exibe o `diagnostico_final.txt` em caso de falha, checagens estruturais rápidas (README, esqueleto e ausência de `println` no domínio) e o resultado individual de cada `#TEST_CASE`.
  - **README.md** e **shell.kt**: editáveis diretamente na interface — você pode ajustar manualmente o enunciado, os testes ou o esqueleto e clicar em **Salvar edições**.
  - **main.kt**: visualização da solução de referência gerada pelo auditor.
  - **Metadados**: aprovação, `Pass@1`, tentativas usadas, tempo total, tokens de entrada/saída, custo estimado total e consumo detalhado por modelo.
- **Validar offline**: recompila `shell.kt` e `main.kt` e executa todos os casos de teste localmente, sem gastar tokens de API.
- **Reexecutar auditoria**: permite escolher um novo número de **Tentativas** e rodar novamente o ciclo de auditoria e autocorreção em qualquer questão já existente (ideal para consertar questões que atingiram o limite de tentativas na geração inicial).

#### 3. Modelos & Chaves
- **Chaves de API dos provedores**: cadastre, atualize ou remova chaves para **Google Gemini**, **OpenAI**, **Anthropic Claude**, **Groq**, **OpenRouter** e **DeepSeek** (salvas localmente no `.env`, exibidas sempre mascaradas e ignoradas pelo Git). Modelos locais via **Ollama** (`ollama/...`) não exigem chave.
- **Modelos por agente**: escolha independentemente o provedor, o modelo (por preset ou identificador LiteLLM customizado), a temperatura e o limite de tokens para cada um dos 3 agentes (**Designer**, **Especialista** e **Auditor**). Você pode combinar provedores diferentes na mesma execução.
- **Padrões da oficina**: configure tentativas padrão, mínimo de casos de teste, tipo de atividade padrão, caminho do repositório `arcade` e pasta de saída — tudo salvo em `forja.toml`.

---

## Uso pela Linha de Comando (CLI)

Todos os recursos também estão disponíveis via terminal:

```bash
# Modo interativo guiado
uv run forja

# Geração não-interativa
uv run forja generate \
  --prompt "3 classes, com encapsulamento, mapas e exceções, no contexto de biblioteca" \
  --name biblioteca_bairro \
  --topics encapsulamento_invariantes mapas excecoes \
  --type TRAIN

# Validação offline de uma questão existente (sem chamar LLM)
uv run forja validate output/Questão-01

# Reexecutar ciclo de auditoria e autocorreção em uma questão existente
uv run forja fix output/minha_questao

# Listar tópicos e testar detecção com pré-requisitos transitivos
uv run forja topics
uv run forja topics --detect "sistema com indice secundario e excecoes"

# Abrir a interface gráfica web
uv run forja gui
```

---

## Estrutura dos arquivos gerados

Cada questão salva em `output/` segue o padrão do repositório `arcade`:

```text
output/nome_da_questao/
├── README.md              # Enunciado, regras, diagrama Mermaid, guide e testes (#TEST_CASE)
├── src/
│   └── kt/
│       ├── main.kt        # Solução completa validada pelo auditor
│       └── shell.kt       # Esqueleto com TODO(...) para o estudante e main implementada
├── assets/                # Diretório reservado para a imagem de capa (cover.webp)
├── prompt.txt             # Descrição original utilizada na geração
├── metadata.json          # Modelos, tokens, custos (USD), tentativas e validações
└── diagnostico_final.txt  # Presente apenas quando a questão não passa em todas as validações
```

---

## Estrutura do projeto

```text
src/forja/
├── __init__.py
├── config.py             # Settings (.env / forja.toml), provedores, modelos, custos e caminhos
├── cli.py                # CLI (interativa, generate, validate, fix, topics e gui)
├── models.py             # Modelos Pydantic (TestCase, ValidationResult, RunReport, CostSummary)
├── topics.py             # Catálogo carregado de data/topicos.json e pré-requisitos transitivos
├── repository.py         # Leitura do repo arcade e cache em data/padroes.json
├── llm/
│   ├── factory.py        # Criação sob demanda de LLMs multiproviders e Agentes CrewAI
│   ├── cost_tracker.py   # Callback LiteLLM por execução (sem estado global) + fallback CrewAI
│   └── prompts/          # Templates de prompts separados fora do código Python
├── validation/
│   ├── parser.py         # Extração de blocos, #TEST_CASE e normalização de saída
│   ├── skeleton.py       # Checagem estática de TODOs, ausência de println no domínio e main
│   ├── readme_lint.py    # Validação de front matter, seções, Mermaid e quantidade de testes
│   └── kotlin_runner.py  # Compilação (shell.kt e main.kt) e execução isolada com kotlinc/java
├── web/
│   ├── app.py            # Aplicação Starlette e launcher Uvicorn
│   ├── jobs.py           # Execução em background com streaming SSE
│   ├── routes_config.py  # API de chaves multiproviders e modelos por agente
│   ├── routes_topics.py  # API de tópicos e detecção em tempo real
│   ├── routes_questions.py # API da biblioteca, validação offline, geração e reauditoria
│   └── static/           # Interface web modular (HTML, CSS editorial e ES modules JS)
├── pipeline.py           # Orquestração geração -> validação -> auditoria -> autocorreção
└── storage.py            # Salvamento de artefatos, diagnósticos e metadados
```
