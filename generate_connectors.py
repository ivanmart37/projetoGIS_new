import os
import sqlite3
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, LineString
from pyproj import Transformer
from funcoes import abrir_cnxn
import shutil
from sync_installations import align_to_schema

def get_santo_antonio_mapped_ins(eqp_id, default_ins):
    eqp = str(eqp_id).strip()
    if 'ROUHSN5T912' in eqp or 'ROUHSN5T316' in eqp or 'ROUHSN5T720' in eqp or 'ROUHSN5T124' in eqp or 'ROUHSN5T528' in eqp or 'ROUHSN5T932' in eqp:
        return 'ROSNME'
    if 'ROUHSN53336' in eqp or 'ROUHSN53740' in eqp or 'ROUHSN54144' in eqp:
        return 'ROUSSA' # Green Group
    if 'ROUSSN5TR14' in eqp or 'ROUHSN5TR58' in eqp:
        return 'ROSNMD'
    if 'ROUHSN24547' in eqp or 'ROUHSN24850' in eqp:
        return 'ROSNLR'
    return default_ins

def main():
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    backup_path = 'gis_database_backup_before_connectors.gpkg'
    
    # 1. Backup preventivo
    print(f"Fazendo backup preventivo de {db_path} para {backup_path}...")
    try:
        shutil.copy2(db_path, backup_path)
        print("Backup concluído com sucesso!")
    except Exception as e:
        print(f"Erro ao fazer backup: {e}")
        return

    # 2. Carregar patios do GPKG
    print(f"Lendo patios do {db_path}...")
    try:
        gdf_patios = gpd.read_file(db_path, layer='gp_est')
    except Exception as e:
        print(f"Erro ao ler camada patios: {e}")
        return
        
    patios_map = {}
    for idx, row in gdf_patios.iterrows():
        ins_id = str(row['ins_id']).strip()
        vn = row['vn']
        if row.geometry and not row.geometry.is_empty:
            patios_map[(ins_id, vn)] = row.geometry
            
    print(f"Carregados {len(patios_map)} pátios no mapa local.")

    # 3. Buscar dados de transformadores (TR2 e TR3) no INBOUND
    print("Conectando ao INBOUND SQL Server para buscar dados de transformadores...")
    try:
        cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
        query = """
        SELECT 
            e.eqp_id, e.tpeqp_id, e.est_id_1, e.est_id_2, e.est_id_3,
            e.tpmalha_id,
            TRIM(i1.ins_id) as ins_id,
            st1.vn as vn_1,
            st2.vn as vn_2,
            st3.vn as vn_3,
            TRIM(st1.ins_id) as ins_id_1,
            TRIM(st2.ins_id) as ins_id_2,
            TRIM(st3.ins_id) as ins_id_3
        FROM inbound.dbo.eqp e
        INNER JOIN inbound.dbo.est st1 ON e.est_id_1 = st1.est_id
        INNER JOIN inbound.dbo.est st2 ON e.est_id_2 = st2.est_id
        LEFT JOIN inbound.dbo.est st3 ON e.est_id_3 = st3.est_id
        INNER JOIN inbound.dbo.ins i1 ON st1.ins_id = i1.ins_id
        WHERE e.dtdesativa IS NULL 
          AND e.util_id LIKE '%T%' 
          AND e.tpeqp_id IN ('TR2', 'TR3')
          AND st1.ins_id IN ('ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR')
        """
        df_tr = pd.read_sql(query, cnxn)
        cnxn.close()
        print(f"Encontrados {len(df_tr)} transformadores no INBOUND.")
    except Exception as e:
        print(f"Erro ao conectar ou ler dados do INBOUND: {e}")
        return

    # 4. Projeções para cálculo de ponto médio métrico
    transformer_to_m = Transformer.from_crs("EPSG:4674", "EPSG:3857", always_xy=True)
    transformer_to_deg = Transformer.from_crs("EPSG:3857", "EPSG:4674", always_xy=True)

    # Identificar pátios ativos para cada transformador
    # Override ins_id for Santo Antonio
    df_tr['ins_id'] = df_tr.apply(lambda r: get_santo_antonio_mapped_ins(r['eqp_id'], r['ins_id']), axis=1)
    df_tr['ins_id'] = df_tr['ins_id'].str.strip()
    
    def get_active_vns(row):
        ins_id = row['ins_id'].strip()
        active = []
        for col_idx, col in enumerate(['vn_1', 'vn_2', 'vn_3'], start=1):
            vn = row[col]
            if pd.notna(vn):
                # Rule #3: For MGUSFU, disregard tertiary winding (which is 13.8 kV and doesn't have UGE)
                if ins_id == 'MGUSFU' and col == 'vn_3':
                    continue
                term_ins_col = f'ins_id_{col_idx}'
                term_ins = str(row[term_ins_col]).strip() if pd.notna(row[term_ins_col]) else ins_id
                if ins_id.strip() in ['ROSNME', 'ROSNMD', 'ROSNLR', 'ROUSSA'] and float(vn) > 69.0:
                    term_ins = ins_id.strip()
                if (term_ins, float(vn)) in patios_map:
                    active.append(float(vn))
        return sorted(list(set(active)))

    df_tr['active_vns'] = df_tr.apply(get_active_vns, axis=1)
    df_tr['num_active'] = df_tr['active_vns'].apply(len)

    # Identificar sobreposições de pátios ativos entre TR2 e TR3
    df_tr_valid = df_tr[df_tr['num_active'] >= 2].copy()
    df_tr_valid['active_high'] = df_tr_valid['active_vns'].apply(max)
    df_tr_valid['active_low'] = df_tr_valid['active_vns'].apply(min)
    
    df_tr2_valid = df_tr_valid[df_tr_valid['tpeqp_id'] == 'TR2']
    df_tr3_valid = df_tr_valid[df_tr_valid['tpeqp_id'] == 'TR3']
    
    keys_tr2 = set(zip(df_tr2_valid['ins_id'], df_tr2_valid['active_high'].astype(float), df_tr2_valid['active_low'].astype(float)))
    keys_tr3 = set(zip(df_tr3_valid['ins_id'], df_tr3_valid['active_high'].astype(float), df_tr3_valid['active_low'].astype(float)))
    overlap_keys = keys_tr2.intersection(keys_tr3)
    print(f"Identificados {len(overlap_keys)} pares de pátios ativos com sobreposição para conectores.")

    # Emitir avisos para auditoria de dados
    df_tr_invalid = df_tr[df_tr['num_active'] < 2]
    if not df_tr_invalid.empty:
        print("\n[AVISO AUDITORIA] Encontrados transformadores com menos de 2 pátios ativos mapeados no GeoPackage:")
        for idx, r in df_tr_invalid.iterrows():
            all_vns = [r[col] for col in ['vn_1', 'vn_2', 'vn_3'] if pd.notna(r[col])]
            print(f"  - Eqp: {r['eqp_id'].strip()} ({r['tpeqp_id']}) na Instalação: '{r['ins_id']}' com tensões {all_vns} mas apenas {r['num_active']} pátio(s) correspondente(s) no GPKG.")
        print()

    # 5. Gerar conectores agrupando transformadores paralelos para evitar duplicações
    connector_features = []
    skipped_count = len(df_tr_invalid)

    print("Gerando conectores...")
    df_tr_valid['active_vns_tuple'] = df_tr_valid['active_vns'].apply(tuple)
    grouped = df_tr_valid.groupby(['ins_id', 'tpeqp_id', 'active_vns_tuple'])
    
    for (ins_id, tpeqp_id, active_vns_tuple), group in grouped:
        raw_ids = sorted(group['eqp_id'].dropna().astype(str).str.strip().unique())
        if len(raw_ids) == 0:
            continue
        # Mantém apenas o primeiro eqp_id do grupo paralelo para o conector (tamanho fixo 20)
        eqp_id_val = raw_ids[0].ljust(20, ' ')
            
        tpmalha_id = group['tpmalha_id'].dropna().iloc[0] if not group['tpmalha_id'].dropna().empty else None
        
        # Buscar os pontos dos pátios ativos correspondentes
        first_row = group.iloc[0]
        p_points = []
        for vn in active_vns_tuple:
            term_ins = ins_id.strip()
            for col_idx, col in enumerate(['vn_1', 'vn_2', 'vn_3'], start=1):
                if pd.notna(first_row[col]) and float(first_row[col]) == float(vn):
                    term_ins_col = f'ins_id_{col_idx}'
                    term_ins = str(first_row[term_ins_col]).strip() if pd.notna(first_row[term_ins_col]) else term_ins
                    break
            if ins_id.strip() in ['ROSNME', 'ROSNMD', 'ROSNLR', 'ROUSSA'] and float(vn) > 69.0:
                term_ins = ins_id.strip()
            p_points.append(patios_map[(term_ins, vn)])
        
        # Projetar coordenadas para cálculo do ponto médio
        coords_m = [transformer_to_m.transform(p.x, p.y) for p in p_points]
        
        cx_m = sum(c[0] for c in coords_m) / len(coords_m)
        cy_m = sum(c[1] for c in coords_m) / len(coords_m)
        
        # Se for TR2 e houver sobreposição ativa com TR3, desloca 20m perpendicularmente (+90 graus)
        active_high = max(active_vns_tuple)
        active_low = min(active_vns_tuple)
        if tpeqp_id == 'TR2' and (ins_id, float(active_high), float(active_low)) in overlap_keys and len(coords_m) == 2:
            x1_m, y1_m = coords_m[0]
            x2_m, y2_m = coords_m[1]
            dx = x2_m - x1_m
            dy = y2_m - y1_m
            dist = (dx**2 + dy**2)**0.5
            if dist > 0:
                ux = dx / dist
                uy = dy / dist
                # Perpendicular +90 graus: (-uy, ux)
                perpx = -uy
                perpy = ux
                cx_m = cx_m + 20.0 * perpx
                cy_m = cy_m + 20.0 * perpy
        
        rx, ry = transformer_to_deg.transform(cx_m, cy_m)
        t_geom = Point(rx, ry)
        
        # Criar linhas de conector para todos os pátios ativos
        for vn, p in zip(active_vns_tuple, p_points):
            line = LineString([p, t_geom])
            connector_features.append({
                'eqp_id': eqp_id_val,
                'tpeqp_id': tpeqp_id,
                'ins_id': ins_id,
                'vn': vn,
                'tpmalha_id': tpmalha_id,
                'geometry': line
            })

    print(f"Feitos {len(connector_features)} conectores. Ignorados/pátios não localizados: {skipped_count}")

    if not connector_features:
        print("Nenhum conector gerado.")
        return

    # 6. Salvar a camada CONECTOR_TRAFO no GPKG de forma segura para os JOINs do QGIS
    gdf_connectors = gpd.GeoDataFrame(connector_features, geometry='geometry', crs="EPSG:4674")
    
    # Forçar mesclagem com a camada existente para preservar outras instalações
    santo_antonio_ins = ['ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR']
    print("Mesclando resultados de Santo Antônio com a camada existente para 'gp_conectores'...")
    try:
        gdf_old = gpd.read_file(db_path, layer='gp_conectores')
        gdf_old['ins_id_strip'] = gdf_old['ins_id'].astype(str).str.strip()
        gdf_others = gdf_old[~gdf_old['ins_id_strip'].isin(santo_antonio_ins)]
        gdf_others = gdf_others.drop(columns=['ins_id_strip'])
        gdf_combined = pd.concat([gdf_others, gdf_connectors], ignore_index=True)
    except Exception as e:
        print(f"Não foi possível ler camada antiga gp_conectores: {e}. Criando nova.")
        gdf_combined = gdf_connectors
        
    gdf_save = align_to_schema(gdf_combined, 'gp_conectores', db_path)
    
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
        
    # Limpar as camadas individuais antigas CONECTOR_TR2 e CONECTOR_TR3 se existirem
    drop_layer('CONECTOR_TR2')
    drop_layer('CONECTOR_TR3')
    drop_layer('gp_conectores')
    conn.close()
    gdf_save.to_file(db_path, layer='gp_conectores', driver="GPKG")
    print(f"Sucesso! Camada 'gp_conectores' gerada com {len(gdf_save)} linhas.")

    # Reabrir ou usar conexão ativa para reconstruir o índice RTree manualmente
    conn_rtree = sqlite3.connect(db_path)
    cur_rtree = conn_rtree.cursor()
    
    try:
        print("Reconstruindo o índice espacial rtree_gp_conectores_geom manualmente...")
        cur_rtree.execute("DELETE FROM rtree_gp_conectores_geom")
        
        # Buscar os fids reais recém gerados pela tabela
        cur_rtree.execute("SELECT fid FROM gp_conectores ORDER BY fid")
        fids = [r[0] for r in cur_rtree.fetchall()]
        
        if len(fids) == len(gdf_save):
            records_to_insert = []
            for idx, fid in enumerate(fids):
                geom = gdf_save.iloc[idx]['geometry']
                if geom is not None and not geom.is_empty:
                    minx, miny, maxx, maxy = geom.bounds
                    records_to_insert.append((fid, minx, maxx, miny, maxy))
            
            cur_rtree.executemany("""
                INSERT INTO rtree_gp_conectores_geom (id, minx, maxx, miny, maxy)
                VALUES (?, ?, ?, ?, ?)
            """, records_to_insert)
            conn_rtree.commit()
            print(f"[OK] Indice espacial rtree_gp_conectores_geom reconstruido com {len(records_to_insert)} registros.")
        else:
            print(f"[AVISO] Contagem de fids salvos ({len(fids)}) difere do GeoDataFrame ({len(gdf_connectors)}). RTree nao pode ser alinhado.")
    except Exception as e:
        print(f"[ERRO] Erro ao reconstruir indice espacial: {e}")
    finally:
        # Recreate the triggers since we dropped them dynamically to bypass ST_IsEmpty errors
        try:
            from unify_generation_bars import create_rtree_triggers_and_extensions
            create_rtree_triggers_and_extensions(conn_rtree, 'gp_conectores', 'geom')
            conn_rtree.commit()
        except Exception as e_tr:
            print(f"[AVISO] Nao foi possivel recriar triggers de gp_conectores: {e_tr}")
        conn_rtree.close()
        
    pass

if __name__ == '__main__':
    main()
