import geopandas as gpd

def check_local():
    gdf = gpd.read_file('gis_database.gpkg', layer='INS_POINTS')
    # Buscar por ins_id ou por nome
    match_id = gdf[gdf['INS_ID'].str.strip() == 'PRCTE']
    match_nome = gdf[gdf['NOME_INS'].str.contains('CASCAVEL NORTE', case=False)]
    
    print("--- Resultados no GeoPackage ---")
    if not match_id.empty:
        print("Encontrado por INS_ID 'PRCTE':")
        print(match_id.to_string())
    else:
        print("Cdigo 'PRCTE' NO encontrado no GPKG.")
        
    if not match_nome.empty:
        print("\nEncontrado por Nome 'CASCAVEL NORTE':")
        print(match_nome.to_string())
    else:
        print("\nNome 'CASCAVEL NORTE' NO encontrado no GPKG.")

if __name__ == "__main__":
    check_local()
