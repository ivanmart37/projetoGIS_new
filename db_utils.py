import os
import sys
import pyodbc
import numpy as np
import geopandas as gpd
from shapely.geometry import Point
from sqlalchemy import create_engine
from dotenv import load_dotenv
from unittest.mock import MagicMock
import streamlit as st

# Load environment variables
load_dotenv()

# --- Mock Heavy Dependencies --- 
# (Removido: Não podemos mockar aqui pois quebra o app Streamlit ao sobrescrever sys.modules)

from funcoes import abrir_cnxn

def get_sql_server_connection(base='INBOUND'):
    """Returns a connection and schemas using the established abrir_cnxn function."""
    cnxn, s1, s2, s3, s4 = abrir_cnxn(base)
    return cnxn, (s1, s2, s3, s4)

def save_to_local_gis(df, table_name, layer_name=None, crs="EPSG:3395"):
    """
    Saves a DataFrame with x, y coordinates to a local GeoPackage.
    GeoPackage is excellent for georeferenced data and ArcGIS compatibility.
    """
    # Use layer_name if provided, else table_name
    layer = layer_name if layer_name else table_name
    
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    
    # Ensure it's a GeoDataFrame
    if not isinstance(df, gpd.GeoDataFrame):
        if 'geometry' in df.columns:
            gdf = gpd.GeoDataFrame(df, geometry='geometry', crs=crs)
        elif 'x' in df.columns and 'y' in df.columns:
            # Assuming the input x, y are already in the target CRS
            gdf = gpd.GeoDataFrame(
                df, 
                geometry=gpd.points_from_xy(df.x, df.y),
                crs=crs 
            )
        elif 'ins1_x' in df.columns and 'ins1_y' in df.columns:
             # Handle specific columns from `obter_dados_instalacoes` if needed generally,
             # though it's better to rename them before calling this.
             # We will assume the caller prepares the DF mostly, but this is a fallback.
             gdf = gpd.GeoDataFrame(
                df, 
                geometry=gpd.points_from_xy(df.ins1_x, df.ins1_y),
                crs=crs 
            )
        else:
             raise ValueError("DataFrame must have 'geometry' col or 'x' and 'y' cols (or 'ins1_x', 'ins1_y').")
    else:
        gdf = df
        
    # Save to GeoPackage
    # header: use 'w' to overwrite file or 'a' to append layers? 'w' might wipe other layers if not careful.
    # geopandas to_file with driver="GPKG" defaults to 'w' (overwrite file) if mode not specified?
    # Actually, for GPKG, it appends layers by default if file exists, unless we specify otherwise.
    # But to be safe lets use mode='w' if we want to reset a specific layer? 
    # gpd.to_file doesn't have a 'mode' param for all drivers easily exposed in older versions, 
    # but recent ones do. simpler to just let it handle it.
    # if layer exists it will be overwritten if we use default behavior? 
    # usually it appends or fails.
    
    # Let's ensure directory exists
    os.makedirs(os.path.dirname(os.path.abspath(db_path)) or '.', exist_ok=True)
    
    gdf.to_file(db_path, layer=layer, driver="GPKG")
    print(f"Dados salvos na camada '{layer}' em '{db_path}'.")

def load_from_local_gis(layer_name):
    """Loads a layer from the local GeoPackage."""
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Database not found at {db_path}")
        
    gdf = gpd.read_file(db_path, layer=layer_name)
    return gdf

def init_local_db():
    """Initializes the local GIS database tables."""
    engine = get_local_engine()
    # Table INS: localização_gis, ido_ins, tp_ins, ins_id, nomedes (from inbound)
    # Table EQP: ido_ons, eqp_id, tpeqp_id, etc.
    
    # We can use pandas to create tables initially or SQLAlchemy models.
    # For now, let's just ensure the database file can be created.
    pass

def fetch_inbound_installations():
    """Fetches all installations from inbound.dbo.ins."""
    conn, schemas = get_sql_server_connection('INBOUND')
    schema = schemas[1] # dbo
    query = f"SELECT nomedes, ido_ins, tpins_id, ins_id FROM {schema}ins"
    df = pd.read_sql(query, conn)
    conn.close()
    return df

