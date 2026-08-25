import pandas as pd
from funcoes import abrir_cnxn

def check_query_match():
    cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
    
    query = """
    SELECT 
        e.eqp_id AS EQP_ID,
        e.tprede_id,
        e.dtdesativa,
        e.est_id_2,
        e.util_id,
        e.tpeqp_id
    FROM eqp e
    INNER JOIN est st1 ON e.est_id_1 = st1.est_id
    INNER JOIN est st2 ON e.est_id_2 = st2.est_id
    INNER JOIN ins i1 ON st1.ins_id = i1.ins_id
    INNER JOIN ins i2 ON st2.ins_id = i2.ins_id
    WHERE e.tprede_id IN ('BAS', 'COM', 'UDC')
      AND e.dtdesativa IS NULL
      AND e.est_id_2 IS NOT NULL
      AND e.util_id NOT IN ('POU')
    """
    df = pd.read_sql(query, cnxn)
    
    ids_to_check = ['PRCBS-2UBR-1', 'PRCBS-2UMB-1']
    
    print("--- Verificando correspondência na query de sincronização ---")
    match = df[df['EQP_ID'].str.strip().isin(ids_to_check)]
    print(f"Total de registros na query original: {len(df)}")
    print(f"Registros correspondentes encontrados: {len(match)}")
    if not match.empty:
        print(match)
    else:
        print("Equipamentos NO encontrados pela query.")
        
        # Investigar por que no esto na query
        print("\nInvestigando causas da excluso...")
        query_invest = f"SELECT e.eqp_id, e.tprede_id, e.dtdesativa, e.est_id_2, e.util_id, st1.est_id as st1, st2.est_id as st2, i1.ins_id as i1, i2.ins_id as i2 FROM eqp e LEFT JOIN est st1 ON e.est_id_1 = st1.est_id LEFT JOIN est st2 ON e.est_id_2 = st2.est_id LEFT JOIN ins i1 ON st1.ins_id = i1.ins_id LEFT JOIN ins i2 ON st2.ins_id = i2.ins_id WHERE e.eqp_id IN ('PRCBS-2UBR-1', 'PRCBS-2UMB-1')"
        df_invest = pd.read_sql(query_invest, cnxn)
        print(df_invest)

    cnxn.close()

if __name__ == "__main__":
    check_query_match()
