import sys
sys.path.append('.')
import os
import pandas as pd
import sqlite3
from db_utils import get_sql_server_connection

def import_eqp():
    db_path = os.getenv('LOCAL_DB_PATH', 'gis_database.gpkg')
    print("Conectando ao SQL Server Inbound...")
    try:
        conn, schemas = get_sql_server_connection('INBOUND')
        schema = schemas[1] # dbo
        
        # Consulta otimizada trazendo apenas as colunas necessárias para União
        query = f"""
        SELECT 
            eqp_id,
            tpeqp_id,
            tprede_id,
            util_id,
            ido_ons
        FROM {schema}eqp
        WHERE tpeqp_id NOT IN ('CNC', 'FIL', 'CAR')
          AND tprede_id NOT IN ('FIC', 'SIM')
          AND util_id LIKE '%T%'
          AND dtdesativa IS NULL
        """
        print("Buscando dados da tabela eqp (filtrados)...")
        df = pd.read_sql(query, conn)
        conn.close()
        
        # Padronização obrigatória conforme Regras de Topologia GIS: eqp_id char(20)
        print("Padronizando identificadores para char(20)...")
        df['eqp_id'] = df['eqp_id'].astype(str).apply(lambda x: x.strip().ljust(20, ' '))
        
        print(f"Carregados {len(df)} registros. Gravando no GeoPackage local...")
        
        # Como o GeoPackage (.gpkg) é um banco SQLite, podemos gravar diretamente
        db_conn = sqlite3.connect(db_path)
        df.to_sql('eqp_filtrada', db_conn, if_exists='replace', index=False)
        db_conn.close()
        
        print("Sucesso! Tabela 'eqp_filtrada' salva no GeoPackage local.")
        
    except Exception as e:
        print("Erro ao importar tabela eqp:", e)

if __name__ == "__main__":
    import_eqp()
