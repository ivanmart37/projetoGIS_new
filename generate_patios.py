import pandas as pd
import geopandas as gpd
import numpy as np
from shapely.geometry import Point, LineString
import math
import os
from pyproj import Transformer
import sqlite3

from funcoes import abrir_cnxn
from db_utils import load_from_local_gis
from sync_installations import align_to_schema

def create_rtree_triggers_and_extensions(conn, table_name, geom_column):
    cur = conn.cursor()
    cur.execute("""
    INSERT OR REPLACE INTO gpkg_extensions (table_name, column_name, extension_name, definition, scope)
    VALUES (?, ?, 'gpkg_rtree_index', 'http://www.geopackage.org/spec120/#extension_rtree', 'write-only')
    """, (table_name, geom_column))
    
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
        
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_insert" AFTER INSERT ON "{table_name}" WHEN (new."{geom_column}" NOT NULL AND NOT ST_IsEmpty(new."{geom_column}")) BEGIN
      INSERT OR REPLACE INTO "rtree_{table_name}_{geom_column}" VALUES (new.fid, ST_MinX(new."{geom_column}"), ST_MaxX(new."{geom_column}"), ST_MinY(new."{geom_column}"), ST_MaxY(new."{geom_column}"));
    END;
    """)
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update1" AFTER UPDATE OF "{geom_column}" ON "{table_name}" WHEN old.fid = new.fid AND (new."{geom_column}" NOT NULL AND NOT ST_IsEmpty(new."{geom_column}")) BEGIN
      INSERT OR REPLACE INTO "rtree_{table_name}_{geom_column}" VALUES (new.fid, ST_MinX(new."{geom_column}"), ST_MaxX(new."{geom_column}"), ST_MinY(new."{geom_column}"), ST_MaxY(new."{geom_column}"));
    END;
    """)
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update2" AFTER UPDATE OF "{geom_column}" ON "{table_name}" WHEN old.fid = new.fid AND (new."{geom_column}" IS NULL OR ST_IsEmpty(new."{geom_column}")) BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = old.fid;
    END;
    """)
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update3" AFTER UPDATE OF "{geom_column}" ON "{table_name}" WHEN old.fid != new.fid AND (new."{geom_column}" NOT NULL AND NOT ST_IsEmpty(new."{geom_column}")) BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = old.fid;
      INSERT OR REPLACE INTO "rtree_{table_name}_{geom_column}" VALUES (new.fid, ST_MinX(new."{geom_column}"), ST_MaxX(new."{geom_column}"), ST_MinY(new."{geom_column}"), ST_MaxY(new."{geom_column}"));
    END;
    """)
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update4" AFTER UPDATE OF "{geom_column}" ON "{table_name}" WHEN old.fid != new.fid AND (new."{geom_column}" IS NULL OR ST_IsEmpty(new."{geom_column}")) BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = old.fid;
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = new.fid;
    END;
    """)
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_delete" AFTER DELETE ON "{table_name}" BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = old.fid;
    END;
    """)
    conn.commit()

# Constantes de distanciamento
DIST_CENTER_TO_FIRST = 100
DIST_PATIO_TO_PATIO = 200
DIST_TRAFO_TO_TERCIARY = 35

