import os
import sqlite3
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from pyproj import Transformer
from funcoes import abrir_cnxn
from sync_installations import align_to_schema

def get_santo_antonio_mapped_ins(eqp_id, default_ins):
    eqp = str(eqp_id).strip()
    if 'ROUHSN5T912' in eqp or 'ROUHSN5T316' in eqp or 'ROUHSN5T720' in eqp or 'ROUHSN5T124' in eqp or 'ROUHSN5T528' in eqp or 'ROUHSN5T932' in eqp:
        return 'ROSNME'
    if 'ROUHSN53336' in eqp or 'ROUHSN53740' in eqp or 'ROUHSN54144' in eqp:
        return 'ROUSSA' # Green Group
    if 'ROUSSN5TR14' in eqp or 'ROUHSN5TR58' in eqp:
        return 'ROSNMD'
    if 'ROUHSN24547' in eqp or 'ROUHSN24850' in eqp:
        return 'ROSNLR'
    return default_ins

def create_rtree_triggers_and_extensions(conn, table_name, geom_column):
    cur = conn.cursor()
    # 1. Registrar em gpkg_extensions
    cur.execute("""
    INSERT OR REPLACE INTO gpkg_extensions (table_name, column_name, extension_name, definition, scope)
    VALUES (?, ?, 'gpkg_rtree_index', 'http://www.geopackage.org/spec120/#extension_rtree', 'write-only')
    """, (table_name, geom_column))
    
    # 2. Apagar triggers existentes se houver
    trigger_names = [
        f"rtree_{table_name}_{geom_column}_insert",
        f"rtree_{table_name}_{geom_column}_update1",
        f"rtree_{table_name}_{geom_column}_update2",
        f"rtree_{table_name}_{geom_column}_update3",
        f"rtree_{table_name}_{geom_column}_update4",
        f"rtree_{table_name}_{geom_column}_update5",
        f"rtree_{table_name}_{geom_column}_update6",
        f"rtree_{table_name}_{geom_column}_delete"
    ]
    for name in trigger_names:
        cur.execute(f"DROP TRIGGER IF EXISTS \"{name}\"")
        
    # 3. Criar triggers padrão GPKG
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_insert" AFTER INSERT ON "{table_name}"
    WHEN (new."{geom_column}" NOT NULL AND NOT ST_IsEmpty(NEW."{geom_column}"))
    BEGIN
      INSERT OR REPLACE INTO "rtree_{table_name}_{geom_column}" VALUES (NEW."fid", ST_MinX(NEW."{geom_column}"), ST_MaxX(NEW."{geom_column}"), ST_MinY(NEW."{geom_column}"), ST_MaxY(NEW."{geom_column}"));
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update1" AFTER UPDATE OF "{geom_column}" ON "{table_name}"
    WHEN OLD."fid" = NEW."fid" AND (NEW."{geom_column}" NOTNULL AND NOT ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" NOTNULL AND NOT ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      UPDATE "rtree_{table_name}_{geom_column}" SET minx = ST_MinX(NEW."{geom_column}"), maxx = ST_MaxX(NEW."{geom_column}"), miny = ST_MinY(NEW."{geom_column}"), maxy = ST_MaxY(NEW."{geom_column}") WHERE id = NEW."fid";
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update2" AFTER UPDATE OF "{geom_column}" ON "{table_name}"
    WHEN OLD."fid" = NEW."fid" AND (NEW."{geom_column}" NOTNULL AND NOT ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" ISNULL OR ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      INSERT INTO "rtree_{table_name}_{geom_column}" VALUES (NEW."fid", ST_MinX(NEW."{geom_column}"), ST_MaxX(NEW."{geom_column}"), ST_MinY(NEW."{geom_column}"), ST_MaxY(NEW."{geom_column}"));
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update3" AFTER UPDATE OF "{geom_column}" ON "{table_name}"
    WHEN OLD."fid" = NEW."fid" AND (NEW."{geom_column}" ISNULL OR ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" NOTNULL AND NOT ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = OLD."fid";
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update4" AFTER UPDATE ON "{table_name}"
    WHEN OLD."fid" != NEW."fid" AND (NEW."{geom_column}" NOTNULL AND NOT ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" NOTNULL AND NOT ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = OLD."fid";
      INSERT OR REPLACE INTO "rtree_{table_name}_{geom_column}" VALUES (NEW."fid", ST_MinX(NEW."{geom_column}"), ST_MaxX(NEW."{geom_column}"), ST_MinY(NEW."{geom_column}"), ST_MaxY(NEW."{geom_column}"));
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update5" AFTER UPDATE ON "{table_name}"
    WHEN OLD."fid" != NEW."fid" AND (NEW."{geom_column}" NOTNULL AND NOT ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" ISNULL OR ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      INSERT OR REPLACE INTO "rtree_{table_name}_{geom_column}" VALUES (NEW."fid", ST_MinX(NEW."{geom_column}"), ST_MaxX(NEW."{geom_column}"), ST_MinY(NEW."{geom_column}"), ST_MaxY(NEW."{geom_column}"));
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_update6" AFTER UPDATE ON "{table_name}"
    WHEN OLD."fid" != NEW."fid" AND (NEW."{geom_column}" ISNULL OR ST_IsEmpty(NEW."{geom_column}")) AND (OLD."{geom_column}" NOTNULL AND NOT ST_IsEmpty(OLD."{geom_column}"))
    BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = OLD."fid";
    END;
    """)
    
    cur.execute(f"""
    CREATE TRIGGER "rtree_{table_name}_{geom_column}_delete" AFTER DELETE ON "{table_name}"
    WHEN old."{geom_column}" NOT NULL
    BEGIN
      DELETE FROM "rtree_{table_name}_{geom_column}" WHERE id = OLD."fid";
    END;
    """)
    conn.commit()
    print(f"Triggers RTree criados e extensão registrada para a tabela '{table_name}'.")

def get_transformers_data(tpeqp='TR2'):
    """Busca TR2 ou TR3 com dados detalhados para o agrupamento."""
    print(f"Buscando dados de {tpeqp} no INBOUND...")
    cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
    
    table_name = tpeqp.lower()
    
    query = f"""
    SELECT 
        e.eqp_id, e.tpeqp_id, e.est_id_1, e.est_id_2, e.est_id_3,
        tr.numfas, tr.snpri,
        e.ido_ons, e.age_id_prop, e.age_id_oper,
        e.tprede_id, e.tpmalha_id, e.areareg_id, e.cos_id,
        COALESCE(ar.ido_areareg, 'N/A') as ido_areareg,
        CONVERT(VARCHAR, e.dtentrada, 103) as dtentrada, 
        e.id_centrooperacaoagente,
        COALESCE(ap.nomecurto, e.age_id_prop) as age_prop_nome,
        COALESCE(ao.nomecurto, e.age_id_oper) as age_oper_nome,
        TRIM(i1.ins_id) as ins_id,
        i1.nomedes as ins_nomedes,
        st1.vn as vn_1,
        st2.vn as vn_2,
        st3.vn as vn_3,
        TRIM(st1.ins_id) as ins_id_1,
        TRIM(st2.ins_id) as ins_id_2,
        TRIM(st3.ins_id) as ins_id_3
    FROM inbound.dbo.eqp e
    INNER JOIN inbound.dbo.{table_name} tr ON (e.eqp_id=tr.eqp_id AND e.tpeqp_id=tr.tpeqp_id)
    INNER JOIN inbound.dbo.est st1 ON e.est_id_1 = st1.est_id
    INNER JOIN inbound.dbo.est st2 ON e.est_id_2 = st2.est_id
    LEFT JOIN inbound.dbo.est st3 ON e.est_id_3 = st3.est_id
    INNER JOIN inbound.dbo.ins i1 ON st1.ins_id = i1.ins_id
    LEFT JOIN inbound.dbo.age ap ON e.age_id_prop = ap.age_id
    LEFT JOIN inbound.dbo.age ao ON e.age_id_oper = ao.age_id
    LEFT JOIN inbound.dbo.areareg ar ON (e.areareg_id = ar.areareg_id)
    WHERE e.dtdesativa IS NULL AND e.util_id LIKE '%T%' AND e.tpeqp_id = '{tpeqp}'
      AND st1.ins_id IN ('ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR')
    """
    df = pd.read_sql(query, cnxn)
    cnxn.close()
    return df

def generate_html_info(group_df):
    """Gera o HTML consolidado para o grupo de transformadores."""
    
    # Pega o primeiro registro para dados comuns como nome da instalação
    first = group_df.iloc[0]
    
    def agg_col(col_name):
        # Pega valores únicos não nulos, converte para string
        vals = group_df[col_name].dropna().unique()
        if len(vals) == 0: return ""
        return ", ".join([str(v) for v in vals])
    
    def map_malha(val):
        if str(val) == '1': return 'Sistêmica'
        if str(val) == '2': return 'Regional'
        if str(val) == '3': return 'Local'
        return str(val)

    # Agregação de potência para o label e para info
    potencias = group_df.groupby(['snpri', 'numfas']).size().reset_index(name='count')
    pot_str_list = []
    for _, p_row in potencias.iterrows():
        fase = " (1Φ)" if p_row['numfas'] == 1 else " (3Φ)" if p_row['numfas'] == 3 else ""
        qtd = int(p_row['count'])
        pot_str_list.append(f"{qtd}x {p_row['snpri']} MVA{fase}")
    label_potencia = "\n".join(pot_str_list)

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
    background-color: #2c3e50;
    color: white;
    text-align: center;
    padding: 10px;
    font-size: 14px;
    border-bottom: 2px solid #1a252f;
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
    <th colspan="2">{first['ins_nomedes']} - {first['tpeqp_id']} ({first['vn_1']}/{first['vn_2']} kV)</th>
  </tr>
  <tr><td class="rotulo">IDO ONS</td><td class="valor">{agg_col('ido_ons')}</td></tr>
  <tr><td class="rotulo">Age Proprietário</td><td class="valor">{agg_col('age_prop_nome')}</td></tr>
  <tr><td class="rotulo">Age Operador</td><td class="valor">{agg_col('age_oper_nome')}</td></tr>
  <tr><td class="rotulo">Potência</td><td class="valor">{label_potencia.replace('\n', '<br>')}</td></tr>
  <tr><td class="rotulo">Data Entrada</td><td class="valor">{agg_col('dtentrada')}</td></tr>
  <tr><td class="rotulo">COS</td><td class="valor">{agg_col('cos_id')}</td></tr>
  <tr><td class="rotulo">Tipo Rede</td><td class="valor">{agg_col('tprede_id')}</td></tr>
  <tr><td class="rotulo">Tipo Malha</td><td class="valor">{', '.join([map_malha(x) for x in group_df['tpmalha_id'].dropna().unique()])}</td></tr>
  <tr><td class="rotulo">Área Elétrica</td><td class="valor">{agg_col('ido_areareg')}</td></tr>
  <tr><td class="rotulo">COS agente</td><td class="valor">{agg_col('id_centrooperacaoagente')}</td></tr>
</table>
"""
    return label_potencia, html

def create_layer_tr(tpeqp, overlap_keys=None):
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    df = get_transformers_data(tpeqp)
    if df.empty:
        print(f"Nenhum {tpeqp} encontrado.")
        return

    print(f"Lendo Pátios para posicionar {tpeqp}...")
    gdf_patios = gpd.read_file(db_path, layer='gp_est')
    gdf_patios['ins_id_pad'] = gdf_patios['ins_id'].apply(lambda x: str(x).strip().ljust(6, ' ') if pd.notna(x) else x)
    
    # Criar dicionário rápido de pátios (ins_id, vn) -> geometry
    patios_geom = {}
    for _, row in gdf_patios.iterrows():
        if row.geometry and not row.geometry.is_empty:
            patios_geom[(row['ins_id_pad'], float(row['vn']))] = row.geometry

    # Override ins_id for Santo Antonio
    df['ins_id'] = df.apply(lambda r: get_santo_antonio_mapped_ins(r['eqp_id'], r['ins_id']), axis=1)
    df['ins_id_pad'] = df['ins_id'].apply(lambda x: str(x).strip().ljust(6, ' '))
    
    def get_active_vns(row):
        ins_id_pad = row['ins_id_pad'].strip()
        active = []
        for col_idx, col in enumerate(['vn_1', 'vn_2', 'vn_3'], start=1):
            vn = row[col]
            if pd.notna(vn):
                # Rule #3: For MGUSFU, disregard tertiary winding (which is 13.8 kV and doesn't have UGE)
                if ins_id_pad == 'MGUSFU' and col == 'vn_3':
                    continue
                term_ins_col = f'ins_id_{col_idx}'
                term_ins = str(row[term_ins_col]).strip() if pd.notna(row[term_ins_col]) else ins_id_pad
                if ins_id_pad.strip() in ['ROSNME', 'ROSNMD', 'ROSNLR', 'ROUSSA'] and float(vn) > 69.0:
                    term_ins = ins_id_pad.strip()
                term_ins_pad = term_ins.ljust(6, ' ')
                if (term_ins_pad, float(vn)) in patios_geom:
                    active.append(float(vn))
        return sorted(list(set(active)))

    df['active_vns'] = df.apply(get_active_vns, axis=1)
    df['num_active'] = df['active_vns'].apply(len)

    # Emitir avisos detalhados para auditoria de dados
    df_invalid = df[df['num_active'] < 2]
    if not df_invalid.empty:
        print(f"\n[AVISO AUDITORIA] Encontrados {tpeqp} com menos de 2 pátios ativos mapeados no GeoPackage:")
        for idx, r in df_invalid.iterrows():
            all_vns = [r[col] for col in ['vn_1', 'vn_2', 'vn_3'] if pd.notna(r[col])]
            print(f"  - Eqp: {r['eqp_id'].strip()} na Instalação: '{r['ins_id'].strip()}' com tensões {all_vns} mas apenas {r['num_active']} pátio(s) correspondente(s) no GPKG.")
        print()

    df_valid = df[df['num_active'] >= 2].copy()
    
    out_features = []
    
    transformer_to_m = Transformer.from_crs("EPSG:4674", "EPSG:3857", always_xy=True)
    transformer_to_deg = Transformer.from_crs("EPSG:3857", "EPSG:4674", always_xy=True)
    
    df_valid['active_vns_tuple'] = df_valid['active_vns'].apply(tuple)
    grouped = df_valid.groupby(['ins_id_pad', 'active_vns_tuple'])
    
    for (ins_id, active_vns_tuple), group in grouped:
        first_row = group.iloc[0]
        p_points = []
        for vn in active_vns_tuple:
            term_ins = ins_id.strip()
            for col_idx, col in enumerate(['vn_1', 'vn_2', 'vn_3'], start=1):
                if pd.notna(first_row[col]) and float(first_row[col]) == float(vn):
                    term_ins_col = f'ins_id_{col_idx}'
                    term_ins = str(first_row[term_ins_col]).strip() if pd.notna(first_row[term_ins_col]) else term_ins
                    break
            if ins_id.strip() in ['ROSNME', 'ROSNMD', 'ROSNLR', 'ROUSSA'] and float(vn) > 69.0:
                term_ins = ins_id.strip()
            term_ins_pad = term_ins.ljust(6, ' ')
            p_points.append(patios_geom[(term_ins_pad, vn)])
        
        # Calcular ponto médio (centro do trafo) em metros
        coords_m = [transformer_to_m.transform(p.x, p.y) for p in p_points]
        cx_m = sum(c[0] for c in coords_m) / len(coords_m)
        cy_m = sum(c[1] for c in coords_m) / len(coords_m)
        
        # Se for TR2 e houver sobreposição ativa com TR3, desloca 20m perpendicularmente (+90 graus)
        active_high = max(active_vns_tuple)
        active_low = min(active_vns_tuple)
        if tpeqp == 'TR2' and overlap_keys and (ins_id.strip(), float(active_high), float(active_low)) in overlap_keys and len(coords_m) == 2:
            x1_m, y1_m = coords_m[0]
            x2_m, y2_m = coords_m[1]
            dx = x2_m - x1_m
            dy = y2_m - y1_m
            dist = (dx**2 + dy**2)**0.5
            if dist > 0:
                ux = dx / dist
                uy = dy / dist
                # Rotacionado +90 graus: (-uy, ux)
                perpx = -uy
                perpy = ux
                cx_m = cx_m + 20.0 * perpx
                cy_m = cy_m + 20.0 * perpy
        
        rx, ry = transformer_to_deg.transform(cx_m, cy_m)
        geom = Point(rx, ry)
            
        label, html = generate_html_info(group)
        
        # Agrega numfas único, tprede único
        numfas = group['numfas'].dropna().unique()
        numfas_val = numfas[0] if len(numfas) > 0 else None
        
        # Agrega os eqp_ids de transformadores em paralelo - mantendo o menor (ordenado), com tamanho fixo 20
        raw_ids = sorted(group['eqp_id'].dropna().astype(str).str.strip().unique())
        first_eqp_id = raw_ids[0]
        eqp_id_val = first_eqp_id.ljust(20, ' ')
        
        out_features.append({
            'ins_id': ins_id.strip(),
            'tpeqp_id': tpeqp,
            'eqp_id': eqp_id_val,
            'vn_high': active_high,
            'vn_low': active_low,
            'label': label,
            'info': html,
            'numfas': numfas_val,
            'geometry': geom
        })
        
    # Também processamos os de 1 pátio ativo apenas como fallback (geom = pátio), mas sem conectores
    df_fallback = df[df['num_active'] == 1].copy()
    if not df_fallback.empty:
        df_fallback['active_vns_tuple'] = df_fallback['active_vns'].apply(tuple)
        grouped_fb = df_fallback.groupby(['ins_id_pad', 'active_vns_tuple'])
        for (ins_id, active_vns_tuple), group in grouped_fb:
            vn = active_vns_tuple[0]
            geom = patios_geom[(ins_id, vn)]
            
            label, html = generate_html_info(group)
            
            numfas = group['numfas'].dropna().unique()
            numfas_val = numfas[0] if len(numfas) > 0 else None
            
            raw_ids = sorted(group['eqp_id'].dropna().astype(str).str.strip().unique())
            first_eqp_id = raw_ids[0]
            eqp_id_val = first_eqp_id.ljust(20, ' ')
            
            out_features.append({
                'ins_id': ins_id.strip(),
                'tpeqp_id': tpeqp,
                'eqp_id': eqp_id_val,
                'vn_high': vn,
                'vn_low': vn,
                'label': label,
                'info': html,
                'numfas': numfas_val,
                'geometry': geom
            })
        
    layer_name = 'gp_tr2' if tpeqp == 'TR2' else 'gp_tr3'
    if out_features:
        gdf_tr = gpd.GeoDataFrame(out_features, geometry='geometry', crs="EPSG:4674")
        
        # Forçar mesclagem com a camada existente para preservar outras instalações
        santo_antonio_ins = ['ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR']
        print(f"Mesclando resultados de Santo Antônio com a camada existente para '{layer_name}'...")
        try:
            gdf_old = gpd.read_file(db_path, layer=layer_name)
            gdf_old['ins_id_strip'] = gdf_old['ins_id'].astype(str).str.strip()
            gdf_others = gdf_old[~gdf_old['ins_id_strip'].isin(santo_antonio_ins)]
            gdf_others = gdf_others.drop(columns=['ins_id_strip'])
            gdf_combined = pd.concat([gdf_others, gdf_tr], ignore_index=True)
        except Exception as e:
            print(f"Não foi possível ler camada antiga {layer_name}: {e}. Criando nova.")
            gdf_combined = gdf_tr
            
        gdf_save = align_to_schema(gdf_combined, layer_name, db_path)
        
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        
        def drop_layer(l_name):
            try: cur.execute(f"DROP TABLE {l_name}")
            except: pass
            try: cur.execute(f"DELETE FROM gpkg_contents WHERE table_name='{l_name}'")
            except: pass
            try: cur.execute(f"DELETE FROM gpkg_geometry_columns WHERE table_name='{l_name}'")
            except: pass
            try: cur.execute(f"DELETE FROM gpkg_ogr_contents WHERE table_name='{l_name}'")
            except: pass
            try: cur.execute(f"DELETE FROM gpkg_data_columns WHERE table_name='{l_name}'")
            except: pass
            try: cur.execute(f"DELETE FROM gpkg_extensions WHERE table_name='{l_name}'")
            except: pass
            conn.commit()
            
        drop_layer(layer_name)
        conn.close()
        gdf_save.to_file(db_path, layer=layer_name, driver="GPKG")
        print(f"Sucesso! {len(gdf_save)} grupos de {layer_name} gravados.")
        
        # Recriar triggers e registrar extensão para TR2 / TR3
        try:
            print(f"Populando índice RTree para {layer_name}...")
            conn_idx = sqlite3.connect(db_path)
            cur_idx = conn_idx.cursor()
            trigger_names = [
                f"rtree_{layer_name}_geom_insert",
                f"rtree_{layer_name}_geom_update1",
                f"rtree_{layer_name}_geom_update2",
                f"rtree_{layer_name}_geom_update3",
                f"rtree_{layer_name}_geom_update4",
                f"rtree_{layer_name}_geom_update5",
                f"rtree_{layer_name}_geom_update6",
                f"rtree_{layer_name}_geom_delete"
            ]
            for name in trigger_names:
                cur_idx.execute(f"DROP TRIGGER IF EXISTS \"{name}\"")
            conn_idx.commit()
            
            cur_idx.execute(f"DELETE FROM rtree_{layer_name}_geom")
            conn_idx.commit()
            
            cur_idx.execute(f"SELECT fid FROM {layer_name} ORDER BY fid")
            fids = [r[0] for r in cur_idx.fetchall()]
            
            records_to_insert = []
            for idx, fid in enumerate(fids):
                if idx < len(gdf_save):
                    geom = gdf_save.iloc[idx]['geometry']
                    if geom is not None and not geom.is_empty:
                        minx, miny, maxx, maxy = geom.bounds
                        records_to_insert.append((fid, minx, miny, maxx, maxy))
            
            if records_to_insert:
                cur_idx.executemany(f"""
                    INSERT OR REPLACE INTO rtree_{layer_name}_geom (id, minx, maxx, miny, maxy)
                    VALUES (?, ?, ?, ?, ?)
                """, records_to_insert)
                conn_idx.commit()
                print(f"[OK] Indice espacial rtree_{layer_name}_geom reconstruido com {len(records_to_insert)} registros.")
                
            create_rtree_triggers_and_extensions(conn_idx, layer_name, 'geom')
            conn_idx.close()
        except Exception as e:
            print(f"Erro ao criar triggers RTree para {layer_name}: {e}")
    else:
        print(f"Não foi possível gerar geomatrias para {tpeqp}.")

def main():
    import shutil
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    backup_path = 'gis_database_backup_before_tr.gpkg'
    
    # 1. Backup preventivo
    print(f"Fazendo backup preventivo de {db_path} para {backup_path}...")
    try:
        shutil.copy2(db_path, backup_path)
        print("Backup concluído com sucesso!")
    except Exception as e:
        print(f"Erro ao fazer backup: {e}")
        return

    print("Identificando transformadores TR2 e TR3 com sobreposições de pátios no INBOUND...")
    try:
        cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
        query_overlap = """
        SELECT e.eqp_id, TRIM(i1.ins_id) as ins_id, e.tpeqp_id, 
               st1.vn as vn_1, st2.vn as vn_2, st3.vn as vn_3,
               TRIM(st1.ins_id) as ins_id_1,
               TRIM(st2.ins_id) as ins_id_2,
               TRIM(st3.ins_id) as ins_id_3
        FROM inbound.dbo.eqp e
        INNER JOIN inbound.dbo.est st1 ON e.est_id_1 = st1.est_id
        INNER JOIN inbound.dbo.est st2 ON e.est_id_2 = st2.est_id
        LEFT JOIN inbound.dbo.est st3 ON e.est_id_3 = st3.est_id
        INNER JOIN inbound.dbo.ins i1 ON st1.ins_id = i1.ins_id
        WHERE e.dtdesativa IS NULL AND e.util_id LIKE '%T%' AND e.tpeqp_id IN ('TR2', 'TR3')
          AND st1.ins_id IN ('ROUSSA', 'ROSNME', 'ROSNMD', 'ROSNLR')
        """
        df_overlap = pd.read_sql(query_overlap, cnxn)
        cnxn.close()
        
        # Usar pátios reais do GPKG para identificar sobreposição ativa
        db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
        gdf_patios = gpd.read_file(db_path, layer='gp_est')
        patios_set = set(zip(gdf_patios['ins_id'].str.strip(), gdf_patios['vn'].astype(float)))
        
        # Override ins_id for Santo Antonio
        df_overlap['ins_id'] = df_overlap.apply(lambda r: get_santo_antonio_mapped_ins(r['eqp_id'], r['ins_id']), axis=1)
        df_overlap['ins_id'] = df_overlap['ins_id'].str.strip()
        
        def get_active_vns_overlap(row):
            ins_id = row['ins_id'].strip()
            active = []
            for col_idx, col in enumerate(['vn_1', 'vn_2', 'vn_3'], start=1):
                vn = row[col]
                if pd.notna(vn):
                    if ins_id == 'MGUSFU' and col == 'vn_3':
                        continue
                    term_ins_col = f'ins_id_{col_idx}'
                    term_ins = str(row[term_ins_col]).strip() if pd.notna(row[term_ins_col]) else ins_id
                    if ins_id.strip() in ['ROSNME', 'ROSNMD', 'ROSNLR', 'ROUSSA'] and float(vn) > 69.0:
                        term_ins = ins_id.strip()
                    if (term_ins, float(vn)) in patios_set:
                        active.append(float(vn))
            return sorted(list(set(active)))
            
        df_overlap['active_vns'] = df_overlap.apply(get_active_vns_overlap, axis=1)
        df_overlap['num_active'] = df_overlap['active_vns'].apply(len)
        
        df_tr_valid = df_overlap[df_overlap['num_active'] >= 2].copy()
        df_tr_valid['active_high'] = df_tr_valid['active_vns'].apply(max)
        df_tr_valid['active_low'] = df_tr_valid['active_vns'].apply(min)
        
        df_tr2 = df_tr_valid[df_tr_valid['tpeqp_id'] == 'TR2']
        df_tr3 = df_tr_valid[df_tr_valid['tpeqp_id'] == 'TR3']
        
        keys_tr2 = set(zip(df_tr2['ins_id'], df_tr2['active_high'].astype(float), df_tr2['active_low'].astype(float)))
        keys_tr3 = set(zip(df_tr3['ins_id'], df_tr3['active_high'].astype(float), df_tr3['active_low'].astype(float)))
        overlap_keys = keys_tr2.intersection(keys_tr3)
        print(f"Identificados {len(overlap_keys)} pares de pátios com sobreposição ativa entre TR2 e TR3.")
    except Exception as e:
        print(f"Erro ao identificar sobreposições: {e}")
        overlap_keys = set()
        
    create_layer_tr('TR2', overlap_keys)
    create_layer_tr('TR3', overlap_keys)

if __name__ == "__main__":
    main()
