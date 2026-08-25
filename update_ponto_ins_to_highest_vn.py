import shutil
import os
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

def execute_adjustment(db_path="gis_database.gpkg"):
    backup_path = f"gis_database_backup_before_ponto_ins_highest_vn.gpkg"
    
    # Restore from backup first to ensure clean state
    if os.path.exists(backup_path):
        print(f"Restoring clean base from backup: {backup_path} -> {db_path}")
        shutil.copyfile(backup_path, db_path)

    # 1. Read layers
    print("Loading 'ponto_ins' and 'gp_est' layers...")
    gdf_ponto = gpd.read_file(db_path, layer='ponto_ins')
    gdf_est = gpd.read_file(db_path, layer='gp_est')

    initial_points_count = len(gdf_ponto)
    initial_null_geoms = gdf_ponto.geometry.isnull().sum()
    print(f"Initial ponto_ins features: {initial_points_count} (Null geoms: {initial_null_geoms})")
    print(f"Initial gp_est features: {len(gdf_est)}")

    # Clean ins_id for matching
    gdf_ponto['ins_id_clean'] = gdf_ponto['ins_id'].astype(str).str.strip()
    
    # Filter gp_est to ONLY consider valid non-null, non-empty geometries
    gdf_est_valid = gdf_est[gdf_est.geometry.notnull() & ~gdf_est.geometry.is_empty].copy()
    gdf_est_valid['ins_id_clean'] = gdf_est_valid['ins_id'].astype(str).str.strip()

    # Convert vn to numeric for robust sorting
    gdf_est_valid['vn_num'] = pd.to_numeric(gdf_est_valid['vn'], errors='coerce').fillna(0.0)

    # Ensure has_sba is numeric (1 or 0)
    gdf_est_valid['has_sba_num'] = pd.to_numeric(gdf_est_valid['has_sba'], errors='coerce').fillna(0).astype(int)

    # Sort valid gp_est by ins_id_clean, vn_num descending, has_sba_num descending
    gdf_est_sorted = gdf_est_valid.sort_values(
        by=['ins_id_clean', 'vn_num', 'has_sba_num'],
        ascending=[True, False, False]
    )

    # Drop duplicates by ins_id_clean, keeping the top (highest valid vn) row
    highest_est_per_ins = gdf_est_sorted.drop_duplicates(subset=['ins_id_clean'], keep='first')
    
    # Map ins_id_clean to highest valid gp_est geometry and vn
    est_lookup = {}
    for _, row in highest_est_per_ins.iterrows():
        est_lookup[row['ins_id_clean']] = {
            'geometry': row.geometry,
            'vn': row['vn']
        }

    moved_count = 0
    unmatched_count = 0

    # Process each ponto_ins
    for idx, row in gdf_ponto.iterrows():
        ins_clean = row['ins_id_clean']
        if ins_clean in est_lookup:
            target_info = est_lookup[ins_clean]
            target_geom = target_info['geometry']
            target_vn = target_info['vn']

            current_geom = row.geometry
            geom_changed = (current_geom is None) or (not current_geom.equals(target_geom))
            vn_changed = (row['vn'] != target_vn)
            
            if geom_changed or vn_changed:
                gdf_ponto.at[idx, 'geometry'] = target_geom
                gdf_ponto.at[idx, 'vn'] = target_vn
                moved_count += 1
        else:
            unmatched_count += 1

    # Cleanup temporary helper columns before saving
    gdf_ponto = gdf_ponto.drop(columns=['ins_id_clean'])

    # Format ins_id to exactly 6 characters per GIS topology rules
    gdf_ponto['ins_id'] = gdf_ponto['ins_id'].astype(str).str.strip().str.ljust(6, ' ')

    final_null_geoms = gdf_ponto.geometry.isnull().sum()
    print("\n--- Adjustment Summary ---")
    print(f"Total ponto_ins: {len(gdf_ponto)}")
    print(f"Features moved/updated to highest valid vn gp_est: {moved_count}")
    print(f"Features unchanged (no valid gp_est matching): {unmatched_count}")
    print(f"Final null geoms: {final_null_geoms} (Initial was {initial_null_geoms})")

    # 2. Save updated ponto_ins layer back to GeoPackage
    print("Saving updated 'ponto_ins' layer to GeoPackage...")
    gdf_ponto.to_file(db_path, layer='ponto_ins', driver='GPKG')
    print("Save complete!")

    # 3. Final verification read
    gdf_verify = gpd.read_file(db_path, layer='ponto_ins')
    print(f"Verification: 'ponto_ins' feature count after save: {len(gdf_verify)}")
    assert len(gdf_verify) == initial_points_count, "Error: feature count mismatch!"
    assert gdf_verify.geometry.isnull().sum() <= initial_null_geoms, "Error: null geometry count increased!"
    print("Verification successful!")

if __name__ == '__main__':
    execute_adjustment()