def get_patios_data(ins_id_filter=None, tpins_id_filter=None, only_tr=True, fic=False):
    """Busca as SBAs no banco INBOUND."""
    print("Conectando ao banco INBOUND para buscar SBAs...")
    cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
    
    where_clauses = ["e.dtdesativa IS NULL", "e.tpeqp_id = 'sba'"]
    where_clauses.append("i.ins_id IN ('ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR')")
    if only_tr:
        where_clauses.append("e.util_id LIKE '%T%'")
    if not fic:
        where_clauses.append("e.tprede_id != 'FIC'")
        
    where_str = " AND ".join(where_clauses)
    
    query = f"""
    WITH EquipamentosValidos AS (
        SELECT 
            i.ins_id as ins_id,
            i.tpins_id as tpins_id,
            e.eqp_id,
            e.tpeqp_id,
            st.vn,
            e.tprede_id,
            e.util_id,
            st.arranjo_id as arranjo_id
        FROM ins i
        INNER JOIN est st ON i.ins_id = st.ins_id
        INNER JOIN eqp e ON st.est_id = e.est_id_1
        WHERE {where_str}
    """
    if ins_id_filter:
        query += f" AND i.ins_id = '{ins_id_filter}'"
    if tpins_id_filter:
        query += f" AND i.tpins_id = '{tpins_id_filter}'"
        
    query += """
    ),
    Padroes AS (
        SELECT 
            ev.ins_id,
            ev.tpins_id,
            ev.vn,
            ev.eqp_id,
            CASE 
                WHEN ev.tprede_id = 'FIC' THEN 0 
                WHEN EXISTS (
                    SELECT 1 
                    FROM eqp uge 
                    INNER JOIN est st_uge ON uge.est_id_1 = st_uge.est_id
                    WHERE uge.tpeqp_id = 'gp_uge' 
                      AND uge.dtdesativa IS NULL 
                      AND st_uge.ins_id = ev.ins_id 
                      AND st_uge.vn = ev.vn
                ) THEN 0
                ELSE 1 
            END as has_sba,
            ev.arranjo_id as arranjo_id
        FROM EquipamentosValidos ev
        INNER JOIN (
            SELECT ins_id, tpins_id, vn, MAX(eqp_id) as max_eqp_id
            FROM EquipamentosValidos
            WHERE vn IS NOT NULL
            GROUP BY ins_id, tpins_id, vn
        ) m ON ev.ins_id = m.ins_id AND ev.tpins_id = m.tpins_id AND ev.vn = m.vn AND ev.eqp_id = m.max_eqp_id
    ),
    Aneis AS (
        SELECT 
            st.ins_id,
            i.tpins_id,
            st.vn,
            RTRIM(st.ins_id) + '_' + CAST(CAST(st.vn AS INT) AS VARCHAR) + '_FIC' as eqp_id,
            0 as has_sba,
            MAX(st.arranjo_id) as arranjo_id
        FROM est st
        INNER JOIN ins i ON st.ins_id = i.ins_id
        WHERE (st.arranjo_id LIKE 'ANEL%' OR i.tpins_id = 'USI')
          AND st.vn IS NOT NULL
          AND i.ins_id IN ('ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR')
        GROUP BY st.ins_id, i.tpins_id, st.vn
    )
    SELECT * FROM Padroes
    UNION ALL
    SELECT a.* FROM Aneis a 
    WHERE NOT EXISTS (
        SELECT 1 FROM Padroes p 
        WHERE p.ins_id = a.ins_id AND p.vn = a.vn AND p.tpins_id = a.tpins_id
    )
    """
    df_patios = pd.read_sql(query, cnxn)
    cnxn.close()
    
    # Garante que eqp_id tenha exatamente 20 caracteres (com espaços à direita) para match com BDT
    if not df_patios.empty and 'eqp_id' in df_patios.columns:
        df_patios['eqp_id'] = df_patios['eqp_id'].apply(lambda x: str(x).strip().ljust(20, ' ') if pd.notna(x) else x)
        
    return df_patios

def get_tertiary_data(ins_id_filter=None, tpins_id_filter=None, only_tr=True):
    """Busca os equipamentos Reativos REA/BCP ligados ao terciário."""
    print("Conectando ao banco INBOUND para buscar Reativos (Terciário)...")
    cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
    
    where_clauses = [
        "e.tpeqp_id IN ('rea', 'BCP')",
        "e.tprede_id IN ('BAS', 'COM')",
        "e.dtdesativa IS NULL",
        "i.ins_id IN ('ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR')"
    ]
    if only_tr:
        where_clauses.append("t.util_id LIKE '%T%'")
        
    where_str = " AND ".join(where_clauses)
    
    query = f"""
    SELECT 
        MIN(e.eqp_id) as eqp_id,
        e.tpeqp_id,
        t.est_id_1 as trafo_est_id_1,
        t.est_id_2 as trafo_est_id_2,
        st1.vn as vn_hv,
        st2.vn as vn_lv,
        i.ins_id as ins_id,
        i.tpins_id as tpins_id,
        COALESCE(r.val, b.val) as val,
        st3.vn as vn_terc,
        COUNT(e.eqp_id) as qtd
    FROM eqp e
    INNER JOIN eqp t ON e.est_id_1 = t.est_id_3
    INNER JOIN est st1 ON t.est_id_1 = st1.est_id
    INNER JOIN est st2 ON t.est_id_2 = st2.est_id
    INNER JOIN est st3 ON e.est_id_1 = st3.est_id
    INNER JOIN ins i ON st1.ins_id = i.ins_id
    LEFT JOIN rea r ON e.eqp_id = r.eqp_id
    LEFT JOIN bcp b ON e.eqp_id = b.eqp_id
    WHERE {where_str}
    """
    if ins_id_filter:
        query += f"      AND i.ins_id = '{ins_id_filter}'"
    if tpins_id_filter:
        query += f"      AND i.tpins_id = '{tpins_id_filter}'"
        
    query += """
    GROUP BY 
        e.tpeqp_id, t.est_id_1, t.est_id_2, st1.vn, st2.vn, i.ins_id, i.tpins_id, COALESCE(r.val, b.val), st3.vn
    """
    df_tert = pd.read_sql(query, cnxn)
    cnxn.close()
    return df_tert

