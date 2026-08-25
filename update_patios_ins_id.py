import geopandas as gpd
import os

db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
print(f"Atualizando a camada patios em: {db_path}")

try:
    # Lemos a camada preservando todas as feições e geometrias
    gdf = gpd.read_file(db_path, layer='gp_est')
    
    # Corrige o ins_id para garantir que tenha 6 caracteres (preenchido com espaços à direita)
    count = 0
    def fix_id(val):
        global count
        if val is None:
            return val
        s = str(val).strip()
        if len(s) < 6:
            count += 1
            return s.ljust(6, ' ')
        return val

    gdf['ins_id'] = gdf['ins_id'].apply(fix_id)
    
    # Salva de volta no GeoPackage, preservando os dados
    gdf.to_file(db_path, layer='gp_est', driver="GPKG")
    print(f"Sucesso! {count} IDs foram ajustados com os espaços em branco na tabela patios.")
    
except Exception as e:
    print(f"Erro: {e}")
