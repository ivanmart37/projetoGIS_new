import os
import shutil
import geopandas as gpd
import pandas as pd

def execute_removal(db_path="gis_database.gpkg"):
    backup_path = "gis_database_backup_before_sup_only_installations_removal.gpkg"
    print(f"Creating safety backup: {db_path} -> {backup_path}")
    shutil.copyfile(db_path, backup_path)
    print("Backup created successfully.")

    target_ins_set = {
        'BATBD', 'ESSSAF', 'PRBGI', 'RJSTIR', 'RJSTRL',
        'RNACA', 'RNMS2', 'RNPDA', 'SPBIO', 'SPDMA',
        'SPGUI1', 'SPJAL', 'SPUFBH', 'SPVAL', 'SPVOT2'
    }

    print(f"\nTarget installations to remove ({len(target_ins_set)}): {sorted(list(target_ins_set))}")

    # Layers with 'ins_id' column
    single_ins_layers = ['ponto_ins', 'poligono_ins', 'gp_est', 'gp_tr2', 'gp_tr3', 'gp_uge', 'gp_conectores']
    
    # Layers with 'ins_de_id' and 'ins_para_id' columns
    dual_ins_layers = ['ltr', 'ldc']

    print("\n--- Cleaning up GeoPackage layers ---")

    for layer in single_ins_layers:
        try:
            gdf = gpd.read_file(db_path, layer=layer)
            initial_count = len(gdf)
            if 'ins_id' in gdf.columns:
                mask_keep = ~gdf['ins_id'].astype(str).str.strip().str.upper().isin(target_ins_set)
                gdf_clean = gdf[mask_keep].copy()
                removed_count = initial_count - len(gdf_clean)
                print(f"Layer '{layer}': {initial_count} -> {len(gdf_clean)} (Removed {removed_count} features)")
                gdf_clean.to_file(db_path, layer=layer, driver='GPKG')
            else:
                print(f"Layer '{layer}' has no 'ins_id' column. Skipping.")
        except Exception as e:
            print(f"Layer '{layer}' processing skipped/error: {e}")

    for layer in dual_ins_layers:
        try:
            gdf = gpd.read_file(db_path, layer=layer)
            initial_count = len(gdf)
            col_de = 'ins_de_id' if 'ins_de_id' in gdf.columns else None
            col_para = 'ins_para_id' if 'ins_para_id' in gdf.columns else None

            if col_de or col_para:
                mask_de = gdf[col_de].astype(str).str.strip().str.upper().isin(target_ins_set) if col_de else pd.Series(False, index=gdf.index)
                mask_para = gdf[col_para].astype(str).str.strip().str.upper().isin(target_ins_set) if col_para else pd.Series(False, index=gdf.index)
                mask_remove = mask_de | mask_para
                gdf_clean = gdf[~mask_remove].copy()
                removed_count = initial_count - len(gdf_clean)
                print(f"Layer '{layer}': {initial_count} -> {len(gdf_clean)} (Removed {removed_count} features)")
                gdf_clean.to_file(db_path, layer=layer, driver='GPKG')
            else:
                print(f"Layer '{layer}' has no ins_de/para columns. Skipping.")
        except Exception as e:
            print(f"Layer '{layer}' processing skipped/error: {e}")

    print("\n--- Final Verification ---")
    gdf_verify = gpd.read_file(db_path, layer='ponto_ins')
    final_ponto_count = len(gdf_verify)
    print(f"Final feature count in 'ponto_ins': {final_ponto_count}")

    # Ensure none of the 15 ins_ids exist in ponto_ins
    remaining_targets = set(gdf_verify['ins_id'].astype(str).str.strip().str.upper()).intersection(target_ins_set)
    assert len(remaining_targets) == 0, f"Error: target ins_ids still present: {remaining_targets}"
    print("Verification successful! All 15 SUP-only installations were completely removed.")

if __name__ == '__main__':
    execute_removal()
