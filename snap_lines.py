import os
import geopandas as gpd
from shapely.geometry import LineString, Point, MultiLineString
import numpy as np

GPKG_PATH = "gis_database.gpkg"
METRIC_CRS = "EPSG:31983"  # UTM 23S for metric distance calculations

def get_endpoints(geom):
    """Retorna os vértices 0 e n de uma geometria LineString ou MultiLineString."""
    if isinstance(geom, LineString):
        coords = list(geom.coords)
        return coords[0], coords[-1], coords
    elif isinstance(geom, MultiLineString):
        # Para MultiLine, consideramos o início da primeira parte e o fim da última parte
        parts = list(geom.geoms)
        first_coords = list(parts[0].coords)
        last_coords = list(parts[-1].coords)
        # Combinamos todas as coordenadas para a lógica de 'vértices intermediários'
        all_coords_list = []
        for p in parts:
            all_coords_list.extend(list(p.coords))
        return first_coords[0], last_coords[-1], all_coords_list
    return None, None, None

def snap_geometries():
    if not os.path.exists(GPKG_PATH):
        print(f"Erro: Arquivo {GPKG_PATH} não encontrado.")
        return

    print("Carregando camadas do GeoPackage...")
    try:
        gdf_ins = gpd.read_file(GPKG_PATH, layer="INS_POINTS")
        # Criar dicionário de busca rápida por ins_id (Stripped)
        ins_lookup = {str(row['ins_id']).strip(): row['geometry'] for _, row in gdf_ins.iterrows() if row['ins_id']}
    except Exception as e:
        print(f"Erro ao carregar INS_POINTS: {e}")
        return

    for layer_name in ["LTR", "LDC"]:
        print(f"\n--- Processando snapping para camada {layer_name} ---")
        try:
            gdf_lines = gpd.read_file(GPKG_PATH, layer=layer_name)
            if gdf_lines.empty:
                print(f"Camada {layer_name} vazia. Pulando.")
                continue

            # Criar cópia métrica para cálculos de distância
            gdf_lines_m = gdf_lines.to_crs(METRIC_CRS)
            gdf_ins_m = gdf_ins.to_crs(METRIC_CRS)
            ins_lookup_m = {str(row['ins_id']).strip(): row['geometry'] for _, row in gdf_ins_m.iterrows() if row['ins_id']}

            updated_geoms = []
            count_corrected = 0

            for idx, row in gdf_lines.iterrows():
                line = row['geometry']
                ins_de_id = str(row.get('ins_de_id', '')).strip()
                ins_para_id = str(row.get('ins_para_id', '')).strip()
                
                target_de = ins_lookup.get(ins_de_id)
                target_para = ins_lookup.get(ins_para_id)
                
                target_de_m = ins_lookup_m.get(ins_de_id)
                target_para_m = ins_lookup_m.get(ins_para_id)

                if not target_de_m or not target_para_m:
                    updated_geoms.append(line)
                    continue

                # Identificar endpoints (Geográficos)
                v0_geo, vn_geo, all_coords_geo = get_endpoints(line)
                if v0_geo is None:
                    updated_geoms.append(line)
                    continue
                
                v0_geo = np.array(v0_geo)
                vn_geo = np.array(vn_geo)

                # Endpoints (Métricos)
                line_m = gdf_lines_m.geometry.iloc[idx]
                v0_m_coords, vn_m_coords, all_coords_m_list = get_endpoints(line_m)
                v0_m = Point(v0_m_coords)
                vn_m = Point(vn_m_coords)

                # 1. Determinar qual instalação está mais próxima de qual vértice
                dist_v0_de = v0_m.distance(target_de_m)
                dist_v0_para = v0_m.distance(target_para_m)
                dist_vn_de = vn_m.distance(target_de_m)
                dist_vn_para = vn_m.distance(target_para_m)

                if dist_v0_de + dist_vn_para < dist_v0_para + dist_vn_de:
                    map_v0 = (target_de, target_de_m)
                    map_vn = (target_para, target_para_m)
                else:
                    map_v0 = (target_para, target_para_m)
                    map_vn = (target_de, target_de_m)

                new_coords = list(all_coords_geo)
                modified = False

                # 2. Aplicar correção para V0 e vizinhos (6km) se dist > 200m
                target_geo, target_m = map_v0
                dist_v0 = v0_m.distance(target_m)
                
                if 200 < dist_v0 < 65000:
                    dx = target_geo.x - v0_geo[0]
                    dy = target_geo.y - v0_geo[1]
                    new_coords[0] = (target_geo.x, target_geo.y)
                    # Corrigir intermediários dentro de 6km
                    for i in range(1, len(new_coords) - 1):
                        if v0_m.distance(Point(all_coords_m_list[i])) < 6000:
                            new_coords[i] = (new_coords[i][0] + dx, new_coords[i][1] + dy)
                    modified = True

                # 3. Aplicar correção para Vn e vizinhos (6km) se dist > 200m
                target_geo, target_m = map_vn
                dist_vn = vn_m.distance(target_m)
                
                if 200 < dist_vn < 65000:
                    dx = target_geo.x - vn_geo[0]
                    dy = target_geo.y - vn_geo[1]
                    new_coords[-1] = (target_geo.x, target_geo.y)
                    # Corrigir intermediários dentro de 6km do fim
                    for i in range(len(new_coords) - 2, 0, -1):
                        if vn_m.distance(Point(all_coords_m_list[i])) < 6000:
                            new_coords[i] = (new_coords[i][0] + dx, new_coords[i][1] + dy)
                    modified = True

                if modified:
                    # Se era MultiLine, vira LineString simplificado ou mantemos a estrutura?
                    # Para simplificar, salvaremos como LineString as corrigidas
                    updated_geoms.append(LineString(new_coords))
                    count_corrected += 1
                else:
                    updated_geoms.append(line)

            gdf_lines['geometry'] = updated_geoms
            print(f"Sucesso: {count_corrected} linhas de {len(gdf_lines)} foram corrigidas.")
            gdf_lines.to_file(GPKG_PATH, layer=layer_name, driver="GPKG")
            print(f"Camada {layer_name} atualizada no GeoPackage.")

        except Exception as e:
            print(f"Erro ao processar camada {layer_name}: {e}")

def main():
    print("=== INÍCIO DO SNAPPING GEOMÉTRICO (VER 2) ===")
    snap_geometries()
    print("=== PROCESSO CONCLUÍDO ===")

if __name__ == "__main__":
    main()