def get_lines_geometry(db_path):
    layers = gpd.list_layers(db_path).name.tolist()
    gdfs = []
    if 'ltr' in layers: gdfs.append(gpd.read_file(db_path, layer='ltr'))
    if 'ldc' in layers: gdfs.append(gpd.read_file(db_path, layer='ldc'))
    if not gdfs: return None
    return pd.concat(gdfs, ignore_index=True)

def calc_vector_for_patio(ins_id, vn, cx_deg, cy_deg, gdf_lines, transformer_to_meters):
    """Retorna o vetor direcional normalizado (dx, dy) para as linhas desse pátio."""
    dx_m_total, dy_m_total = 0, 0
    if gdf_lines is not None and not gdf_lines.empty:
        col_de = 'INS_DE_ID' if 'INS_DE_ID' in gdf_lines.columns else 'ins_de_id'
        col_para = 'INS_PARA_ID' if 'INS_PARA_ID' in gdf_lines.columns else 'ins_para_id'
        col_vn = 'VN' if 'VN' in gdf_lines.columns else 'vn'
        
        mask_ins = (gdf_lines[col_de].astype(str).str.strip() == ins_id.strip()) | \
                   (gdf_lines[col_para].astype(str).str.strip() == ins_id.strip())
        mask_vn = (gdf_lines[col_vn] == vn)
        lines_for_ins = gdf_lines[mask_ins & mask_vn]
        
        for _, line_row in lines_for_ins.iterrows():
            geom = line_row.geometry
            if geom is None or geom.is_empty: continue
            
            if geom.geom_type == 'MultiLineString':
                p_start = Point(geom.geoms[0].coords[0])
                p_end = Point(geom.geoms[-1].coords[-1])
            elif geom.geom_type == 'LineString':
                p_start = Point(geom.coords[0])
                p_end = Point(geom.coords[-1])
            else: continue
            
            dist_start = math.hypot(p_start.x - cx_deg, p_start.y - cy_deg)
            dist_end = math.hypot(p_end.x - cx_deg, p_end.y - cy_deg)
            
            if dist_start < dist_end:
                p_near, p_far = p_start, p_end
            else:
                p_near, p_far = p_end, p_start
                
            far_x_m, far_y_m = transformer_to_meters.transform(p_far.x, p_far.y)
            near_x_m, near_y_m = transformer_to_meters.transform(p_near.x, p_near.y)
            
            v_x = far_x_m - near_x_m
            v_y = far_y_m - near_y_m
            length = math.hypot(v_x, v_y)
            if length > 0:
                dx_m_total += (v_x / length)
                dy_m_total += (v_y / length)
                
    length_total = math.hypot(dx_m_total, dy_m_total)
    if length_total == 0:
        angle = (hash(vn) % 360) * math.pi / 180.0
        return math.cos(angle), math.sin(angle)
    return (dx_m_total / length_total), (dy_m_total / length_total)