def fetch_inbound_equipment():
    """Fetches equipment data for LT matching."""
    conn, schemas = get_sql_server_connection('INBOUND')
    s_dbo = schemas[1]
    # Example query based on user request logic
    query = f"""
    SELECT e.eqp_id, e.tpeqp_id, e.ido_ons, l.cod_numdocircuito
    FROM {s_dbo}eqp e
    INNER JOIN {s_dbo}ltr l ON e.eqp_id = l.eqp_id AND e.tpeqp_id = l.tpeqp_id
    """
    df = pd.read_sql(query, conn)
    conn.close()
    return df

def update_installation_coords(ins_id, new_x, new_y, db_path=None, layer_name='ponto_ins'):
    """
    Atualiza as coordenadas de uma instalação no GeoPackage.
    
    Args:
        ins_id: ID da instalação (ins_id).
        new_x: Nova coordenada X (ou Longitude).
        new_y: Nova coordenada Y (ou Latitude).
        db_path: Caminho para o GeoPackage.
        layer_name: Nome da camada.
    """
    if db_path is None:
        db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
        
    try:
        import sqlite3
        
        # Conectar ao SQLite direto para update rápido (GeoPandas não é bom para updates pontuais)
        # GeoPackage é um SQLite.
        conn = sqlite3.connect(db_path)
        
        # Verificar se a tabela existe
        # Nota: GeoPandas cria a tabela com o nome do layer.
        cursor = conn.cursor()
        cursor.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{layer_name}'")
        if not cursor.fetchone():
            print(f"Tabela {layer_name} não encontrada.")
            conn.close()
            return False
            
        conn.close() # Fechar para o GeoPandas usar
        
        # Vamos usar GeoPandas para garantir a integridade do geometry blob, 
        # já que updates manuais em blob de gpkg são complexos sem extensão espacial.
        
        gdf = gpd.read_file(db_path, layer=layer_name)
        
        # Encontrar índice
        mask = gdf['ins_id'].astype(str).str.strip() == str(ins_id).strip()
        if not mask.any():
            print(f"Instalação {ins_id} não encontrada.")
            return False
            
        # Atualizar
        from shapely.geometry import Point
        gdf.loc[mask, 'geometry'] = [Point(new_x, new_y)] * mask.sum()
        
        # Salvar (overwrite layer)
        # Isso é pesado (lê e reescreve tudo). Para muitos dados, precisaria de SQL direto.
        # Mas para < 20k linhas é aceitável.
        gdf.to_file(db_path, layer=layer_name, driver="GPKG")
        print(f"Instalação {ins_id} atualizada com sucesso.")
        return True

    except Exception as e:
        print(f"Erro ao atualizar coordenadas: {e}")
        return False

