import os
import sqlite3
import geopandas as gpd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# Carregar variáveis de ambiente (.env) usando caminho absoluto
load_dotenv(r"c:\desenvolvimento\ProjetoGis\.env")

def migrate_and_optimize(log_callback=print):
    db_path = "gis_database.gpkg"
    supabase_url = os.getenv("SUPABASE_DB_URL")
    
    if not supabase_url:
        log_callback("[ERRO] A variável SUPABASE_DB_URL não está definida no arquivo .env!")
        return False

    # Para comandos DDL e alteração de proprietário/RLS no Supabase, garantir a porta 5432 (Session Mode)
    if ":6543/" in supabase_url:
        supabase_url = supabase_url.replace(":6543/", ":5432/")

    log_callback("--- Passo 1: Conectando ao Supabase (Modo Administração) ---")
    try:
        engine = create_engine(supabase_url)
        with engine.begin() as connection:
            log_callback("[OK] Conectado ao Supabase!")
            log_callback("Ativando extensão PostGIS...")
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
    except Exception as e:
        log_callback(f"[ERRO] Falha de conexão: {e}")
        return False

    layers = [
        'gp_conectores', 'gp_est', 'gp_tr2', 'gp_tr3', 'gp_uge',
        'ldc', 'ltr', 'poligono_ins', 'ponto_ins',
        'linha_de_transmissao', 'subestacao', 'trecho_subterraneo'
    ]
    geom_types = {
        'gp_conectores': 'LineString',
        'gp_est': 'Point',
        'gp_tr2': 'Point',
        'gp_tr3': 'Point',
        'gp_uge': 'Point',
        'ldc': 'LineString',
        'ltr': 'MultiLineString',
        'poligono_ins': 'Polygon',
        'ponto_ins': 'Point',
        'linha_de_transmissao': 'MultiLineString',
        'subestacao': 'Polygon',
        'trecho_subterraneo': 'LineString'
    }

    log_callback("\n--- Passo 2: Sincronizando Camadas (Local -> Supabase) ---")
    for layer in layers:
        log_callback(f"\nProcessando camada: {layer}...")
        try:
            # 1. Ler arquivo local
            if not os.path.exists(db_path):
                log_callback(f"  [ERRO] Base local {db_path} não encontrada.")
                return False
                
            gdf = gpd.read_file(db_path, layer=layer)
            log_callback(f"  Registros encontrados localmente: {len(gdf)}")
            
            # 2. Ajustar nome da coluna de geometria para 'geometry'
            if 'geom' in gdf.columns:
                gdf = gdf.rename(columns={'geom': 'geometry'}).set_geometry('geometry')
                
            # 3. Remover a coluna 'fid' se existir para deixar o SERIAL do Postgres gerar
            if 'fid' in gdf.columns:
                gdf = gdf.drop(columns=['fid'])

            # 4. Upload para o Supabase
            log_callback("  Enviando para o Supabase...")
            gdf.to_postgis(
                name=layer,
                con=engine,
                schema='public',
                if_exists='replace',
                index=False
            )
            log_callback(f"  [OK] Camada '{layer}' enviada.")
            
            # 5. Adicionar fid SERIAL PRIMARY KEY
            log_callback("  Adicionando chave primária fid...")
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE {layer} ADD COLUMN fid SERIAL PRIMARY KEY;"))
            
            # 6. Ajustar tipo geométrico específico e SRID (4674)
            gtype = geom_types[layer]
            log_callback(f"  Tipando geometria como geometry({gtype}, 4674)...")
            with engine.begin() as connection:
                connection.execute(text(f"""
                    ALTER TABLE {layer} 
                    ALTER COLUMN geometry TYPE geometry({gtype}, 4674) 
                    USING geometry::geometry({gtype}, 4674);
                """))
                
            # 6b. Ativar Row-Level Security (RLS) e Criar Políticas de Acesso Público
            log_callback("  Ativando RLS e configurando políticas de acesso público...")
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE {layer} ENABLE ROW LEVEL SECURITY;"))
                connection.execute(text(f"ALTER TABLE {layer} OWNER TO postgres;"))
                connection.execute(text(f'DROP POLICY IF EXISTS "Allow_public_select" ON {layer};'))
                connection.execute(text(f'CREATE POLICY "Allow_public_select" ON {layer} FOR SELECT USING (true);'))
                connection.execute(text(f'DROP POLICY IF EXISTS "Allow_public_all" ON {layer};'))
                connection.execute(text(f'CREATE POLICY "Allow_public_all" ON {layer} FOR ALL USING (true);'))
                connection.execute(text(f"GRANT ALL ON {layer} TO anon, authenticated, service_role, postgres;"))
                connection.execute(text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO anon, authenticated, service_role;"))
                
            # 7. Criar índices de busca
            log_callback("  Criando índices de busca de atributos...")
            with engine.begin() as connection:
                # Índice para ins_id
                if layer in ['gp_conectores', 'gp_est', 'gp_tr2', 'gp_tr3', 'gp_uge', 'poligono_ins', 'ponto_ins', 'subestacao']:
                    connection.execute(text(f"CREATE INDEX IF NOT EXISTS idx_{layer}_ins_id ON {layer} (ins_id);"))
                # Índice para eqp_id
                if layer in ['gp_conectores', 'gp_est', 'gp_tr2', 'gp_tr3', 'gp_uge', 'ldc', 'ltr', 'linha_de_transmissao']:
                    connection.execute(text(f"CREATE INDEX IF NOT EXISTS idx_{layer}_eqp_id ON {layer} (eqp_id);"))
                # Índices para ins_de_id / ins_para_id
                if layer in ['ldc', 'ltr']:
                    connection.execute(text(f"CREATE INDEX IF NOT EXISTS idx_{layer}_ins_de_id ON {layer} (ins_de_id);"))
                    connection.execute(text(f"CREATE INDEX IF NOT EXISTS idx_{layer}_ins_para_id ON {layer} (ins_para_id);"))
                if layer == 'linha_de_transmissao':
                    connection.execute(text(f'CREATE INDEX IF NOT EXISTS "idx_{layer}_INS_ID_DE" ON {layer} ("INS_ID_DE");'))
                    connection.execute(text(f'CREATE INDEX IF NOT EXISTS "idx_{layer}_INS_ID_PARA" ON {layer} ("INS_ID_PARA");'))
                    
            log_callback(f"  [OK] Camada '{layer}' totalmente processada e indexada!")

        except Exception as e:
            log_callback(f"  [ERRO] Falha ao processar camada '{layer}': {e}")
            return False

    log_callback("\n[SUCESSO] Supabase atualizado e otimizado com sucesso!")
    return True

if __name__ == "__main__":
    migrate_and_optimize()
