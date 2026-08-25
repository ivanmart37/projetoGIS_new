import geopandas as gpd
import pandas as pd
from funcoes import abrir_cnxn

def check_prcbn():
    # 1. Check local GPKG
    print("--- Verificando GeoPackage Local ---")
    try:
        gdf = gpd.read_file('gis_database.gpkg', layer='INS_POINTS')
        match = gdf[gdf['INS_ID'].str.strip() == 'PRCBN']
        if not match.empty:
            print("PRCBN encontrado no GPKG:")
            print(match.to_string())
        else:
            print("PRCBN NO ENCONTRADO no GPKG.")
    except Exception as e:
        print(f"Erro ao ler GPKG: {e}")

    # 2. Check BDT for coordinates
    print("\n--- Verificando Coordenadas na BDT ---")
    cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
    query = "SELECT ins_id, val_latitude_sindat as lat, val_longitude_sindat as lon FROM ins WHERE ins_id = 'PRCBN'"
    df_coords = pd.read_sql(query, cnxn)
    print(df_coords)
    cnxn.close()

if __name__ == "__main__":
    check_prcbn()