def calculate_patio_positions(df_patios, gdf_ins, gdf_lines):
    """Calcula os pátios usando lógica de encadeamento alinhado."""
    print("Calculando posições por ENCADEAMENTO de tensões...")
    
    transformer_to_meters = Transformer.from_crs("EPSG:4674", "EPSG:3857", always_xy=True)
    transformer_to_deg = Transformer.from_crs("EPSG:3857", "EPSG:4674", always_xy=True)
    
    ins_centers = {}
    for idx, row in gdf_ins.iterrows():
        col_name = 'INS_ID' if 'INS_ID' in row else 'ins_id'
        ins_id = str(row[col_name]).strip().ljust(6, ' ') if pd.notna(row[col_name]) else ""
        ins_centers[ins_id] = row.geometry

    df_patios['geometry'] = None
    
    # Agrupa por instalação e tipo de instalação para não misturar USI e SUB
    grouped = df_patios.groupby(['ins_id', 'tpins_id'])
    
    for (ins_id, tpins_id), group in grouped:
        center_geom = ins_centers.get(ins_id)
        if center_geom is None or center_geom.is_empty:
            continue
            
        cx_deg, cy_deg = center_geom.x, center_geom.y
        
        # Ordenar os pátios da instalação pela Tensão Nominal (VN) do maior para o menor
        group_sorted = group.sort_values(by='vn', ascending=False)
        
        curr_x_m, curr_y_m = transformer_to_meters.transform(cx_deg, cy_deg)
        
        first = True
        primary_vx = 0
        primary_vy = 0
        
        for idx, patio in group_sorted.iterrows():
            vn = patio['vn']
            
            if first:
                # O primeiro pátio (Maior VN) vai ficar a 100m do centro na direção do vetor DELE
                primary_vx, primary_vy = calc_vector_for_patio(ins_id, vn, cx_deg, cy_deg, gdf_lines, transformer_to_meters)
                curr_x_m = curr_x_m + (primary_vx * DIST_CENTER_TO_FIRST)
                curr_y_m = curr_y_m + (primary_vy * DIST_CENTER_TO_FIRST)
                first = False
            else:
                # Os próximos pátios ficam a 200m de distância do pátio anterior, na direção INVERSA do vetor primário
                curr_x_m = curr_x_m - (primary_vx * DIST_PATIO_TO_PATIO)
                curr_y_m = curr_y_m - (primary_vy * DIST_PATIO_TO_PATIO)
                
            patio_x_deg, patio_y_deg = transformer_to_deg.transform(curr_x_m, curr_y_m)
            df_patios.at[idx, 'geometry'] = Point(patio_x_deg, patio_y_deg)

    gdf_patios = gpd.GeoDataFrame(df_patios.dropna(subset=['geometry']), geometry='geometry', crs="EPSG:4674")
    return gdf_patios

