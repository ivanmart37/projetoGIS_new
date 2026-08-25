import geopandas as gpd
import pandas as pd
from pyautocad import Autocad, APoint
# import networkx as nx
# import matplotlib.pyplot as plt
from dotenv import load_dotenv
from unittest.mock import MagicMock
import sys
from funcoes import (
    obter_dados_instalacoes,
    converter_para_utm,
    isolar_instalacoes,
    isolar_estacoes,
    isolar_linhas_transmissao,
    isolar_transformadores2,
    isolar_transformadores3,
    cor_por_tensao,
    iniciar_autocad,
    pline_simples,
)

# --- Mock Heavy Dependencies ---
# Mock modules NOT used by db_utils.py but imported by funcoes.py
MOCK_MODULES = [
    'streamlit',
    'streamlit.warning',
    'plotly',
    'plotly.express',
    'plotly.graph_objects',
    'folium',
    'streamlit_folium',
    'folium.plugins',
    # 'geopandas', # Removed because db_utils.py uses it
    # 'shapely',   # Removed because geopandas uses it
    # 'shapely.ops',
    # 'pyproj',
    'xlsxwriter',
    'tkinter',
    'tkinter.messagebox'
]

for mod_name in MOCK_MODULES:
    mock = MagicMock()
    if mod_name == 'streamlit':
        # Setup Pass-through decorators for Streamlit
        def identity(func):
            return func
        mock.cache_data = identity
        mock.cache_resource = identity
    sys.modules[mod_name] = mock

#################################################################################################
##################################################################################################
                                 # FUNÇÕES AUXILIARES
##################################################################################################
##################################################################################################

# Função para obter os dados de instalação do banco de dados
versao = 'LT'
base = 'INBOUND'
ins = None  
area_eletrica = None

# Executa a função para obter dados de instalações
InstalacoesBDT = obter_dados_instalacoes(base=base, versao=versao, ins=ins, area_eletrica=area_eletrica)

# Aplicar a função de conversão para UTM aos valores de latitude e longitude
InstalacoesBDT['ins1_x'], InstalacoesBDT['ins1_y'] = converter_para_utm(InstalacoesBDT['ins1_lat'], InstalacoesBDT['ins1_lon'])
# Filtrar registros com valores não nulos em x e y
InstalacoesBDT = InstalacoesBDT.dropna(subset=['ins1_x', 'ins1_y'])
if versao == 'FULL':
    InstalacoesBDT['ins2_x'], InstalacoesBDT['ins2_y'] = converter_para_utm(InstalacoesBDT['ins2_lat'], InstalacoesBDT['ins2_lon'])


# Criar um GeoDataFrame a partir do DataFrame InstalacoesBDT
gdf_instalacoesBDT = gpd.GeoDataFrame(InstalacoesBDT, geometry=gpd.points_from_xy(InstalacoesBDT.ins1_lat, InstalacoesBDT.ins1_lon))

# Função para isolar instalações únicas

# Define a versão
tamanho_circulo = 200
tamanho_data_eqp = 100


