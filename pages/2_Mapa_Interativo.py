import streamlit as st
import pandas as pd
import geopandas as gpd
from funcoes import cor_por_tensao
import folium
from streamlit_folium import st_folium

st.set_page_config(layout="wide", page_title="Mapa Interativo", page_icon="🗺️")

st.title("Mapa Interativo de Instalações")
with st.form('Mapa Interativo'):
    # Verificar se os dados processados existem na sessão
    submit_button = st.form_submit_button("Gerar Mapa")
    if 'df_isolated_shared' not in st.session_state:
        st.warning("⚠️ Nenhum dado processado encontrado.")
        st.info("Por favor, vá para a **Página Inicial (Pré-visualização)** e clique no botão **'Processar para Mapa'**.")
        st.stop()

    # Recuperar dataframe da sessão
    df_isolated = st.session_state['df_isolated_shared']
    st.success(f"Visualizando {len(df_isolated)} instalações processadas.")
    st.data_editor(df_isolated, key='df_isolated_shared', width='stretch', hide_index=True)
    def rgb_to_hex(rgb):
        return '#{:02x}{:02x}{:02x}'.format(rgb[0], rgb[1], rgb[2])

    df_map = df_isolated.dropna(subset=['ins1_y', 'ins1_x'])

    if not df_map.empty:
        # Centro do mapa
        avg_lat = df_map['ins1_y'].mean()
        avg_lon = df_map['ins1_x'].mean()
        m = folium.Map(location=[avg_lat, avg_lon], zoom_start=5, tiles=None)

        # Adicionar Camadas de Mapa
        folium.TileLayer('CartoDB positron', name='Mapa Limpo', control=True).add_to(m)
        folium.TileLayer('OpenStreetMap', name='OpenStreetMap', control=True).add_to(m)
        
        for _, row in df_map.iterrows():
            # Definir cor
            vn = row.get('vn', 0)
            cor_rgb = cor_por_tensao(float(vn))
            cor_hex = rgb_to_hex(cor_rgb)
            ins_id = str(row.get('ins_id', '')).strip()
            
            folium.CircleMarker(
                location=[row['ins1_y'], row['ins1_x']],
                radius=5,
                color=cor_hex,
                fill=True,
                fill_color=cor_hex,
                fill_opacity=0.7,
                popup=f"SE {ins_id} - {vn}kV",
                tooltip=f"SE {ins_id}"
            ).add_to(m)

            # Adicionar rótulo de texto permanente
            folium.Marker(
                location=[row['ins1_y'], row['ins1_x']],
                icon=folium.DivIcon(
                    html=f"""<div style="font-family: sans-serif; color: black; font-size: 8pt; white-space: nowrap; text-shadow: 1px 1px 2px white; transform: translate(8px, -8px);">{ins_id}</div>"""
                )
            ).add_to(m)

        # Controle de Camadas
        folium.LayerControl().add_to(m)

        # Adicionar ferramentas
        from folium.plugins import Geocoder, MiniMap, Draw
        MiniMap().add_to(m)
        Geocoder().add_to(m)
        Draw(export=True).add_to(m)
        
        folium.LatLngPopup().add_to(m)

        st_folium(m, width='100%', height=800)
    else:
        st.warning("O DataFrame processado não contém coordenadas válidas para plotar.")
