---
index_content: |2
    - Descrição: Gerenciar uma agenda telefônica de tamanho fixo em um celular executando operações de CRUD.
    - Domínio: Coleção linear de tamanho fixo com índices limitados e validações de integridade.
    - Objetivos: Praticar encapsulamento de coleções de tamanho fixo, validação de limites de vetores e manipulação de referências nulas.
---
# [TRAIN] Lista de Contatos de Celular

<!-- toc-table -->

![_](assets/cover.webp)

## Intro

No início dos anos 2000, os primeiros celulares digitais enfrentavam severas restrições de memória de hardware. O chip de memória EEPROM do clássico modelo *Tijolão 3310* possuía espaço reservado para uma lista telefônica de exatamente 10 registros, identificados rigidamente pelas teclas numéricas de `0` a `9`.

Você foi contratado pela equipe de firmware para programar o módulo de gerenciamento dessa agenda telefônica. O sistema deve permitir criar, consultar, atualizar e remover contatos da memória fixa de 10 posições, garantindo que nenhum índice fora de faixa seja acessado e impedindo sobrescritas acidentais de números existentes.

### Classes e Métodos

- **`Contact`**:
  - Atributos: `name: String` e `number: String`.
  - Construtor: `Contact(name: String, number: String)`.
  - Métodos: `getName(): String`, `getNumber(): String`, `setName(name: String)`, `setNumber(number: String)`.
  - Formatação: `toString(): String` deve retornar `nome:numero`.

- **`CellPhone`**:
  - Atributos: `contacts: Array<Contact?>` (coleção linear interna com exatamente 10 posições, todas inicializadas com `null`).
  - Métodos:
    - `getContact(index: Int): Contact?`: retorna o contato da posição especificada ou `null` se a posição estiver vazia ou o índice for inválido.
    - `addContact(index: Int, name: String, number: String): Boolean`: adiciona um novo contato se o índice estiver entre `0` e `9` e o slot estiver vazio (`null`). Retorna `true` em caso de sucesso e `false` se o índice for inválido ou a posição já estiver ocupada.
    - `removeContact(index: Int): Boolean`: remove o contato da posição informada (atribuindo `null`). Retorna `true` em caso de sucesso e `false` se o índice for inválido ou a posição já estiver vazia.
    - `updateContact(index: Int, name: String, number: String): Boolean`: atualiza o nome e número do contato existente na posição indicada. Retorna `true` em caso de sucesso e `false` se o índice for inválido ou a posição estiver vazia.
    - `getCapacity(): Int`: retorna o tamanho fixo da memória (10).

- **`Shell / Main`**:
  - Processa os comandos de terminal, converte parâmetros e delega para o `CellPhone`.
  - Mensagens de erro padronizadas do shell:
    - Ao tentar operar em índice fora de `0..9`: `fail: invalid index`
    - Ao tentar adicionar em posição ocupada: `fail: position busy`
    - Ao tentar remover ou atualizar posição vazia: `fail: empty position`

## Regras

- A lista de contatos deve possuir exatamente 10 posições fixas, indexadas de 0 a 9.
- O acesso direto à coleção linear deve ser privado dentro de `CellPhone`.
- Nenhuma operação pode lançar exceções de estouro de vetor (`IndexOutOfBoundsException`); o índice deve ser validado antes do acesso.
- Uma posição ocupada não pode ser sobrescrita pelo comando `add`; para modificar uma posição ocupada deve-se usar `update`.
- Apenas posições ocupadas podem ser atualizadas ou removidas.
- O comando `show` exibe todas as 10 posições no formato `indice: contato` ou `indice: -` se vazia.

## Diagrama

