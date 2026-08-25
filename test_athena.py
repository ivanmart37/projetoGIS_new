import pyodbc
import os
from dotenv import load_dotenv
from funcoes import abrir_cnxn
import pandas as pd

def test_connection():
    load_dotenv()
    print("Iniciando teste de conexão com Athena...")
    
    try:
        # Tenta abrir conexão com base='ATHENA'
        cnxn, s1, s2, s3, s4 = abrir_cnxn('ATHENA')
        print("Conexão aberta com sucesso!")
        print(f"Schemas detectados: {s1}, {s2}, {s3}, {s4}")
        
        # Tenta uma query simples
        # Como o schema já está em s1, s2, etc., vamos usar um deles
        # O usuário disse que mudou para GERCAD, então s1 deve ser 'GERCAD.'
        query = f"SELECT * FROM {s1}ins LIMIT 5"
        print(f"Executando query: {query}")
        
        df = pd.read_sql(query, cnxn)
        print("Dados recuperados com sucesso:")
        print(df.head())
        
        cnxn.close()
        print("Teste concluído com sucesso!")
        
    except Exception as e:
        print(f"Erro no teste: {str(e)}")

if __name__ == "__main__":
    test_connection()
