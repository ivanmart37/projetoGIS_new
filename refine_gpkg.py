import os
import sqlite3
import pandas as pd
import geopandas as gpd
from funcoes import abrir_cnxn

GPKG_PATH = "gis_database.gpkg"

def refine_ins_points():
    print("--- Refinando camada INS_POINTS ---")
    try:
        gdf = gpd.read_file(GPKG_PATH, layer="INS_POINTS")
        
        # 1. Renomear colunas para UPPER CASE e substituir 'INS1' por 'INS'
        new_columns = {}
        for col in gdf.columns:
            if col == 'geometry':
                continue
            
            # Converte para Upper Case
            new_name = col.upper()
            # Substitui INS1 por INS (considerando o caso de já estar em upper)
            new_name = new_name.replace('INS1', 'INS')
            new_columns[col] = new_name
            
        gdf.rename(columns=new_columns, inplace=True)
        
        # 1.1 Limpar espaços em branco dos valores nas colunas de ID
        if 'INS_ID' in gdf.columns:
            gdf['INS_ID'] = gdf['INS_ID'].astype(str).str.strip().str.ljust(6, ' ')
        if 'INS_IDO_INS' in gdf.columns:
            gdf['INS_IDO_INS'] = gdf['INS_IDO_INS'].astype(str).str.strip()
        
        print(f"Colunas renomeadas: {list(new_columns.values())}")
        
        # Salva de volta no GPKG (sobrescrevendo a camada)
        gdf.to_file(GPKG_PATH, layer="INS_POINTS", driver="GPKG")
        print("Camada INS_POINTS atualizada com sucesso.")
        return gdf
    except Exception as e:
        print(f"Erro ao refinar INS_POINTS: {e}")
        return None

def get_ins_lookup():
    print("Buscando mapa de IDs de Instalações (INS_ID <-> IDO_INS) no Athena...")
    try:
        cnxn, s1, s2, s3, s4 = abrir_cnxn('ATHENA')
        # Buscamos a tabela de instalações
        query = f"SELECT ins_id, ido_ins FROM {s1}ins WHERE ido_ins IS NOT NULL"
        df = pd.read_sql(query, cnxn)
        cnxn.close()
        
        # Cria dicionário de busca: IDO_INS -> INS_ID (Limpando espaços extras)
        df['ido_ins_clean'] = df['ido_ins'].astype(str).str.strip()
        df['ins_id_clean'] = df['ins_id'].astype(str).str.strip()
        lookup = df.set_index('ido_ins_clean')['ins_id_clean'].to_dict()
        print(f"Lookup carregado com {len(lookup)} instalações (limpas).")
        return lookup
    except Exception as e:
        print(f"Erro ao buscar lookup no Athena: {e}")
        return {}

def process_line_layer(layer_name, lookup):
    print(f"\n--- Refinando camada {layer_name} ---")
    try:
        if not os.path.exists(GPKG_PATH):
             print("GeoPackage não encontrado.")
             return

        gdf = gpd.read_file(GPKG_PATH, layer=layer_name)
        
        # 1. Renomear ido_ons para IDO_ONS e converter todas para UPPER
        gdf.rename(columns={'ido_ons': 'IDO_ONS'}, inplace=True)
        new_columns = {col: col.upper() for col in gdf.columns if col != 'geometry'}
        gdf.rename(columns=new_columns, inplace=True)
        
        # 2. Extrair INS_DE_ID e INS_PARA_ID
        def extract_ids(row):
            ido = str(row.get('IDO_ONS', ''))
            if not ido or '_' not in ido:
                return pd.Series([None, None], index=['INS_DE_ID', 'INS_PARA_ID'])
            
            parts = ido.split('_')
            
            # Lógica DE: Parte [0]
            ido_de = parts[0].strip()
            
            # Lógica PARA: Parte [2] (Chars 1 e 2 são tipo, resto é IDO_PARA)
            ido_para = None
            if len(parts) >= 3:
                part2 = parts[2].strip()
                if len(part2) > 2:
                    ido_para = part2[2:]
            
            # Mapeamento via Lookup
            ins_de_id = lookup.get(ido_de)
            ins_para_id = lookup.get(ido_para)
            
            return pd.Series([ins_de_id, ins_para_id], index=['INS_DE_ID', 'INS_PARA_ID'])

        print(f"Processando extração De/Para para {len(gdf)} registros...")
        gdf[['INS_DE_ID', 'INS_PARA_ID']] = gdf.apply(extract_ids, axis=1)
        
        found_de = gdf['INS_DE_ID'].notnull().sum()
        found_para = gdf['INS_PARA_ID'].notnull().sum()
        print(f"Sucesso: Encontrados {found_de} IDs de origem e {found_para} IDs de destino.")

        # 3. Salvar de volta
        gdf.to_file(GPKG_PATH, layer=layer_name, driver="GPKG")
        print(f"Camada {layer_name} atualizada com sucesso.")
        
    except Exception as e:
        print(f"Erro ao processar camada {layer_name}: {e}")

def main():
    print("=== INÍCIO DO REFINAMENTO DO GEOPACKAGE ===")
    
    # 1. Limpeza de INS_POINTS
    refine_ins_points()
    
    # 2. Carrega Lookup do Banco
    lookup = get_ins_lookup()
    
    # 3. Processa LTR e LDC
    if lookup:
        process_line_layer("LTR", lookup)
        process_line_layer("LDC", lookup)
    else:
        print("Não foi possível prosseguir com LTR/LDC sem o mapa de IDs do Athena.")
        
    print("\n=== PROCESSO CONCLUÍDO ===")

if __name__ == "__main__":
    main()