if versao == 'FULL':
    doc = iniciar_autocad()

    # Isolar dados únicos
    instalacoes = isolar_instalacoes(InstalacoesBDT)
    estacoes = isolar_estacoes(InstalacoesBDT, tamanho_circulo)
    linhas_transmissao = isolar_linhas_transmissao(InstalacoesBDT)
    transformadores2 = isolar_transformadores2(InstalacoesBDT, tamanho_circulo)
    transformadores3 = isolar_transformadores3(InstalacoesBDT, tamanho_circulo)

    # Desenhar no AutoCAD
    offset_texto = tamanho_circulo * 1.25

    # Desenhar instalações e estações
    for _, row in instalacoes.iterrows():
        ins_x, ins_y = row['ins1_x'], row['ins1_y']
        text = doc.ModelSpace.AddText(f'{row["Nomedescritivo_Ins1"]} ({row["ins1_ido_ins"]})', APoint(ins_x + 2*offset_texto, ins_y + 2*offset_texto), tamanho_circulo)
        text.Layer = 'INF_FULL'
        estacoes_locais = estacoes[estacoes['ins_id'] == row['ins1_id']]
        print(estacoes_locais)
        for _, row_est in estacoes_locais.iterrows():
            est_x, est_y = row_est['x'], row_est['y']
            vn = row_est['vn']
            circle = doc.ModelSpace.AddCircle(APoint(est_x, est_y), tamanho_circulo)
            circle.Layer = 'INF_FULL'
            cor_rgb = cor_por_tensao(float(vn))
            # Define a cor do círculo usando TrueColor
            color = circle.TrueColor
            color.SetRGB(*cor_rgb)  # Define a cor RGB
            circle.TrueColor = color

            # Desenhar linhas de transmissão
            ltrs_estacao_atual = linhas_transmissao[linhas_transmissao['est1_id'] == row_est['est_id']]
            # print(ltrs_estacao_atual)
            for _, row_ltr in ltrs_estacao_atual.iterrows():
                x1, y1 = row_ltr['ins1_x'], row_ltr['ins1_y']
                x2, y2 = row_ltr['ins2_x'], row_ltr['ins2_y']
                vn = row_ltr['est1_vn']
                malha = row_ltr['Tipo Malha']
                
                pline = pline_simples(doc, x1, y1, x2, y2, malha)

                pline.Layer = 'INF_FULL'
                cor_rgb = cor_por_tensao(float(vn))
                # Define a cor da LTR usando TrueColor
                color = pline.TrueColor
                color.SetRGB(*cor_rgb)  # Define a cor RGB
                pline.TrueColor = color
        
            tr2s_estacao_atual = transformadores2[transformadores2['est1_id'] == row_est['est_id']]
            print(tr2s_estacao_atual)
            if not tr2s_estacao_atual.empty:
                # Desenhar transformadores2
                for i, row_tr2 in tr2s_estacao_atual.iterrows():
                    if i == 0:
                        x1, y1= row_tr2['est1_x'], row_tr2['est1_y']
                        x2, y2 = row_tr2['est2_x'], row_tr2['est2_y']
                        vn1 = row_tr2['est1_vn']
                        vn2 = row_tr2['est2_vn']
                        malha = row_tr2['Tipo Malha']
                        traf1 = pline_simples(doc, x1, y1, x2, y2, malha)
                        traf1.Layer = 'INF_FULL'
                        cor_rgb = cor_por_tensao(float(vn1))
                        # Define a cor do círculo usando TrueColor
                        color = traf1.TrueColor
                        color.SetRGB(*cor_rgb)  # Define a cor RGB
                        traf1.TrueColor = color
                potencia_trafo = 100 # a definir função       
                quantidade = len(tr2s_estacao_atual)
                text_trafo2 = doc.ModelSpace.AddText(f'{quantidade}x{potencia_trafo}MVA', APoint((x1 + x2) / 2, (y1-200 + y2-200)), tamanho_data_eqp)
                text_trafo2.Layer = 'INF_FULL'
            
            tr3s_estacao_atual = transformadores3[transformadores3['est1_id'] == row_est['est_id']]
            print(tr3s_estacao_atual)
            if not tr3s_estacao_atual.empty:
                # Desenhar transformadores3
                for i, row_tr3 in tr3s_estacao_atual.iterrows():
                    if i == 0:
                        x1, y1 = row_tr3['est1_x'], row_tr3['est1_y']
                        x2, y2 = row_tr3['est2_x'], row_tr3['est2_y']
                        x3, y3 = row_tr3['est3_x'], row_tr3['est3_y']
                        x_terc, y_terc = ((x1+x2)/2) + tamanho_circulo/2, y2 + tamanho_circulo/2
                        vn1 = row_tr3['est1_vn']
                        vn2 = row_tr3['est2_vn']
                        vn3 = row_tr3['est3_vn']
                        malha = row_tr3['Tipo Malha']
                        traf1_1 = pline_simples(doc, x1, y1, (x1 + x2) / 2, y2, malha)
                        traf1_1.Layer = 'INF_FULL'
                        traf1_2 = pline_simples(doc, (x1 + x2) / 2, y2, x2, y2, malha)
                        traf1_2.Layer = 'INF_FULL'
                        traf3 = pline_simples(doc, x_terc, y_terc,  x_terc, y_terc + 2*tamanho_circulo, malha)
                        traf3.Layer = 'INF_FULL'
                        cor_rgb1_1 = cor_por_tensao(float(vn1))
                        cor_rgb1_2 = cor_por_tensao(float(vn2))
                        cor_rgb3 = cor_por_tensao(float(vn3))
                        # Define a cor da parte 1 do trafo 
                        color1_1 = traf1_1.TrueColor
                        color1_1.SetRGB(*cor_rgb1_1)  # Define a cor RGB
                        traf1_1.TrueColor = color1_1
                        # Define a cor da parte 2 do trafo 
                        color1_2 = traf1_2.TrueColor
                        color1_2.SetRGB(*cor_rgb1_2)  # Define a cor RGB
                        traf1_2.TrueColor = color1_2
                        # Define a cor da parte 3(terciário) do trafo 
                        color3 = traf3.TrueColor
                        color3.SetRGB(*cor_rgb3)  # Define a cor RGB
                        traf3.TrueColor = color3
                potencia_trafo = 100 # a definir função       
                quantidade = len(tr3s_estacao_atual)
                text_trafo3 = doc.ModelSpace.AddText(f'{quantidade}x{potencia_trafo}MVA', APoint((x1 + x2) / 2, (y1-200 + y2-200)), tamanho_data_eqp)
                text_trafo3.Layer = 'INF_FULL'
    print("Salvando o desenho...")
    doc.Save()
    print("Desenho salvo com sucesso.")
else:
    doc = iniciar_autocad()
    offset_texto = tamanho_circulo * 1.25
    # Isolar dados únicos
    instalacoes = isolar_instalacoes(InstalacoesBDT)
    # Iterar sobre os registros e desenhar círculos e textos
     # Desenhar instalações
    for _, row in instalacoes.iterrows():
        ins_x, ins_y = row['ins1_x'], row['ins1_y']
        text = doc.ModelSpace.AddText(f'{row["Nomedescritivo_Ins1"]} ({row["ins1_ido_ins"]})', APoint(ins_x + offset_texto, ins_y ), tamanho_circulo)
        text.Layer = 'INS_REFERENCIA'
        circle = doc.ModelSpace.AddCircle(APoint(ins_x, ins_y), tamanho_circulo)
        circle.Layer = 'INS_REFERENCIA'
        
    
    print("Salvando o desenho...")
    doc.Save()
    print("Desenho salvo com sucesso.")


print("Processo concluído.")