def calculate_tertiary_positions(df_tert, gdf_patios):
    """
    Coloca o REA/BCP 35m rotacionado a 90 graus do Trafo.
    O Trafo é o ponto médio entre o pátio HV e o pátio LV.
    """
    if df_tert.empty: return gpd.GeoDataFrame()
    print("Calculando posições de Reativos em Terciários (REA/BCP)...")
    
    transformer_to_meters = Transformer.from_crs("EPSG:4674", "EPSG:3857", always_xy=True)
    transformer_to_deg = Transformer.from_crs("EPSG:3857", "EPSG:4674", always_xy=True)
    
    # Dicionário rápido de pátios: (ins_id, tpins_id, vn) -> Point
    patio_dict = {}
    for idx, row in gdf_patios.iterrows():
        patio_dict[(row['ins_id'], row['tpins_id'], row['vn'])] = row.geometry
        
    df_tert['geometry'] = None
    
    for idx, row in df_tert.iterrows():
        ins_id = row['ins_id']
        tpins_id = row['tpins_id']
        p_hv = patio_dict.get((ins_id, tpins_id, row['vn_hv']))
        p_lv = patio_dict.get((ins_id, tpins_id, row['vn_lv']))
        
        # Se não encontramos HV e LV, o trafo fica flutuando.
        # Fallback para o pátio terciário, se existir.
        if not p_hv or not p_lv:
            p_terc = patio_dict.get((ins_id, tpins_id, row['vn_terc']))
            if p_terc:
                # Apenas afasta do pátio terciário
                tx_m, ty_m = transformer_to_meters.transform(p_terc.x, p_terc.y)
                angle = 0
            else:
                continue
        else:
            # Ponto Médio (Trafo)
            hv_x_m, hv_y_m = transformer_to_meters.transform(p_hv.x, p_hv.y)
            lv_x_m, lv_y_m = transformer_to_meters.transform(p_lv.x, p_lv.y)
            
            tx_m = (hv_x_m + lv_x_m) / 2.0
            ty_m = (hv_y_m + lv_y_m) / 2.0
            
            # Eixo HV -> LV
            dx = lv_x_m - hv_x_m
            dy = lv_y_m - hv_y_m
            angle = math.atan2(dy, dx)
            
        # REA fica a +90 graus, BCP fica a -90 graus para não se sobreporem
        if row['tpeqp_id'] == 'BCP':
            angle_offset = angle - (math.pi / 2.0)
        else:
            angle_offset = angle + (math.pi / 2.0)
        
        # Move 35m
        final_x_m = tx_m + (math.cos(angle_offset) * DIST_TRAFO_TO_TERCIARY)
        final_y_m = ty_m + (math.sin(angle_offset) * DIST_TRAFO_TO_TERCIARY)
        
        rx_deg, ry_deg = transformer_to_deg.transform(final_x_m, final_y_m)
        df_tert.at[idx, 'geometry'] = Point(rx_deg, ry_deg)
        
    # Formatando para layer 'Reatores_terciario'
    df_tert['texto_pot'] = df_tert['qtd'].astype(str) + "x" + df_tert['val'].astype(str) + " Mvar"
    df_out = df_tert[['eqp_id', 'tpeqp_id', 'texto_pot', 'ins_id', 'vn_terc', 'geometry']].copy()
    df_out = df_out.rename(columns={'vn_terc': 'vn'})
    
    return gpd.GeoDataFrame(df_out.dropna(subset=['geometry']), geometry='geometry', crs="EPSG:4674")

