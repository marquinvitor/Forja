---
index_content: |2
    - Descrição: (uma frase)
    - Domínio: (uma frase)
    - Objetivos: (uma frase)
---
# [TIPO] Título da questão

<!-- toc-table -->

![_](assets/cover.webp)

## Intro

(história criativa + descrição dos atributos, construtor e métodos)

## Regras

- (uma regra por linha)

## Diagrama

```mermaid
%%{init: { "fontFamily": "monospace" } }%%
classDiagram
    direction TB

    class Slipper {
        +MIN_SIZE : Int$
        -size : Int
        +getSize() Int
        +setSize(size : Int) Boolean
    }

    class Main {
        +main() Unit
    }

    Main ..> Slipper : creates and uses
```
## Guide

* (passo 1: o que implementar primeiro e o cuidado principal)
* (passo 2)
* (passo 3)
* (passo 4)

Perguntas de reflexão: (uma ou mais perguntas sobre decisões de design da questão)?

## Shell

```bash
#TEST_CASE iniciando

$init lion roar
$show
lion:0:roar
$grow 1
$noise
roar
$end
```

```bash
#TEST_CASE morrendo

$init cat meow
$grow 4
warning: animal is dead
$noise
RIP
$end
```

<!-- MERMAID -->
