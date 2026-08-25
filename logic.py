from rapidfuzz import process, fuzz
import pandas as pd
import re

def fuzzy_match_installations(acad_names, inbound_df, threshold=95):
    """
    Matches AutoCAD names with inbound database names using fuzzy matching.
    acad_names: List of dicts with 'name', 'x', 'y'
    inbound_df: DataFrame from inbound.dbo.ins with 'nomedes', 'ido_ins', 'tp_ins', 'ins_id'
    """
    results = []
    failed_matches = []
    
    inbound_names = inbound_df['nomedes'].tolist()
    
    for item in acad_names:
        name = item['name']
        # RapidFuzz extractOne find the best match
        match = process.extractOne(name, inbound_names, scorer=fuzz.WRatio)
        
        if match and match[1] >= threshold:
            matched_name = match[0]
            matched_row = inbound_df[inbound_df['nomedes'] == matched_name].iloc[0]
            
            results.append({
                'name_acad': name,
                'name_inbound': matched_name,
                'similarity': match[1],
                'x': item['x'],
                'y': item['y'],
                'ido_ins': matched_row['ido_ins'],
                'tp_ins': matched_row['tp_ins'],
                'ins_id': matched_row['ins_id']
            })
        else:
            failed_matches.append({
                'name_acad': name,
                'similarity': match[1] if match else 0,
                'x': item['x'],
                'y': item['y']
            })
            
    return pd.DataFrame(results), pd.DataFrame(failed_matches)

def construct_lt_ido(ins_de_ido, ins_para_ido, tensao, circuito):
    """
    Constructs the LT IDO string.
    Example: MGARI2_500_LTBARDE_N4
    """
    return f"{ins_de_ido}_{tensao}_LT{ins_para_ido}_{circuito}"

def find_lt_in_db(ins_de_ido, ins_para_ido, tensao, circuito, eqp_df):
    """
    Tries to find the LT by its IDO, trying both directions if necessary.
    """
    ido1 = construct_lt_ido(ins_de_ido, ins_para_ido, tensao, circuito)
    ido2 = construct_lt_ido(ins_para_ido, ins_de_ido, tensao, circuito)
    
    match = eqp_df[eqp_df['ido_ons'] == ido1]
    if not match.empty:
        return match.iloc[0], False # False = not swapped
    
    match = eqp_df[eqp_df['ido_ons'] == ido2]
    if not match.empty:
        return match.iloc[0], True # True = swapped
        
    return None, None

def match_lines_to_installations(lines, df_matched, max_distance=50):
    """
    Finds which installations (from df_matched) are connected by which lines.
    lines: List of lines from AutoCAD.
    df_matched: DataFrame of matched installations (must have x, y).
    max_distance: Maximum distance to consider a point 'near' an installation.
    """
    matched_lts = []
    
    for line in lines:
        start_pt = line['start']
        end_pt = line['end']
        
        # Find nearest installation to start point
        dist_start = ((df_matched['x'] - start_pt[0])**2 + (df_matched['y'] - start_pt[1])**2)**0.5
        nearest_start_idx = dist_start.idxmin()
        min_dist_start = dist_start.min()
        
        # Find nearest installation to end point
        dist_end = ((df_matched['x'] - end_pt[0])**2 + (df_matched['y'] - end_pt[1])**2)**0.5
        nearest_end_idx = dist_end.idxmin()
        min_dist_end = dist_end.min()
        
        if min_dist_start <= max_distance and min_dist_end <= max_distance:
            ins_de = df_matched.loc[nearest_start_idx]
            ins_para = df_matched.loc[nearest_end_idx]
            
            if ins_de['ido_ins'] != ins_para['ido_ins']:
                matched_lts.append({
                    'ins_de_name': ins_de['name_acad'],
                    'ins_de_ido': ins_de['ido_ins'],
                    'ins_para_name': ins_para['name_acad'],
                    'ins_para_ido': ins_para['ido_ins'],
                    'line_layer': line['layer'],
                    'tension': line.get('tension'),
                    'dist_de': min_dist_start,
                    'dist_para': min_dist_end
                })
                
    return pd.DataFrame(matched_lts)
