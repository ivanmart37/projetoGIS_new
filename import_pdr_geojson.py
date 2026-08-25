import os
import sys
import sqlite3
import geopandas as gpd
from shapely.geometry import MultiLineString, LineString

# Adicionar pasta scratch ao path para importar utilitários
sys.path.append(os.path.abspath("scratch"))
from rebuild_all_rtrees import rebuild_rtree

def force_multilinestring(geom):
    """Converte LineString para MultiLineString de forma segura."""
    if isinstance(geom, LineString):
        return MultiLineString([geom])
    return geom

def import_pdr_layers():
    db_path = "gis_database.gpkg"
    folder_geojson = os.path.join("GISjeosonSGBDIT")
    
    files = [
        ("Linha de Transmissão.geojson", "linha_de_transmissao", "MultiLineString"),
        ("Subestação.geojson", "subestacao", "Polygon"),
        ("Trecho Subterrâneo.geojson", "trecho_subterraneo", "LineString")
    ]
    
    print("=== Iniciando Importação de Camadas PDR ===")
    
    if not os.path.exists(db_path):
        print(f"[ERRO] Arquivo GeoPackage local {db_path} não encontrado!")
        return False
        
    for filename, layer_name, target_geom_type in files:
        path = os.path.join(folder_geojson, filename)
        print(f"\nProcessando arquivo: {path} -> Camada: {layer_name}")
        
        if not os.path.exists(path):
            print(f"  [ERRO] Arquivo GeoJSON não encontrado: {path}")
            return False
            
        try:
            # 1. Carregar GeoJSON
            print("  Carregando dados com GeoPandas...")
            gdf = gpd.read_file(path)
            print(f"  Registros encontrados: {len(gdf)}")
            
            # 2. Projetar para EPSG:4674
            if gdf.crs != "EPSG:4674":
                print(f"  Reprojetando CRS de {gdf.crs} para EPSG:4674...")
                gdf = gdf.to_crs("EPSG:4674")
                
            # 3. Ajustar geometria para 'geom'
            if "geometry" in gdf.columns:
                gdf = gdf.rename(columns={"geometry": "geom"}).set_geometry("geom")
                
            # 4. Ajustar tipo geométrico específico
            if target_geom_type == "MultiLineString":
                print("  Forçando conversão de LineString para MultiLineString...")
                gdf["geom"] = gdf["geom"].apply(force_multilinestring)
                
            # 5. Remover a coluna 'fid' da tabela se existir para que o GPKG controle as chaves primárias
            if "fid" in gdf.columns:
                print("  Removendo coluna 'fid' pré-existente...")
                gdf = gdf.drop(columns=["fid"])
                
            # 6. Salvar no GeoPackage
            print(f"  Salvando camada '{layer_name}' no GeoPackage...")
            gdf.to_file(db_path, layer=layer_name, driver="GPKG")
            print(f"  [OK] Camada '{layer_name}' salva localmente.")
            
            # 7. Garantir que a tabela RTree virtual exista no SQLite
            print("  Garantindo que a tabela RTree exista no banco...")
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            cur.execute(f'CREATE VIRTUAL TABLE IF NOT EXISTS "rtree_{layer_name}_geom" USING rtree(id, minx, maxx, miny, maxy);')
            conn.commit()
            conn.close()
            
            # 8. Reconstruir RTree e Triggers espaciais
            print("  Reconstruindo RTree e triggers espaciais...")
            rebuild_rtree(db_path, layer_name, "geom")
            print(f"  [OK] Índices espaciais criados para '{layer_name}'!")
            
        except Exception as e:
            print(f"  [ERRO] Falha ao processar camada '{layer_name}': {e}")
            return False
            
    print("\n=== Camadas PDR importadas com sucesso para a base local! ===")
    return True

if __name__ == "__main__":
    import_pdr_layers()
