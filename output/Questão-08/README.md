---
index_content: |2
    - Descrição: Gerenciar diferentes variedades de abacaxis e calcular seus preços de venda utilizando herança e polimorfismo.
    - Domínio: Sistema de gerenciamento e precificação para uma loja de abacaxis.
    - Objetivos: Aplicar despacho polimórfico e abstração para tratar diferentes tipos de abacaxis através de uma interface comum.
---
# [TRAIN] Loja de Abacaxis

<!-- toc-table -->

![_](assets/cover.webp)

## Intro

Seu Valdir abriu a *Rei dos Abacaxis*, uma boutique de frutas tropicais no centro da cidade. Com a grande variedade de abacaxis recebidos diariamente dos produtores rurais, ele começou a enfrentar problemas no caixa: cada variedade tem uma composição de custo e precificação distinta. O Abacaxi Pérola, por ser muito doce e macio, tem um valor adicional por quilo devido ao seu bônus de doçura. Já o Abacaxi Hawai, mais ácido e resistente, possui uma taxa fixa de transporte e conservação adicionada ao valor final da pesagem.

Para evitar confusões dos atendentes e garantir que a balança calcule os valores de forma automática e precisa, Seu Valdir contratou você para desenvolver o núcleo de gerenciamento de estoque e precificação da loja.

O sistema deve trabalhar orientado a objetos, garantindo que o cálculo de preço de qualquer variedade seja disparado polimorficamente através de uma classe base comum, sem que o sistema de vendas precise saber detalhes internos ou fazer checagens manuais de tipo (`is` ou `cast`).

### Entidades e Comportamento

- **`Pineapple`** (classe abstrata):
  - Atributos privados:
    - `name: String` (nome identificador único do lote/fruta)
    - `basePrice: Double` (preço base da fruta)
  - Métodos:
    - `getName(): String`: retorna o nome da fruta.
    - `getBasePrice(): Double`: retorna o preço base.
    - `abstract fun calculatePrice(weight: Double): Double`: calcula o valor final da fruta a partir do peso fornecido.
    - `abstract fun getType(): String`: retorna o nome da variedade (ex: `"Perola"` ou `"Hawai"`).
    - `fun toString(): String`: formata o abacaxi na forma `- Nome: Tipo, base: PrecoBase`.
- **`Perola`** (subclasse de `Pineapple`):
  - Fórmula: `(basePrice + 1.0) * weight` (o bônus de doçura adiciona 1.00 ao preço base por quilo).
  - Variedade: `"Perola"`.
- **`Hawai`** (subclasse de `Pineapple`):
  - Fórmula: `(basePrice * weight) + 2.0` (adiciona uma taxa fixa de conservação de 2.00 ao total).
  - Variedade: `"Hawai"`.
- **`Store`**:
  - Atributo privado `pineapples: MutableList<Pineapple>`.
  - Métodos de manipulação para cadastrar abacaxis, buscar por nome e listar os itens cadastrados.

## Regras

- Nomes de abacaxis são identificadores únicos no estoque (não podem existir dois abacaxis com o mesmo nome).
- Não é permitido cadastrar abacaxis com preço base menor ou igual a zero (`fail: preco base invalido`).
- Ao cadastrar um abacaxi com nome já existente, o sistema deve emitir: `fail: abacaxi com esse nome ja existe`.
- O peso fornecido no comando `calculate` deve ser estritamente maior que zero (`fail: peso deve ser maior que zero`).
- Se o abacaxi buscado para cálculo não existir na loja, o sistema deve emitir: `fail: abacaxi nao encontrado`.
- Os valores monetários e pesos exibidos no cálculo e na listagem devem ser formatados com duas casas decimais (`%.2f`).
- As classes do domínio de negócio não realizam impressões na tela nem interagem diretamente com o terminal; apenas lançam exceções ou retornam valores ao Shell.

## Diagrama

