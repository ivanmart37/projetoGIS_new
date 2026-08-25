import pandas as pd
from funcoes import abrir_cnxn

def debug_missing_lines():
    cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
    
    ids = ['PRCBS-2UBR-1', 'PRCBS-2UMB-1']
    
    # Check eqp table
    print("--- Verificando Tabela EQP ---")
    query_eqp = f"SELECT eqp_id, tprede_id, dtdesativa, est_id_1, est_id_2, util_id, tpeqp_id FROM eqp WHERE eqp_id IN ({','.join([f'{chr(39)}{i}{chr(39)}' for i in ids])})"
    df_eqp = pd.read_sql(query_eqp, cnxn)
    print(df_eqp)
    
    if not df_eqp.empty:
        # Check est and ins for coordinates
        print("\n--- Verificando Terminais (Estações e Instalações) ---")
        for idx, row in df_eqp.iterrows():
            print(f"\nEquipamento: {row['eqp_id']}")
            est1 = row['est_id_1']
            est2 = row['est_id_2']
            
            if est1 and est2:
                query_coords = f"""
                SELECT 
                    e.est_id, e.ins_id, i.val_latitude_sindat as lat, i.val_longitude_sindat as lon
                FROM est e
                INNER JOIN ins i ON e.ins_id = i.ins_id
                WHERE e.est_id IN ('{est1}', '{est2}')
                """
                df_coords = pd.read_sql(query_coords, cnxn)
                print(df_coords)
            else:
                print(f"Aviso: est_id_2 é nulo para {row['eqp_id']}")

    cnxn.close()

if __name__ == "__main__":
    debug_missing_lines()
