import os
import sqlite3
import pandas as pd
import geopandas as gpd
from funcoes import abrir_cnxn

# Configurações de caminhos
GPKG_PATH = "gis_database.gpkg"
LTR_GEOJSON = os.path.join("SINMaps", "LTR.geojson")
LDC_GEOJSON = os.path.join("SINMaps", "LDC.geojson")

def step_1_rename_instalacoes():
    print("Passo 1: Renomeando camada 'instalacoes' para 'INS_POINTS'...")
    if not os.path.exists(GPKG_PATH):
        print(f"Erro: Arquivo GeoPackage não encontrado em {GPKG_PATH}")
        return
        
    conn = sqlite3.connect(GPKG_PATH)
    cur = conn.cursor()
    
    # Check layer exists cases
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND lower(name)='instalacoes'")
    row = cur.fetchone()
    
    if row:
        table_name = row[0]
        try:
            # Drop INS_POINTS if it already exists to avoid errors
            cur.execute("DROP TABLE IF EXISTS INS_POINTS")
            
            # Execute the table rename
            cur.execute(f"ALTER TABLE {table_name} RENAME TO INS_POINTS")
            
            # Update GPKG specification metadata tables
            cur.execute(f"UPDATE gpkg_contents SET table_name='INS_POINTS', identifier='INS_POINTS' WHERE table_name='{table_name}'")
            cur.execute(f"UPDATE gpkg_geometry_columns SET table_name='INS_POINTS' WHERE table_name='{table_name}'")
            conn.commit()
            print(f"Sucesso: Camada '{table_name}' renomeada para 'INS_POINTS' no GeoPackage.")
        except Exception as e:
            print(f"Erro ao renomear camada: {str(e)}")
            conn.rollback()
    else:
        # Check if INS_POINTS already exists
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='INS_POINTS'")
        if cur.fetchone():
            print("A tabela 'INS_POINTS' já existe. Renomeio ignorado.")
        else:
            print("Tabela 'instalacoes' não encontrada no banco de dados.")
            
    conn.close()

def chunker(seq, size):
    """Gera pedacos de tamanhos limitados para a query IN(...)"""
    return (seq[pos:pos + size] for pos in range(0, len(seq), size))

def import_and_update_layer(geojson_path, layer_name):
    print(f"\n--- Processando camada {layer_name} ---")
    
    # 1. Carregar GeoJSON
    if not os.path.exists(geojson_path):
        print(f"Erro: Arquivo GeoJSON não encontrado em: {geojson_path}")
        return

    print(f"Lendo entidades de {geojson_path}...")
    gdf = gpd.read_file(geojson_path)
    
    # Ensure column casing is lowercase for the key attributes
    gdf.rename(columns={'EQP_ID': 'eqp_id', 'TPEQP_ID': 'tpeqp_id'}, inplace=True)
    
    print(f"Total de feições carregadas: {len(gdf)}")
    
    if 'eqp_id' not in gdf.columns or 'tpeqp_id' not in gdf.columns:
        print(f"Erro: Colunas 'eqp_id' e/ou 'tpeqp_id' não estão presentes no GeoJSON da camada {layer_name}.")
        print(f"Colunas disponíveis: {gdf.columns.tolist()}")
        return

    # 2. Buscar 'ido_ons' no ATHENA e cruzar
    print("Conectando ao banco de dados ATHENA...")
    try:
        cnxn, s1, s2, s3, s4 = abrir_cnxn('ATHENA')
        
        # Filtra registros com eqp_id válido
        valid_eqps = gdf.dropna(subset=['eqp_id']).copy()
        
        # Converte ID para string, limpa casas decimais qd vem do json (.0)
        valid_eqps['eqp_id_str'] = valid_eqps['eqp_id'].astype(str).str.replace(r'\.0$', '', regex=True)
        eqp_ids_list = valid_eqps['eqp_id_str'].unique().tolist()
        
        if not eqp_ids_list:
            print("Nenhum eqp_id válido encontrado para realizar a consulta.")
            cnxn.close()
        else:
            # Busca fatiada para não estourar o limite de 2100 parametros do SQL Server
            print(f"Buscando 'ido_ons' para {len(eqp_ids_list)} IDs únicos de equipamento...")
            df_eqp_list = []
            
            for chunk in chunker(eqp_ids_list, 1000):
                # formata para string safe 'id1','id2'
                in_clause = ",".join([f"'{str(x)}'" for x in chunk])
                
                query = f"""
                SELECT eqp_id, tpeqp_id, ido_ons 
                FROM {s1}eqp 
                WHERE CAST(eqp_id AS VARCHAR) IN ({in_clause})
                """
                chunk_df = pd.read_sql(query, cnxn)
                df_eqp_list.append(chunk_df)

            cnxn.close()
            
            # Concatenar todos os resultados parciais
            if df_eqp_list:
                df_eqp_full = pd.concat(df_eqp_list, ignore_index=True)
                
                # Prepara para o Merge
                df_eqp_full['eqp_id_str'] = df_eqp_full['eqp_id'].astype(str).str.replace(r'\.0$', '', regex=True)
                df_eqp_full['tpeqp_id_str'] = df_eqp_full['tpeqp_id'].astype(str).str.replace(r'\.0$', '', regex=True)
                
                gdf['eqp_id_str'] = gdf['eqp_id'].astype(str).str.replace(r'\.0$', '', regex=True)
                gdf['tpeqp_id_str'] = gdf['tpeqp_id'].astype(str).str.replace(r'\.0$', '', regex=True)
                
                print(f"Encontrados {len(df_eqp_full)} correspondentes no banco. Realizando cruzamento...")
                
                # Faz o merge para incluir a coluna ido_ons correspondente ao eqp_id e tpeqp_id
                gdf = gdf.merge(
                    df_eqp_full[['eqp_id_str', 'tpeqp_id_str', 'ido_ons']], 
                    on=['eqp_id_str', 'tpeqp_id_str'], 
                    how='left'
                )
                
                matched = gdf['ido_ons'].notnull().sum()
                print(f"Sucesso: {matched} equipamentos da camada {layer_name} receberam o atributo 'ido_ons'.")
                
                # Cleanup a coluna temp para n poluir o gpkg
                gdf = gdf.drop(columns=['eqp_id_str', 'tpeqp_id_str'], errors='ignore')
            else:
                print("Aviso: Nenhum correspondente retornado do banco de dados (A tabela eqp retornou vazio para os IDs enviados).")
                gdf['ido_ons'] = None
                
    except Exception as e:
        print(f"Erro durante a comunicação ou extração do banco INBOUND: {e}")
        print("Atributo 'ido_ons' ficará vazio.")
        gdf['ido_ons'] = None

    # 3. Salvar como camada no GPKG
    print(f"Salvando a camada '{layer_name}' no banco espacial ({GPKG_PATH})...")
    try:
        gdf.to_file(GPKG_PATH, layer=layer_name, driver="GPKG")
        print(f"Camada '{layer_name}' importada e gravada com sucesso!")
    except Exception as e:
        print(f"Erro ao salvar camada {layer_name} no GeoPackage: {str(e)}")


def main():
    print("=== INÍCIO DA ATUALIZAÇÃO DO GEOPACKAGE ===")
    step_1_rename_instalacoes()
    
    import_and_update_layer(LTR_GEOJSON, 'LTR')
    import_and_update_layer(LDC_GEOJSON, 'LDC')
    
    print("\n=== PROCESSO CONCLUÍDO ===")

if __name__ == "__main__":
    main()
