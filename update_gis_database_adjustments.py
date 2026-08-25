import os
import shutil
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point
import sys
sys.path.append('.')
from db_utils import get_sql_server_connection

def build_uge_html_info(nomedes, ins_id, vn, eqp_list, ido_list, age_prop, age_oper, pot_total, comp_str, dt_ent, cos_id, tipo_rede, area_el):
    eqp_str = ", ".join(eqp_list)
    ido_str = ", ".join(ido_list)
    html = f"""<style>
  .dica-qgis {{
    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    border-collapse: collapse;
    width: 350px;
    font-size: 12px;
    box-shadow: 0 4px 8px rgba(0,0,0,0.1);
    background: white;
    border-radius: 5px;
    overflow: hidden;
  }}
  .dica-qgis th {{
    background-color: #16a085;
    color: white;
    text-align: center;
    padding: 10px;
    font-size: 14px;
    border-bottom: 2px solid #117a65;
  }}
  .dica-qgis td {{
    padding: 7px 10px;
    border-bottom: 1px solid #f0f0f0;
  }}
  .rotulo {{
    font-weight: 600;
    color: #555;
    width: 45%;
    background-color: #f9f9f9;
  }}
  .valor {{
    color: #222;
    font-weight: 500;
  }}
</style>
 
<table class="dica-qgis">
  <tr>
    <th colspan="2">{nomedes} - UGE ({vn:.1f} kV)</th>
  </tr>
  <tr><td class="rotulo">Equipamentos</td><td class="valor">{eqp_str}</td></tr>
  <tr><td class="rotulo">IDO ONS</td><td class="valor">{ido_str}</td></tr>
  <tr><td class="rotulo">Age Proprietário</td><td class="valor">{age_prop}</td></tr>
  <tr><td class="rotulo">Age Operador</td><td class="valor">{age_oper}</td></tr>
  <tr><td class="rotulo">Potência Total</td><td class="valor">{pot_total:.1f} MW ({len(eqp_list)} gerador(es))</td></tr>
  <tr><td class="rotulo">Composição</td><td class="valor">{comp_str}</td></tr>
  <tr><td class="rotulo">Data Entrada</td><td class="valor">{dt_ent}</td></tr>
  <tr><td class="rotulo">COS</td><td class="valor">{cos_id}</td></tr>
  <tr><td class="rotulo">Tipo Rede</td><td class="valor">{tipo_rede}</td></tr>
  <tr><td class="rotulo">Área Elétrica</td><td class="valor">{area_el}</td></tr>
</table>"""
    return html

