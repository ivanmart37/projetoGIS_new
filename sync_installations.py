import pandas as pd
import geopandas as gpd
from funcoes import abrir_cnxn
from db_utils import load_from_local_gis
from pyproj import Transformer
from shapely.geometry import Point, LineString
import os
import sqlite3

def get_existing_ids(layer_name, id_column):
    """Retorna uma lista de IDs que j existem no GeoPackage para uma determinada camada (apenas registros com geometria)."""
    try:
        db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
        if layer_name not in gpd.list_layers(db_path).name.tolist():
             return set()
        
        # Carregar camada e filtrar apenas as que possuem geometria vlida
        gdf = load_from_local_gis(layer_name)
        if id_column in gdf.columns:
            # Pegar apenas IDs de registros que possuem geometria no nula
            valid_ids = gdf[gdf.geometry.notna()][id_column].astype(str).str.strip().unique()
            return set(valid_ids)
        return set()
    except Exception as e:
        print(f"Erro ao ler IDs de '{layer_name}': {e}")
        return set()

def remove_ghost_records(layer_name, id_column, ids_to_remove):
    """Remove registros especficos de uma camada do GeoPackage usando SQL (SQLite)."""
    if ids_to_remove is None or len(ids_to_remove) == 0:
        return
        
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Converter IDs para formato SQL
        ids_str = ",".join([f"'{i}'" for i in ids_to_remove])
        
        # Deletar da tabela (no GPKG a tabela tem o mesmo nome do layer)
        # Usar TRIM para garantir que bate com IDs com padding no banco
        query = f"DELETE FROM {layer_name} WHERE TRIM({id_column}) IN ({ids_str})"
        cursor.execute(query)
        
        conn.commit()
        print(f"Limpando {cursor.rowcount} registros antigos/fantasmas na camada '{layer_name}'.")
        conn.close()
    except Exception as e:
        print(f"Erro ao remover registros fantasmas de '{layer_name}': {e}")

def align_to_schema(df, layer_name, db_path):
    """Garante que o DataFrame tenha as mesmas colunas e ordem da camada existente."""
    try:
        layers = gpd.list_layers(db_path)
        if layer_name not in layers.name.tolist():
            return df # Camada nova, mantm colunas
            
        # Ler apenas uma linha para pegar o schema
        ref_df = gpd.read_file(db_path, layer=layer_name, rows=1)
        ref_cols = ref_df.columns.tolist()
        
        # Criar colunas faltantes com None
        for col in ref_cols:
            if col not in df.columns and col != 'geometry':
                df[col] = None
        
        # Reordenar e filtrar para bater com o original
        return df[ref_cols]
    except Exception as e:
        print(f"Aviso ao alinhar schema de '{layer_name}': {e}")
        return df

