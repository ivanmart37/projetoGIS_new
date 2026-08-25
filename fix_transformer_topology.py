import os
import math
import sqlite3
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from pyproj import Transformer
from funcoes import abrir_cnxn

def load_transformers_relations():
    """Busca as relações est_id_1 e est_id_2 de TR2 e TR3, e mapeia para (ins_id, vn)"""
    print("Conectando ao INBOUND para buscar topologia de TR2 e TR3...")
    cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
    
    query = """
    WITH Trafos AS (
        SELECT e.eqp_id, e.tpeqp_id, e.est_id_1, e.est_id_2, e.est_id_3
        FROM inbound.dbo.eqp e
        WHERE e.dtdesativa IS NULL AND e.util_id LIKE '%T%' AND e.tpeqp_id IN ('gp_tr2', 'gp_tr3')
    )
    SELECT 
        t.eqp_id,
        TRIM(i1.ins_id) as ins_id,
        st1.vn as vn_1,
        st2.vn as vn_2,
        st3.vn as vn_3
    FROM Trafos t
    INNER JOIN est st1 ON t.est_id_1 = st1.est_id
    INNER JOIN est st2 ON t.est_id_2 = st2.est_id
    LEFT JOIN est st3 ON t.est_id_3 = st3.est_id
    INNER JOIN ins i1 ON st1.ins_id = i1.ins_id
    INNER JOIN ins i2 ON st2.ins_id = i2.ins_id
    WHERE i1.ins_id = i2.ins_id -- Trafos dentro da mesma instalação
    """
    df = pd.read_sql(query, cnxn)
    cnxn.close()
    return df

