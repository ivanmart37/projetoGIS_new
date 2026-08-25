import streamlit as st
import pandas as pd
import os
from funcoes import obter_dados_instalacoes, isolar_instalacoes
from db_utils import process_geojson_installations, update_gis_with_geometries
st.set_page_config(layout="wide", page_title="Pré-visualização BDT", page_icon="📊")
st.title("Pré-visualização de Instalações BDT")

st.sidebar.info("Para visualizar o mapa, acesse a página **Mapa Interativo** no menu lateral.")

st.sidebar.divider()
st.sidebar.header("📍 Sincronização Espacial")
geojson_path = st.sidebar.text_input(
    "Caminho do GeoJSON (Polígonos)", 
    value=os.path.join("GISjeosonSGBDIT", "Subestação.geojson")
)

if st.sidebar.button("Sincronizar Polígonos & Centroides"):
    if not os.path.exists(geojson_path):
        st.sidebar.error("Arquivo GeoJSON não encontrado!")
    else:
        with st.spinner("Sincronizando geometrias..."):
            try:
                # 1. Processar GeoJSON
                gdf_polygons = process_geojson_installations(geojson_path)
                # st.write(gdf_polygons.columns)

                # 2. Atualizar GeoPackage
                count = update_gis_with_geometries(gdf_polygons)
                st.write(count)
                if count > 0:
                    st.sidebar.success(f"Sucesso! {count} instalações atualizadas com centroides oficiais.")
                else:
                    st.sidebar.warning("Processamento concluído, mas nenhuma instalação foi atualizada (verifique os IDs).")
                
                st.sidebar.info("A camada 'poligono_ins' foi adicionada/atualizada no GeoPackage.")
            except Exception as e:
                st.sidebar.error(f"Erro na sincronização: {e}")

@st.cache_data
def load_data():
    df = obter_dados_instalacoes(base='INBOUND', versao='LT')
    return df

def main():
    with st.spinner("Carregando dados da BDT..."):
        df_raw = load_data()

    st.subheader("Dados Brutos (Equipamentos/Estações)")
    st.write(f"Total de registros: {len(df_raw)}")
    st.data_editor(df_raw, key='df_raw', width='stretch', hide_index=True)

    st.divider()
    
    col1, col2 = st.columns([1, 4])
    with col1:
        st.subheader("Visualização")
        
        if st.button("Carregar Mapa (Base Local)"):
            with st.spinner("Carregando dados locais..."):
                from db_utils import load_from_local_gis
                try:
                    # Carregar direto do GPKG
                    df_isolated = load_from_local_gis('ponto_ins')
                    
                    # ATUALIZAR COLUNAS X/Y COM BASE NA GEOMETRIA (QGIS atualiza geometry, não as colunas)
                    if 'geometry' in df_isolated.columns:
                            # Extrair X e Y da geometria atualizada
                            df_isolated['ins1_x'] = df_isolated.geometry.x
                            df_isolated['ins1_y'] = df_isolated.geometry.y
                    
                    st.session_state['df_isolated_shared'] = df_isolated
                    st.success(f"Dados locais carregados! {len(df_isolated)} instalações.")
                    st.info("Agora acesse a página **Mapa Interativo** no menu lateral.")
                    
                except Exception as e:
                    st.error(f"Erro ao carregar dados locais: {e}")
                    st.warning("Verifique se o arquivo 'gis_database.gpkg' existe. Se não, execute o script 'sync_installations.py' para criar a base local.")

    with col2:
        st.subheader("Ferramentas de Dados")
        col_sync, col_comp, col_sup = st.columns(3)
        
        with col_sync:
            if st.button("🔄 Sincronizar (SQL -> Local)"):
                with st.spinner("Sincronizando bases... Isso pode levar alguns minutos."):
                    try:
                        import sync_installations
                        # Recarregar módulo para garantir que pegue alterações se houver (opcional)
                        import importlib
                        importlib.reload(sync_installations)
                        
                        sync_installations.sync_data()
                        st.success("Sincronização concluída! A base local foi atualizada com os dados do SQL Server.")
                    except Exception as e:
                        st.error(f"Erro na sincronização: {e}")
        
        with col_comp:
            if st.button("📊 Comparar e Gerar Relatório"):
                with st.spinner("Comparando base local com remota..."):
                    try:
                        from db_utils import comparar_bases
                        from funcoes import convert_df
                        excel_buffer = comparar_bases()
                        
                        if not excel_buffer.empty:
                            st.success("Diferenças encontradas!")
                            st.download_button(
                                label="📥 Baixar Relatório (Excel)",
                                data=convert_df(excel_buffer, 'xlsx'),
                                file_name="relatorio_diferencas_gis.xlsx",
                                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                            )
                        else:
                            st.info("Nenhuma diferença encontrada entre a base local e a remota.")
                    except Exception as e:
                        st.error(f"Erro na comparação: {e}")
                        
        with col_sup:
            if st.button("☁️ Sincronizar Supabase (Local -> Cloud)"):
                log_placeholder = st.empty()
                log_lines = []
                def log_cb(msg):
                    log_lines.append(msg)
                    log_placeholder.code("\n".join(log_lines))
                
                with st.spinner("Sincronizando e indexando Supabase..."):
                    try:
                        from migrate_to_supabase import migrate_and_optimize
                        success = migrate_and_optimize(log_callback=log_cb)
                        if success:
                            st.success("Supabase sincronizado e indexado com sucesso!")
                        else:
                            st.error("Erro durante a sincronização com o Supabase.")
                    except Exception as e:
                        st.error(f"Falha de execução: {e}")
        
    st.divider()
    st.subheader("🛠️ Inspeção de Dados Espaciais")
    if st.button("Visualizar Tabelas INS_POINTS e INS_POLYGONS no GeoPackage"):
        with st.spinner("Carregando bases para comparação..."):
            from db_utils import load_from_local_gis
            try:
                df_ins = load_from_local_gis('ponto_ins')
                st.write(f"### Camada INS_POINTS ({len(df_ins)} registros)")
                cols_ins = [c for c in ['ins_id', 'vn', 'geometry'] if c in df_ins.columns]
                st.data_editor(df_ins[cols_ins] if cols_ins else df_ins, key='df_ins', width='stretch', hide_index=True)
            except Exception as e:
                st.warning(f"Não foi possível carregar a camada INS_POINTS: {e}")
                
            try:
                df_poly = load_from_local_gis('poligono_ins')
                st.write(f"### Camada INS_POLYGONS ({len(df_poly)} registros)")
                cols_poly = [c for c in ['ins_id', 'id_bdit', 'geometry'] if c in df_poly.columns]
                st.data_editor(df_poly[cols_poly] if cols_poly else df_poly, key='df_poly', width='stretch', hide_index=True)
            except Exception as e:
                st.warning(f"Não foi possível carregar a camada INS_POLYGONS: {e}")

if __name__ == "__main__":
    main()