import geopandas as gpd
from shapely.geometry import Point, LineString, MultiLineString
import pandas as pd
import numpy as np

def update_line_geometry(geom, old_pt, new_pt, tolerance):
    """
    Updates the first or last vertex of a LineString or MultiLineString 
    if it's within tolerance of old_pt.
    """
    if isinstance(geom, LineString):
        coords = list(geom.coords)
        changed = False
        
        # Check start point
        d_start = Point(coords[0]).distance(old_pt)
        if d_start <= tolerance:
            coords[0] = (new_pt.x, new_pt.y)
            changed = True
            
        # Check end point
        d_end = Point(coords[-1]).distance(old_pt)
        if d_end <= tolerance:
            coords[-1] = (new_pt.x, new_pt.y)
            changed = True
            
        return LineString(coords) if changed else geom, changed

    elif isinstance(geom, MultiLineString):
        lines = list(geom.geoms)
        new_lines = []
        any_changed = False
        
        for line in lines:
            updated_line, changed = update_line_geometry(line, old_pt, new_pt, tolerance)
            new_lines.append(updated_line)
            if changed:
                any_changed = True
                
        return MultiLineString(new_lines) if any_changed else geom, any_changed
    
    return geom, False

def sync_centroids(db_path, tolerance_m=250.0):
    # 250m to degrees (rough approx for EPSG:4674 / 4326)
    # 1 deg ~ 111320m
    tolerance_deg = tolerance_m / 111320.0
    print(f"Using tolerance: {tolerance_m}m (~{tolerance_deg:.6f} degrees)")

    # Load layers
    print("Loading layers...")
    points = gpd.read_file(db_path, layer='ponto_ins')
    polygons = gpd.read_file(db_path, layer='poligono_ins')
    ltr = gpd.read_file(db_path, layer='ltr')
    ldc = gpd.read_file(db_path, layer='ldc')

    # Ensure everything is in the same CRS for calculation (using points CRS)
    target_crs = points.crs
    polygons = polygons.to_crs(target_crs)
    # LTR and LDC might be in 4326, we convert to target_crs for processing
    original_ltr_crs = ltr.crs
    original_ldc_crs = ldc.crs
    ltr = ltr.to_crs(target_crs)
    ldc = ldc.to_crs(target_crs)

    # Use centroids
    polygons['centroid'] = polygons.geometry.centroid
    
    # Track changes
    moved_points_count = 0
    updated_ltr_count = 0
    updated_ldc_count = 0

    # Match and update
    for idx_pt, pt_row in points.iterrows():
        pt_id = pt_row['ins_id']
        if not pt_id or pd.isna(pt_id):
            continue
            
        pt_id_clean = str(pt_id).strip()
            
        # Find matching polygon (using strip for robust comparison)
        poly_match = polygons[polygons['ins_id'].astype(str).str.strip() == pt_id_clean]
        if poly_match.empty:
            continue
            
        old_geometry = pt_row.geometry
        new_centroid = poly_match.iloc[0]['centroid']
        
        # Round centroid to 6 decimal places
        new_centroid = Point(round(new_centroid.x, 6), round(new_centroid.y, 6))
        
        if old_geometry.equals(new_centroid):
            continue

        print(f"Moving Point {pt_id}: {old_geometry} -> {new_centroid}")
        
        # Update point geometry
        points.at[idx_pt, 'geometry'] = new_centroid
        moved_points_count += 1
        
        # Update LTR terminals
        relevant_ltr = ltr[(ltr['ins_de_id'].astype(str).str.strip() == pt_id_clean) | 
                           (ltr['ins_para_id'].astype(str).str.strip() == pt_id_clean)]
        for idx_l, l_row in relevant_ltr.iterrows():
            new_geom, changed = update_line_geometry(l_row.geometry, old_geometry, new_centroid, tolerance_deg)
            if changed:
                ltr.at[idx_l, 'geometry'] = new_geom
                updated_ltr_count += 1

        # Update LDC terminals
        relevant_ldc = ldc[(ldc['ins_de_id'].astype(str).str.strip() == pt_id_clean) | 
                           (ldc['ins_para_id'].astype(str).str.strip() == pt_id_clean)]
        for idx_l, l_row in relevant_ldc.iterrows():
            new_geom, changed = update_line_geometry(l_row.geometry, old_geometry, new_centroid, tolerance_deg)
            if changed:
                ldc.at[idx_l, 'geometry'] = new_geom
                updated_ldc_count += 1

    # Save results
    if moved_points_count > 0:
        print(f"\nSummary:")
        print(f"- Points moved: {moved_points_count}")
        print(f"- LTR terminals updated: {updated_ltr_count}")
        print(f"- LDC terminals updated: {updated_ldc_count}")
        
        print("\nSaving changes to GeoPackage...")
        # Convert back to original CRS if they were different
        ltr = ltr.to_crs(original_ltr_crs)
        ldc = ldc.to_crs(original_ldc_crs)
        
        points.to_file(db_path, layer='ponto_ins', driver='GPKG')
        ltr.to_file(db_path, layer='ltr', driver='GPKG')
        ldc.to_file(db_path, layer='ldc', driver='GPKG')
        print("Changes saved.")
    else:
        print("No changes needed.")

if __name__ == "__main__":
    sync_centroids("gis_database.gpkg", tolerance_m=250.0)
