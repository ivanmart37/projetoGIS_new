---
name: "GIS Topology Rules"
description: "Regras de negócio, chaves primárias e relacionamentos do banco de dados geográfico (INBOUND.DBO) e GeoPackage."
---

# GIS Topology Rules (Regras de Topologia GIS)

Este skill define o mapa mental de como o banco de dados `INBOUND.DBO` (SQL Server) se estrutura e como devemos manipular seus dados para renderização geográfica no QGIS.

## Regras de Negócio Fundamentais

### 1. Equipamentos e Instalações
- O sistema elétrico gira em torno de **Instalações** (`ins`) e **Equipamentos** (`eqp`).
- **NÃO use** tabelas genéricas para roteamento se não tiver certeza; prefira os `JOINs` exatos detalhados abaixo.
- Apenas os equipamentos cuja coluna `eqp.util_id` contenha um 'T' (`eqp.util_id LIKE '%T%'`) e que não estejam desativados (`eqp.dtdesativa IS NULL`) nos interessam para geração de mapas.
- **Tipagem e Padding de Identificadores**: No banco INBOUND, a coluna `eqp_id` é do tipo `CHAR(20)` (completada com espaços em branco à direita) e `ins_id` é do tipo `CHAR(6)`. 
  - **Regra de Negócio Local**: Todas as camadas espaciais e tabelas locais no GeoPackage (`gp_est`, `gp_uge`, `gp_tr2`, `gp_tr3`, `ponto_ins`, `poligono_ins`, `ltr`, `ldc`, `gp_conectores`) devem obrigatoriamente manter a coluna `ins_id` (assim como `ins_de_id` e `ins_para_id`) com tamanho fixo preenchido de espaços em branco à direita até totalizar exatamente **6 caracteres** (ex: `.strip().ljust(6, ' ')` em Python).
  - A coluna `eqp_id` deve ser mantida com tamanho fixo preenchido de espaços em branco à direita até totalizar exatamente **20 caracteres** (ex: `.strip().ljust(20, ' ')` em Python).
  - Esta padronização evita falhas nas junções (joins) locais no QGIS, impede duplicações em sincronizações incrementais e preserva a integridade de chaves primárias.

### 2. O Papel da Tabela `est` (Estado)
- A tabela `est` (estado elétrico) é a **ponte** entre o equipamento (`eqp`) e a instalação (`ins`).
- **Chave de Tensão**: O campo `est.vn` informa a Tensão Nominal do terminal em que o equipamento está ligado.
- Relacionamento:
  ```sql
  eqp.est_id_1 = est.est_id -- Terminal 1 do equipamento
  eqp.est_id_2 = est.est_id -- Terminal 2 do equipamento
  est.ins_id = ins.ins_id   -- A instalação à qual o terminal pertence
  ```

### 3. Pátios de Tensão (SBA)
Dentro de uma única instalação (`ins`), existem diferentes níveis de tensão (Pátios).
1. Um pátio é fisicamente representado por um Sistema de Barras (`tpeqp_id = 'SBA'`).
2. Uma instalação pode ter VÁRIAS barras para a mesma tensão. No mapa, precisamos de apenas **UMA SBA por tensão (`vn`) por instalação**.
3. Exceção (Setas): Quando não houver SBA para um determinado `vn`, mas existir uma linha de transmissão saindo/chegando, a linha sai diretamente do secundário de um transformador. Nesses casos, o nó deve existir (com a flag `has_sba = 0`).

### 4. Linhas de Transmissão (`LTR` e `LDC`)
- Identificadas por `tpeqp_id` sendo 'LTR' ou 'LDC'.
- Só devem ser renderizadas se o campo `eqp.tprede_id` for `'BAS'`, `'COM'`, ou `'UDC'`. (Linhas `'SUP'` que viram cargas não entram aqui, entram como equipamentos `CAR` de 1 terminal).
- Uma linha LTR liga dois terminais geográficos distintos. O `est_id_1` da LTR fornece a tensão `vn` e a instalação de origem (`ins_id_de`). O `est_id_2` fornece a instalação de destino (`ins_id_para`).
- A conexão de uma LTR deve ser feita **no Pátio (SBA)** correspondente à sua tensão e instalação (não no centro da instalação).

### 5. Tensões Especiais / Equipamentos de Baixa Tensão (12kV, 15kV)
- Alguns pátios não possuem linhas conectadas, apenas equipamentos locais como Compensador Síncrono (`CSI`) ou Compensador Estático (`CRE`). 
- Estes não devem ser renderizados na camada `SBA` padrão de forma confusa. Devem ser representados pelas simbologias específicas dos próprios equipamentos numa camada de controle de reativo ou equivalente.

## Exemplo de Consulta Mestra de Equipamentos Válidos

Sempre inicie as consultas SQL aos equipamentos com o filtro obrigatório:

```sql
SELECT e.* 
FROM inbound.dbo.eqp e
WHERE e.util_id LIKE '%T%' 
  AND e.dtdesativa IS NULL
```

### 6. Transformadores (TR2 e TR3)
- Representados pelas tabelas `tr2` e `tr3` juntamente com a tabela `eqp` (`tpeqp_id`='TR2' ou 'TR3').
- Conectam diferentes pátios (SBA) através dos terminais `est_id_1` (HV), `est_id_2` (MV/LV) e `est_id_3` (Terciário, apenas TR3).
- **Posicionamento**: Pátios ligados por transformadores devem manter exatamente **200m** de distância. Em caso de múltiplas ramificações (ex: HV ligando a MV e LV simultaneamente), o segundo pátio deve ser rotacionado para garantir distância segura de colisão.
- Os transformadores (TR2/TR3) devem ser plotados geometricamente no ponto médio (centro) entre os pátios que eles interligam.
- Equipamentos paralelos (mesmos pátios de origem e destino) são agregados no GIS com soma de potências (`snpri`) e aglutinação de propriedades divergentes no HTML.