def fix_topology():
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    print(f"Lendo camada patios de {db_path}...")
    
    try:
        gdf_patios = gpd.read_file(db_path, layer='gp_est')
    except Exception as e:
        print(f"Erro ao ler patios: {e}")
        return

    # Padroniza ins_id
    gdf_patios['ins_id_pad'] = gdf_patios['ins_id'].apply(lambda x: str(x).strip().ljust(6, ' ') if pd.notna(x) else x)
    
    df_tr = load_transformers_relations()
    # Limpa ins_id_pad para o join
    df_tr['ins_id_pad'] = df_tr['ins_id'].apply(lambda x: str(x).strip().ljust(6, ' '))
    
    # Monta a estrutura de grafo por instalação
    # ins_id -> list of edges (vn_a, vn_b) onde vn_a > vn_b
    graph = {}
    for _, row in df_tr.iterrows():
        ins = row['ins_id_pad']
        v1 = row['vn_1']
        v2 = row['vn_2']
        v3 = row['vn_3']
        
        voltages = [v for v in [v1, v2, v3] if pd.notna(v)]
        if not voltages:
            continue
        v_high = max(voltages)
        
        if ins not in graph:
            graph[ins] = set()
            
        # Adicionar conexões entre as tensões mais baixas e a mais alta
        if len(set(voltages)) == 1:
            if pd.notna(v3):
                graph[ins].add((v_high, v1))
                graph[ins].add((v_high, v2))
            else:
                graph[ins].add((v_high, v2))
        else:
            if v1 < v_high:
                graph[ins].add((v_high, v1))
            if v2 < v_high:
                graph[ins].add((v_high, v2))
            if pd.notna(v3) and v3 < v_high:
                graph[ins].add((v_high, v3))
        
    transformer_to_m = Transformer.from_crs("EPSG:4674", "EPSG:3857", always_xy=True)
    transformer_to_deg = Transformer.from_crs("EPSG:3857", "EPSG:4674", always_xy=True)
    
    count_moved = 0
    
    # Agrupa pátios por instalação para processar
    grouped = gdf_patios.groupby('ins_id_pad')
    
    for ins_id, group in grouped:
        if ins_id not in graph:
            continue
            
        edges = list(graph[ins_id])
        if not edges: continue
        
        # patios disponíveis
        patios_dict = {}
        for idx, row in group.iterrows():
            geom = row.geometry
            if geom and not geom.is_empty:
                x_m, y_m = transformer_to_m.transform(geom.x, geom.y)
                patios_dict[row['vn']] = {'idx': idx, 'x': x_m, 'y': y_m, 'fixed': False}
                
        if not patios_dict: continue
        
        # Inicializa fixed como False para todos
        for vn in patios_dict:
            patios_dict[vn]['fixed'] = False
            
        # Processa as arestas em loop para garantir propagação por componentes conexos
        while True:
            # Arestas onde nenhum dos dois pátios está fixado ainda
            unfixed_edges = [(hv, lv) for (hv, lv) in edges if hv in patios_dict and lv in patios_dict and not patios_dict[hv]['fixed'] and not patios_dict[lv]['fixed']]
            # Arestas onde apenas um dos pátios está fixado (propagação pendente)
            half_fixed_edges = [(hv, lv) for (hv, lv) in edges if hv in patios_dict and lv in patios_dict and (patios_dict[hv]['fixed'] != patios_dict[lv]['fixed'])]
            
            if not unfixed_edges and not half_fixed_edges:
                break
                
            # Se há arestas não fixadas e nenhuma propagação pendente, precisamos ancorar um novo componente
            if unfixed_edges and not half_fixed_edges:
                vns_in_unfixed = set()
                for (hv, lv) in unfixed_edges:
                    vns_in_unfixed.add(hv)
                    vns_in_unfixed.add(lv)
                max_unfixed_vn = max(vns_in_unfixed)
                patios_dict[max_unfixed_vn]['fixed'] = True
                
            # Loop de propagação de distâncias
            changed = True
            while changed:
                changed = False
                for (hv, lv) in edges:
                    if hv in patios_dict and lv in patios_dict:
                        # Cenário 1: HV está fixo e LV não está
                        if patios_dict[hv]['fixed'] and not patios_dict[lv]['fixed']:
                            hx, hy = patios_dict[hv]['x'], patios_dict[hv]['y']
                            lx, ly = patios_dict[lv]['x'], patios_dict[lv]['y']
                            
                            dist = math.hypot(lx - hx, ly - hy)
                            if abs(dist - 200.0) > 2.0:
                                if dist == 0:
                                    angle = 0
                                else:
                                    angle = math.atan2(ly - hy, lx - hx)
                                    
                                safe = False
                                for attempt in range(24):
                                    test_angle = angle + (attempt * 15 * math.pi / 180.0)
                                    nx = hx + math.cos(test_angle) * 200.0
                                    ny = hy + math.sin(test_angle) * 200.0
                                    
                                    collision = False
                                    for other_vn, other_p in patios_dict.items():
                                        if other_p['fixed']:
                                            d_other = math.hypot(other_p['x'] - nx, other_p['y'] - ny)
                                            if d_other < 30.0:
                                                collision = True
                                                break
                                    if not collision:
                                        lx, ly = nx, ny
                                        safe = True
                                        break
                                        
                                if not safe:
                                    lx = hx + math.cos(angle) * 200.0
                                    ly = hy + math.sin(angle) * 200.0
                                    
                                patios_dict[lv]['x'] = lx
                                patios_dict[lv]['y'] = ly
                                
                                rx, ry = transformer_to_deg.transform(lx, ly)
                                gdf_patios.at[patios_dict[lv]['idx'], 'geometry'] = Point(rx, ry)
                                count_moved += 1
                                
                            patios_dict[lv]['fixed'] = True
                            changed = True
                            
                        # Cenário 2: LV está fixo e HV não está
                        elif patios_dict[lv]['fixed'] and not patios_dict[hv]['fixed']:
                            hx, hy = patios_dict[hv]['x'], patios_dict[hv]['y']
                            lx, ly = patios_dict[lv]['x'], patios_dict[lv]['y']
                            
                            dist = math.hypot(hx - lx, hy - ly)
                            if abs(dist - 200.0) > 2.0:
                                if dist == 0:
                                    angle = 0
                                else:
                                    angle = math.atan2(hy - ly, hx - lx)
                                    
                                safe = False
                                for attempt in range(24):
                                    test_angle = angle + (attempt * 15 * math.pi / 180.0)
                                    nx = lx + math.cos(test_angle) * 200.0
                                    ny = ly + math.sin(test_angle) * 200.0
                                    
                                    collision = False
                                    for other_vn, other_p in patios_dict.items():
                                        if other_p['fixed']:
                                            d_other = math.hypot(other_p['x'] - nx, other_p['y'] - ny)
                                            if d_other < 30.0:
                                                collision = True
                                                break
                                    if not collision:
                                        hx, hy = nx, ny
                                        safe = True
                                        break
                                        
                                if not safe:
                                    hx = lx + math.cos(angle) * 200.0
                                    hy = ly + math.sin(angle) * 200.0
                                    
                                patios_dict[hv]['x'] = hx
                                patios_dict[hv]['y'] = hy
                                
                                rx, ry = transformer_to_deg.transform(hx, hy)
                                gdf_patios.at[patios_dict[hv]['idx'], 'geometry'] = Point(rx, ry)
                                count_moved += 1
                                
                            patios_dict[hv]['fixed'] = True
                            changed = True
                        
    if count_moved > 0:
        print(f"Salvando alterações... {count_moved} pátios foram reposicionados!")
        # Atualiza o gpkg
        gdf_patios.drop(columns=['ins_id_pad'], inplace=True, errors='ignore')
        gdf_patios.to_file(db_path, layer='gp_est', driver="GPKG")
        
        # Chama o script de snap para grudar as linhas nos pátios movidos
        print("Executando snap_terminals.py para ajustar LTR/LDC aos novos pátios...")
        from snap_terminals import snap_lines
        snap_lines()
        print("Topologia ajustada com sucesso!")
    else:
        print("Nenhum pátio precisou ser movido. Todos já estão a 200m com base nos transformadores.")

if __name__ == "__main__":
    fix_topology()