def comparar_bases():
    """
    Compara a base local (GeoPackage) com a base remota (SQL Server).
    Retorna um objeto BytesIO contendo o arquivo Excel com as diferenças.
    """
    from io import BytesIO
    import pandas as pd
    import numpy as np
    from funcoes import obter_dados_instalacoes, isolar_instalacoes
    
    # 1. Carregar Local
    try:
        print("Carregando base local...")
        df_local = load_from_local_gis('ponto_ins')
        # Garantir geometria em colunas
        if 'geometry' in df_local.columns:
            df_local['ins1_x'] = df_local.geometry.x
            df_local['ins1_y'] = df_local.geometry.y
    except Exception as e:
        raise Exception(f"Erro ao ler base local: {e}")

    # 2. Carregar Remoto
    print("Carregando base remota (SQL)...")
    try:
        df_raw = obter_dados_instalacoes(base='INBOUND', versao='LT')
        
        # Processamento idêntico ao sync
        df_raw['ins1_lat'] = pd.to_numeric(df_raw['ins1_lat'], errors='coerce')
        df_raw['ins1_lon'] = pd.to_numeric(df_raw['ins1_lon'], errors='coerce')
        df_clean = df_raw.dropna(subset=['ins1_lat', 'ins1_lon']).copy()
        
        # Mapear para X e Y
        df_clean['ins1_x'] = df_clean['ins1_lon']
        df_clean['ins1_y'] = df_clean['ins1_lat']
        
        # Vamos isolar para ter ins1_id único
        df_remoto = isolar_instalacoes(df_clean)
        
        is_metric = False
        if df_local.crs and df_local.crs.is_projected:
             is_metric = True
             pass

    except Exception as e:
        raise Exception(f"Erro ao ler base remota: {e}")

    # 3. Comparar
    print("Comparando...")
    df_local_renamed = df_local.rename(columns={'ins_id': 'ins1_id'})
    df_local_renamed['ins1_id'] = df_local_renamed['ins1_id'].astype(str).str.strip()
    df_remoto['ins1_id'] = df_remoto['ins1_id'].astype(str).str.strip()

    # Merge no ID da instalação
    df_merge = pd.merge(
        df_local_renamed[['ins1_id', 'ins1_x', 'ins1_y']],
        df_remoto[['ins1_id', 'ins1_x', 'ins1_y', 'Nomedescritivo_Ins1']],
        on='ins1_id',
        how='inner',
        suffixes=('_local', '_remoto')
    )
    
    # Definir tolerância
    tol = 1e-5 if not is_metric else 0.1
    
    diffs = []
    
    for idx, row in df_merge.iterrows():
        motivos = []
        
        # Checar geometria
        dist = np.sqrt((row['ins1_x_local'] - row['ins1_x_remoto'])**2 + (row['ins1_y_local'] - row['ins1_y_remoto'])**2)
        if dist > tol:
            motivos.append(f"Geometria (Dist: {dist:.6f})")
            
        if motivos:
            diffs.append({
                'ID Instalação': row['ins1_id'],
                'Nome (Local)': 'N/A (Campos removidos localmente)',
                'Nome (Remoto)': row['Nomedescritivo_Ins1'],
                'X (Local)': row['ins1_x_local'],
                'X (Remoto)': row['ins1_x_remoto'],
                'Y (Local)': row['ins1_y_local'],
                'Y (Remoto)': row['ins1_y_remoto'],
                'Mudanças': ", ".join(motivos)
            })
            
    df_diff = pd.DataFrame(diffs)
    
    if df_diff.empty:
        return None
        
    return df_diff

def process_geojson_installations(geojson_path):
    """
    Lê o GeoJSON de subestações, limpa IDs, calcula centroides e reprojeta para EPSG:4674.
    """
    if not os.path.exists(geojson_path):
        raise FileNotFoundError(f"Arquivo GeoJSON não encontrado: {geojson_path}")
        
    print(f"Lendo GeoJSON: {geojson_path}")
    gdf = gpd.read_file(geojson_path)
    
    # Limpar espaços dos IDs
    # if 'ins_id' in gdf.columns:
    #     gdf['ins_id'] = gdf['ins_id']  #.astype(str).str.strip()
    # if 'tpins_id' in gdf.columns:
    #     gdf['tpins_id'] = gdf['tpins_id']  #.astype(str).str.strip()
        
    # Calcular centroides (manter geometria original de polígono para salvar depois)
    # Mas precisamos do centroide para a camada de pontos
    gdf['centroid'] = gdf.geometry.centroid
    
    # Reprojetar para EPSG:4674 (Web Mercator)
    # gdf = gdf.to_crs("EPSG:4674")
    gdf = gdf.to_crs("EPSG:4674")
    return gdf

import re

def formatar_nome_instalacao(nome):
    """
    Formata o nome da instalação com a primeira letra maiúscula para cada palavra,
    mantendo preposições em minúsculo e algarismos romanos em maiúsculo.
    """
    if not isinstance(nome, str):
        return nome
        
    # Remove os prefixos 'Sub ', 'Se ', 'Usi ' (case-insensitive)
    nome = re.sub(r'(?i)\b(Sub|Se|Usi|Ute|Uhe)\s+', '', nome).strip()
    
    preposicoes = {'de', 'da', 'do', 'das', 'dos', 'e'}
    palavras = nome.split()
    resultado = []
    
    def is_romano(p):
        v = p.upper()
        # Regex para numerais romanos válidos
        return bool(re.match(r'^M{0,4}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$', v)) and len(v) > 0

    for i, p in enumerate(palavras):
        p_lower = p.lower()
        if is_romano(p):
            resultado.append(p.upper())
        elif p_lower in preposicoes and i > 0: # Não capitaliza se for preposição no meio
            resultado.append(p_lower)
        else:
            resultado.append(p.capitalize())
            
    return " ".join(resultado)

