import geopandas as gpd
import os
import pandas as pd

def align_single_patios():
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    print(f"Abrindo banco de dados: {db_path}")

    try:
        print("Carregando camadas patios e INS_POINTS...")
        gdf_patios = gpd.read_file(db_path, layer='gp_est')
        gdf_ins = gpd.read_file(db_path, layer='ponto_ins')
        
        # Criar dicionário com as geometrias centrais das instalações
        ins_geom_dict = {}
        for idx, row in gdf_ins.iterrows():
            ins_id_val = row.get('ins_id')
            if pd.notna(ins_id_val):
                ins_id = str(ins_id_val).strip().ljust(6, ' ')
                if row.geometry and not row.geometry.is_empty:
                    ins_geom_dict[ins_id] = row.geometry

        # Agrupar pátios para descobrir quais têm exatamente 1 registro
        counts = gdf_patios['ins_id'].value_counts()
        single_patios_ids = counts[counts == 1].index.tolist()
        
        print(f"Encontrados {len(single_patios_ids)} instalações que possuem apenas 1 pátio.")
        
        count_updated = 0
        new_geoms = []
        
        for idx, row in gdf_patios.iterrows():
            ins_id = str(row['ins_id'])
            current_geom = row.geometry
            
            # Se a instalação tem apenas 1 pátio e encontramos a geometria central dela
            if ins_id in single_patios_ids and ins_id in ins_geom_dict:
                target_geom = ins_geom_dict[ins_id]
                # Verifica se já estão no mesmo lugar para não atualizar à toa
                if current_geom is None or not current_geom.equals(target_geom):
                    new_geoms.append(target_geom)
                    count_updated += 1
                else:
                    new_geoms.append(current_geom)
            else:
                new_geoms.append(current_geom)

        if count_updated > 0:
            gdf_patios['geometry'] = new_geoms
            print("Salvando alterações no arquivo GeoPackage...")
            gdf_patios.to_file(db_path, layer='gp_est', driver="GPKG")
            print(f"Sucesso! {count_updated} pátios foram movidos para a coordenada central de INS_POINTS.")
        else:
            print("Nenhum pátio precisou ser movido (ou eles já estavam no lugar exato).")
            
    except Exception as e:
        print(f"Erro durante a execução: {e}")

if __name__ == "__main__":
    align_single_patios()
