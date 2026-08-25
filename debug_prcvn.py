import pandas as pd
from funcoes import abrir_cnxn

def debug_prcvn():
    cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
    
    # 1. Check INS
    print("--- Verificando Tabela INS ---")
    query_ins = "SELECT ins_id, nomelongo, val_latitude_sindat as lat, val_longitude_sindat as lon FROM ins WHERE ins_id LIKE 'PRCVN%'"
    df_ins = pd.read_sql(query_ins, cnxn)
    print(df_ins)
    
    if not df_ins.empty:
        ins_id = df_ins.iloc[0]['ins_id']
        # 2. Check EQP and filtering criteria
        print(f"\n--- Verificando Equipamentos para {ins_id} ---")
        query_eqp = f"""
        SELECT 
            e.eqp_id, e.tprede_id, e.dtdesativa, e.util_id, st.est_id, st.vn
        FROM eqp e
        INNER JOIN est st ON st.est_id = e.est_id_1
        WHERE st.ins_id = '{ins_id}'
        """
        df_eqp = pd.read_sql(query_eqp, cnxn)
        print(df_eqp)
        
        # Check criteria
        print("\n--- Verificação de Critérios ---")
        has_rede = df_eqp['tprede_id'].isin(['BAS', 'COM', 'UDC']).any()
        not_desativa = df_eqp[df_eqp['tprede_id'].isin(['BAS', 'COM', 'UDC'])]['dtdesativa'].isna().any()
        not_pou = (df_eqp[df_eqp['tprede_id'].isin(['BAS', 'COM', 'UDC'])]['util_id'] != 'POU').any()
        
        print(f"Possui Rede (BAS/COM/UDC): {has_rede}")
        print(f"Algum NO desativado: {not_desativa}")
        print(f"Algum NO 'POU': {not_pou}")
        
    cnxn.close()

if __name__ == "__main__":
    debug_prcvn()