**Consulta TR3 Base:**
```sql
SELECT 
	e.eqp_id 
	,e.tpeqp_id
	,e.est_id_1
	,e.est_id_2
	,e.est_id_3
	,tr3.numfas
	,tr3.snpri
    -- demais campos da tabela eqp (idade, etc)
FROM inbound.dbo.eqp e
INNER JOIN inbound.dbo.tr3 ON (e.eqp_id=tr3.eqp_id AND e.tpeqp_id=tr3.tpeqp_id)
WHERE e.dtdesativa IS NULL
  AND e.util_id LIKE '%T%'
  AND e.tpeqp_id = 'TR3'
```

**Consulta TR2 Base:**
```sql
SELECT 
	e.eqp_id 
	,e.tpeqp_id
	,e.est_id_1
	,e.est_id_2
	,tr2.numfas
	,tr2.snpri
FROM inbound.dbo.eqp e
INNER JOIN inbound.dbo.tr2 ON (e.eqp_id=tr2.eqp_id AND e.tpeqp_id=tr2.tpeqp_id)
WHERE e.dtdesativa IS NULL
  AND e.util_id LIKE '%T%'
  AND e.tpeqp_id = 'TR2'
```

## Regras de Unificação de UGE e Limpeza de Terciários

### 7. Unificação e Posicionamento de UGE (Geração)
- **Unificação**: Múltiplas UGEs da mesma tensão (`vn`) e instalação (`ins_id`) devem ser unificadas em uma única feição na camada `UGE` com a potência total somada (`potefe` acumulado) e composição descrita em formato HTML no campo `info`.
- **Posicionamento**: O pátio fictício da geração (`has_sba = 0`) e a UGE unificada correspondente devem ser posicionados **exatamente na coordenada do terminal de baixa tensão (LV)** do transformador elevador correspondente.
- **Identificação da LV**: O terminal LV é a ponta extrema (extremidade oposta ao centro do transformador) da linha do conector correspondente na camada `CONECTOR_TRAFO` onde a tensão coincide com a tensão de baixa (vn).
- **Remoção de Redundâncias**: Os pátios de gerador reais (`has_sba = 1`) adicionais para aquela VN e instalação devem ser excluídos.

### 8. Limpeza de Terciários Vazios e Conectores
- **Critério de Limpeza**: Pátios de terciários (< 69.0 kV e com `has_sba = 0`) que não possuam nenhum equipamento relevante ativo conectado (`UGE`, `CSE`, `CSI`, `CRE`, `REA`, `BCP`, `LTR`, `LDC`) devem ser totalmente excluídos da camada `Pátios`.
- **Regra de Equipamentos Importantes**: Para tensões inferiores a 69 kV, os transformadores das tabelas `TR2` e `TR3` não impedem a limpeza, pois transformadores auxiliares locais não qualificam o pátio como relevante.
- **Conectores Órfãos**: Ao excluir um pátio de terciário vazio, a respectiva linha de conector correspondente na camada `CONECTOR_TRAFO` (mesma instalação e VN) deve ser **totalmente deletada** para evitar linhas órfãs no QGIS.

### 9. Integridade de Índices Espaciais (RTree) no GeoPackage
- **Escrita via GeoPandas/Fiona**: A escrita de dados utilizando a biblioteca GeoPandas (`gdf.to_file(..., driver="GPKG")`) reconstrói as tabelas de forma nativa e registra automaticamente os índices RTrees e triggers padrão compatíveis com o QGIS/GDAL.
- **Evitar Triggers Customizados**: Não devem ser criados triggers manuais utilizando funções que dependem do módulo `SpatiaLite` (como `ST_MinX`, `ST_IsEmpty` etc.) em conexões SQLite bare (sem extensão carregada), pois isso corrompe a assinatura esperada pelo QGIS e deixa as camadas invisíveis.
- **Reconstrução Limpa**: Caso uma camada fique invisível no QGIS embora seus dados existam na base, ela deve ser reescrita de forma limpa pelo GeoPandas/Fiona para restaurar o RTree nativo do GDAL, ou ter os índices e triggers atualizados respeitando o padrão nativo.

### 10. Padronização de Arranjos Nulos/Vazios na Camada `gp_est`
- **Valores Nulos e Vazios**: A coluna `arranjo_id` na camada `gp_est` não deve conter valores nulos (`NULL`), vazios (`''`) ou preenchidos apenas com espaços.
- **Regra de Ajuste por Tensão (vn)**:
  - Para registros onde `arranjo_id` seja nulo ou vazio, caso a tensão nominal `vn` seja maior ou igual a 69.0 kV (`vn >= 69.0`), o campo deve ser ajustado para `'OUTROS'`.
  - Caso a tensão nominal `vn` seja menor que 69.0 kV (`vn < 69.0`), o campo deve ser ajustado para `'BSIMP'` (Barra Simples).
- **Abordagem de Implementação**: Devido aos triggers espaciais (que necessitam do SpatiaLite em conexões SQLite comuns), atualizações de atributos nesta camada devem ser preferencialmente feitas carregando a tabela no GeoPandas, aplicando a máscara de alteração, e salvando o GeoDataFrame de volta com `gdf.to_file(..., driver="GPKG")`.