def generate(ins_id=None, tpins_id=None, only_tr=True, fic=False):
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    
    df_patios = get_patios_data(ins_id, tpins_id, only_tr, fic)
    print(f"Encontrados {len(df_patios)} pátios/barras únicos no banco.")
    
    if df_patios.empty:
        print("Nenhum pátio encontrado. Abortando.")
        return

    gdf_ins = load_from_local_gis('ponto_ins')
    gdf_lines = get_lines_geometry(db_path)
    
    gdf_patios_new = calculate_patio_positions(df_patios, gdf_ins, gdf_lines)
    
    df_tert = get_tertiary_data(ins_id, tpins_id, only_tr)
    gdf_tert_new = calculate_tertiary_positions(df_tert, gdf_patios_new)
    
    # Forçar mesclagem com a camada existente mantendo outras instalações intactas
    santo_antonio_ins = ['ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR']
    print("Mesclando resultados de Santo Antônio com a camada existente...")
    try:
        gdf_old_sba = gpd.read_file(db_path, layer='gp_est')
        gdf_old_sba['ins_id_strip'] = gdf_old_sba['ins_id'].astype(str).str.strip()
        gdf_old_sba = gdf_old_sba[~gdf_old_sba['ins_id_strip'].isin(santo_antonio_ins)]
        gdf_old_sba = gdf_old_sba.drop(columns=['ins_id_strip'])
        gdf_patios = pd.concat([gdf_old_sba, gdf_patios_new], ignore_index=True)
    except Exception as e:
        print(f"Não foi possível ler camada antiga de patios: {e}. Criando nova.")
        gdf_patios = gdf_patios_new
        
    try:
        gdf_old_rea = gpd.read_file(db_path, layer='Reatores_terciario')
        gdf_old_rea['ins_id_strip'] = gdf_old_rea['ins_id'].astype(str).str.strip()
        gdf_old_rea = gdf_old_rea[~gdf_old_rea['ins_id_strip'].isin(santo_antonio_ins)]
        gdf_old_rea = gdf_old_rea.drop(columns=['ins_id_strip'])
        gdf_tert = pd.concat([gdf_old_rea, gdf_tert_new], ignore_index=True)
    except Exception as e:
        gdf_tert = gdf_tert_new

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    def drop_layer(layer_name):
        try: cursor.execute(f"DROP TABLE {layer_name}")
        except: pass
        try: cursor.execute(f"DELETE FROM gpkg_contents WHERE table_name='{layer_name}'")
        except: pass
        try: cursor.execute(f"DELETE FROM gpkg_geometry_columns WHERE table_name='{layer_name}'")
        except: pass
        try: cursor.execute(f"DELETE FROM gpkg_ogr_contents WHERE table_name='{layer_name}'")
        except: pass
        try: cursor.execute(f"DELETE FROM gpkg_data_columns WHERE table_name='{layer_name}'")
        except: pass
        try: cursor.execute(f"DELETE FROM gpkg_extensions WHERE table_name='{layer_name}'")
        except: pass
        conn.commit()

    print("Salvando camada 'gp_est'...")
    gdf_save_sba = align_to_schema(gdf_patios, 'gp_est', db_path)
    drop_layer('gp_est')
    if not gdf_save_sba.empty:
        gdf_save_sba.to_file(db_path, layer='gp_est', driver="GPKG")
        print(f"Sucesso! {len(gdf_save_sba)} registros gravados na camada 'gp_est'.")
        
        # Reconstruir índice RTree e triggers para gp_est manualmente
        try:
            print("Populando índice RTree para gp_est...")
            conn_rtree = sqlite3.connect(db_path)
            cur_rtree = conn_rtree.cursor()
            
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
                cur_rtree.execute(f"DROP TRIGGER IF EXISTS \"{name}\"")
            conn_rtree.commit()
            
            cur_rtree.execute("DELETE FROM rtree_gp_est_geom")
            conn_rtree.commit()
            
            cur_rtree.execute("SELECT fid FROM gp_est ORDER BY fid")
            fids = [r[0] for r in cur_rtree.fetchall()]
            
            records_to_insert = []
            for idx, fid in enumerate(fids):
                if idx < len(gdf_save_sba):
                    geom = gdf_save_sba.iloc[idx]['geometry']
                    if geom is not None and not geom.is_empty:
                        minx, miny, maxx, maxy = geom.bounds
                        records_to_insert.append((fid, minx, miny, maxx, maxy))
            
            if records_to_insert:
                cur_rtree.executemany("""
                    INSERT OR REPLACE INTO rtree_gp_est_geom (id, minx, maxx, miny, maxy)
                    VALUES (?, ?, ?, ?, ?)
                """, records_to_insert)
                conn_rtree.commit()
                print(f"[OK] Indice espacial rtree_gp_est_geom reconstruido com {len(records_to_insert)} registros.")
                
            create_rtree_triggers_and_extensions(conn_rtree, 'gp_est', 'geom')
            conn_rtree.close()
            print("Triggers RTree de gp_est recriados com sucesso.")
        except Exception as e:
            print(f"Erro ao reconstruir RTree/triggers para gp_est: {e}")

    print("Salvando camada 'Reatores_terciario'...")
    gdf_save_rea = align_to_schema(gdf_tert, 'Reatores_terciario', db_path)
    drop_layer('Reatores_terciario')
    if not gdf_save_rea.empty:
        gdf_save_rea.to_file(db_path, layer='Reatores_terciario', driver="GPKG")
        print(f"Sucesso! {len(gdf_save_rea)} equipamentos em 'Reatores_terciario'.")
    else:
        print("Nenhum equipamento REA/BCP terciário encontrado com essas regras.")
        
    conn.commit()
    conn.close()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description='Gerar pátios SBA no GeoPackage.')
    parser.add_argument('--ins_id', type=str, help='Filtrar por ins_id específico (ex: MGUSIM)')
    parser.add_argument('--tpins_id', type=str, help='Filtrar por tpins_id específico (ex: USI, SUB)')
    parser.add_argument('--onlyTR', type=str, default='True', help='Filtrar apenas tempo real (Default=True)')
    parser.add_argument('--fic', type=str, default='False', help='Permitir barras fictícias (Default=False)')
    args = parser.parse_args()
    
    only_tr = args.onlyTR.lower() == 'true'
    fic = args.fic.lower() == 'true'
    
    generate(args.ins_id, args.tpins_id, only_tr, fic)
