# Criação da Camada de Transformadores (TR2 / TR3) e Lógica Espacial

Este documento avalia e consolida o plano para a criação das camadas `TR2` e `TR3`, agrupamento de transformadores, elaboração do HTML da dica de tela, e reposicionamento de pátios.

## Avaliação e Definições (Atualizado com Feedback do Usuário)

### 1. Localização Espacial e `est_id`
Acordamos que **NÃO** precisaremos adicionar o `est_id` na camada Pátios. O script de geração Python cuidará disso: ele pegará o `est_id_1` e `est_id_2` dos transformadores, cruzará com a tabela `est` para descobrir `(ins_id, vn)` e localizará os pátios correspondentes espacialmente em tempo de execução.

### 2. Dica HTML, Agrupamento e o campo `numfas`
- O campo `numfas` (número de fases: 1 ou 3) das tabelas `tr2` e `tr3` será adicionado à consulta SQL, incluído como atributo da camada (para facilitar a simbologia no QGIS) e também exibido na Dica HTML.
- Quando houver agrupamento de transformadores paralelos (entre os mesmos dois pátios), as informações que variam (`ido_ons`, `age_id_prop`, `age_id_oper`, `numfas`, `snpri`) serão agregadas e separadas por vírgula no HTML.

### 3. Reposicionamento Inteligente (A Relação entre Pátios)
O problema atual do `generate_patios.py` é que ele assume um encadeamento linear baseado apenas na tensão (HV -> MV -> LV), o que deixa o LV a 400m do HV.
Como na vida real podemos ter `HV -> MV` e `HV -> LV` na mesma instalação, usaremos a real topologia dos transformadores para corrigir isso!
O novo script irá:
1. Ler os relacionamentos reais fornecidos pelos Transformadores.
2. Posicionar os pátios (ex: LV ou MV) a exatamente **200 metros** do seu pátio de origem (HV), de acordo com a ligação do transformador.
3. Se houver mais de um pátio conectado ao mesmo HV (ex: um MV e um LV), o script aplicará uma rotação angular no segundo pátio para garantir que não fiquem sobrepostos (anti-colisão).
4. Após mover os pátios, a rotina `snap_terminals.py` será chamada para colar as linhas LTR/LDC nas novas posições.

---

## Proposed Changes (Plano Técnico Consolidado)

### 1. Atualização de Documentação
#### [MODIFY] [SKILL.md](file:///c:/desenvolvimento/ProjetoGis/.agent/skills/gis-topology-rules/SKILL.md)
- Inclusão das queries SQL base para TR3 e TR2 (agora contemplando o campo `numfas`).
- Descrição da nova regra topológica: Pátios são conectados espacialmente através da relação real dos transformadores, garantindo a distância de 200m.

### 2. Scripts Python
#### [NEW] `generate_transformers.py`
- Executa as queries TR2/TR3 no INBOUND.
- Cruza `est_id` com a tabela `est` para descobrir `(ins_id, vn)` da Alta e da Baixa Tensão.
- Agrupa trafos pelo par de pátios (Origem -> Destino).
- Calcula o `label` de potência (ex: `2x 150 MVA`).
- Agrupa atributos divergentes por vírgula (`ido_ons`, agentes, `numfas`, potência).
- Gera a string HTML completa e salva na coluna `info` das novas camadas `TR2` e `TR3` no GPKG.

#### [NEW] `fix_transformer_topology.py`
- Analisa a rede de transformadores gerada.
- Reposiciona os pátios para garantir que a distância entre o Pátio 1 e o Pátio 2 de um transformador seja exatamente **200m**.
- Algoritmo de deslocamento rotacional (+15°/-15°) se a posição a 200m já estiver ocupada por outro pátio.
- Atualiza a geometria da camada `Pátios`.
- Chama automaticamente a rotina `snap_terminals()` no final.

## Verification Plan
1. Rodar `generate_transformers.py` e verificar as camadas TR2 e TR3 no QGIS, checando o campo `label`, `numfas` e `info` (HTML).
2. Rodar `fix_transformer_topology.py` e checar visualmente se as instalações que tinham "HV -> LV" a 400m foram corrigidas para 200m com as linhas devidamente reconectadas.