def run_updates(db_path="gis_database.gpkg"):
    backup_path = "gis_database_backup_before_gouest_bask01_cleanup.gpkg"
    print(f"Creating safety backup: {db_path} -> {backup_path}")
    shutil.copyfile(db_path, backup_path)
    print("Backup created successfully.")

    # 1. Update gp_uge layer for GOUEST and BASK01
    print("\n--- Updating 'gp_uge' layer for GOUEST and BASK01 ---")
    gdf_uge = gpd.read_file(db_path, layer='gp_uge')
    gdf_ponto = gpd.read_file(db_path, layer='ponto_ins')

    # GOUEST geometry
    gouest_ponto = gdf_ponto[gdf_ponto['ins_id'].astype(str).str.strip() == 'GOUEST']
    gouest_geom = gouest_ponto.iloc[0].geometry if len(gouest_ponto) > 0 else Point(-51.65446, -18.49583)

    # BASK01 geometry
    bask01_ponto = gdf_ponto[gdf_ponto['ins_id'].astype(str).str.strip() == 'BASK01']
    bask01_geom = bask01_ponto.iloc[0].geometry if len(bask01_ponto) > 0 else Point(-45.51929, -12.99832)

    # Build UGE records for GOUEST
    gouest_html = build_uge_html_info(
        nomedes="UHE ESTRELA",
        ins_id="GOUEST",
        vn=13.8,
        eqp_list=["GOUEST001", "GOUEST0UG02"],
        ido_list=["GOUEST_13P8_UG01", "GOUEST_13P8_UG02"],
        age_prop="HGG",
        age_oper="AIA",
        pot_total=48.4,
        comp_str="2 x 24.2 MW",
        dt_ent="Em Projeto",
        cos_id="N",
        tipo_rede="UDC",
        area_el="5GB"
    )
    gouest_record = {
        'ins_id': 'GOUEST'.ljust(6, ' '),
        'eqp_id': 'GOUEST001'.ljust(20, ' '),
        'potefe': 48.4,
        'label': 'Pot. Total = 48.4 MW (2 Ug)\n 2 x 24.2 MW',
        'info': gouest_html,
        'geometry': gouest_geom
    }

    # Build UGE records for BASK01
    bask01_html = build_uge_html_info(
        nomedes="Sykuá I",
        ins_id="BASK01",
        vn=13.8,
        eqp_list=["BASK010UG1"],
        ido_list=["BASK01_13P8_UG1"],
        age_prop="SFA",
        age_oper="SFA",
        pot_total=30.0,
        comp_str="1 x 30.0 MW",
        dt_ent="26/11/2010",
        cos_id="NE",
        tipo_rede="UDC",
        area_el="5BA"
    )
    bask01_record = {
        'ins_id': 'BASK01'.ljust(6, ' '),
        'eqp_id': 'BASK010UG1'.ljust(20, ' '),
        'potefe': 30.0,
        'label': 'Pot. Total = 30.0 MW (1 Ug)\n 1 x 30.0 MW',
        'info': bask01_html,
        'geometry': bask01_geom
    }

    # Remove existing GOUEST or BASK01 rows from gp_uge if present
    gdf_uge_clean = gdf_uge[~gdf_uge['ins_id'].astype(str).str.strip().isin(['GOUEST', 'BASK01'])].copy()

    # Append new records
    new_uge_df = gpd.GeoDataFrame([gouest_record, bask01_record], crs=gdf_uge.crs)
    gdf_uge_updated = pd.concat([gdf_uge_clean, new_uge_df], ignore_index=True)
    gdf_uge_updated = gpd.GeoDataFrame(gdf_uge_updated, crs=gdf_uge.crs)

    print(f"Saving updated 'gp_uge' layer. Total UGE count: {len(gdf_uge_updated)}")
    gdf_uge_updated.to_file(db_path, layer='gp_uge', driver='GPKG')

    # 2. Cleanup ponto_ins layer (Remove SCCISF, SEPSG, RN, None/empty)
    print("\n--- Cleaning up 'ponto_ins' layer ---")
    initial_ponto_count = len(gdf_ponto)
    
    # Identify invalid/unwanted ins_ids to remove
    to_remove = {'SCCISF', 'SEPSG', 'RN', 'NONE', '', 'NAN'}
    
    mask_keep = []
    for idx, row in gdf_ponto.iterrows():
        val = str(row['ins_id']).strip().upper()
        if pd.isna(row['ins_id']) or val in to_remove or val is None or row['ins_id'] is None:
            mask_keep.append(False)
        else:
            mask_keep.append(True)

    gdf_ponto_clean = gdf_ponto[mask_keep].copy()
    removed_count = initial_ponto_count - len(gdf_ponto_clean)
    print(f"ponto_ins: {initial_ponto_count} -> {len(gdf_ponto_clean)} (Removed {removed_count} features)")

    # Save clean ponto_ins
    gdf_ponto_clean.to_file(db_path, layer='ponto_ins', driver='GPKG')

    # Also clean gp_est if those removed ins_ids exist there
    print("\n--- Cleaning up 'gp_est' layer ---")
    gdf_est = gpd.read_file(db_path, layer='gp_est')
    initial_est_count = len(gdf_est)
    gdf_est_clean = gdf_est[~gdf_est['ins_id'].astype(str).str.strip().str.upper().isin(to_remove)].copy()
    print(f"gp_est: {initial_est_count} -> {len(gdf_est_clean)} (Removed {initial_est_count - len(gdf_est_clean)} features)")
    gdf_est_clean.to_file(db_path, layer='gp_est', driver='GPKG')

    print("\nSave complete!")

if __name__ == '__main__':
    run_updates()
