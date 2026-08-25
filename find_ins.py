import pandas as pd
from funcoes import abrir_cnxn

def find_curitiba():
    cnxn, _, _, _, _ = abrir_cnxn('INBOUND')
    
    # 1. Search for CURITIBA in nomelongo
    print("--- Buscando 'CURITIBA' no Nome Longo ---")
    query = "SELECT ins_id, nomelongo FROM ins WHERE nomelongo LIKE '%CURITIBA%'"
    df = pd.read_sql(query, cnxn)
    print(df)
    
    # 2. Search for any PR... in ins_id
    print("\n--- Buscando 'PR%' no ins_id (Top 20) ---")
    query_pr = "SELECT TOP 20 ins_id, nomelongo FROM ins WHERE ins_id LIKE 'PR%'"
    df_pr = pd.read_sql(query_pr, cnxn)
    print(df_pr)

    cnxn.close()

if __name__ == "__main__":
    find_curitiba()
