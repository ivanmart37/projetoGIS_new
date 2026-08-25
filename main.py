import streamlit as st
import pandas as pd
import os
from dotenv import load_dotenv
from autocad_utils import AutoCADHandler
from db_utils import (
    fetch_inbound_installations, 
    fetch_inbound_equipment, 
    save_to_local_gis
)
from logic import fuzzy_match_installations

st.set_page_config(page_title="Projeto GIS - AutoCAD Integration", layout="wide")

st.title("🚀 Projeto GIS - Integração AutoCAD & Inbound")

# Sidebar for configuration
st.sidebar.header("Configurações")
dwg_path = st.sidebar.text_input("Caminho do DWG", value=os.getenv('DWG_PATH', ''))
layer_name = st.sidebar.text_input("Camada de Instalações", value=os.getenv('LAYER_NAME', 'Nome Instalação'))
threshold = st.sidebar.slider("Limiar de Similitude (%)", 0, 100, 95)


if st.button("Iniciar Processamento"):
    if not dwg_path or not os.path.exists(dwg_path):
        st.error("Caminho do arquivo DWG inválido ou não encontrado.")
    else:
        with st.status("Conectando ao AutoCAD...", expanded=True) as status:
            try:
                acad = AutoCADHandler(dwg_path)
                acad.open_dwg()
                st.write(f"Extraindo nomes da camada '{layer_name}'...")
                acad_data = acad.extract_names_from_layer(layer_name)
                st.write(f"Encontradas {len(acad_data)} instalações no AutoCAD.")
                
                st.write("Buscando dados no banco Inbound...")
                inbound_df = fetch_inbound_installations()
                
                st.write("Executando Matching Fuzzy...")
                df_matched, df_failed = fuzzy_match_installations(acad_data, inbound_df, threshold)
                
                st.write("Processando Linhas de Transmissão...")
                from logic import match_lines_to_installations, find_lt_in_db
                acad_lines = acad.extract_lines()
                df_lts_proximity = match_lines_to_installations(acad_lines, df_matched)
                
                st.write("Buscando Equipamentos no Inbound...")
                eqp_df = fetch_inbound_equipment()
                
                # Further logic to construct IDO and search
                lt_results = []
                for _, lt in df_lts_proximity.iterrows():
                    # Use tension if extracted, else use wildcard
                    tension_val = int(lt['tension']) if pd.notna(lt['tension']) else '%'
                    
                    # Heuristic: Find any LT that connects these two installations
                    # Use the tension in the pattern
                    pattern_str = f"{lt['ins_de_ido']}_{tension_val}_LT{lt['ins_para_ido']}"
                    pattern_str_rev = f"{lt['ins_para_ido']}_{tension_val}_LT{lt['ins_de_ido']}"
                    
                    match = eqp_df[
                        eqp_df['ido_ons'].str.contains(pattern_str, case=False, na=False) |
                        eqp_df['ido_ons'].str.contains(pattern_str_rev, case=False, na=False)
                    ]
                    
                    if not match.empty:
                        for _, row in match.iterrows():
                            lt_results.append({
                                **lt,
                                'ido_ons': row['ido_ons'],
                                'eqp_id': row['eqp_id'],
                                'tpeqp_id': row['tpeqp_id']
                            })
                    else:
                        lt_results.append({
                            **lt,
                            'ido_ons': 'NÃO ENCONTRADO',
                            'eqp_id': None,
                            'tpeqp_id': None
                        })
                
                df_lt_final = pd.DataFrame(lt_results)
                
                status.update(label="Processamento Concluído!", state="complete", expanded=False)
                
                # Show results
                st.subheader("✅ Instalações Encontradas")
                st.dataframe(df_matched)
                
                if not df_failed.empty:
                    st.subheader("⚠️ Instalações para Confirmação Manual")
                    st.write("Edite a coluna 'nomedes_manual' com o nome correto do Inbound para salvar.")
                    df_failed['nomedes_manual'] = ""
                    edited_df = st.data_editor(df_failed, key="manual_editor")
                    
                    if st.button("Salvar Correções Manuais"):
                        corrections = edited_df[edited_df['nomedes_manual'] != ""]
                        if not corrections.empty:
                            # Re-match corrections
                            st.write("Processando correções...")
                            # Add logic to merge corrections into df_matched
                            # For simplicity, just notifying
                            st.success(f"{len(corrections)} correções prontas para serem processadas.")
                
                st.subheader("⚡ Linhas de Transmissão (LTs) Identificadas")
                st.dataframe(df_lt_final)
                
                # Save to local DB (GeoPackage)
                if not df_matched.empty:
                    save_to_local_gis(df_matched, 'INS')
                if not df_lt_final.empty:
                    save_to_local_gis(df_lt_final, 'EQP')
                
                st.success(f"Dados salvos no arquivo GeoPackage local (gis_database.gpkg).")
                    
            except Exception as e:
                st.error(f"Erro durante o processamento: {e}")

# Upcoming feature
st.divider()
st.info("Próxima Etapa: Processamento de Linhas de Transmissão (EQP) baseado em proximidade geográfica.")
