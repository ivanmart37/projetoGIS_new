import sys
import pandas as pd
from funcoes import abrir_cnxn

try:
    cnxn, s1, s2, s3, s4 = abrir_cnxn('ATHENA')
    # Use a broad query to see what's there
    query = f"SELECT ins_id, ido_ins, nomelongo FROM {s1}ins WHERE ido_ins LIKE 'PI%' OR ido_ins LIKE 'BA%'"
    df = pd.read_sql(query, cnxn)
    print("Found installations starting with PI or BA:")
    # Filter for exact matches or similar ones
    matches = df[df['ido_ins'].str.strip().isin(['PIBJE', 'PIELM', 'BABSD', 'BABJD', 'PEMNO'])]
    print(matches)
    
    print("\nSample of ido_ins with spaces:")
    print(df[df['ido_ins'].str.contains(' ')].head())
    
    cnxn.close()
except Exception as e:
    print(f"Error: {e}")
