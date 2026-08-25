import pandas as pd
from funcoes import abrir_cnxn

def debug_cascavel():
    cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
    
    # 1. Search for CASCAVEL in nomelongo
    print("--- Buscando 'CASCAVEL' no Nome Longo ---")
    query = "SELECT ins_id, nomelongo, val_latitude_sindat as lat, val_longitude_sindat as lon FROM ins WHERE nomelongo LIKE '%CASCAVEL%'"
    df = pd.read_sql(query, cnxn)
    print(df)
    
    # 2. Check equipments for PRCVN specifically
    print("\n--- Verificando Equipamentos para ins_id 'PRCVN' ---")
    query_eqp = """
    SELECT 
        e.eqp_id, e.tprede_id, e.dtdesativa, e.util_id, st.est_id
    FROM eqp e
    INNER JOIN est st ON st.est_id = e.est_id_1
    WHERE TRIM(st.ins_id) = 'PRCVN'
    """
    df_eqp = pd.read_sql(query_eqp, cnxn)
    print(df_eqp)

    cnxn.close()

if __name__ == "__main__":
    debug_cascavel()