def sync_data(target_crs="EPSG:4674"):
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    print(f"Iniciando sincronizao incremental refinada com {db_path}...")
    
    cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
    
    # 1. OBTER DADOS DE INSTALAES (INS_POINTS)
    print("Obtendo dados de Instalaes (Pontos)...")
    query_ins = """
    SELECT 
        TRIM(i.ins_id) AS ins_id,
        i.val_longitude_sindat AS lon,
        i.val_latitude_sindat AS lat,
        (SELECT MAX(vn) FROM est WHERE ins_id = i.ins_id) AS vn
    FROM ins i
    WHERE EXISTS (
        SELECT 1 FROM eqp e 
        INNER JOIN est st ON st.est_id = e.est_id_1
        WHERE st.ins_id = i.ins_id 
          AND e.tprede_id IN ('BAS', 'COM', 'UDC')
          AND e.dtdesativa IS NULL
          AND e.util_id NOT IN ('POU')
    )
    """
    df_ins_raw = pd.read_sql(query_ins, cnxn)
    
    # OS IDs podem vir com paddings do banco, vamos padronizar para char(6)
    df_ins_raw['ins_id'] = df_ins_raw['ins_id'].astype(str).str.strip().str.ljust(6, ' ')

    # 2. OBTER DADOS DE EQUIPAMENTOS (LTR e LDC)
    print("Obtendo dados de Equipamentos (Linhas)...")
    query_eqp = """
    SELECT 
        TRIM(e.eqp_id) AS eqp_id,
        e.tpeqp_id AS tpeqp_id,
        TRIM(st1.ins_id) AS ins_de_id,
        TRIM(st2.ins_id) AS ins_para_id,
        st1.vn AS vn,
        i1.val_latitude_sindat AS lat1,
        i1.val_longitude_sindat AS lon1,
        i2.val_latitude_sindat AS lat2,
        i2.val_longitude_sindat AS lon2
    FROM eqp e
    INNER JOIN est st1 ON e.est_id_1 = st1.est_id
    INNER JOIN est st2 ON e.est_id_2 = st2.est_id
    INNER JOIN ins i1 ON st1.ins_id = i1.ins_id
    INNER JOIN ins i2 ON st2.ins_id = i2.ins_id
    WHERE e.tprede_id IN ('BAS', 'COM', 'UDC')
      AND e.dtdesativa IS NULL
      AND e.est_id_2 IS NOT NULL
      AND e.util_id NOT IN ('POU')
    """
    df_eqp_raw = pd.read_sql(query_eqp, cnxn)
    
    # Limpar paddings e alinhar com char(20) e char(6)
    df_eqp_raw['eqp_id'] = df_eqp_raw['eqp_id'].astype(str).str.strip().str.ljust(20, ' ')
    df_eqp_raw['ins_de_id'] = df_eqp_raw['ins_de_id'].astype(str).str.strip().str.ljust(6, ' ')
    df_eqp_raw['ins_para_id'] = df_eqp_raw['ins_para_id'].astype(str).str.strip().str.ljust(6, ' ')
    
    cnxn.close()

    transformer = Transformer.from_crs("EPSG:4326", target_crs, always_xy=True)

    # --- PROCESSAR INS_POINTS ---
    print("\n--- Sincronizando INS_POINTS ---")
    df_ins = df_ins_raw.dropna(subset=['lat', 'lon']).copy()
    existing_ins_ids = get_existing_ids('ponto_ins', 'ins_id')
    df_new_ins = df_ins[~df_ins['ins_id'].astype(str).str.strip().isin(existing_ins_ids)].copy()
    
    # Limpeza de fantasmas (ID existe mas sem geometria) antes do append
    ids_to_clean = df_new_ins['ins_id'].astype(str).str.strip().str.ljust(6, ' ').unique()
    remove_ghost_records('ponto_ins', 'ins_id', ids_to_clean)

    if not df_new_ins.empty:
        xx, yy = transformer.transform(df_new_ins['lon'].values, df_new_ins['lat'].values)
        geoms = [Point(x, y) for x, y in zip(xx, yy)]
        gdf_new_ins = gpd.GeoDataFrame(df_new_ins, geometry=geoms, crs=target_crs)
        gdf_save_ins = align_to_schema(gdf_new_ins, 'ponto_ins', db_path)
        
        mode = 'a' if 'ponto_ins' in gpd.list_layers(db_path).name.tolist() else 'w'
        gdf_save_ins.to_file(db_path, layer='ponto_ins', driver="GPKG", mode=mode)
        print(f"Adicionadas {len(gdf_save_ins)} instalaes.")
    else:
        print("Nenhuma nova instalao.")

    # --- PROCESSAR LTR e LDC ---
    for type_name, layer_name in [('LTR', 'ltr'), ('LDC', 'ldc')]:
        print(f"\n--- Sincronizando {layer_name} ---")
        df_type = df_eqp_raw[df_eqp_raw['tpeqp_id'] == type_name].copy()
        
        if df_type.empty:
            print(f"Nenhum dado para {type_name}.")
            continue
            
        existing_ids = get_existing_ids(layer_name, 'eqp_id')
        df_new = df_type[~df_type['eqp_id'].astype(str).str.strip().isin(existing_ids)].copy()
        
        # Limpeza de fantasmas (ID existe mas sem geometria) antes do append
        ids_to_clean_eqp = df_new['eqp_id'].astype(str).str.strip().str.ljust(20, ' ').unique()
        remove_ghost_records(layer_name, 'eqp_id', ids_to_clean_eqp)

        # Filtro de coordenadas vlidas
        df_new = df_new.dropna(subset=['lat1', 'lon1', 'lat2', 'lon2'])
        
        if not df_new.empty:
            geoms = []
            for _, row in df_new.iterrows():
                x1, y1 = transformer.transform(row['lon1'], row['lat1'])
                x2, y2 = transformer.transform(row['lon2'], row['lat2'])
                geoms.append(LineString([(x1, y1), (x2, y2)]))
            
            gdf_new = gpd.GeoDataFrame(df_new, geometry=geoms, crs=target_crs)
            gdf_save = align_to_schema(gdf_new, layer_name, db_path)
            
            mode = 'a' if layer_name in gpd.list_layers(db_path).name.tolist() else 'w'
            gdf_save.to_file(db_path, layer=layer_name, driver="GPKG", mode=mode)
            print(f"Adicionadas {len(gdf_save)} novas linhas de {type_name}.")
        else:
            print(f"Nenhuma nova linha de {type_name}.")

    print("\nSincronizao incremental concluda.")

if __name__ == "__main__":
    sync_data()
