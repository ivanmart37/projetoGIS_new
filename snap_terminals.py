import os
import sqlite3
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, LineString
import math

from db_utils import load_from_local_gis

def snap_lines():
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    print("Conectando ao GeoPackage...")
    
    try:
        gdf_sba = load_from_local_gis('gp_est')
    except Exception as e:
        print(f"Erro ao carregar patios: {e}")
        return
        
    print(f"Carregados {len(gdf_sba)} patios para snapping.")
    
    sba_dict = {}
    for idx, row in gdf_sba.iterrows():
        ins_id = str(row.get('ins_id', '')).strip()
        vn = row.get('vn', None)
        geom = row.geometry
        if ins_id and pd.notna(vn) and geom is not None and not geom.is_empty:
            sba_dict[(ins_id, vn)] = geom

    layers = gpd.list_layers(db_path).name.tolist()
    
    for layer_name in ['ltr', 'ldc']:
        if layer_name not in layers:
            print(f"Camada {layer_name} não encontrada.")
            continue
            
        print(f"\nProcessando camada {layer_name}...")
        gdf_lines = load_from_local_gis(layer_name)
        count_updated = 0
        new_geoms = []
        
        for idx, row in gdf_lines.iterrows():
            geom = row.geometry
            if geom is None or geom.is_empty:
                new_geoms.append(geom)
                continue
                
            ins_de = str(row.get('ins_de_id', '')).strip()
            ins_para = str(row.get('ins_para_id', '')).strip()
            vn = row.get('vn', None)
            
            is_multi = False
            if geom.geom_type == 'MultiLineString':
                is_multi = True
                coords = list(geom.geoms[0].coords)
                coords_end_part = list(geom.geoms[-1].coords)
                start_p = coords[0]
                end_p = coords_end_part[-1]
            elif geom.geom_type == 'LineString':
                coords = list(geom.coords)
                start_p = coords[0]
                end_p = coords[-1]
            else:
                new_geoms.append(geom)
                continue
            
            patio_de = sba_dict.get((ins_de, vn))
            patio_para = sba_dict.get((ins_para, vn))
            
            updated = False
            
            # Ajuste baseado na distância geométrica dos vértices até os pátios conhecidos
            if patio_de and patio_para:
                d_s_de = math.hypot(start_p[0] - patio_de.x, start_p[1] - patio_de.y)
                d_e_de = math.hypot(end_p[0] - patio_de.x, end_p[1] - patio_de.y)
                if d_s_de < d_e_de:
                    start_p = (patio_de.x, patio_de.y)
                    end_p = (patio_para.x, patio_para.y)
                else:
                    end_p = (patio_de.x, patio_de.y)
                    start_p = (patio_para.x, patio_para.y)
                updated = True
            elif patio_de:
                d_s_de = math.hypot(start_p[0] - patio_de.x, start_p[1] - patio_de.y)
                d_e_de = math.hypot(end_p[0] - patio_de.x, end_p[1] - patio_de.y)
                if d_s_de < d_e_de:
                    start_p = (patio_de.x, patio_de.y)
                else:
                    end_p = (patio_de.x, patio_de.y)
                updated = True
            elif patio_para:
                d_s_para = math.hypot(start_p[0] - patio_para.x, start_p[1] - patio_para.y)
                d_e_para = math.hypot(end_p[0] - patio_para.x, end_p[1] - patio_para.y)
                if d_s_para < d_e_para:
                    start_p = (patio_para.x, patio_para.y)
                else:
                    end_p = (patio_para.x, patio_para.y)
                updated = True
                    
            if updated:
                count_updated += 1
                if is_multi:
                    new_parts = []
                    for i, part in enumerate(geom.geoms):
                        part_c = list(part.coords)
                        if i == 0: part_c[0] = start_p
                        if i == len(geom.geoms)-1: part_c[-1] = end_p
                        new_parts.append(LineString(part_c))
                    from shapely.geometry import MultiLineString
                    new_geoms.append(MultiLineString(new_parts))
                else:
                    coords[0] = start_p
                    coords[-1] = end_p
                    new_geoms.append(LineString(coords))
            else:
                new_geoms.append(geom)
                
        if count_updated > 0:
            gdf_lines['geometry'] = new_geoms
            gdf_lines.to_file(db_path, layer=layer_name, driver="GPKG")
            print(f"-> {count_updated} linhas de {layer_name} reconectadas aos novos pátios por proximidade!")
        else:
            print(f"-> Nenhuma linha precisou ser atualizada em {layer_name}.")

if __name__ == "__main__":
    snap_lines()
