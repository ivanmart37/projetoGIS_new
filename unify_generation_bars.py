import os
import sys
import shutil
import sqlite3
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from funcoes import abrir_cnxn
from sync_installations import align_to_schema

def create_rtree_triggers_and_extensions(conn, table_name, geom_column):
    cur = conn.cursor()
    # 1. Registrar em gpkg_extensions
    cur.execute("""
    INSERT OR REPLACE INTO gpkg_extensions (table_name, column_name, extension_name, definition, scope)
    VALUES (?, ?, 'gpkg_rtree_index', 'http://www.geopackage.org/spec120/#extension_rtree', 'write-only')
    """, (table_name, geom_column))
    
    # 2. Apagar triggers existentes se houver
    trigger_names = [
        f"rtree_{table_name}_{geom_column}_insert",
        f"rtree_{table_name}_{geom_column}_update1",
        f"rtree_{table_name}_{geom_column}_update2",
        f"rtree_{table_name}_{geom_column}_update3",
        f"rtree_{table_name}_{geom_column}_update4",
        f"rtree_{table_name}_{geom_column}_update5",
        f"rtree_{table_name}_{geom_column}_update6",
        f"rtree_{table_name}_{geom_column}_delete"
    ]
    for name in trigger_names:
        cur.execute(f"DROP TRIGGER IF EXISTS \"{name}\"")
        
    # 3. Criar triggers padrão GPKG
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_insert" AFTER INSERT ON "{table_name}"
    WHEN (new."{geom_column}" NOT NULL AND NOT ST_IsEmpty(NEW."{geom_column}"))
    BEGIN
      INSERT OR REPLACE INTO "rtree_{table_name}_{geom_column}" VALUES (NEW."fid", ST_MinX(NEW."{geom_column}"), ST_MaxX(NEW."{geom_column}"), ST_MinY(NEW."{geom_column}"), ST_MaxY(NEW."{geom_column}"));
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update1" AFTER UPDATE OF "{geom_column}" ON "{table_name}"
    WHEN OLD."fid" = NEW."fid" AND (NEW."{geom_column}" NOTNULL AND NOT ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" NOTNULL AND NOT ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      UPDATE "rtree_{table_name}_{geom_column}" SET minx = ST_MinX(NEW."{geom_column}"), maxx = ST_MaxX(NEW."{geom_column}"), miny = ST_MinY(NEW."{geom_column}"), maxy = ST_MaxY(NEW."{geom_column}") WHERE id = NEW."fid";
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update2" AFTER UPDATE OF "{geom_column}" ON "{table_name}"
    WHEN OLD."fid" = NEW."fid" AND (NEW."{geom_column}" NOTNULL AND NOT ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" ISNULL OR ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      INSERT INTO "rtree_{table_name}_{geom_column}" VALUES (NEW."fid", ST_MinX(NEW."{geom_column}"), ST_MaxX(NEW."{geom_column}"), ST_MinY(NEW."{geom_column}"), ST_MaxY(NEW."{geom_column}"));
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update3" AFTER UPDATE OF "{geom_column}" ON "{table_name}"
    WHEN OLD."fid" = NEW."fid" AND (NEW."{geom_column}" ISNULL OR ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" NOTNULL AND NOT ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = OLD."fid";
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update4" AFTER UPDATE ON "{table_name}"
    WHEN OLD."fid" != NEW."fid" AND (NEW."{geom_column}" NOTNULL AND NOT ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" NOTNULL AND NOT ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = OLD."fid";
      INSERT OR REPLACE INTO "rtree_{table_name}_{geom_column}" VALUES (NEW."fid", ST_MinX(NEW."{geom_column}"), ST_MaxX(NEW."{geom_column}"), ST_MinY(NEW."{geom_column}"), ST_MaxY(NEW."{geom_column}"));
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update5" AFTER UPDATE ON "{table_name}"
    WHEN OLD."fid" != NEW."fid" AND (NEW."{geom_column}" NOTNULL AND NOT ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" ISNULL OR ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      INSERT OR REPLACE INTO "rtree_{table_name}_{geom_column}" VALUES (NEW."fid", ST_MinX(NEW."{geom_column}"), ST_MaxX(NEW."{geom_column}"), ST_MinY(NEW."{geom_column}"), ST_MaxY(NEW."{geom_column}"));
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update6" AFTER UPDATE ON "{table_name}"
    WHEN OLD."fid" != NEW."fid" AND (NEW."{geom_column}" ISNULL OR ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" NOTNULL AND NOT ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = OLD."fid";
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_delete" AFTER DELETE ON "{table_name}"
    WHEN old."{geom_column}" NOT NULL
    BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = OLD."fid";
    END;
    """)
    conn.commit()
    print(f"Triggers RTree criados e extensão registrada para a tabela '{table_name}'.")

def main():
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    backup_path = 'gis_database_backup_before_generation_unification.gpkg'
    
    # 1. Backup preventivo
    print(f"Fazendo backup preventivo de {db_path} para {backup_path}...")
    try:
        shutil.copy2(db_path, backup_path)
        print("Backup concluído com sucesso!")
    except Exception as e:
        print(f"Erro ao fazer backup: {e}")
        return

    # 2. Conectar ao INBOUND para buscar dados de UGEs e transformadores
    print("Conectando ao INBOUND SQL Server...")
    try:
        cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
        
        # Buscar UGEs
        query_uge = """
        SELECT
            e.eqp_id, e.tpeqp_id, e.est_id_1 as est_low, uge.potefe, uge.usi_id,
            e.ido_ons, e.age_id_prop, e.age_id_oper,
            e.tprede_id, e.tpmalha_id, e.areareg_id, e.cos_id,
            COALESCE(ar.ido_areareg, 'N/A') as ido_areareg,
            CONVERT(VARCHAR, e.dtentrada, 103) as dtentrada, 
            e.id_centrooperacaoagente,
            COALESCE(ap.nomecurto, e.age_id_prop) as age_prop_nome,
            COALESCE(ao.nomecurto, e.age_id_oper) as age_oper_nome,
            TRIM(i1.ins_id) as ins_id,
            i1.nomedes as ins_nomedes
        FROM
            inbound.dbo.eqp e
        INNER JOIN inbound.dbo.uge uge ON (e.eqp_id=uge.eqp_id AND e.tpeqp_id=uge.tpeqp_id)
        INNER JOIN inbound.dbo.est st1 ON e.est_id_1 = st1.est_id
        INNER JOIN inbound.dbo.ins i1 ON st1.ins_id = i1.ins_id
        LEFT JOIN inbound.dbo.age ap ON e.age_id_prop = ap.age_id
        LEFT JOIN inbound.dbo.age ao ON e.age_id_oper = ao.age_id
        LEFT JOIN inbound.dbo.areareg ar ON (e.areareg_id = ar.areareg_id)
        WHERE
            e.dtdesativa IS NULL
            AND e.util_id LIKE '%T%'
            AND e.tpeqp_id = 'UGE'
            AND e.tprede_id = 'UDC'
            AND st1.ins_id IN ('ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR')
        """
        df_uge = pd.read_sql(query_uge, cnxn)
        print(f"Carregadas {len(df_uge)} UGEs ativas.")
        
        # Override ins_id for Santo Antonio UGEs
        def map_santo_antonio_uge_ins(eqp_id):
            uge = str(eqp_id).strip()
            num_str = ''.join(filter(str.isdigit, uge))
            if num_str:
                num = int(num_str)
                if 1 <= num <= 8:
                    return 'ROSNMD'
                elif 9 <= num <= 32:
                    return 'ROSNME'
                elif 33 <= num <= 44:
                    return 'ROUSSA'
                elif 45 <= num <= 50:
                    return 'ROSNLR'
            return 'ROUSSA'
            
        df_uge['ins_id'] = df_uge.apply(lambda r: map_santo_antonio_uge_ins(r['eqp_id']) if r['ins_id'].strip() == 'ROUSSA' else r['ins_id'], axis=1)

        # Buscar Transformadores (TR2 e TR3)
        query_tr = """
        SELECT 
            e.eqp_id, e.tpeqp_id, e.est_id_1, e.est_id_2, e.est_id_3,
            st1.vn as vn_1,
            st2.vn as vn_2,
            st3.vn as vn_3
        FROM inbound.dbo.eqp e
        INNER JOIN inbound.dbo.est st1 ON e.est_id_1 = st1.est_id
        INNER JOIN inbound.dbo.est st2 ON e.est_id_2 = st2.est_id
        LEFT JOIN inbound.dbo.est st3 ON e.est_id_3 = st3.est_id
        WHERE e.dtdesativa IS NULL 
          AND e.util_id LIKE '%T%' 
          AND e.tpeqp_id IN ('TR2', 'TR3')
          AND st1.ins_id IN ('ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR')
        """
        df_tr = pd.read_sql(query_tr, cnxn)
        
        # Buscar mapeamento de est_id para sba_eqp_id (equipamento do tipo SBA conectado na estação)
        print("Buscando mapeamento de estações para SBAs...")
        query_sba_map = """
        SELECT TRIM(eqp_id) as sba_eqp_id, TRIM(est_id_1) as est_low
        FROM inbound.dbo.eqp
        WHERE tpeqp_id = 'SBA' AND dtdesativa IS NULL
          AND est_id_1 IN (SELECT est_id FROM inbound.dbo.est WHERE ins_id IN ('ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR'))
        """
        df_sba_map = pd.read_sql(query_sba_map, cnxn)

        # Buscar conexões de baixa tensão (linhas, conectores, etc.) para propagação
        print("Buscando conexões de baixa tensão (< 69 kV) para propagação de pátios...")
        query_bt_conns = """
        SELECT 
            TRIM(e.est_id_1) as est_1, 
            TRIM(e.est_id_2) as est_2, 
            st1.vn as vn_1, 
            st2.vn as vn_2
        FROM inbound.dbo.eqp e
        INNER JOIN inbound.dbo.est st1 ON e.est_id_1 = st1.est_id
        INNER JOIN inbound.dbo.est st2 ON e.est_id_2 = st2.est_id
        WHERE e.dtdesativa IS NULL
          AND e.tpeqp_id IN ('LTR', 'LDC', 'CNC')
          AND st1.vn < 69.0
          AND st2.vn < 69.0
          AND st1.ins_id IN ('ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR')
        """
        df_bt_conns = pd.read_sql(query_bt_conns, cnxn)
        cnxn.close()
        print(f"Carregados {len(df_tr)} transformadores, {len(df_sba_map)} mapeamentos de SBAs e {len(df_bt_conns)} conexões de BT do INBOUND.")
    except Exception as e:
        print(f"Erro ao conectar ou ler do INBOUND: {e}")
        return

    # 3. Mapear barras de baixa tensão para barras de alta tensão
    mappings = []
    for _, row in df_tr.iterrows():
        v1 = row['vn_1']
        v2 = row['vn_2']
        v3 = row['vn_3']
        
        # Rule #3: For MGUSFU, disregard tertiary winding (which is 13.8 kV and doesn't have UGE)
        if str(row['eqp_id']).strip().startswith('MGUSFU'):
            v3 = None
            
        voltages = [v for v in [v1, v2, v3] if pd.notna(v)]
        if not voltages:
            continue
        v_high = max(voltages)
        
        # Determinar est_high
        if v1 == v_high:
            est_high = row['est_id_1']
        elif v2 == v_high:
            est_high = row['est_id_2']
        elif pd.notna(v3) and v3 == v_high:
            est_high = row['est_id_3']
        else:
            est_high = row['est_id_1']
            
        # Determinar est_low
        # Caso todas as tensões sejam iguais, mapeia est_id_2 (e est_id_3 se existir) para est_id_1
        if len(set(voltages)) == 1:
            if pd.notna(row['est_id_3']):
                mappings.append({'est_low': row['est_id_1'], 'est_high': row['est_id_3'], 'vn_high': v_high, 'vn_low': v1})
                mappings.append({'est_low': row['est_id_2'], 'est_high': row['est_id_3'], 'vn_high': v_high, 'vn_low': v2})
            else:
                mappings.append({'est_low': row['est_id_2'], 'est_high': est_high, 'vn_high': v_high, 'vn_low': v2})
        else:
            # Caso padrão: mapeia qualquer enrolamento de baixa para o de alta
            if v1 < v_high:
                mappings.append({'est_low': row['est_id_1'], 'est_high': est_high, 'vn_high': v_high, 'vn_low': v1})
            if v2 < v_high:
                mappings.append({'est_low': row['est_id_2'], 'est_high': est_high, 'vn_high': v_high, 'vn_low': v2})
            if pd.notna(v3) and v3 < v_high:
                mappings.append({'est_low': row['est_id_3'], 'est_high': est_high, 'vn_high': v_high, 'vn_low': v3})
                
    df_mappings = pd.DataFrame(mappings)
    
    # Criar mapeamento único de est_low para est_high
    if not df_mappings.empty:
        mapping_low_to_high = df_mappings.groupby('est_low').first().reset_index()[['est_low', 'est_high', 'vn_high', 'vn_low']]
    else:
        mapping_low_to_high = pd.DataFrame(columns=['est_low', 'est_high', 'vn_high', 'vn_low'])
    
    # --- Propagação de mapeamento por conexões de BT ---
    if not df_bt_conns.empty and not mapping_low_to_high.empty:
        print(f"Propagando mapeamentos através de {len(df_bt_conns)} conexões de baixa tensão...")
        # Converter mapping_low_to_high para um dicionário para busca rápida: est_low -> (est_high, vn_high, vn_low)
        map_dict = {row['est_low']: (row['est_high'], row['vn_high'], row['vn_low']) 
                    for _, row in mapping_low_to_high.iterrows()}
        
        # Realizar a propagação em loop (limite de 3 iterações)
        added_new = True
        for iteration in range(3):
            if not added_new:
                break
            added_new = False
            for _, row in df_bt_conns.iterrows():
                e1, e2 = row['est_1'], row['est_2']
                # Se e1 está mapeado e e2 não, propaga para e2
                if e1 in map_dict and e2 not in map_dict:
                    map_dict[e2] = map_dict[e1]
                    added_new = True
                # Se e2 está mapeado e e1 não, propaga para e1
                elif e2 in map_dict and e1 not in map_dict:
                    map_dict[e1] = map_dict[e2]
                    added_new = True
                    
        # Reconstruir o DataFrame mapping_low_to_high com os mapeamentos propagados
        propagated_rows = [{'est_low': est, 'est_high': val[0], 'vn_high': val[1], 'vn_low': val[2]} 
                           for est, val in map_dict.items()]
        mapping_low_to_high = pd.DataFrame(propagated_rows)
        print(f"Mapeamento após propagação de baixa tensão: {len(mapping_low_to_high)} registros.")
    
    # Fazer merge das UGEs com o mapeamento
    df_uge_mapped = pd.merge(df_uge, mapping_low_to_high, on='est_low', how='inner')
    print(f"UGEs mapeadas com pátio de alta: {len(df_uge_mapped)}")
    
    # Agrupar as est_low por (ins_id, vn_high, vn_low)
    groups = df_uge_mapped.groupby(['ins_id', 'vn_high', 'vn_low'])
    
    # Criar dicionário de mapeamento est_low -> sba_eqp_id
    sba_map_dict = dict(zip(df_sba_map['est_low'], df_sba_map['sba_eqp_id']))
    
    bar_unification_map = {} # mapeia est_low original para a sba_eqp_id sobrevivente
    bars_to_delete = set() # guarda os sba_eqp_ids das barras redundantes
    
    print("\nProcessando grupos de unificação de barras fictícias...")
    for (ins_id, vn_high, vn_low), group in groups:
        unique_est_low = sorted(group['est_low'].unique())
        if len(unique_est_low) > 1:
            survivor_est = unique_est_low[0]
            redundants_est = unique_est_low[1:]
            
            survivor_sba = sba_map_dict.get(survivor_est, survivor_est)
            print(f"Instalação {ins_id}: Mantendo pátio sobrevivente '{survivor_sba}' (estação '{survivor_est}'), eliminando estações redundantes {redundants_est} (associadas à alta de {vn_high} kV - baixa {vn_low} kV)")
            
            for est in unique_est_low:
                bar_unification_map[est] = survivor_sba
                
            for est in redundants_est:
                redundant_sba = sba_map_dict.get(est)
                if redundant_sba:
                    bars_to_delete.add(redundant_sba)
        else:
            # Apenas uma barra, mapeia para seu próprio sba_eqp_id correspondente
            est = unique_est_low[0]
            bar_unification_map[est] = sba_map_dict.get(est, est)

    # 4. Remover barras redundantes da camada 'gp_est' do GeoPackage e atualizar a sobrevivente para has_sba=0
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    
    # Drop triggers on gp_est temporarily to avoid "ST_IsEmpty" missing function errors during update/delete
    trigger_names = [
        "rtree_gp_est_geom_insert",
        "rtree_gp_est_geom_update1",
        "rtree_gp_est_geom_update2",
        "rtree_gp_est_geom_update3",
        "rtree_gp_est_geom_update4",
        "rtree_gp_est_geom_update5",
        "rtree_gp_est_geom_update6",
        "rtree_gp_est_geom_delete"
    ]
    for name in trigger_names:
        cur.execute(f"DROP TRIGGER IF EXISTS \"{name}\"")
    conn.commit()
    
    # Atualizar todas as barras sobreviventes para has_sba = 0
    survivors_to_update = set(bar_unification_map.values())
    if survivors_to_update:
        try:
            update_list = [s.strip() for s in survivors_to_update]
            placeholders = ",".join(["?"] * len(update_list))
            cur.execute(f"UPDATE gp_est SET has_sba = 0 WHERE TRIM(eqp_id) IN ({placeholders})", update_list)
            print(f"Sucesso! Atualizados {cur.rowcount} pátios sobreviventes para has_sba = 0.")
        except Exception as e:
            print(f"Erro ao atualizar pátios sobreviventes: {e}")

    if bars_to_delete:
        print(f"\nRemovendo {len(bars_to_delete)} barras redundantes da camada 'gp_est'...")
        delete_list = [b.strip() for b in bars_to_delete]
        
        try:
            placeholders = ",".join(["?"] * len(delete_list))
            cur.execute(f"DELETE FROM gp_est WHERE TRIM(eqp_id) IN ({placeholders})", delete_list)
            deleted_rows = cur.rowcount
            print(f"Sucesso! Removidos {deleted_rows} registros da tabela 'gp_est'.")
            
            # Limpar RTree órfãos
            cur.execute("DELETE FROM rtree_gp_est_geom WHERE id NOT IN (SELECT fid FROM gp_est)")
            conn.commit()
            print("Índice espacial rtree_gp_est_geom updated.")
        except Exception as e:
            print(f"Erro ao deletar barras redundantes: {e}")
            conn.rollback()
        finally:
            try:
                create_rtree_triggers_and_extensions(conn, 'gp_est', 'geom')
            except Exception as e_tr:
                print(f"Erro ao recriar triggers para gp_est: {e_tr}")
            conn.close()
    else:
        conn.commit()
        try:
            create_rtree_triggers_and_extensions(conn, 'gp_est', 'geom')
        except Exception as e_tr:
            print(f"Erro ao recriar triggers para gp_est: {e_tr}")
        conn.close()
        print("\nNenhuma barra redundante a ser eliminada.")

    # 5. Carregar pátios sobreviventes para definir coordenadas das UGEs
    print(f"\nLendo geometrias dos patios do {db_path}...")
    try:
        gdf_patios = gpd.read_file(db_path, layer='gp_est')
    except Exception as e:
        print(f"Erro ao ler camada patios: {e}")
        return
        
    patios_geom = {}
    for _, row in gdf_patios.iterrows():
        eqp_id = str(row['eqp_id']).strip()
        if row.geometry and not row.geometry.is_empty:
            patios_geom[eqp_id] = row.geometry

    # 6. Agrupar as UGEs na barra sobrevivente correspondente e criar a camada UGE
    # Mapear a barra correspondente de cada UGE
    df_uge_mapped['est_survivor'] = df_uge_mapped['est_low'].apply(lambda x: bar_unification_map.get(x, x))
    
    uge_features = []
    skipped_uge_count = 0
    
    # Agrupar UGEs por barra sobrevivente
    uge_groups = df_uge_mapped.groupby('est_survivor')
    
    for est_survivor, uge_group in uge_groups:
        geom = patios_geom.get(est_survivor)
        if geom is None:
            # Caso a barra sobrevivente não tenha geometria mapeada localmente, tentamos buscar pelo ins_id e vn
            first_row = uge_group.iloc[0]
            ins_id = first_row['ins_id']
            vn_low = first_row['vn_low']
            
            # Tentar achar algum pátio correspondente à instalação e tensão de baixa
            matched_patio = gdf_patios[(gdf_patios['ins_id'].str.strip() == ins_id.strip()) & (gdf_patios['vn'] == vn_low)]
            if not matched_patio.empty:
                geom = matched_patio.iloc[0].geometry
            else:
                # Fallback: Tentar achar o pátio correspondente à instalação e tensão de ALTA
                vn_high = first_row['vn_high']
                matched_patio_high = gdf_patios[(gdf_patios['ins_id'].str.strip() == ins_id.strip()) & (gdf_patios['vn'] == vn_high)]
                if not matched_patio_high.empty:
                    geom = matched_patio_high.iloc[0].geometry
                
        if geom is not None:
            # Gerar HTML
            first = uge_group.iloc[0]
            
            def agg_col(col_name):
                vals = uge_group[col_name].dropna().unique()
                if len(vals) == 0: return ""
                return ", ".join([str(v) for v in vals])
                
            def format_pot(val):
                s = f"{val:.3f}"
                if '.' in s:
                    s = s.rstrip('0').rstrip('.')
                return s.replace('.', ',')
                
            total_pot = uge_group['potefe'].sum()
            qtd = len(uge_group)
            
            # Label formatado conforme solicitação do usuário:
            # Pot. Total = <pot_total> MW (<qtd> Ug)
            # <qtd_ug> x <pot_ug> MW (alinhado à direita, ordenado por quantidade decrescente, potência com casas decimais variáveis)
            total_pot_str = format_pot(total_pot)
            first_line = f"Pot. Total = {total_pot_str} MW ({qtd} Ug)"
            
            # Tratar possíveis nulos de potefe como 0.0 para agrupamento seguro
            df_temp = uge_group.copy()
            df_temp['potefe'] = df_temp['potefe'].fillna(0.0)
            pot_counts = df_temp.groupby('potefe').size().reset_index(name='count')
            pot_counts = pot_counts.sort_values(by=['count', 'potefe'], ascending=[False, True])
            
            label_lines = [first_line]
            html_lines = []
            for _, r in pot_counts.iterrows():
                p_val = float(r['potefe'])
                p_count = int(r['count'])
                p_val_str = format_pot(p_val)
                label_lines.append(f"{p_count:2d} x {p_val_str} MW")
                html_lines.append(f"{p_count} x {p_val_str} MW")
                
            label_potencia = "\n".join(label_lines)
            html_composicao = "<br>".join(html_lines)
            
            html = f"""<style>
  .dica-qgis {{
    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    border-collapse: collapse;
    width: 350px;
    font-size: 12px;
    box-shadow: 0 4px 8px rgba(0,0,0,0.1);
    background: white;
    border-radius: 5px;
    overflow: hidden;
  }}
  .dica-qgis th {{
    background-color: #16a085;
    color: white;
    text-align: center;
    padding: 10px;
    font-size: 14px;
    border-bottom: 2px solid #117a65;
  }}
  .dica-qgis td {{
    padding: 7px 10px;
    border-bottom: 1px solid #f0f0f0;
  }}
  .rotulo {{
    font-weight: 600;
    color: #555;
    width: 45%;
    background-color: #f9f9f9;
  }}
  .valor {{
    color: #222;
    font-weight: 500;
  }}
</style>
 
<table class="dica-qgis">
  <tr>
    <th colspan="2">{first['ins_nomedes']} - UGE ({first['vn_low']} kV)</th>
  </tr>
  <tr><td class="rotulo">Equipamentos</td><td class="valor">{agg_col('eqp_id')}</td></tr>
  <tr><td class="rotulo">IDO ONS</td><td class="valor">{agg_col('ido_ons')}</td></tr>
  <tr><td class="rotulo">Age Proprietário</td><td class="valor">{agg_col('age_prop_nome')}</td></tr>
  <tr><td class="rotulo">Age Operador</td><td class="valor">{agg_col('age_oper_nome')}</td></tr>
  <tr><td class="rotulo">Potência Total</td><td class="valor">{total_pot_str} MW ({qtd} gerador(es))</td></tr>
  <tr><td class="rotulo">Composição</td><td class="valor">{html_composicao}</td></tr>
  <tr><td class="rotulo">Data Entrada</td><td class="valor">{agg_col('dtentrada')}</td></tr>
  <tr><td class="rotulo">COS</td><td class="valor">{agg_col('cos_id')}</td></tr>
  <tr><td class="rotulo">Tipo Rede</td><td class="valor">{agg_col('tprede_id')}</td></tr>
  <tr><td class="rotulo">Área Elétrica</td><td class="valor">{agg_col('ido_areareg')}</td></tr>
</table>
"""
            # Mantém apenas o primeiro eqp_id do grupo, com tamanho fixo = 20
            first_eqp_id = uge_group['eqp_id'].dropna().astype(str).str.strip().unique()[0]
            eqp_id_val = first_eqp_id.ljust(20, ' ')
            usi_id_val = str(first['usi_id']).strip().ljust(6, ' ') if pd.notna(first['usi_id']) else None
            
            uge_features.append({
                'ins_id': first['ins_id'].strip().ljust(6, ' '),
                'usi_id': usi_id_val,
                'eqp_id': eqp_id_val,
                'potefe': total_pot,
                'label': label_potencia,
                'info': html,
                'geometry': geom
            })
        else:
            skipped_uge_count += len(uge_group)

    print(f"Grupos de UGE mapeados: {len(uge_features)}. UGEs puladas (sem pátio de baixa): {skipped_uge_count}")

    if uge_features:
        gdf_uge = gpd.GeoDataFrame(uge_features, geometry='geometry', crs="EPSG:4674")
        
        # Forçar mesclagem com a camada existente mantendo outras instalações intactas
        santo_antonio_ins = ['ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR']
        print("Salvando no GeoPackage...")
        try:
            gdf_old = gpd.read_file(db_path, layer='gp_uge')
            gdf_old['ins_id_strip'] = gdf_old['ins_id'].astype(str).str.strip()
            gdf_others = gdf_old[~gdf_old['ins_id_strip'].isin(santo_antonio_ins)]
            gdf_others = gdf_others.drop(columns=['ins_id_strip'])
            gdf_combined = pd.concat([gdf_others, gdf_uge], ignore_index=True)
        except Exception as e:
            print(f"Não foi possível ler camada antiga gp_uge: {e}. Criando nova.")
            gdf_combined = gdf_uge
            
        gdf_save = align_to_schema(gdf_combined, 'gp_uge', db_path)
        
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        
        def drop_layer(l_name):
            try: cur.execute(f"DROP TABLE {l_name}")
            except: pass
            try: cur.execute(f"DELETE FROM gpkg_contents WHERE table_name='{l_name}'")
            except: pass
            try: cur.execute(f"DELETE FROM gpkg_geometry_columns WHERE table_name='{l_name}'")
            except: pass
            try: cur.execute(f"DELETE FROM gpkg_ogr_contents WHERE table_name='{l_name}'")
            except: pass
            try: cur.execute(f"DELETE FROM gpkg_data_columns WHERE table_name='{l_name}'")
            except: pass
            try: cur.execute(f"DELETE FROM gpkg_extensions WHERE table_name='{l_name}'")
            except: pass
            conn.commit()
            
        drop_layer('gp_uge')
        conn.close()
        gdf_save.to_file(db_path, layer='gp_uge', driver="GPKG")
        print(f"Sucesso! Camada 'gp_uge' gerada com {len(gdf_save)} grupos no GeoPackage.")
        # Reabrir conexão para rodar os triggers
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        
        # Reconstruir índice RTree e recriar triggers da camada gp_uge
        try:
            print("Populando índice RTree para gp_uge...")
            # 1. Dropar triggers temporariamente
            trigger_names_uge = [
                "rtree_gp_uge_geom_insert",
                "rtree_gp_uge_geom_update1",
                "rtree_gp_uge_geom_update2",
                "rtree_gp_uge_geom_update3",
                "rtree_gp_uge_geom_update4",
                "rtree_gp_uge_geom_update5",
                "rtree_gp_uge_geom_update6",
                "rtree_gp_uge_geom_delete"
            ]
            for name in trigger_names_uge:
                cur.execute(f"DROP TRIGGER IF EXISTS \"{name}\"")
            conn.commit()
            
            # 2. Limpar a tabela de índice RTree
            cur.execute("DELETE FROM rtree_gp_uge_geom")
            conn.commit()
            
            # 3. Ler fids reais gravados no SQLite
            cur.execute("SELECT fid FROM gp_uge ORDER BY fid")
            db_fids = [r[0] for r in cur.fetchall()]
            
            records_to_insert = []
            for idx, fid in enumerate(db_fids):
                if idx < len(gdf_save):
                    geom = gdf_save.iloc[idx]['geometry']
                    if geom is not None and not geom.is_empty:
                        minx, miny, maxx, maxy = geom.bounds
                        records_to_insert.append((fid, minx, miny, maxx, maxy))
                        
            if records_to_insert:
                cur.executemany("""
                    INSERT OR REPLACE INTO rtree_gp_uge_geom (id, minx, maxx, miny, maxy)
                    VALUES (?, ?, ?, ?, ?)
                """, records_to_insert)
                conn.commit()
                print(f"Índice espacial rtree_gp_uge_geom populado com {len(records_to_insert)} registros.")
            
            # 4. Recriar triggers e extensões
            create_rtree_triggers_and_extensions(conn, 'gp_uge', 'geom')
            print("Triggers RTree de gp_uge recriados com sucesso.")
        except Exception as e:
            print(f"Erro ao reconstruir RTree/triggers para gp_uge: {e}")
            
        conn.close()
    else:
        print("Nenhuma UGE pôde ser mapeada geometricamente.")

if __name__ == '__main__':
    main()
