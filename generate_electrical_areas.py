import os
import sys
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, LineString, MultiLineString
from shapely.ops import unary_union

# Adicionar o diretório raiz ao path para importar funções locais
sys.path.append(os.path.abspath(os.path.dirname(__file__)))
from db_utils import fetch_inbound_installations

def get_first_vertex(geom):
    if geom is None or geom.is_empty:
        return None
    if isinstance(geom, LineString):
        return Point(geom.coords[0])
    elif isinstance(geom, MultiLineString):
        for g in geom.geoms:
            if not g.is_empty:
                return Point(g.coords[0])
    return None

def get_last_vertex(geom):
    if geom is None or geom.is_empty:
        return None
    if isinstance(geom, LineString):
        return Point(geom.coords[-1])
    elif isinstance(geom, MultiLineString):
        for g in reversed(geom.geoms):
            if not g.is_empty:
                return Point(g.coords[-1])
    return None

def main():
    db_path = "gis_database.gpkg"
    if not os.path.exists(db_path):
        print(f"Erro: Banco de dados {db_path} não encontrado.")
        return

    print("--- GERADOR DE ÁREAS DE INSTALAÇÃO (poligono_ins) ---")
    print("Buffer Configurado: 40 metros para detalhes (gp_est, trafos, uges, conectores)")
    print("Buffer Configurado: 40 metros apenas nos vértices 0 e -1 de LTR e LDC")
    
    # 1. Carregar as camadas do GeoPackage
    print("\nCarregando camadas...")
    layers = gpd.list_layers(db_path).name.tolist()
    
    detail_gdfs = []
    
    # Detalhes: gp_est, gp_tr2, gp_tr3, gp_uge, gp_conectores
    for layer in ['gp_est', 'gp_tr2', 'gp_tr3', 'gp_uge', 'gp_conectores']:
        if layer in layers:
            print(f"  Carregando {layer}...")
            gdf = gpd.read_file(db_path, layer=layer)
            if not gdf.empty:
                # Padronizar ins_id
                if 'ins_id' in gdf.columns:
                    gdf['ins_id'] = gdf['ins_id'].astype(str).str.strip().str.ljust(6, ' ')
                    detail_gdfs.append(gdf[['ins_id', 'geometry']])
    
    # Linhas: ltr, ldc
    line_gdfs = []
    for layer in ['ltr', 'ldc']:
        if layer in layers:
            print(f"  Carregando {layer}...")
            gdf = gpd.read_file(db_path, layer=layer)
            if not gdf.empty:
                # Padronizar ins_de_id e ins_para_id
                if 'ins_de_id' in gdf.columns:
                    gdf['ins_de_id'] = gdf['ins_de_id'].astype(str).str.strip().str.ljust(6, ' ')
                if 'ins_para_id' in gdf.columns:
                    gdf['ins_para_id'] = gdf['ins_para_id'].astype(str).str.strip().str.ljust(6, ' ')
                line_gdfs.append(gdf)

    # Identificar todas as instalações únicas
    all_ins_ids = set()
    for gdf in detail_gdfs:
        all_ins_ids.update(gdf['ins_id'].dropna().tolist())
    for gdf in line_gdfs:
        if 'ins_de_id' in gdf.columns:
            all_ins_ids.update(gdf['ins_de_id'].dropna().tolist())
        if 'ins_para_id' in gdf.columns:
            all_ins_ids.update(gdf['ins_para_id'].dropna().tolist())
            
    all_ins_ids = sorted([x for x in all_ins_ids if x.strip() != ""])
    print(f"\nTotal de instalações únicas encontradas: {len(all_ins_ids)}")

    # 2. Processar geometrias agrupadas por ins_id
    polygons_list = []
    
    for ins_id in all_ins_ids:
        geoms_3857 = []
        
        # A. Processar elementos de detalhe pertencentes à instalação
        for gdf in detail_gdfs:
            subset = gdf[gdf['ins_id'] == ins_id]
            if not subset.empty:
                # Converter para CRS métrico para buffer de 40m
                subset_3857 = subset.to_crs("EPSG:3857")
                buffered = subset_3857.geometry.buffer(40.0)
                geoms_3857.extend(buffered.tolist())
                
        # B. Processar vértices de LTR/LDC conectando a esta instalação
        for gdf in line_gdfs:
            # Caso ins_de_id matches (origem da linha -> vértice 0)
            if 'ins_de_id' in gdf.columns:
                de_subset = gdf[gdf['ins_de_id'] == ins_id]
                for _, row in de_subset.iterrows():
                    v0 = get_first_vertex(row.geometry)
                    if v0:
                        # Criar GeoSeries para projetar e aplicar o buffer
                        gs_v0 = gpd.GeoSeries([v0], crs=gdf.crs).to_crs("EPSG:3857")
                        geoms_3857.append(gs_v0.iloc[0].buffer(40.0))
            
            # Caso ins_para_id matches (destino da linha -> vértice -1)
            if 'ins_para_id' in gdf.columns:
                para_subset = gdf[gdf['ins_para_id'] == ins_id]
                for _, row in para_subset.iterrows():
                    v_last = get_last_vertex(row.geometry)
                    if v_last:
                        # Criar GeoSeries para projetar e aplicar o buffer
                        gs_v_last = gpd.GeoSeries([v_last], crs=gdf.crs).to_crs("EPSG:3857")
                        geoms_3857.append(gs_v_last.iloc[0].buffer(40.0))
                        
        if geoms_3857:
            # Fazer a união de todas as geometrias dessa instalação
            union_geom_3857 = unary_union(geoms_3857)
            if not union_geom_3857.is_empty:
                # Reprojetar de volta para EPSG:4674
                gs_union = gpd.GeoSeries([union_geom_3857], crs="EPSG:3857").to_crs("EPSG:4674")
                final_geom = gs_union.iloc[0]
                polygons_list.append({
                    'ins_id': ins_id,
                    'geometry': final_geom
                })

    if not polygons_list:
        print("Nenhum polígono pôde ser gerado.")
        return

    # Criar GeoDataFrame final
    gdf_final = gpd.GeoDataFrame(polygons_list, crs="EPSG:4674")
    print(f"\nGerados {len(gdf_final)} polígonos de instalação.")

    # 3. Adicionar metadados (nomedes e id_bdit) a partir do SQL Server
    print("Buscando metadados no SQL Server...")
    try:
        df_inbound = fetch_inbound_installations()
        if not df_inbound.empty:
            df_inbound['ins_id'] = df_inbound['ins_id'].astype(str).str.strip().str.ljust(6, ' ')
            df_inbound = df_inbound.drop_duplicates(subset=['ins_id'])
            gdf_final = gdf_final.merge(df_inbound[['ins_id', 'nomedes', 'id_bdit']], on='ins_id', how='left')
    except Exception as e:
        print(f"Erro/Aviso ao buscar metadados do SQL Server: {e}")
        gdf_final['nomedes'] = None
        gdf_final['id_bdit'] = None

    # Ajustar colunas essenciais
    cols_to_keep = ['geometry', 'ins_id', 'id_bdit', 'nomedes']
    gdf_final = gdf_final[[col for col in cols_to_keep if col in gdf_final.columns]].copy()
    
    # 4. Salvar no GeoPackage
    print(f"\nSalvando camada 'poligono_ins' em '{db_path}'...")
    
    # Fazer backup da camada antiga antes de sobrescrever
    backup_layer = "poligono_ins_backup"
    if 'poligono_ins' in layers:
        try:
            old_poly = gpd.read_file(db_path, layer='poligono_ins')
            old_poly.to_file(db_path, layer=backup_layer, driver="GPKG")
            print(f"  Backup da camada anterior salvo em '{backup_layer}'.")
        except Exception as e:
            print(f"  Não foi possível fazer backup da camada antiga: {e}")
            
    gdf_final.to_file(db_path, layer='poligono_ins', driver="GPKG")
    print("\nProcesso concluído com sucesso!")
    print("Nova camada 'poligono_ins' salva na base local.")

if __name__ == "__main__":
    main()
