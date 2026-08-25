import geopandas as gpd
import os
from db_utils import load_from_local_gis

def verify_data():
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    print(f"Verificando banco de dados em: {db_path}")
    
    if not os.path.exists(db_path):
        print("[ERRO] Arquivo do banco de dados não encontrado.")
        return

    try:
        # Tenta carregar a camada 'ponto_ins'
        gdf = load_from_local_gis('ponto_ins')
        print(f"[OK] Camada 'ponto_ins' carregada com sucesso.")
        print(f"   Total de registros: {len(gdf)}")
        print(f"   CRS: {gdf.crs}")
        
        # Verifica se as coordenadas parecem estar em UTM (valores grandes)
        if not gdf.empty:
            sample = gdf.iloc[0].geometry
            print(f"   Exemplo de geometria: {sample}")
            if abs(sample.x) < 180 and abs(sample.y) < 90:
                 print("[AVISO] As coordenadas parecem estar em graus decimais, não em metros (UTM/Mercator).")
            else:
                 print("[OK] As coordenadas parecem estar projetadas (metros).")
                 
    except Exception as e:
        print(f"[ERRO] Erro ao ler a camada 'ponto_ins': {e}")
        # Tenta listar camadas
        try:
            import fiona
            layers = fiona.listlayers(db_path)
            print(f"   Camadas disponíveis no arquivo: {layers}")
        except Exception as ex:
             print(f"   Erro ao listar camadas: {ex}")

if __name__ == "__main__":
    verify_data()