```mermaid
%%{init: { "fontFamily": "monospace" } }%%
classDiagram
    direction TB

    class Contact {
        -name : String
        -number : String
        +Contact(name : String, number : String)
        +getName() String
        +getNumber() String
        +setName(name : String) Unit
        +setNumber(number : String) Unit
        +toString() String
    }

    class CellPhone {
        -contacts : Array~Contact?~
        +CellPhone()
        +getContact(index : Int) Contact?
        +addContact(index : Int, name : String, number : String) Boolean
        +removeContact(index : Int) Boolean
        +updateContact(index : Int, name : String, number : String) Boolean
        +getCapacity() Int
    }

    class Main {
        +main(args : Array~String~) Unit
    }

    CellPhone o--> Contact : armazena 0..10
    Main ..> CellPhone : gerencia
    Main ..> Contact : instancia
```

## Guide

* Comece criando a classe `Contact`. Implemente os atributos imutáveis ou mutáveis conforme o design, e garanta que o método `toString()` formate corretamente como `nome:numero`.
* Crie a classe `CellPhone`. Utilize um array de referências nulas `arrayOfNulls<Contact>(10)` para representar os slots de memória fixos.
* Crie um método utilitário privado `isValidIndex(index: Int): Boolean` em `CellPhone` que verifica se `index in 0 until 10`. Use-o em todas as operações de CRUD.
* Implemente os métodos `addContact`, `removeContact` e `updateContact` garantindo os retornos booleanos e a verificação do conteúdo do slot (`null` vs existente).
* No laço do `Shell`, conecte os comandos de texto aos métodos do modelo e imprima as mensagens de erro adequadas para cada cenário de falha.

Perguntas de reflexão:
- Por que utilizar um vetor de referências nulas de tamanho fixo em vez de uma lista dinâmica `ArrayList` neste cenário?
- Quais os riscos de permitir que a lista interna de contatos seja retornada diretamente por uma função pública sem proteção de cópia ou encapsulamento?

## Shell

```bash
#TEST_CASE inicializando_vazio

$show
0: -
1: -
2: -
3: -
4: -
5: -
6: -
7: -
8: -
9: -
$end
```

```bash
#TEST_CASE inserindo_contatos

$add 0 Joao 988887777
$add 2 Maria 977776666
$add 9 Carlos 966665555
$show
0: Joao:988887777
1: -
2: Maria:977776666
3: -
4: -
5: -
6: -
7: -
8: -
9: Carlos:966665555
$end
```

```bash
#TEST_CASE validacoes_de_adicao

$add 0 Joao 988887777
$add 0 Pedro 955554444
fail: position busy
$add -1 Ana 911112222
fail: invalid index
$add 10 Bruno 922223333
fail: invalid index
$show
0: Joao:988887777
1: -
2: -
3: -
4: -
5: -
6: -
7: -
8: -
9: -
$end
```

```bash
#TEST_CASE atualizacao_de_contatos

$add 3 Marcos 933331111
$update 3 MarcosSilva 933332222
$show
0: -
1: -
2: -
3: MarcosSilva:933332222
4: -
5: -
6: -
7: -
8: -
9: -
$update 4 Lucas 944440000
fail: empty position
$update 15 Lucas 944440000
fail: invalid index
$end
```

```bash
#TEST_CASE remocao_de_contatos

$add 5 Julia 955556666
$rm 5
$show
0: -
1: -
2: -
3: -
4: -
5: -
6: -
7: -
8: -
9: -
$rm 5
fail: empty position
$rm 12
fail: invalid index
$end
```

```bash
#TEST_CASE fluxo_completo

$add 0 Alice 90001
$add 1 Bob 90002
$add 2 Carol 90003
$update 1 Roberto 99002
$rm 0
$show
0: -
1: Roberto:99002
2: Carol:90003
3: -
4: -
5: -
6: -
7: -
8: -
9: -
$add 0 Amanda 99001
$show
0: Amanda:99001
1: Roberto:99002
2: Carol:90003
3: -
4: -
5: -
6: -
7: -
8: -
9: -
$end
```

<!-- MERMAID -->