```mermaid
%%{init: { "fontFamily": "monospace" } }%%
classDiagram
    direction TB

    class Pineapple {
        <<abstract>>
        -name : String
        -basePrice : Double
        +getName() String
        +getBasePrice() Double
        +calculatePrice(weight : Double)* Double
        +getType()* String
        +toString() String
    }

    class Perola {
        +Perola(name : String, basePrice : Double)
        +calculatePrice(weight : Double) Double
        +getType() String
    }

    class Hawai {
        +Hawai(name : String, basePrice : Double)
        +calculatePrice(weight : Double) Double
        +getType() String
    }

    class Store {
        -pineapples : List~Pineapple~
        +addPineapple(pineapple : Pineapple) Unit
        +getPineapple(name : String) Pineapple?
        +getAll() List~Pineapple~
        +clear() Unit
    }

    Pineapple <|-- Perola
    Pineapple <|-- Hawai
    Store "1" o-- "*" Pineapple : armazena
```

## Guide

* Comece criando a classe abstrata `Pineapple` com os atributos privados `name` e `basePrice`, métodos de acesso `getName()` e `getBasePrice()`, além dos métodos abstratos `calculatePrice(weight: Double): Double` e `getType(): String`.
* Implemente as classes `Perola` e `Hawai` estendendo `Pineapple`, sobrescrevendo os métodos necessários com suas fórmulas específicas.
* Crie a classe `Store` mantendo uma lista polimórfica `MutableList<Pineapple>` e implementando validações (como evitar nomes duplicados e validar valores positivos).
* No laço do Shell, conecte cada comando ao método correspondente e realize a formatação adequada dos resultados com `String.format(Locale.US, "%.2f", ...)`.

Perguntas de reflexão:
- Como a adição de uma nova variedade de abacaxi (como *Jupi*) impactaria a classe `Store` e o método de cálculo? O que isso demonstra sobre o princípio do Polimorfismo?

## Shell

```bash
#TEST_CASE cadastro_e_calculo_basico

$init
$add_perola Doce 5.00
$add_hawai Gigante 4.00
$show
- Doce: Perola, base: 5.00
- Gigante: Hawai, base: 4.00
$calculate Doce 2.00
- Doce: 12.00
$calculate Gigante 1.50
- Gigante: 8.00
$end
```

```bash
#TEST_CASE item_duplicado_e_nao_encontrado

$init
$add_perola Especial 6.00
$add_perola Especial 7.00
fail: abacaxi com esse nome ja existe
$calculate Inexistente 2.00
fail: abacaxi nao encontrado
$show
- Especial: Perola, base: 6.00
$end
```

```bash
#TEST_CASE validacao_de_entradas

$init
$add_perola Amargo 0.00
fail: preco base invalido
$add_hawai Azedo -3.50
fail: preco base invalido
$add_hawai Valido 4.50
$calculate Valido 0.00
fail: peso deve ser maior que zero
$calculate Valido -1.50
fail: peso deve ser maior que zero
$show
- Valido: Hawai, base: 4.50
$end
```

```bash
#TEST_CASE preservacao_de_estado_e_multiplos_calculos

$init
$add_perola P1 5.50
$add_hawai H1 3.20
$add_perola P2 4.00
$show
- P1: Perola, base: 5.50
- H1: Hawai, base: 3.20
- P2: Perola, base: 4.00
$calculate P1 1.00
- P1: 6.50
$calculate P2 3.00
- P2: 15.00
$calculate H1 2.50
- H1: 10.00
$end
```

```bash
#TEST_CASE reinicializacao_e_loja_vazia

$init
$show
$add_hawai Tropical 5.00
$show
- Tropical: Hawai, base: 5.00
$calculate Tropical 2.00
- Tropical: 12.00
$init
$show
$calculate Tropical 2.00
fail: abacaxi nao encontrado
$end
```

<!-- MERMAID -->