def update_gis_with_geometries(gdf_polygons):
    """
    Salva os polígonos em INS_POLYGONS e atualiza os centroides na camada INS_POINTS baseando-se no ins_id.
    """
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    
    # 1. Salvar polígonos em uma nova camada
    print(f"Salvando polígonos na camada 'poligono_ins' em '{db_path}'...")
    gdf_to_save = gdf_polygons.set_geometry('geometry').copy()
    
    # Pad e filtrar colunas para INS_POLYGONS
    if 'ins_id' in gdf_to_save.columns:
        gdf_to_save['ins_id'] = gdf_to_save['ins_id'].astype(str).str.strip().str.ljust(6, ' ')
    
    # Remover registros com ins_id nulo, vazio ou inválido
    if 'ins_id' in gdf_to_save.columns:
        gdf_to_save = gdf_to_save.dropna(subset=['ins_id'])
        gdf_to_save = gdf_to_save[gdf_to_save['ins_id'].astype(str).str.strip() != '']
        gdf_to_save = gdf_to_save[gdf_to_save['ins_id'].astype(str).str.lower() != 'none']
        gdf_to_save = gdf_to_save[gdf_to_save['ins_id'].astype(str).str.lower() != 'nan']

    # Adicionar nomedes a partir do SQL Server
    try:
        df_inbound = fetch_inbound_installations()
        if 'ins_id' in df_inbound.columns and 'nomedes' in df_inbound.columns:
            df_inbound['ins_id'] = df_inbound['ins_id'].astype(str).str.strip().str.ljust(6, ' ')
            df_inbound = df_inbound.dropna(subset=['ins_id']).drop_duplicates(subset=['ins_id'])
            gdf_to_save = gdf_to_save.merge(df_inbound[['ins_id', 'nomedes']], on='ins_id', how='left')
    except Exception as e:
        print(f"Aviso ao buscar nomedes no SQL Server: {e}")
        if 'nomedes' not in gdf_to_save.columns:
            gdf_to_save['nomedes'] = None
    
    cols_to_keep = ['geometry', 'ins_id', 'id_bdit', 'nomedes']
    gdf_to_save = gdf_to_save[[col for col in cols_to_keep if col in gdf_to_save.columns]]
        
    gdf_to_save.to_file(db_path, layer='poligono_ins', driver="GPKG")
    
    # 2. Atualizar camada INS_POINTS existente
    print("Atualizando camada 'ponto_ins' com novos centroides...")
    try:
        gdf_ins = load_from_local_gis('ponto_ins')
    except Exception as e:
        print(f"Aviso: Camada 'ponto_ins' não encontrada para atualização: {e}")
        return 0

    # Garantir que INS está no mesmo CRS (EPSG:4674)
    if gdf_ins.crs != "EPSG:4674":
        gdf_ins = gdf_ins.to_crs("EPSG:4674")
        
    # Criar um mapeamento de ins_id -> centroid
    # Padronizar as chaves com strip e ljust(6, ' ')
    gdf_polygons['ins_id_clean'] = gdf_polygons['ins_id'].astype(str).str.strip().str.ljust(6, ' ')
    gdf_polygons['centroid_4674'] = gdf_polygons.geometry.centroid
    mapping = gdf_polygons.set_index('ins_id_clean')['centroid_4674'].to_dict()
    
    count = 0
    
    for idx, row in gdf_ins.iterrows():
        # A coluna em INS_POINTS é ins_id (lowercase) e já está padronizada para char(6)
        iid = str(row['ins_id']).strip().ljust(6, ' ')
        if iid in mapping:
            gdf_ins.at[idx, 'geometry'] = mapping[iid]
            count += 1
            
    if count > 0:
        # Salvar de volta
        gdf_ins.to_file(db_path, layer='ponto_ins', driver="GPKG")
        print(f"Atualizadas {count} geometrias na camada 'ponto_ins'.")
    else:
        print("Nenhuma correspondência de ins_id encontrada para atualizar geometrias.")
        
    return count
