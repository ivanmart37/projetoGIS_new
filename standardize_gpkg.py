import os
import sqlite3
import pandas as pd
import geopandas as gpd

GPKG_PATH = "gis_database.gpkg"
TEMP_GPKG_PATH = "gis_database_temp.gpkg"

def pad_ins_id(val):
    if pd.isna(val):
        return None
    s = str(val).strip()
    if s == "":
        return None
    return s.ljust(6, ' ')

def pad_eqp_id(val):
    if pd.isna(val):
        return None
    s = str(val).strip()
    if s == "":
        return None
    return s.ljust(20, ' ')

# Define mapping from old/current layer names to new layer names
layer_mappings = {
    'patios': 'gp_est',
    'Pátios': 'gp_est',
    'INS_POINTS': 'ponto_ins',
    'INS_POLYGONS': 'poligono_ins',
    'LTR': 'ltr',
    'LDC': 'ldc',
    'TR2': 'gp_tr2',
    'TR3': 'gp_tr3',
    'UGE': 'gp_uge',
    'CONECTOR_TRAFO': 'gp_conectores',
    'REA': 'rea',
    'SBA': 'sba'
}

def standardize():
    print("=== INÍCIO DA PADRONIZAÇÃO DO GEOPACKAGE ===")
    
    if not os.path.exists(GPKG_PATH):
        print(f"Erro: GeoPackage {GPKG_PATH} não encontrado.")
        return

    # 0. Verificar se o arquivo está bloqueado por outro processo (QGIS/Streamlit)
    try:
        with open(GPKG_PATH, 'r+'):
            pass
    except IOError:
        print("\n[ERRO] O arquivo 'gis_database.gpkg' está bloqueado por outro processo.")
        print("Por favor, feche o QGIS e pare a execução do app Streamlit antes de continuar.")
        return

    # Se o temp_gpkg_path existe de uma tentativa anterior, removemos
    if os.path.exists(TEMP_GPKG_PATH):
        os.remove(TEMP_GPKG_PATH)

    # 1. Obter todas as camadas espaciais registradas no GeoPackage
    layers = gpd.list_layers(GPKG_PATH)
    spatial_layers = layers['name'].tolist()
    print("Camadas espaciais encontradas:", spatial_layers)

    # 2. Processar camadas espaciais
    for layer in spatial_layers:
        if layer == 'gis_database':
            print("PULANDO E REMOVENDO camada legada: gis_database")
            continue
        if layer == 'layer_styles':
            print("PULANDO layer_styles no loop de camadas espaciais (será processado depois)")
            continue
            
        target_layer = layer_mappings.get(layer, layer.lower())
        print(f"\n--- Processando camada: {layer} -> {target_layer} ---")
        gdf = gpd.read_file(GPKG_PATH, layer=layer)
        print(f"  Colunas originais: {gdf.columns.tolist()}")
        print(f"  Total de registros: {len(gdf)}")

        # A. Converter nomes de colunas para minúsculas
        gdf.columns = [col.lower() if col != 'geometry' else col for col in gdf.columns]

        # B. Renomear tensao -> vn
        if 'tensao' in gdf.columns:
            print("  Renomeando coluna 'tensao' para 'vn'")
            gdf.rename(columns={'tensao': 'vn'}, inplace=True)

        # C. Filtrar campos essenciais
        if target_layer == 'ponto_ins':
            print("  Filtrando colunas essenciais para ponto_ins (ins_id, vn)")
            essential = ['geometry', 'ins_id', 'vn']
            gdf = gdf[[col for col in essential if col in gdf.columns]]
        elif target_layer == 'poligono_ins':
            print("  Filtrando colunas essenciais para poligono_ins (ins_id, id_bdit, nomedes)")
            essential = ['geometry', 'ins_id', 'id_bdit', 'nomedes']
            # Garantir que a coluna 'nomedes' exista no DataFrame antes de filtrar
            if 'nomedes' not in gdf.columns:
                gdf['nomedes'] = None
            gdf = gdf[[col for col in essential if col in gdf.columns]]
            
            # Remover registros com ins_id nulo/vazio
            if 'ins_id' in gdf.columns:
                gdf['ins_id'] = gdf['ins_id'].apply(pad_ins_id)
                gdf = gdf.dropna(subset=['ins_id'])

            # Atualizar/preencher nomedes a partir do inbound se conexão estiver disponível
            try:
                from funcoes import abrir_cnxn
                print("  Atualizando coluna 'nomedes' a partir do SQL Server...")
                cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
                df_inbound = pd.read_sql("SELECT ins_id, nomedes FROM inbound.dbo.ins WHERE ins_id IS NOT NULL", cnxn)
                cnxn.close()
                
                df_inbound['ins_id'] = df_inbound['ins_id'].apply(pad_ins_id)
                df_inbound = df_inbound.dropna(subset=['ins_id']).drop_duplicates(subset=['ins_id'])
                
                # Remover coluna antiga de nomedes antes do merge para evitar colunas duplicadas
                if 'nomedes' in gdf.columns:
                    gdf = gdf.drop(columns=['nomedes'])
                gdf = gdf.merge(df_inbound, on='ins_id', how='left')
            except Exception as e:
                print(f"  Aviso ao atualizar 'nomedes' a partir do SQL Server: {e}. Mantendo valores locais.")
                if 'nomedes' not in gdf.columns:
                    gdf['nomedes'] = None
        elif target_layer in ['ltr', 'ldc']:
            print(f"  Filtrando colunas essenciais para {target_layer} (eqp_id, vn, ins_de_id, ins_para_id)")
            essential = ['geometry', 'eqp_id', 'vn', 'ins_de_id', 'ins_para_id']
            gdf = gdf[[col for col in essential if col in gdf.columns]]
        elif target_layer == 'gp_uge':
            if 'usi_id' in gdf.columns:
                print("  Removendo coluna 'usi_id' de gp_uge conforme solicitação")
                gdf = gdf.drop(columns=['usi_id'])

        # D. Aplicar preenchimento (padding) de ins_id (char 6) e eqp_id (char 20)
        for col in ['ins_id', 'ins_de_id', 'ins_para_id']:
            if col in gdf.columns:
                print(f"  Aplicando preenchimento char(6) na coluna '{col}'")
                gdf[col] = gdf[col].apply(pad_ins_id)
        
        if 'eqp_id' in gdf.columns:
            print("  Aplicando preenchimento char(20) na coluna 'eqp_id'")
            gdf['eqp_id'] = gdf['eqp_id'].apply(pad_eqp_id)

        # E. Escrever no GeoPackage temporário
        print(f"  Escrevendo camada '{target_layer}' no GeoPackage temporário...")
        gdf.to_file(TEMP_GPKG_PATH, layer=target_layer, driver="GPKG")
        print(f"  Camada '{target_layer}' gravada com sucesso.")

    # 3. Processar tabela não-espacial (layer_styles)
    conn = sqlite3.connect(GPKG_PATH)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='layer_styles'")
    has_layer_styles = cur.fetchone() is not None
    conn.close()

    if has_layer_styles:
        print("\n--- Processando tabela não-espacial: layer_styles ---")
        conn = sqlite3.connect(GPKG_PATH)
        df_styles = pd.read_sql_query("SELECT * FROM layer_styles", conn)
        conn.close()

        # Converter colunas para minúsculas
        df_styles.columns = [col.lower() if col != 'geometry' else col for col in df_styles.columns]
        
        # Salvar na base temporária
        conn_temp = sqlite3.connect(TEMP_GPKG_PATH)
        df_styles.to_sql("layer_styles", conn_temp, if_exists="replace", index=False)
        conn_temp.close()
        print("  Tabela 'layer_styles' gravada com sucesso.")

    # 4. Substituição do banco antigo pelo padronizado
    print("\nSubstituindo base original pelo banco padronizado...")
    try:
        if os.path.exists(GPKG_PATH):
            os.remove(GPKG_PATH)
        os.rename(TEMP_GPKG_PATH, GPKG_PATH)
        print("=== PROCESSO DE PADRONIZAÇÃO CONCLUÍDO COM SUCESSO! ===")
    except Exception as e:
        print(f"Erro ao substituir arquivo do GeoPackage: {e}")

if __name__ == "__main__":
    standardize()
