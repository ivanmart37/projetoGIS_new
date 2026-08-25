import pyodbc
import pandas as pd
import os
import socket
from dotenv import load_dotenv
from cryptography.fernet import Fernet
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta, date
import time
import sqlite3
import re
import traceback
import numpy as np
import tkinter.messagebox as messagebox
import streamlit as st
from streamlit import warning
import plotly.express as px
import time
import subprocess
import math
from pyproj import Proj, Transformer, transform
import warnings
import inspect
import platform
import xlsxwriter
from io import BytesIO
import folium
from streamlit_folium import folium_static
from folium.plugins import Geocoder, MiniMap, MeasureControl, Draw
from folium.plugins import BeautifyIcon
import geopandas as gpd
from typing import Dict, List, Optional, Tuple
import plotly.express as px
import plotly.graph_objects as go
from urllib.parse import quote_plus, unquote
import base64
from pyautocad import Autocad, APoint, aDouble

def convert_df(data, file_type, **kwargs):
    """
    Converte DataFrame para Excel com formatação avançada
    VERSÃO CORRIGIDA - Trata valores NaT/NaN
    """
    
    if file_type == 'csv':
        return data.to_csv(index=False).encode('utf-8')
    
    elif file_type == 'xlsx':
        # Parâmetros opcionais com valores padrão
        sheet_name = kwargs.get('sheet_name', 'Dados')
        table_style = kwargs.get('table_style', 'Table Style Medium 2')
        header_color = kwargs.get('header_color', '#4472C4')
        freeze_panes = kwargs.get('freeze_panes', True)
        auto_filter = kwargs.get('auto_filter', True)
        
        output = BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet(sheet_name)
        
        # === FORMATOS ===
        header_format = workbook.add_format({
            'bold': True,
            'text_wrap': True,
            'valign': 'top',
            'fg_color': header_color,
            'font_color': 'white',
            'border': 1
        })
        
        cell_format = workbook.add_format({
            'border': 1,
            'align': 'left',
            'valign': 'vcenter'
        })
        
        number_format = workbook.add_format({
            'border': 1,
            'align': 'right',
            'num_format': '#,##0.00'
        })
        
        date_format = workbook.add_format({
            'border': 1,
            'align': 'center',
            'num_format': 'dd/mm/yyyy'
        })
        
        # === ESCREVER CABEÇALHOS ===
        for col_num, column in enumerate(data.columns):
            worksheet.write(0, col_num, column, header_format)
        
        # === ESCREVER DADOS COM TRATAMENTO DE NaT/NaN ===
        for row_num, row_data in enumerate(data.itertuples(index=False), 1):
            for col_num, value in enumerate(row_data):
                
                # 🔥 TRATAMENTO PRINCIPAL - Verificar se é NaT ou NaN
                if pd.isna(value) or pd.isnull(value):
                    worksheet.write(row_num, col_num, "", cell_format)
                
                # Verificar se é data/datetime válida
                elif isinstance(value, (pd.Timestamp, pd.DatetimeIndex)) or pd.api.types.is_datetime64_any_dtype(type(value)):
                    # Verificar se não é NaT antes de escrever
                    if pd.notna(value):
                        worksheet.write(row_num, col_num, value, date_format)
                    else:
                        worksheet.write(row_num, col_num, "", cell_format)
                
                # Números
                elif isinstance(value, (int, float, np.integer, np.floating)):
                    if not np.isnan(value) if isinstance(value, float) else True:
                        worksheet.write(row_num, col_num, value, number_format)
                    else:
                        worksheet.write(row_num, col_num, "", cell_format)
                
                # Texto e outros
                else:
                    worksheet.write(row_num, col_num, str(value), cell_format)
        
        # === CRIAR TABELA ===
        if not data.empty:
            worksheet.add_table(0, 0, len(data), len(data.columns) - 1, {
                'columns': [{'header': col} for col in data.columns],
                'style': table_style,
                'autofilter': auto_filter
            })
        
        # === AJUSTAR COLUNAS ===
        for col_num, column in enumerate(data.columns):
            # Calcular largura considerando valores não-nulos
            col_data = data[column].dropna().astype(str) if not data[column].empty else pd.Series([''])
            max_length = max(
                len(str(column)),  # Tamanho do cabeçalho
                col_data.str.len().max() if not col_data.empty else 0
            )
            worksheet.set_column(col_num, col_num, min(max(max_length + 2, 10), 50))
        
        # === CONGELAR PAINÉIS ===
        if freeze_panes:
            worksheet.freeze_panes(1, 0)
        
        workbook.close()
        output.seek(0)
        return output.getvalue()
 

def converter_para_utm(lat, lon, km=False):
    # Defina o sistema de coordenadas de entrada (WGS84 - graus decimais)
    in_proj = Proj(init='epsg:4326')

# Defina o sistema de coordenadas de saída (World Mercator)
    out_proj = Proj(init='epsg:3395')

# Converta as coordenadas para metros
    x, y = transform(in_proj, out_proj, lon, lat)

# Ajuste as coordenadas para o ponto de referência
# Como exemplo, suponha que o ponto de referência seja (0, 0) em metros
    x_ref, y_ref = 0, 0
    x_adjusted = x - x_ref
    y_adjusted = y - y_ref
    if km:
        x_adjusted = x_adjusted / 1000   
        y_adjusted = y_adjusted / 1000
# Exiba as coordenadas ajustadas
    return x_adjusted, y_adjusted


def isolar_instalacoes(df):
    # Colunas de identificação da instalação
    cols_id = ['ins1_id', 'ins1_ido_ins', 'Nome_Ins1', 'Nomedescritivo_Ins1', 'Age_Prin_Ins1', 'ins1_x', 'ins1_y']
    
    # Garantir ordenação por tensão para pegar a maior
    if 'Tensao' in df.columns:
        df = df.sort_values(by='Tensao', ascending=False)
        # Incluir est1_vn no resultado
        cols_final = cols_id + ['Tensao']
    else:
        cols_final = cols_id

    # Remover duplicatas considerando apenas as colunas de identificação, mantendo a primeira (maior tensão)
    return df[cols_final].drop_duplicates(subset=['ins1_id'])



def isolar_estacoes(df, tamanho_circulo, offset_est=6):
    estacoes = []
    for ins_id in df['ins1_id'].unique():
        estacoes.extend(df[df['ins1_id'] == ins_id][['ins1_id', 'est1_id', 'est1_ido', 'est1_vn', 'ins1_x', 'ins1_y']].drop_duplicates().values.tolist())
        estacoes.extend(df[df['ins1_id'] == ins_id][['ins1_id', 'est2_id', 'est2_ido', 'est2_vn', 'ins2_x', 'ins2_y']].drop_duplicates().values.tolist())
    
    # Criar DataFrame
    estacoes_df = pd.DataFrame(estacoes, columns=['ins_id', 'est_id', 'est_ido', 'vn', 'x', 'y']).drop_duplicates()
    
    # Ordenar por ins_id (crescente) e vn (decrescente)
    estacoes_df = estacoes_df.sort_values(by=['ins_id', 'vn'], ascending=[True, False])

    # Aplicar offset nas coordenadas x
    offset_x = 0
    last_ins_id = None
    for index, row in estacoes_df.iterrows():
        if last_ins_id != row['ins_id']:
            offset_x = 0
            last_ins_id = row['ins_id']
        estacoes_df.at[index, 'x'] += offset_x
        offset_x += offset_est * tamanho_circulo
    
    return estacoes_df

# Função para isolar linhas de transmissão por instalação
def isolar_linhas_transmissao(df):
    return df[df['tpeqp_id'] == 'LTR'][['eqp_id', 'ido_eqp', 'ins1_x', 'ins1_y', 'ins2_x', 'ins2_y', 'est1_id' , 'est2_id', 'Tensao','Tipo Malha']].drop_duplicates()

# Função para isolar transformadores 2 enrolamento por instalação e estação
def isolar_transformadores2(df, tamanho_circulo, offset_est=6):
    transformadores2 = []
    for _, row in df[df['tpeqp_id'].str.startswith('TR2')].iterrows():
        ins1_id = row['ins1_id']
        est1_x, est1_y = row['ins1_x'], row['ins1_y']
        est2_x, est2_y = est1_x + offset_est * tamanho_circulo, est1_y
        transformadores2.append([row['eqp_id'], row['ido_eqp'], est1_x, est1_y, est2_x, est2_y])
    return pd.DataFrame(transformadores2, columns=['eqp_id', 'ido_eqp', 'est1_id', 'est1_x', 'est1_y', 'Tensao',  'est2_x', 'est2_vn', 'est2_y', '[Tipo Malha]'])

# Função para isolar transformadores 3 enrolamento por instalação e estação
def isolar_transformadores3(df, tamanho_circulo, offset_est=6):
    transformadores3 = []
    for _, row in df[df['tpeqp_id'].str.startswith('TR3')].iterrows():
        ins1_id = row['ins1_id']
        
        # Coordenadas da estação 1
        est1_x, est1_y = row['ins1_x'], row['ins1_y']
        est1_vn = row['est1_vn']
        
        # Coordenadas da estação 2
        est2_x, est2_y = est1_x + offset_est * tamanho_circulo, est1_y
        est2_vn = row['est2_vn']
        
        # Coordenadas da estação 3 (90 graus ao norte da estação 2)
        est3_x, est3_y = est2_x, est2_y + offset_est * tamanho_circulo
        est3_vn = row['est3_vn']
        
        # Adicionar informações ao transformadores3
        transformadores3.append([
            row['eqp_id'], row['ido_eqp'], row['est1_id'],
            est1_x, est1_y, est1_vn, 
            est2_x, est2_y, est2_vn, 
            est3_x, est3_y, est3_vn,
            row['Tipo Malha']
        ])
    
    return pd.DataFrame(transformadores3, columns=[
        'eqp_id', 'ido_eqp',
        'est1_id', 
        'est1_x', 'est1_y', 'est1_vn',  
        'est2_x', 'est2_y', 'est2_vn', 
        'est3_x', 'est3_y', 'est3_vn',
        'Tipo Malha'
    ])

def pline_simples(doc, x1, y1, x2, y2, malha):
    # Definir a espessura com base no valor de malha
    if malha == 1:
        espessura = 60
    elif malha == 2:
        espessura = 27
    else:
        espessura = 10

    # Definir os pontos da polilinha
    points = aDouble(x1, y1, 0, x2, y2, 0)
    
    # Adicionar a polilinha ao documento
    pline = doc.ModelSpace.AddPolyline(points)
    

    # Definir a largura inicial e final para cada segmento da polilinha
    retCoord = pline.Coordinates

    segment = 0
    i = 0  # Start index of coordinates array
    j = len(retCoord) - 1  # End index of coordinates array
    num_of_vertices = (j - i) // 3 + 1  # Number of vertices in the polyline
    num_of_segments = num_of_vertices - 1
    for i in range(num_of_segments):
        pline.SetWidth(i, espessura, espessura)

    return pline

# Função para dar zoom no ponto x, y
def zoom_to_point(acad, x, y, scale=1.0):
        acad.app.ZoomCenter(APoint(x, y), scale)
        print(f"Zoom aplicado ao ponto ({x}, {y}) com escala {scale}.")

def iniciar_autocad():
    acad = Autocad(create_if_not_exists=True)
    dwg_path = r'\\bsb-arq-01\mpo\Diagramas\Diagramas Unifilares Sistêmicos\00 - Brasil\Diagrama Brasil.dwg'

    print("Abrindo o desenho no AutoCAD...")
    doc = acad.app.Documents.Open(dwg_path)

    if not doc:
        raise Exception("Não foi possível abrir o documento AutoCAD.")

    print("Desenho aberto com sucesso.")
    layers = doc.Layers

    # Verificar se a camada já existe
    if 'INS_REFERENCIA' not in [layer.Name for layer in layers]:
        # A camada não existe, então adicione-a
        print("Adicionando nova camada 'INS_REFERENCIA'...")
        doc.Layers.Add('INS_REFERENCIA')
    else:
        print("Camada 'INS_REFERENCIA' já existe.")
    return doc

def obter_dados_instalacoes( base='INBOUND', versao='FULL',ins=None, area_eletrica=None):
    WHERE_INS = f"AND i1.ins_id = '{ins}' " if ins else ''
    WHERE_AREA_ELETRICA = f"AND e.areareg_id = '{area_eletrica}' " if area_eletrica else ''
    if versao == 'FULL':
        QueryINS = (
            f"""
            SELECT  
                -- DADOS DA INS 1
                    i1.ins_id ins1_id, 
                    i1.tpins_id ins1_tpins, 
                    i1.ido_ons ins1_ido_ins, 
                    i1.dtentrada [Dt_Ent_Ins1], 
                    i1.val_latitude_sindat AS ins1_lat, 
                    i1.val_longitude_sindat AS ins1_lon, 
                    i1.nomelongo [Nome_Ins1], 
                    i1.nomedes [Nomedescritivo_Ins1],
                -- AGENTE PRINCIPAL INS1
                    age_ins1.nomecurto [Age_Prin_Ins1], 
                -- DADOS ESTAÇÃO 1
                    est1.est_id est1_id, 
                    est1.ido_est est1_ido, 
                    est1.vn est1_vn,
                    est1.arranjo_id est1_arranjo,
                -- DADOS DA INS 2
                    i2.ins_id ins2_id,
                    i2.tpins_id ins2_tpins,
                    i2.ido_ons ins2_ido_ins,
                    i2.dtentrada [Dt_Ent_Ins2],
                    i2.val_latitude_sindat AS ins2_lat,
                    i2.val_longitude_sindat AS ins2_lon,
                    i2.nomelongo [Nomelongo_Ins2],
                    i2.nomedes [Nome_Ins2],
                -- AGENTE PRINCIPAL INS2
                    age_ins2.nomecurto [Age_Prin_Ins2], 
                -- DADOS ESTAÇÃO 2
                    est2.est_id est2_id, 
                    est2.ido_est est2_ido, 
                    est2.vn est2_vn,
                    est2.arranjo_id est2_arranjo,
                -- DADOS ESTAÇÃO 3
                    est3.est_id est3_id, 
                    est3.ido_est est3_ido, 
                    est3.vn est3_vn,
                    est3.arranjo_id est3_arranjo,
                -- DADOS EQP
                    e.eqp_id,
                    e.ido_eqp,
                    e.nomelongo [Nomelongo_Eqp],
                    e.tpeqp_id,
                    e.tprede_id [Tipo_Rede],
                    e.tpmalha_id [Tipo_Malha],
                    e.dtprevista,
                    e.dtentrada,
                    e.cos_id COS,
                    e.areareg_id [Area_Eletrica],
                    e.util_id,
                -- AGENTES DOS EQUIPAMENTOS
                    age_prop.nomecurto [Age_Prop_Eqp],
                    age_oper.nomecurto [Age_Oper_Eqp]
                FROM eqp e 
                    LEFT OUTER JOIN age age_prop ON (age_prop.age_id = e.age_id_prop)
                    LEFT OUTER JOIN age age_oper ON (age_oper.age_id = e.age_id_oper)
                    INNER JOIN est est1 ON est1.est_id = e.est_id_1
                    LEFT OUTER JOIN est est2 ON est2.est_id = e.est_id_2
                    LEFT OUTER JOIN est est3 ON est3.est_id = e.est_id_3
                    INNER JOIN ins i1 ON est1.ins_id = i1.ins_id
                    LEFT OUTER JOIN ins i2 ON est2.ins_id = i2.ins_id
                    LEFT OUTER JOIN age age_ins1 ON (age_ins1.age_id = i1.age_id_prin) 
                    LEFT OUTER JOIN age age_ins2 ON (age_ins2.age_id = i2.age_id_prin)
                WHERE  e.dtdesativa is null AND 
                        --e.util_id LIKE ('%T%') AND 
                        e.tpeqp_id NOT IN ('CNC','ELE','CNV','FIL','CAR') AND
                        e.tprede_id IN ('BAS','COM','UDC') 
                        {WHERE_AREA_ELETRICA}
                        {WHERE_INS}
                ORDER BY i1.nomelongo, e.tpeqp_id
            """
        )
    else:
        QueryINS = (
                f"""
                SELECT 	
                    -- DADOS INSTALAÇÃO 
                        i.ins_id ins1_id, 
                        i.tpins_id ins1_tpins, 
                        i.ido_ons ins1_ido_ins, 
                        i.dtentrada Dt_Ent_Ins1, 
                        i.val_latitude_sindat AS ins1_lat, 
                        i.val_longitude_sindat AS ins1_lon, 
                        i.nomelongo Nome_Ins1, 
                        i.nomedes Nomedescritivo_Ins1,
                    -- DADOS EQP
                        e.eqp_id,
                        e.ido_eqp,
                        e.nomelongo Nomelongo_Eqp,
                        e.tpeqp_id,
                        e.tprede_id Tipo_Rede,
                        e.tpmalha_id Tipo_Malha,
                        e.dtprevista,
                        e.dtentrada,
                        e.cos_id COS,
                        e.areareg_id Area_Eletrica,
                        e.util_id,
                    -- DADOS AGENTES
                        age_ins.nomecurto Age_Prin_Ins1, 
                        age_prop.nomecurto Age_Prop_Eqp,
                        age_oper.nomecurto Age_Oper_Eqp,
                    -- DADOS ESTAÇÃO
                        est.ido_est, 
                        est.vn Tensao,
                        est.arranjo_id Arranjo
                FROM eqp e 
                    LEFT OUTER JOIN age age_prop ON (age_prop.age_id = e.age_id_prop)
                    LEFT OUTER JOIN age age_oper ON (age_oper.age_id = e.age_id_oper)
                    INNER JOIN est ON est.est_id IN (e.est_id_1, e.est_id_2, est_id_3)
                    INNER JOIN ins i ON est.ins_id = i.ins_id
                    LEFT OUTER JOIN age age_ins ON (age_ins.age_id = i.age_id_prin) 
                WHERE 	e.dtdesativa is null AND 
                        e.util_id LIKE ('%T%') AND 
                        e.tpeqp_id NOT IN ('CNC','ELE','CNV','FIL','CAR') AND
                        e.tprede_id IN ('BAS','COM','UDC')
                        {WHERE_AREA_ELETRICA}
                        {WHERE_INS}
                ORDER BY i.nomelongo, e.tpeqp_id 
        """)
    cnxn, _, _, _, _ = abrir_cnxn(base)
    return pd.read_sql_query(QueryINS, cnxn)


def cor_por_tensao(tensao):
    if tensao == 230.0:
        return (0, 153, 0)  # Verde
    elif tensao == 345.0:
        return (0, 153, 255)  # Azul Claro
    elif tensao == 440.0:
        return (153, 0, 230)  # Roxo
    elif tensao == 500.0 or tensao == 525.0:
        return (230, 0, 46)  # Vermelho
    elif tensao == 600.0:
        return (8, 0, 2)  # Quase preto
    elif tensao == 750.0:
        return (153, 102, 51)  # Marrom
    elif tensao == 800.0:
        return (204, 51, 51)  # Vermelho claro
    elif tensao == 138.0:
        return (255, 204, 0)  # Amarelo
    elif tensao == 88.0:
        return (222, 117, 24)  # Laranja
    elif tensao == 69.0:
        return (0, 0, 204)  # Azul
    elif tensao == 34.5:
        return (58, 194, 199)  # Azul esverdeado
    elif tensao == 13.8:
        return (153, 102, 51)  # Marrom
    else:
        return (82, 80, 81)  # Cinza



def decodificar_url_string(texto):
    """
    Decodifica uma string que pode conter caracteres especiais codificados em URL.
    Inclui tratamento de erros para sequências de escape inválidas.
    """
    if pd.isna(texto):
        return texto
    try:
        # Decodifica a string. Assume UTF-8 como codificação padrão para URLs.
        texto = texto.replace('+', ' ')  
        return unquote(str(texto))
    except Exception as e:
        print(f"Erro ao decodificar '{texto}': {e}. Retornando string original.")
        return texto

@st.cache_data
def ver_tabelas_schema(db, schema):
    sql_tabelas = f"""
        WITH CTE_pk AS (
                SELECT
                    t.cod_tabela, 
                    c.cod_coluna,
                    CASE WHEN bpk.id_coluna IS NOT NULL THEN 1 ELSE NULL END AS IsPrimaryKey
                FROM 
                    [MapaInformacao].[dbo].tb_bdpkcoluna bpk
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_coluna c ON bpk.id_coluna = c.id_coluna
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_tabela t ON t.id_tabela = c.id_tabela 
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_owner ow ON t.id_owner = ow.id_owner
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_database AS db ON db.id_database = ow.id_database
                WHERE
                    bpk.din_iniciovig = (
                        SELECT MAX(sbpk.din_iniciovig)
                        FROM [MapaInformacao].[dbo].tb_bdpkcoluna sbpk
                        WHERE sbpk.id_coluna = bpk.id_coluna)
            --AND db.cod_database = '{db}'
            ),
            CTE_fk AS (
                SELECT
                    t.cod_tabela, 
                    c.cod_coluna,
                    CASE WHEN bfk.id_colunapai IS NOT NULL THEN 1 ELSE NULL END AS IsForeingKey,
                    cp.cod_coluna AS ColunaPai,
                    tp.cod_tabela AS TabelaPai,
                    owp.cod_owner AS SchemaPai
                FROM 
                    [MapaInformacao].[dbo].tb_bdfkcoluna bfk
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_coluna c ON bfk.id_colunafilha = c.id_coluna
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_tabela t ON t.id_tabela = c.id_tabela 
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_owner ow ON t.id_owner = ow.id_owner
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_coluna cp ON bfk.id_colunaPai = cp.id_coluna
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_tabela tp ON tp.id_tabela = cp.id_tabela 
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_owner owp ON tp.id_owner = owp.id_owner
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_database AS db ON db.id_database = ow.id_database
                WHERE
                bfk.din_iniciovig = (
                    SELECT MAX(sbfk.din_iniciovig)
                    FROM [MapaInformacao].[dbo].tb_bdfkcoluna sbfk
                    WHERE sbfk.id_colunafilha = bfk.id_colunafilha)
                --AND db.cod_database = '{db}'
            ),
            CTE_ak AS (
                SELECT
                    t.cod_tabela, 
                    c.cod_coluna,
                    CASE WHEN bak.id_coluna IS NOT NULL THEN 1 ELSE NULL END AS IsAlterKey
                FROM 
                    [MapaInformacao].[dbo].tb_bdakcoluna bak
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_coluna c ON bak.id_coluna = c.id_coluna
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_tabela t ON t.id_tabela = c.id_tabela 
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_owner ow ON t.id_owner = ow.id_owner	
                INNER JOIN 
                    [MapaInformacao].[dbo].tb_database AS db ON db.id_database = ow.id_database
                WHERE
                bak.din_iniciovig = (
                    SELECT MAX(sbak.din_iniciovig)
                    FROM [MapaInformacao].[dbo].tb_bdakcoluna sbak
                    WHERE sbak.id_coluna = bak.id_coluna)
                --AND db.cod_database = '{db}'
            )
            SELECT DISTINCT
                --ty.din_iniciovig
                t.cod_tabela AS TableName 
                ,c.cod_coluna AS ColumnName
                ,ty.dsc_tipodado AS DataType 
                ,ty.flg_mandatorio AS Mandatorio 
                --,ty.dsc_name AS NomeColuna
                ,ty.dsc_description AS DescricaoColuna
                ,pk.IsPrimaryKey
                ,ak.IsAlterKey 
                ,fk.IsForeingKey
                ,fk.TabelaPai
                ,fk.SchemaPai
                --,db.cod_database AS dbPai 
            FROM 
                [MapaInformacao].[dbo].tb_tabela t 
            INNER JOIN 
                [MapaInformacao].[dbo].tb_coluna c ON t.id_tabela = c.id_tabela
            INNER JOIN 
                [MapaInformacao].[dbo].tb_owner ow ON t.id_owner = ow.id_owner
            LEFT OUTER JOIN 
                [MapaInformacao].[dbo].tb_database AS db ON ow.id_database = db.id_database
            INNER JOIN 
                [MapaInformacao].[dbo].tb_pdmcoluna ty ON c.id_coluna = ty.id_coluna 
            LEFT JOIN 
                CTE_pk pk ON t.cod_tabela = pk.cod_tabela AND c.cod_coluna = pk.cod_coluna
            LEFT JOIN 
                CTE_fk fk ON t.cod_tabela = fk.cod_tabela AND c.cod_coluna = fk.cod_coluna
            LEFT JOIN 
                CTE_ak ak ON t.cod_tabela = ak.cod_tabela AND c.cod_coluna = ak.cod_coluna
            WHERE 
                ow.cod_owner = '{schema}'
                AND db.cod_database = '{db}'
                AND ty.din_iniciovig = (
                    SELECT MAX(sty.din_iniciovig)
                    FROM [MapaInformacao].[dbo].tb_pdmcoluna sty
                    WHERE sty.id_coluna = ty.id_coluna)
            ORDER BY
                --ty.din_iniciovig DESC
                t.cod_tabela 
                ,c.cod_coluna
    """

    cnxn, _, _, _, _ = abrir_cnxn('MapaInformacao')
    # Consulta para buscar tabelas do schema
    tabelas_schema = pd.read_sql_query(sql_tabelas, cnxn)
    cnxn.close()
    return tabelas_schema


@st.cache_data
def consulta_schemas(db):
    cnxn, _, _, _, _ = abrir_cnxn('MapaInformacao')
    sql_schemas = f"""
                        SELECT DISTINCT 
                        db.cod_database AS [Database]
                        ,ow.cod_owner AS [Schema]
                        ,pow.dsc_description AS [Descrição] 
                        FROM [MapaInformacao].[dbo].tb_owner AS ow
                        INNER JOIN [MapaInformacao].[dbo].tb_database AS db ON db.id_database = ow.id_database
                        INNER JOIN [MapaInformacao].[dbo].tb_pdmowner AS pow ON ow.id_owner = pow.id_owner
                        WHERE 
                            db.cod_database = '{db}'
                        AND 
                            pow.din_iniciovig = (
                                    SELECT MAX(spow.din_iniciovig)
                                    FROM [MapaInformacao].[dbo].tb_pdmowner spow
                                    WHERE spow.id_owner = pow.id_owner) 
                """
                # Consulta para buscar os schemas
    df_consulta_schemas = pd.read_sql_query(sql_schemas, cnxn)
    cnxn.close()
    return df_consulta_schemas


def obter_ip_configurado():
    
    try:
        hostname = socket.gethostname()
        ip_automatico = socket.gethostbyname(hostname)
        # st.write(f"🌐 IP detectado automaticamente: {ip_automatico}")
        return ip_automatico
    except Exception as e:
        print(f"❌ Erro ao detectar IP: {str(e)}")
        return None

def criar_link_kml_local(kml_content, eqp_id):
    """
    Cria um link para download do KML que pode ser usado no Google Earth Web.
    """
    # Codificar o KML em base64 para criar um data URL
    kml_b64 = base64.b64encode(kml_content.encode()).decode()
    
    # Criar data URL
    data_url = f"data:application/vnd.google-earth.kml+xml;base64,{kml_b64}"
    
    return data_url


# ----------------------------------------------------------------------
# FUNÇÃO 1: calcular_heading (CORRIGIDA)
# ----------------------------------------------------------------------
def calcular_heading(ponto1, ponto2):
    """Calcula a direção (heading) de ponto1 para ponto2 em graus."""
    # CORREÇÃO: Acessar tuplas por índice [0] para longitude e [1] para latitude
    lon1, lat1 = math.radians(ponto1[0]), math.radians(ponto1[1])
    lon2, lat2 = math.radians(ponto2[0]), math.radians(ponto2[1])
    
    dLon = lon2 - lon1
    x = math.cos(lat2) * math.sin(dLon)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dLon)
    
    initial_bearing = math.atan2(x, y)
    return (math.degrees(initial_bearing) + 360) % 360

def hex_to_kml_color(hex_color, alpha="ff"):
    """
    Converte cor hexadecimal (#RRGGBB) para formato KML (AABBGGRR).
    
    Args:
        hex_color: Cor em formato #RRGGBB (ex: "#525051")
        alpha: Transparência em hex (ff = opaco, 00 = transparente)
    
    Returns:
        Cor no formato KML AABBGGRR (ex: "ff515052")
    """
    # Remove o # se presente
    hex_color = hex_color.lstrip('#')
    
    # Extrai R, G, B
    r = hex_color[0:2]  # Red
    g = hex_color[2:4]  # Green  
    b = hex_color[4:6]  # Blue
    
    # ✅ FORMATO CORRETO: AABBGGRR
    kml_color = f"{alpha}{b}{g}{r}"
    
    return kml_color


def process_coordinates_for_kml(geometry_coords):
    """
    Processa coordenadas para KML: converte de Web Mercator se necessário
    Retorna coordenadas no formato [lon, lat] (ordem correta para KML)
    """
    original_coords = list(geometry_coords)
    
    if not original_coords:
        return []
    
    # Verificar se precisa converter (Web Mercator tem valores muito grandes)
    first_point = original_coords[0]
    if abs(first_point[0]) > 180 or abs(first_point[1]) > 90:
        # Converter de Web Mercator para WGS84
        transformer = Transformer.from_crs('EPSG:3857', 'EPSG:4326', always_xy=True)
        coords = []
        for coord in original_coords:
            lon, lat = transformer.transform(coord[0], coord[1])
            coords.append([lon, lat])  # KML usa [lon, lat]
        return coords
    else:
        # Já está em WGS84, manter ordem original [lon, lat]
        return [[point[0], point[1]] for point in original_coords]

def criar_voo_kml_ltr(row, geometry, eqp_id, cor, altitude_linha=25, insDe=None, insPara=None, subterranea=False):
    """
    Cria um arquivo KML para um tour aéreo, suportando LineString e MultiLineString.
    """
    if geometry is None or geometry.is_empty:
        return None

    filepath = f"tour_{eqp_id}.kml"
    
    # --- CONVERSÃO DE COORDENADAS ---
    all_coords = []
    geometry_kml = ""
    
    # Converter cor para formato KML
    cor_kml = hex_to_kml_color(cor)
    
    if geometry.geom_type == 'LineString':
        # ✅ APLICAR CONVERSÃO DE COORDENADAS
        all_coords = process_coordinates_for_kml(geometry.coords)
        # Adicionar altitude nas coordenadas
        coord_str = ' '.join([f'{lon},{lat},{altitude_linha}' for lon, lat in all_coords])
        geometry_kml = f"""
        <LineString>
            <extrude>1</extrude>
            <tessellate>1</tessellate>
            <altitudeMode>relativeToGround</altitudeMode>
            <coordinates>{coord_str}</coordinates>
        </LineString>"""
        
    elif geometry.geom_type == 'MultiLineString':
        geometry_kml = "<MultiGeometry>"
        for line in geometry.geoms:
            # ✅ APLICAR CONVERSÃO DE COORDENADAS PARA CADA LINHA
            coords_part = process_coordinates_for_kml(line.coords)
            all_coords.extend(coords_part)
            # Adicionar altitude nas coordenadas
            coord_str = ' '.join([f'{lon},{lat},{altitude_linha}' for lon, lat in coords_part])
            geometry_kml += f"""
            <LineString>
                <extrude>1</extrude>
                <tessellate>1</tessellate>
                <altitudeMode>relativeToGround</altitudeMode>
                <coordinates>{coord_str}</coordinates>
            </LineString>"""
        geometry_kml += "</MultiGeometry>"
    else:
        return None

    # Tratar datas
    dt_entrada = pd.to_datetime(row.get('dtentrada', ''), errors='coerce')
    dt_prevista = pd.to_datetime(row.get('dtprevista', ''), errors='coerce')
    dt_desativa = pd.to_datetime(row.get('dtdesativa', ''), errors='coerce')

    dt_entrada = dt_entrada.strftime("%d/%m/%Y") if not pd.isnull(dt_entrada) else ''
    dt_prevista = dt_prevista.strftime("%d/%m/%Y") if not pd.isnull(dt_prevista) else ''
    dt_desativa = dt_desativa.strftime("%d/%m/%Y") if not pd.isnull(dt_desativa) else ''
    
    # Descrição HTML
    description_html = f"""
    <![CDATA[
    <table border="1" cellpadding="4" cellspacing="0" style="font-family: Arial, sans-serif; font-size: 12px;">
        <tr><td><b>Nome:</b></td><td>{row.get('nomelongo', 'N/A')}</td></tr>
        <tr><td><b>ID:</b></td><td>{row.get('eqp_id', 'N/A')}</td></tr>
        <tr><td><b>Tipo:</b></td><td>{row.get('tpeqp_id_y', 'N/A')}</td></tr>
        <tr><td><b>IDO ONS:</b></td><td>{row.get('ido', 'N/A')}</td></tr>
        <tr><td><b>Agente Proprietário:</b></td><td>{row.get('Agente_Proprietario', 'N/A')}</td></tr>
        <tr><td><b>Agente Operador:</b></td><td>{row.get('ageoper', 'N/A')}</td></tr>
        <tr><td><b>Tensão:</b></td><td>{row.get('Tensao', 'N/A')} kV</td></tr>
        <tr><td><b>Área Elétrica:</b></td><td>{row.get('areaeletrica', 'N/A')}</td></tr>
        <tr><td><b>COS:</b></td><td>{row.get('cos', 'N/A')}</td></tr>
        <tr><td><b>Tipo de Rede:</b></td><td>{row.get('tprede', 'N/A')}</td></tr>
        <tr><td><b>Tipo de Malha:</b></td><td>{row.get('tpmalha', 'N/A')}</td></tr>
        <tr><td><b>Extensão:</b></td><td>{row.get('val_extensaototallinha', 'N/A')} km</td></tr>
        <tr><td><b>Data Entrada:</b></td><td>{dt_entrada}</td></tr>
        <tr><td><b>Data Prevista:</b></td><td>{dt_prevista}</td></tr>
        <tr><td><b>Data Desativa:</b></td><td>{dt_desativa}</td></tr>
    </table>
    ]]>
    """
    
    # Gerar conteúdo KML
    kml_content = f"""<?xml version="1.0" encoding="UTF-8"?>
    <kml xmlns="http://www.opengis.net/kml/2.2" xmlns:gx="http://www.google.com/kml/ext/2.2">
    <Document>
        <name>Voo sobre LTR {eqp_id}</name>
        
        <!-- SCHEMA -->
        <Schema name="LTR_Schema" id="schema_ltr">
            <SimpleField type="string" name="Nome"><displayName>Nome</displayName></SimpleField>
            <SimpleField type="string" name="Eqp_ID"><displayName>ID Equipamento</displayName></SimpleField>
            <SimpleField type="string" name="Tipo"><displayName>Tipo</displayName></SimpleField>
            <SimpleField type="string" name="IDO"><displayName>IDO ONS</displayName></SimpleField>
            <SimpleField type="string" name="Agente_Proprietario"><displayName>Agente Proprietário</displayName></SimpleField>
            <SimpleField type="string" name="Agente_Operador"><displayName>Agente Operador</displayName></SimpleField>
            <SimpleField type="string" name="Tensao"><displayName>Tensão (kV)</displayName></SimpleField>
            <SimpleField type="string" name="Area_Eletrica"><displayName>Área Elétrica</displayName></SimpleField>
            <SimpleField type="string" name="COS"><displayName>COS</displayName></SimpleField>
            <SimpleField type="string" name="Tipo_Rede"><displayName>Tipo de Rede</displayName></SimpleField>
            <SimpleField type="string" name="Tipo_Malha"><displayName>Tipo de Malha</displayName></SimpleField>
            <SimpleField type="string" name="Extensao"><displayName>Extensão (km)</displayName></SimpleField>
            <SimpleField type="string" name="Data_Entrada"><displayName>Data Entrada</displayName></SimpleField>
            <SimpleField type="string" name="Data_Prevista"><displayName>Data Prevista</displayName></SimpleField>
            <SimpleField type="string" name="Data_Desativa"><displayName>Data Desativa</displayName></SimpleField>
        </Schema>
        
        <!-- ESTILOS -->
        <StyleMap id="lineStyle">
            <Pair>
                <key>normal</key>
                <styleUrl>#lineStyle0</styleUrl>
            </Pair>
            <Pair>
                <key>highlight</key>
                <styleUrl>#lineStyle1</styleUrl>
            </Pair>
        </StyleMap>
        <Style id="lineStyle0">
            <LineStyle>
                <color>{cor_kml}</color>
                <width>4</width>
            </LineStyle>
            <PolyStyle>
                <color>00ffffff</color>
            </PolyStyle>
        </Style>
        <Style id="lineStyle1">
            <LineStyle>
                <color>{cor_kml}</color>
                <width>6</width>
            </LineStyle>
            <PolyStyle>
                <color>00ffffff</color>
            </PolyStyle>
        </Style>
        
        <open>1</open>
        
        <!-- PLACEMARK -->
        <Placemark>
            <name>{row.get('nomelongo', 'N/A')}</name>
            <description>{description_html}</description>
            <styleUrl>#lineStyle</styleUrl>
            
            <!-- EXTENDED DATA -->
            <ExtendedData>
                <SchemaData schemaUrl="#schema_ltr">
                    <SimpleData name="Nome">{row.get('nomelongo', 'N/A')}</SimpleData>
                    <SimpleData name="Eqp_ID">{row.get('eqp_id', 'N/A')}</SimpleData>
                    <SimpleData name="Tipo">{row.get('tpeqp_id_y', 'N/A')}</SimpleData>
                    <SimpleData name="IDO">{row.get('ido', 'N/A')}</SimpleData>
                    <SimpleData name="Agente_Proprietario">{row.get('Agente_Proprietario', 'N/A')}</SimpleData>
                    <SimpleData name="Agente_Operador">{row.get('ageoper', 'N/A')}</SimpleData>
                    <SimpleData name="Tensao">{row.get('Tensao', 'N/A')} kV</SimpleData>
                    <SimpleData name="Area_Eletrica">{row.get('areaeletrica', 'N/A')}</SimpleData>
                    <SimpleData name="COS">{row.get('cos', 'N/A')}</SimpleData>
                    <SimpleData name="Tipo_Rede">{row.get('tprede', 'N/A')}</SimpleData>
                    <SimpleData name="Tipo_Malha">{row.get('tpmalha', 'N/A')}</SimpleData>
                    <SimpleData name="Extensao">{row.get('val_extensaototallinha', 'N/A')} km</SimpleData>
                    <SimpleData name="Data_Entrada">{dt_entrada}</SimpleData>
                    <SimpleData name="Data_Prevista">{dt_prevista}</SimpleData>
                    <SimpleData name="Data_Desativa">{dt_desativa}</SimpleData>
                </SchemaData>
            </ExtendedData>
            {geometry_kml}
        </Placemark>
        <gx:Tour>
        <name>Iniciar Voo 3D</name>
        <gx:Playlist>
    """
        
    # ✅ ADICIONAR PONTOS DO TOUR COM COORDENADAS CONVERTIDAS
    for i in range(len(all_coords) - 1):
        ponto_atual = all_coords[i]
        ponto_proximo = all_coords[i+1]
        
        heading = calcular_heading(ponto_atual, ponto_proximo)
        
        kml_content += f"""
                <gx:FlyTo>
                <gx:duration>3.0</gx:duration>
                <gx:flyToMode>smooth</gx:flyToMode>
                <LookAt>
                    <longitude>{ponto_atual[0]}</longitude>
                    <latitude>{ponto_atual[1]}</latitude>
                    <altitude>250</altitude>
                    <heading>{heading}</heading>
                    <tilt>75</tilt>
                    <range>500</range>
                    <altitudeMode>relativeToGround</altitudeMode>
                </LookAt>
                </gx:FlyTo>
        """
    
    kml_content += """
        </gx:Playlist>
        </gx:Tour>
    </Document>
    </kml>
    """
    return kml_content


def fix_datetime_columns(df_infosgi_timeline):
    """Correção simples para colunas de data"""
    
    # Verificar e corrigir Dt ini efetivo
    if not pd.api.types.is_datetime64_any_dtype(df_infosgi_timeline['Dt ini efetivo']):
        try:
            df_infosgi_timeline['Dt ini efetivo'] = pd.to_datetime(
                df_infosgi_timeline['Dt ini efetivo'], 
                errors='coerce'
            )
            # st.success("✅ Dt ini efetivo convertida para datetime")
        except Exception as e:
            st.error(f"❌ Erro ao converter Dt ini efetivo: {str(e)}")
    else:
        st.info("ℹ️ Dt ini efetivo já está em formato datetime")
    
    # Verificar e corrigir Dt fim efetivo
    if not pd.api.types.is_datetime64_any_dtype(df_infosgi_timeline['Dt fim efetivo']):
        try:
            df_infosgi_timeline['Dt fim efetivo'] = pd.to_datetime(
                df_infosgi_timeline['Dt fim efetivo'], 
                errors='coerce'
            )
            # st.success("✅ Dt fim efetivo convertida para datetime")
        except Exception as e:
            st.error(f"❌ Erro ao converter Dt fim efetivo: {str(e)}")
    else:
        st.info("ℹ️ Dt fim efetivo já está em formato datetime")
    
    return df_infosgi_timeline


def convert_coordinates(coords):
    # Converter de Web Mercator para WGS84
    transformer = Transformer.from_crs(
        'EPSG:3857',  # Web Mercator
        'EPSG:4326',  # WGS84
        always_xy=True
    )
    
    converted_coords = []
    for coord in coords:
        lon, lat = transformer.transform(coord[0], coord[1])
        converted_coords.append([lat, lon])  # Folium usa [lat, lon]
    
    return converted_coords

def needs_coordinate_conversion(coords):
    """
    Verifica se as coordenadas precisam ser convertidas de Web Mercator para WGS84
    Web Mercator tem valores muito grandes (milhões) para longitude/latitude
    """
    if not coords:
        return False
    
    # Pega o primeiro ponto para verificar
    first_point = coords[0]
    lon, lat = first_point[0], first_point[1]
    
    # Se os valores estão fora do range normal de lat/lon, provavelmente é Web Mercator
    # WGS84: longitude [-180, 180], latitude [-90, 90]
    # Web Mercator: valores muito maiores (milhões)
    if abs(lon) > 180 or abs(lat) > 90:
        return True
    
    return False


def processar_geometrias_linha(gdf_equipamentos):
    from shapely.ops import unary_union

    """
    Processa as geometrias para separar trechos aéreos e subterrâneos
    """
    resultados = []
    
    # Agrupar por linha de transmissão
    for linha_id, grupo in gdf_equipamentos.groupby('eqp_id'):  # ou sua coluna de ID
        
        # 1. Unir todas as geometrias principais da linha
        geometrias_principais = [row.geometry for _, row in grupo.iterrows() 
                               if row.geometry and not row.geometry.is_empty]
        # st.write("geometrias_principais>>>", geometrias_principais)
        if not geometrias_principais:
            continue
            
        linha_completa = unary_union(geometrias_principais)
        
        # 2. Unir todas as geometrias subterrâneas (se existirem)
        geometrias_sub = [row.geometry_sub for _, row in grupo.iterrows() 
                         if hasattr(row, 'geometry_sub') and 
                         row.geometry_sub and 
                         not pd.isna(row.geometry_sub) and
                         not row.geometry_sub.is_empty]
        
        if geometrias_sub:
            trechos_subterraneos = unary_union(geometrias_sub)
            
            # 3. Subtrair trechos subterrâneos da linha principal
            try:
                # Criar buffer pequeno para garantir interseção
                buffer_sub = trechos_subterraneos.buffer(0.00001)  # ~1 metro
                linha_aerea = linha_completa.difference(buffer_sub)
                
                # Adicionar resultado
                primeira_linha = grupo.iloc[0].copy()
                resultados.append({
                    'dados': primeira_linha,
                    'geometry_aerea': linha_aerea,
                    'geometry_subterranea': trechos_subterraneos,
                    'tem_subterranea': True
                })
                # st.write("linha aerea", linha_aerea)   
                # st.write("trechos subterraneos", trechos_subterraneos) 
            except Exception as e:
                print(f"Erro ao processar linha {linha_id}: {e}")
                # Fallback: usar geometria original
                primeira_linha = grupo.iloc[0].copy()
                resultados.append({
                    'dados': primeira_linha,
                    'geometry_aerea': linha_completa,
                    'geometry_subterranea': trechos_subterraneos,
                    'tem_subterranea': True
                })
        else:
            # Só tem trecho aéreo
            primeira_linha = grupo.iloc[0].copy()
            resultados.append({
                'dados': primeira_linha,
                'geometry_aerea': linha_completa,
                'geometry_subterranea': None,
                'tem_subterranea': False
            })
    
    return resultados

class GISDataProcessor:
    """Classe para processar dados GIS dos equipamentos"""
    
    def __init__(self, path_gis: str):
        self.path_gis = path_gis
        self.gdf_cache = {}  # Cache para arquivos GeoJSON
    
    def _find_id_column(self, gdf: gpd.GeoDataFrame, possible_columns: List[str]) -> Optional[str]:
        """Encontra a coluna de ID no GeoDataFrame"""
        for col in possible_columns:
            if col in gdf.columns:
                return col
        return None
    
    def plotar_linhas_processadas(self, linhas_processadas, m):
        """
        Plota as linhas processadas no mapa Folium
        """
        
        for linha_info in linhas_processadas:
            row = linha_info['dados']
            # st.write(f"Row: {row}")
            try:
                # ✅ PLOTAR TRECHO AÉREO
                if linha_info['geometry_aerea'] and not linha_info['geometry_aerea'].is_empty:
                    cor = self.cor_por_tensao(float(row.get('Tensao', 0)))
                    popup = self.create_popup_ltr(row, subterranea=False)
                    
                    self._desenhar_geometria_no_mapa(
                        geometry=linha_info['geometry_aerea'],
                        mapa=m,
                        cor=cor,
                        popup=popup,
                        tooltip=f"{row.get('nomelongo', 'Linha')} - Aéreo",
                        weight=4,
                        opacity=0.4 if row.get('dtentrada') is None else 1,
                        dash_array=None
                    )
                
                # ✅ PLOTAR TRECHO SUBTERRÂNEO (se existir)
                if linha_info['tem_subterranea'] and linha_info['geometry_subterranea']:
                    popup_sub = self.create_popup_ltr(row, subterranea=True)
                    
                    self._desenhar_geometria_no_mapa(
                        geometry=linha_info['geometry_subterranea'],
                        mapa=m,
                        cor='violet',
                        popup=popup_sub,
                        tooltip=f"{row.get('nomelongo', 'Linha')} - Subterrâneo",
                        weight=6,
                        opacity=0.8,
                        dash_array='10, 10'
                    )
                    
            except Exception as e:
                st.error(f"❌ Erro ao plotar linha {row.get('eqp_id', 'N/A')}: {str(e)}")



    def _desenhar_geometria_no_mapa(self, geometry, mapa, cor, popup, tooltip, weight, opacity, dash_array):
        """
        Função auxiliar para desenhar geometria no mapa
        """
        style_config = {
            'popup': popup,
            'tooltip': tooltip,
            'color': cor,
            'weight': weight,
            'opacity': opacity,
            'dashArray': dash_array
        }
        
        # Seu código modificado:
        if geometry.geom_type == 'LineString':
            # Extrair coordenadas originais
            original_coords = list(geometry.coords)
            
            # Verificar se precisa converter
            if needs_coordinate_conversion(original_coords):
                converted_coords = convert_coordinates(original_coords)
                coords = converted_coords
            else:
                # Apenas inverter lat/lon se já estiver em WGS84
                coords = [[point[1], point[0]] for point in original_coords]
            
            if len(coords) >= 2:
                folium.PolyLine(locations=coords, **style_config).add_to(mapa)
                
        elif geometry.geom_type == 'MultiLineString':
            for line_geom in geometry.geoms:
                # Extrair coordenadas originais
                original_coords = list(line_geom.coords)
                
                # Verificar se precisa converter
                if needs_coordinate_conversion(original_coords):
                    converted_coords = convert_coordinates(original_coords)
                    coords = converted_coords
                else:
                    # Apenas inverter lat/lon se já estiver em WGS84
                    coords = [[point[1], point[0]] for point in original_coords]
                    
                if len(coords) >= 2:
                    folium.PolyLine(locations=coords, **style_config).add_to(mapa)


    def cor_por_tensao(self, tensao: float) -> str:
    
        if tensao == 230.0:
            return '#009900'
        elif tensao == 345.0:
            return '#0099FF'  
        elif tensao == 440.0:
            return '#9900e6'
        elif tensao == 500.0:
            return '#e6002e'
        elif tensao == 525.0:
            return '#e6002e'
        elif tensao == 600.0:
            return '#080002'
        elif tensao == 750.0:
            return '#996633'
        elif tensao == 800.0:
            return '#CC3333'
        elif tensao == 138.0:                  
            return '#FFCC00'
        elif tensao == 88.0:
            return '#de7518'
        elif tensao == 69.0:
            return '#0000CC'
        elif tensao == 34.5:
            return '#3ac2c7'
        elif tensao == 13.8:
            return '#996633'
        else:
            return "#FFFFFF"


    def load_geojson(self, filename: str) -> Optional[gpd.GeoDataFrame]:
        """Carrega arquivo GeoJSON com cache"""
        if filename in self.gdf_cache:
            return self.gdf_cache[filename]
        
        try:
            filepath = os.path.join(self.path_gis, filename)
            if os.path.exists(filepath):
                gdf = gpd.read_file(filepath)
                self.gdf_cache[filename] = gdf
                # st.success(f"✅ Arquivo {filename} carregado com sucesso!")
                return gdf
            else:
                st.error(f"❌ Arquivo não encontrado: {filepath}")
                return None
        except Exception as e:
            st.error(f"❌ Erro ao carregar {filename}: {str(e)}")
            return None
    


    def find_equipment_data(self, dfeqps: Dict[str, List], arquivo_gis_lt: str, arquivo_gis_lt_sub: str, arquivo_gis_ins: str) -> Tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, gpd.GeoDataFrame]:
        """Busca dados dos equipamentos e instalações nos arquivos GeoJSON"""
        
        # Carregar dados GIS
        gdf_lt = self.load_geojson(arquivo_gis_lt)
        gdf_lt_sub = self.load_geojson(arquivo_gis_lt_sub)
        gdf_ins = self.load_geojson(arquivo_gis_ins)

        # st.data_editor(gdf_lt, use_container_width=True)    
        # st.write('dfeqps', dfeqps)
        if gdf_lt is None:
            gdf_lt = gpd.GeoDataFrame()
        if gdf_lt_sub is None:  
            gdf_lt_sub = gpd.GeoDataFrame()
        if gdf_ins is None:
            gdf_ins = gpd.GeoDataFrame()

        # st.data_editor(gdf_lt_sub, use_container_width=True)

        gdf_lt_sub = gdf_lt_sub[['IDBDITLT', 'IDBDITTT', 'IDBDITTF', 'geometry']]
        # st.data_editor(gdf_lt_sub, use_container_width=True)
        # Converter dicionário para DataFrame
        df_equipamentos = pd.DataFrame(dfeqps)
        
        # Buscar equipamentos (LTR)
        gdf_equipamentos = gpd.GeoDataFrame()
        if not gdf_lt.empty and 'eqp_id' in df_equipamentos.columns:
            # Identificar coluna de ID no GeoJSON de linhas
            id_column_lt = 'eqp_id'
            id_column_lt_sub = 'IDBDITLT'
            id_column_bdit = 'id_bdit'
            # Limpar dados
            gdf_lt[id_column_lt] = gdf_lt[id_column_lt].astype(str).str.strip()
            df_equipamentos[id_column_lt] = df_equipamentos[id_column_lt].astype(str).str.strip()
            
            gdf_equipamentos_sub = gdf_lt_sub[gdf_lt_sub[id_column_lt_sub].isin(gdf_lt[id_column_bdit])].copy()
            gdf_equipamentos = gdf_lt[gdf_lt[id_column_lt].isin(df_equipamentos[id_column_lt])].copy()
            
            gdf_equipamentos = gdf_equipamentos.merge(
                df_equipamentos, 
                left_on=id_column_lt, 
                right_on=id_column_lt, 
                how='left',
                
            )

            # st.data_editor(gdf_equipamentos_sub, use_container_width=True)
            # st.data_editor(gdf_equipamentos, use_container_width=True)
            gdf_equipamentos = gdf_equipamentos.merge(
                gdf_equipamentos_sub, 
                left_on=id_column_bdit, 
                right_on=id_column_lt_sub, 
                how='left',
                suffixes=('', '_sub'),
            )
            
            
        # Buscar instalações DE
        # gdf_instalacoesDe = gpd.GeoDataFrame()
        dict_instalacoesDe = {}
        gdf_instalacoesDe = gpd.GeoDataFrame()
        # st.write("df_equipamentos", df_equipamentos)
        if not gdf_ins.empty and 'insDe' in df_equipamentos.columns:

            # Itera sobre cada linha do DataFrame
            for idx, row in df_equipamentos.iterrows():
                insDe_dict = row['insDe']
                # st.write("L692",insDe_dict)
                # Verifica se é um dicionário válido e não vazio
                if isinstance(insDe_dict, dict) and insDe_dict:
                    ins_id = insDe_dict.get('ins_id')
                    
                    # Adiciona apenas se ins_id existe e não está duplicado
                    if ins_id is not None and ins_id not in dict_instalacoesDe:
                        dict_instalacoesDe[ins_id] = insDe_dict
            
            # Cria GeoDataFrame se houver dados
            # st.write("l189", dict_instalacoesDe)
            if dict_instalacoesDe:  
                gdf_instalacoesDe = gpd.GeoDataFrame(list(dict_instalacoesDe.values()))
                
                # Se houver arquivo GIS de instalações, fazer merge com geometria
                if not gdf_ins.empty:
                    id_column_ins = 'ins_id'
                    if id_column_ins:
                        # Limpar dados para merge
                        gdf_ins[id_column_ins] = gdf_ins[id_column_ins].astype(str).str.strip()
                        gdf_instalacoesDe[id_column_ins]=gdf_instalacoesDe[id_column_ins].astype(str).str.strip()
                        
                        # Fazer merge para adicionar geometria
                        # st.write("l201", gdf_ins[id_column_ins])
                        # st.write("l202", gdf_instalacoesDe[id_column_ins])
                        gdf_instalacoesDe = gdf_ins[gdf_ins[id_column_ins].isin(gdf_instalacoesDe[id_column_ins])].merge(
                            gdf_instalacoesDe,
                            left_on=id_column_ins,
                            right_on=id_column_ins,
                            how='right',
                            suffixes=('_gis', '_data')
                        )
                        # st.write("l209 - Informações:")
                        # st.data_editor(gdf_instalacoesDe)
        # Buscar instalações PARA
        dict_instalacoesPara = {}
        gdf_instalacoesPara = gpd.GeoDataFrame()
        
        if not gdf_ins.empty and 'insPara' in df_equipamentos.columns:
            # Itera sobre cada linha do DataFrame
            for idx, row in df_equipamentos.iterrows():
                insPara_dict = row['insPara']
                
                # Verifica se é um dicionário válido e não vazio
                if isinstance(insPara_dict, dict) and insPara_dict:
                    ins_id = insPara_dict.get('ins_id')
                    
                    # Adiciona apenas se ins_id existe e não está duplicado
                    if ins_id is not None and ins_id not in dict_instalacoesPara:
                        dict_instalacoesPara[ins_id] = insPara_dict
            
            # Cria GeoDataFrame se houver dados
            if dict_instalacoesPara:
                gdf_instalacoesPara = gpd.GeoDataFrame(list(dict_instalacoesPara.values()))
                
                # Se houver arquivo GIS de instalações, fazer merge com geometria
                if not gdf_ins.empty:
                    id_column_ins = 'ins_id'
                    if id_column_ins:
                        # Limpar dados para merge
                        gdf_ins[id_column_ins] = gdf_ins[id_column_ins].astype(str).str.strip()
                        gdf_instalacoesPara[id_column_ins] = gdf_instalacoesPara[id_column_ins].astype(str).str.strip()
                        
                        # Fazer merge para adicionar geometria
                        gdf_instalacoesPara = gdf_ins[gdf_ins[id_column_ins].isin(gdf_instalacoesPara[id_column_ins])].merge(
                            gdf_instalacoesPara,
                            left_on=id_column_ins,
                            right_on=id_column_ins,
                            how='right',
                            suffixes=('_gis', '_data')
                        )

        
        return gdf_equipamentos, gdf_instalacoesDe, gdf_instalacoesPara
    
    def create_popup_ltr(self, row, subterranea=False) -> folium.Html:
        """Cria popup para equipamentos LTR"""
        
        # Tratar datas
        dt_entrada = pd.to_datetime(row.get('dtentrada', ''), errors='coerce')
        dt_prevista = pd.to_datetime(row.get('dtprevista', ''), errors='coerce')
        dt_desativa = pd.to_datetime(row.get('dtdesativa', ''), errors='coerce')

        dt_entrada = dt_entrada.strftime("%d/%m/%Y") if not pd.isnull(dt_entrada) else ''
        dt_prevista = dt_prevista.strftime("%d/%m/%Y") if not pd.isnull(dt_prevista) else ''
        dt_desativa = dt_desativa.strftime("%d/%m/%Y") if not pd.isnull(dt_desativa) else ''
        
        # st.write(f"dt_entrada: {dt_entrada}, dt_prevista: {dt_prevista}, dt_desativa: {dt_desativa}")
        # No seu código onde você cria o popup
        # st.write("Teste geometry: ",'geometry' in row, row['geometry'] is not None)
        if 'geometry' in row and row['geometry'] is not None:
            eqp_id = row.get('eqp_id', 'N/A')
            
            # Gerar conteúdo KML
            # st.write(f"Gerando KML para Tensão: {row.get('Tensao', 0)}...")
            # st.write(row)

            kml_content = criar_voo_kml_ltr(row, row['geometry'], eqp_id, cor=self.cor_por_tensao(float(row.get('Tensao', 0))), subterranea=subterranea)
            
            if kml_content:
                # Criar botão de download do KML
                kml_b64 = base64.b64encode(kml_content.encode()).decode()
                download_url = f"data:application/vnd.google-earth.kml+xml;base64,{kml_b64}"
                # Opção 1: Usar o mesmo data URL para o desktop
                full_kml_url = download_url
                # Links para diferentes opções
                fly_links = f"""
                <a href="{download_url}" download="tour_{eqp_id}.kml" target="_blank">📥 Baixar KML</a><br>
                <a href="https://earth.google.com/web/" target="_blank">🌍 Abrir Google Earth Web</a><br>
                <small style="color: #666;">↳ Baixe o KML e arraste para o Google Earth Web</small><br>
                """
            else:
                fly_links = ""
        else:
            fly_links = ""

        popup_html = (
                f"<b><u>{row.get('nomelongo', 'N/A')}</u></b><br>"
                f"<b>ID:</b> {row.get('eqp_id', 'N/A')}<br>"
                f"<b>Tipo:</b> {row.get('tpeqp_id_y', 'N/A')}<br>"
                f"<b>Agente prop:</b> {row.get('Agente_Proprietario', 'N/A')}<br>"
                f"<b>Agente oper:</b> {row.get('ageoper', 'N/A')}<br>"
                f"<b>Área elétrica:</b> {row.get('areaeletrica', 'N/A')}<br>"
                f"<b>COS:</b> {row.get('cos', 'N/A')}<br>"
                f"<b>Tipo de rede:</b> {row.get('tprede', 'N/A')}<br>"
                f"<b>Tipo de malha:</b> {row.get('tpmalha', 'N/A')}<br>"
                f"<b>Extensão:</b> {row.get('val_extensaototallinha', 'N/A')} km<br>"
                f"<b>Dt entrada:</b> {dt_entrada}<br>"
                f"<b>Dt prevista:</b> {dt_prevista}<br>"
                f"<b>Dt desativa:</b> {dt_desativa}<br>"
                f'{fly_links}' # Adiciona o link do voo 3D aqui
        )
        
        return popup_html
    
    def _extract_coordinates_from_geometry(self, geometry) -> Tuple[Optional[float], Optional[float]]:
        """Extrai coordenadas de qualquer tipo de geometria"""
        
        if geometry is None or pd.isna(geometry):
            return None, None
        
        try:
            geom_type = geometry.geom_type
            
            if geom_type == 'Point':
                return geometry.y, geometry.x
            
            elif geom_type in ['LineString', 'MultiLineString']:
                # Para linhas, usar o centroide
                centroid = geometry.centroid
                return centroid.y, centroid.x
            
            elif geom_type in ['Polygon', 'MultiPolygon']:
                # Para polígonos, usar o centroide
                centroid = geometry.centroid
                return centroid.y, centroid.x
            
            elif geom_type == 'GeometryCollection':
                # Para coleções, tentar extrair o primeiro ponto válido
                for geom in geometry.geoms:
                    lat, lon = self._extract_coordinates_from_geometry(geom)
                    if lat is not None and lon is not None:
                        return lat, lon
                return None, None
            
            else:
                # Para outros tipos, tentar usar centroide
                try:
                    centroid = geometry.centroid
                    return centroid.y, centroid.x
                except:
                    return None, None
                    
        except Exception as e:
            st.warning(f"⚠️ Erro ao extrair coordenadas da geometria {geom_type}: {str(e)}")
            return None, None

    def create_popup_ins(self, row) -> folium.Html:
        """Cria popup para instalações - CORRIGIDO"""
        
        # Tratar datas
        
        dt_entrada = pd.to_datetime(row.get('Dt entrada', ''), errors='coerce')
        dt_prevista = pd.to_datetime(row.get('Dt prevista', ''), errors='coerce')
        dt_desativa = pd.to_datetime(row.get('Dt desativa', ''), errors='coerce')

        dt_entrada = dt_entrada.strftime("%d/%m/%Y") if not pd.isnull(dt_entrada) else ''
        dt_prevista = dt_prevista.strftime("%d/%m/%Y") if not pd.isnull(dt_prevista) else ''
        dt_desativa = dt_desativa.strftime("%d/%m/%Y") if not pd.isnull(dt_desativa) else ''
        NomeIns = row.get('nomelongo')
        if not NomeIns or pd.isna(NomeIns):
            NomeIns = row.get('Nome curto', 'N/A')
        # Extrair coordenadas de forma segura
        lat, lon = self._get_coordinates_from_row(row)
        
        # Se não conseguiu extrair coordenadas, usar valores padrão
        if lat is None:
            lat = 0
        if lon is None:
            lon = 0
        
        popup_html = (
            
                f"<b><u>{NomeIns}</u></b><br>"
                f"<b>ID:</b> {row.get('ins_id', 'N/A')}<br>"
                f"<b>IDO:</b> {row.get('IDO ONS', 'N/A')}<br>"
                f"<b>Tipo:</b> {row.get('tpins_id', 'N/A')}<br>"
                f"<b>Agente:</b> {row.get('Agente prin', 'N/A')}<br>"
                # f"<b>Age ID:</b> {row.get('age_id', 'N/A')}<br>"
                f"<b>Dt entrada:</b> {dt_entrada}<br>"
                f"<b>Dt prevista:</b> {dt_prevista}<br>"
                f"<b>Área elétrica:</b> {row.get('ID Área elétrica', 'N/A')}<br>"
                f"<b>Tipo de malha:</b> {row.get('Tp malha', 'N/A')}<br>"
                f"<b>Subsistema:</b> {row.get('Subsistema', 'N/A')}<br>"
                f"<b>Submercado:</b> {row.get('Submercado', 'N/A')}<br>"
                f'<a href="https://openinframap.org/#16.45/{lat}/{lon}" target="_blank">OpenInfraMap</a><br>'
                f'<a href="http://maps.google.com/maps?q=&layer=c&cbll={lat},{lon}" target="_blank">Street View</a><br>'
            
        )
        return popup_html
    
    def get_coordinates_from_gdf(self, gdf: gpd.GeoDataFrame) -> List[List[float]]:
        """Extrai coordenadas do GeoDataFrame - CORRIGIDO"""
        coords_list = []
        
        for idx, row in gdf.iterrows():
            lat, lon = self._get_coordinates_from_row(row)
            if lat is not None and lon is not None:
                coords_list.append([lat, lon])
        
        return coords_list
    
    def _get_coordinates_from_row(self, row) -> Tuple[Optional[float], Optional[float]]:
        """Extrai coordenadas de uma linha, priorizando geometry depois LAT/LON - CORRIGIDO"""
        
        # Tentar geometry primeiro
        if hasattr(row, 'geometry') and row.geometry is not None:
            lat, lon = self._extract_coordinates_from_geometry(row.geometry)
            if lat is not None and lon is not None:
                return lat, lon
        
        # Tentar LAT/LON como fallback
        lat_columns = ['Latitude']
        lon_columns = ['Longitude']
        
        lat = None
        lon = None
        
        # Procurar coluna de latitude
        for lat_col in lat_columns:
            if lat_col in row and pd.notna(row[lat_col]):
                try:
                    lat = float(row[lat_col])
                    break
                except (ValueError, TypeError):
                    continue
        
        # Procurar coluna de longitude
        for lon_col in lon_columns:
            if lon_col in row and pd.notna(row[lon_col]):
                try:
                    lon = float(row[lon_col])
                    break
                except (ValueError, TypeError):
                    continue
        
        # Validar coordenadas
        if lat is not None and lon is not None:
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return lat, lon
        
        return None, None
    
    def calculate_optimal_zoom(self, coords_list: List[List[float]]) -> int:
        """Calcula zoom ótimo baseado na distância entre coordenadas mais extremas"""
        
        if not coords_list:
            return 6  # Zoom padrão mundial
        
        if len(coords_list) == 1:
            return 15  # Zoom alto para um único ponto
        
        if len(coords_list) == 2:
            # Para dois pontos, calcular distância direta
            lat1, lon1 = coords_list[0]
            lat2, lon2 = coords_list[1]
            distance = haversine_distance(lat1, lon1, lat2, lon2)
            
            return distance_to_zoom_level(distance)
        
        # Para múltiplas coordenadas, encontrar extremos
        lats = [coord[0] for coord in coords_list]
        lons = [coord[1] for coord in coords_list]
        
        # Encontrar coordenadas extremas
        min_lat, max_lat = min(lats), max(lats)
        min_lon, max_lon = min(lons), max(lons)
        
        # Calcular distâncias entre extremos
        # Diagonal principal (canto superior esquerdo para inferior direito)
        diagonal_distance = haversine_distance(max_lat, min_lon, min_lat, max_lon)
        
        # Distância horizontal (oeste para leste)
        horizontal_distance = haversine_distance(min_lat, min_lon, min_lat, max_lon)
        
        # Distância vertical (norte para sul)
        vertical_distance = haversine_distance(min_lat, min_lon, max_lat, min_lon)
        
        # Usar a maior distância para garantir que todos os pontos sejam visíveis
        max_distance = max(diagonal_distance, horizontal_distance, vertical_distance)
        
        # Adicionar margem de 20% para garantir que todos os pontos fiquem bem visíveis
        max_distance_with_margin = max_distance * 1.2
        
        return distance_to_zoom_level(max_distance_with_margin)

    def remove_problematic_repetitions(self, coords):
        """Remove repetições que causam fechamento indesejado"""
        
        if len(coords) < 4:
            return coords
        
        start_point = coords[0]
        last_point = coords[-1]
        
        # Encontrar repetições no meio
        problematic_indices = []
        
        for idx in range(1, len(coords) - 1):
            coord = coords[idx]
            
            # Se uma coordenada do meio é igual ao início ou fim
            if coord == start_point or coord == last_point:
                # Verificar se está causando um "triângulo"
                prev_coord = coords[idx - 1]
                next_coord = coords[idx + 1]
                
                # Se os pontos anterior e posterior são diferentes,
                # provavelmente é uma derivação triangular
                if prev_coord != next_coord:
                    problematic_indices.append(idx)
        
        # Remover índices problemáticos (de trás para frente)
        cleaned_coords = coords.copy()
        for idx in reversed(problematic_indices):
            st.info(f"🔄 Removendo coordenada repetida problemática no índice {idx}: {cleaned_coords[idx]}")
            cleaned_coords.pop(idx)
        
        return cleaned_coords

    
    def create_interactive_map(self, gdf_equipamentos: gpd.GeoDataFrame, 
                         gdf_instalacoesDe: gpd.GeoDataFrame, 
                         gdf_instalacoesPara: gpd.GeoDataFrame) -> folium.Map:
        """Cria mapa interativo com configurações do mapa antigo - CORRIGIDO"""
        
        # Coletar todas as coordenadas
        coords_list = []
        coords_list.extend(self.get_coordinates_from_gdf(gdf_instalacoesDe))
        coords_list.extend(self.get_coordinates_from_gdf(gdf_instalacoesPara))
        
        if not coords_list:
            st.warning("Nenhuma coordenada válida encontrada")
            return folium.Map(location=[-15.7942, -47.8822], zoom_start=6)
        
        # Calcular centro do mapa
        lats = [coord[0] for coord in coords_list]
        lons = [coord[1] for coord in coords_list]
        lat_mean = sum(lats) / len(lats)
        lon_mean = sum(lons) / len(lons)
        zoom_start = self.calculate_optimal_zoom(coords_list)
        
        # Criar mapa
        m = folium.Map(
            location=[lat_mean, lon_mean], 
            control_scale=True, 
            zoom_start=zoom_start
        )
        # st.write("gdf_instalacoesDe>>>", not gdf_instalacoesDe.empty)
        # st.write("gdf_instalacoesDe>>>", not gdf_instalacoesDe.empty)
         # Adicionar instalações DE
        if not gdf_instalacoesDe.empty:
            # st.write(gdf_instalacoesDe)
            for idx, row in gdf_instalacoesDe.iterrows():
                try:
                    popup_ins = folium.Popup(self.create_popup_ins(row), max_width=300)
                    
                    if pd.notna(row['nomelongo']):
                        tooltip_base = str(row.get('nomelongo', 'InstalaçãoDE')).strip()
                    else:
                        tooltip_base = f"{row.get('ins_id', 'InstalaçãoDE').strip()}"
                    # Verificar se tem geometry válida
                    has_valid_geometry_DE = (hasattr(row, 'geometry') and 
                                        row.geometry is not None and 
                                        not pd.isna(row.geometry))
                    # st.write(f"Processando instalação DE {tooltip_base} - Geometria válida: {has_valid_geometry_DE}")
                    if has_valid_geometry_DE:
                        geom_type = row.geometry.geom_type
                        # st.write(f"  - Instalação DE: {tooltip_base} ({geom_type})")
                        
                        if geom_type == 'Point':
                            folium.Marker(
                                location=[row.geometry.y, row.geometry.x],
                                popup=popup_ins,
                                tooltip=tooltip_base,
                                icon=folium.Icon(color='blue', icon='square', prefix='fa')
                            ).add_to(m)
                        
                        elif geom_type in ['Polygon', 'MultiPolygon']:
                            if geom_type == 'Polygon':
                                coords = [[[point[1], point[0]] for point in row.geometry.exterior.coords]]
                                for interior in row.geometry.interiors:
                                    coords.append([[point[1], point[0]] for point in interior.coords])
                            else:  # MultiPolygon
                                coords = []
                                for polygon in row.geometry.geoms:
                                    poly_coords = [[point[1], point[0]] for point in polygon.exterior.coords]
                                    coords.append(poly_coords)
                            # st.write(row)
                            folium.Polygon(
                                locations=coords,
                                popup=popup_ins,
                                tooltip=tooltip_base,
                                color='violet',
                                weight=2,
                                fill=True,
                                fillColor='lightgray',
                                fillOpacity=0.2,
                                dashArray='5, 5' if row['Dt entrada'] is None else None,  # Linha tracejada
                            ).add_to(m)

                            # Calcular centroide do polígono
                            centroid_lat, centroid_lon = self.calcula_centroid(row, coords)

                            # Adicionar ícone discreto no centroide
                            folium.Marker(
                                location=[centroid_lat, centroid_lon],
                                color='violet',
                                tooltip=tooltip_base,
                                icon=folium.Icon(
                                    color='violet',
                                    icon='circle',
                                    prefix='fa',
                                    # icon_size=(35, 35)  # Tamanho pequeno mas visível
                                )
                            ).add_to(m)
                            # Adicionar outros tipos de geometry conforme necessário...
                    
                    else:
                        # SEM GEOMETRY
                        lat_DE, lon_DE = self._get_coordinates_from_row(row)
                        popup_ins = self.create_popup_ins(row)
                        if lat_DE is not None and lon_DE is not None:
                            custom_icon = BeautifyIcon(
                                icon="square",
                                icon_shape="square",
                                border_width=1,
                                border_color="#000",
                                text_color="#000",
                                background_color="gray",
                                inner_icon_style="font-size:12px;padding-top:-5px;",
                            )
                            
                            folium.Marker(
                                location=[lat_DE, lon_DE],
                                popup=popup_ins,
                                tooltip=tooltip_base,
                                # icon=custom_icon,
                            ).add_to(m)
                            
                            # st.write(f"  - Instalação PARA (LAT/LON): {tooltip_base}")
                            
                
                        else:
                            st.warning(f"⚠️ Sem coordenadas para instalação DE {row.get('ins_id', 'N/A')}")
                            
                except Exception as e:
                    st.error(f"❌ Erro ao processar instalação DE {row.get('ins_id', 'N/A')}: {str(e)}")
                    import traceback
                    st.error(f"Traceback: {traceback.format_exc()}")
                    continue

        # Adicionar instalações PARA
        if not gdf_instalacoesPara.empty:
            # st.write(gdf_instalacoesPara)
            for idx, row in gdf_instalacoesPara.iterrows():
                popup_ins = self.create_popup_ins(row)
                # st.write(popup_ins)
                try:
                    # st.write('popup_ins', popup_ins)
                    if pd.notna(row['nomelongo']):
                        tooltip_base = str(row.get('nomelongo', 'InstalaçãoPARA')).strip()
                    else:
                        tooltip_base = f"{row.get('ins_id', 'InstalaçãoPARA').strip()}"
                    
                    has_valid_geometry_PARA = (hasattr(row, 'geometry') and 
                                        row.geometry is not None and 
                                        not pd.isna(row.geometry))
                    
                    if has_valid_geometry_PARA:
                        geom_type = row.geometry.geom_type
                        # st.write(f"  - Instalação DE: {tooltip_base} ({geom_type})")
                        
                        if geom_type == 'Point':
                            folium.Marker(
                                location=[row.geometry.y, row.geometry.x],
                                popup=popup_ins,
                                tooltip=tooltip_base,
                                icon=folium.Icon(color='blue', icon='square', prefix='fa')
                            ).add_to(m)
                        
                        elif geom_type in ['Polygon', 'MultiPolygon']:
                            if geom_type == 'Polygon':
                                coords = [[[point[1], point[0]] for point in row.geometry.exterior.coords]]
                                for interior in row.geometry.interiors:
                                    coords.append([[point[1], point[0]] for point in interior.coords])
                            else:  # MultiPolygon
                                coords = []
                                for polygon in row.geometry.geoms:
                                    poly_coords = [[point[1], point[0]] for point in polygon.exterior.coords]
                                    coords.append(poly_coords)
                            
                            folium.Polygon(
                                locations=coords,
                                popup=popup_ins,
                                tooltip=tooltip_base,
                                color='blue',
                                weight=2,
                                fill=True,
                                fillColor='lightgray',
                                fillOpacity=0.2,
                                dashArray='5, 5' if row['Dt entrada'] is None else None,  # Linha tracejada
                            ).add_to(m)
                            # Calcular centroide do polígono
                            if hasattr(row, 'geometry') and row.geometry:
                                centroid = row.geometry.centroid
                                centroid_lat, centroid_lon = centroid.y, centroid.x
                            else:
                                # Calcular centroide manualmente das coordenadas
                                lats = [coord[0] for coord in coords[0]]  # coords[0] porque é lista de listas
                                lons = [coord[1] for coord in coords[0]]
                                centroid_lat = sum(lats) / len(lats)
                                centroid_lon = sum(lons) / len(lons)

                            # Adicionar ícone discreto no centroide
                            folium.Marker(
                                location=[centroid_lat, centroid_lon],
                                color='violet',
                                popup=popup_ins,
                                tooltip=tooltip_base,
                                icon=folium.Icon(
                                    color='violet',
                                    icon='circle',
                                    prefix='fa',
                                    # icon_size=(35, 35)  # Tamanho pequeno mas visível
                                )
                            ).add_to(m)
                            # Adicionar outros tipos de geometry conforme necessário...
                    
                    else:
                        # SEM GEOMETRY
                        lat_PARA, lon_PARA = self._get_coordinates_from_row(row)
                        popup_ins = folium.Popup(self.create_popup_ins(row), max_width=300)
                        if lat_PARA is not None and lon_PARA is not None:
                            custom_icon = BeautifyIcon(
                                icon="square",
                                icon_shape="square",
                                border_width=1,
                                border_color="#000",
                                text_color="#000",
                                background_color="gray",
                                inner_icon_style="font-size:12px;padding-top:-5px;",
                            )
                            
                            folium.Marker(
                                location=[lat_PARA, lon_PARA],
                                popup=popup_ins,
                                tooltip=tooltip_base,
                                # icon=custom_icon,
                            ).add_to(m)
                            
                            # st.write(f"  - Instalação PARA (LAT/LON): {tooltip_base}")
                            
                except Exception as e:
                    st.error(f"❌ Erro ao processar instalação PARA {row.get('ins_id', 'N/A')}: {str(e)}")
                    import traceback
                    st.error(f"Traceback: {traceback.format_exc()}")
                    continue
                
        # Adicionar equipamentos LTR
        if not gdf_equipamentos.empty:
            
            # ✅ PROCESSAR GEOMETRIAS ANTES DE PLOTAR
            # st.write("🔄 Processando geometrias das linhas...")
            linhas_processadas = processar_geometrias_linha(gdf_equipamentos)
            # st.write(f"✅ Processadas {len(linhas_processadas)} linhas")
            # st.data_editor(linhas_processadas, use_container_width=True)
            # ✅ PLOTAR LINHAS PROCESSADAS
            self.plotar_linhas_processadas(linhas_processadas, m)

        
       
        # Adicionar funcionalidades do mapa
        try:
            # st.write("🗺️ Adicionando funcionalidades do mapa...")
            self._add_map_features(m)
            # st.success("✅ Funcionalidades do mapa adicionadas")
        except Exception as e:
            st.error(f"❌ Erro ao adicionar funcionalidades do mapa: {str(e)}")
            import traceback
            st.error(f"Traceback: {traceback.format_exc()}")
        
        return m

    def calcula_centroid(self, row, coords):
        if hasattr(row, 'geometry') and row.geometry:
            centroid = row.geometry.centroid
            centroid_lat, centroid_lon = centroid.y, centroid.x
        else:
                                # Calcular centroide manualmente das coordenadas
            lats = [coord[0] for coord in coords[0]]  # coords[0] porque é lista de listas
            lons = [coord[1] for coord in coords[0]]
            centroid_lat = sum(lats) / len(lats)
            centroid_lon = sum(lons) / len(lons)
        return centroid_lat,centroid_lon

    def _add_map_features(self, m: folium.Map):
        """Adiciona funcionalidades do mapa antigo"""
        
        # Adicionar caixa de busca
        Geocoder(collapsed=True, position="topleft").add_to(m)
        
        # Adicionar mini mapa
        MiniMap(tile_layer="cartodbpositron", position="bottomright").add_to(m)
        
        # Adicionar popup de coordenadas
        m.add_child(folium.LatLngPopup())
        
        
        # Adicionar camada OpenTopoMap
        folium.TileLayer(
            'https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png',
            attr='Map data: &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, <a href="http://viewfinderpanoramas.org">SRTM</a> | Map style: &copy; <a href="https://opentopomap.org">OpenTopoMap</a> (<a href="https://creativecommons.org/licenses/by-sa/3.0/">CC-BY-SA</a>)',
            name="OpenTopoMap",
            max_zoom=19,
        ).add_to(m)
        
        # Adicionar camada Esri.WorldImagery
        folium.TileLayer(
            "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
            attr='Tiles &copy; Esri &mdash; Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community',
            name="Esri.WorldImagery",
            max_zoom=19,
        ).add_to(m)

        # Adicionar controle de camadas
        folium.LayerControl().add_to(m)
        
        # Adicionar ferramenta de medição
        measure_control = MeasureControl(
            position="topright",
            active_color="red",
            completed_color="red",
            primary_length_unit="meters",
        )
        m.add_child(measure_control)
        
        # Adicionar ferramenta de desenho (polígonos, polylines, etc)
        draw = Draw(
            export=True,
            position='topleft',
            draw_options={
                'polyline': {
                    'shapeOptions': {
                        'color': '#3388ff',
                        'weight': 3,
                        'opacity': 0.8
                    }
                },
                'polygon': {
                    'shapeOptions': {
                        'color': '#3388ff',
                        'weight': 2,
                        'opacity': 0.8,
                        'fill': True,
                        'fillOpacity': 0.3,
                        'fillColor': '#3388ff'
                    }
                },
                'circle': {
                    'shapeOptions': {
                        'color': '#3388ff',
                        'weight': 2
                    }
                },
                'rectangle': {
                    'shapeOptions': {
                        'color': '#3388ff',
                        'weight': 2
                    }
                }
            }
        )
        draw.add_to(m)
   
#################################################################################################################################    
# Implementação no seu código principal
def processar_dados_gis(dfeqps: Dict[str, List]):
    """Função principal para processar dados GIS"""
    
    
    # Configurações
    pathGis = os.getenv('PATH_GIS', './GISjeosonSGBDIT')
    arquivo_gis_lt = "Linha de Transmissão.geojson"
    arquivo_gis_lt_sub = "Trecho Subterrâneo.geojson"
    arquivo_gis_ins = "Subestação.geojson"
    arquivo_gis_torres = "Torre ou Ponto (Subterrânea).geojson"
    # Inicializar processador
    gis_processor = GISDataProcessor(pathGis)
    
    # Buscar dados dos equipamentos
    with st.spinner("🔍 Buscando dados GIS dos equipamentos..."):
        gdf_equipamentos, gdf_instalacoesDe, gdf_instalacoesPara = gis_processor.find_equipment_data(
            dfeqps, arquivo_gis_lt, arquivo_gis_lt_sub, arquivo_gis_ins 
        )
    # st.data_editor(gdf_equipamentos, use_container_width=True)
    # Verificar se há dados para exibir
    tem_dados = (not gdf_equipamentos.empty or 
                not gdf_instalacoesDe.empty or 
                not gdf_instalacoesPara.empty)
    if tem_dados:
        # Tabs para organizar visualizações
        tab1, tab2 = st.tabs(["🗺️ Mapa Interativo", "📋 Dados Detalhados"])
        
        with tab1:
            st.subheader("Mapa dos Equipamentos e Instalações")
            
            # Criar e exibir mapa
            mapa = gis_processor.create_interactive_map(
                gdf_equipamentos, gdf_instalacoesDe, gdf_instalacoesPara
            )
            
            # Renderizar o mapa
            folium_static(mapa, width=None, height=1000 )# width=1600, height=1000
            
        
        with tab2:
            st.subheader("Dados Detalhados")
            
            # Mostrar dados dos equipamentos
            if not gdf_equipamentos.empty:
                st.write("**Equipamentos (LTR):**")
                df_display = gdf_equipamentos
                try:
                    st.data_editor(df_display, use_container_width=True)
                except Exception as e:
                    st.data_editor(df_display.drop(columns=['geometry'], errors='ignore'), use_container_width=True)
            
            # Mostrar dados das instalações DE
            if not gdf_instalacoesDe.empty:
                st.write("**Instalações DE:**")
                df_display = gdf_instalacoesDe
                try:
                    st.data_editor(df_display, use_container_width=True)
                except Exception as e:
                    st.data_editor(df_display.drop(columns=['geometry'], errors='ignore'), use_container_width=True)
            
            # Mostrar dados das instalações PARA
            if not gdf_instalacoesPara.empty:
                st.write("**Instalações PARA:**")
                df_display = gdf_instalacoesPara
                try:
                    st.data_editor(df_display, use_container_width=True)
                except Exception as e:
                    st.data_editor(df_display.drop(columns=['geometry'], errors='ignore'), use_container_width=True)
    
    else:
        st.warning("⚠️ Nenhum dado GIS encontrado para os equipamentos selecionados")
    
    return gdf_equipamentos, gdf_instalacoesDe, gdf_instalacoesPara

load_dotenv()
class RDOEquipmentMonitor:
    def __init__(self, base, sql_query, email_recipient="ivan@ons.org.br"):
        self.base = base
        self.sql_query = sql_query
        self.email_recipient = email_recipient
        self.processed_records = set()
        self.load_processed_records()
        
    def load_processed_records(self):
        """Carrega os registros já processados de um banco SQLite"""
        try:
            conn = sqlite3.connect('processed_rdo.db')
            cursor = conn.cursor()
            cursor.execute('''CREATE TABLE IF NOT EXISTS processed_records
                             (record_id TEXT PRIMARY KEY)''')
            cursor.execute('SELECT record_id FROM processed_records')
            self.processed_records = {row[0] for row in cursor.fetchall()}
            conn.close()
        except Exception as e:
            st.error(f"Erro ao carregar registros processados: {e}")
    
    def mark_as_processed(self, record_id):
        """Marca um registro como processado no banco SQLite"""
        try:
            conn = sqlite3.connect('processed_rdo.db')
            cursor = conn.cursor()
            cursor.execute('INSERT OR IGNORE INTO processed_records (record_id) VALUES (?)', (record_id,))
            conn.commit()
            conn.close()
            self.processed_records.add(record_id)
        except Exception as e:
            st.error(f"Erro ao marcar registro como processado: {e}")
    
    def check_new_equipment(self, df):
        """Identifica novos equipamentos não processados"""
        new_equipments = []
        for _, row in df.iterrows():
            record_id = f"{row['ID eqp']}_{row['Data início']}"
            if record_id not in self.processed_records:
                new_equipments.append((record_id, row))
        return new_equipments
    
    def check_equipment_status(self, base, equipment_id, tpeqp_id):
        """Consulta o status do equipamento na base de dados"""
        search_term = [None, None]
        search_term[0] = equipment_id
        search_term[1] = tpeqp_id
        status = 'Todos(-desativados)'
        result, _ = search(search_term, base, status, 'rdo_eqp')
        
        if result.empty:
            return {"status": "Não encontrado"}
        
        result = tratar_dados(result)

        # Formata as colunas de data no DataFrame
        colunas_data = ['Dt entrada', 'Dt prevista', 'DT desativa']
        for coluna in colunas_data:
            if coluna in result.columns:
                result[coluna] = pd.to_datetime(result[coluna], errors='coerce').dt.strftime('%d/%m/%Y')
                result[coluna] = result[coluna].replace('NaT', None).fillna('N/A')

        # Agora pode acessar os valores já formatados
        equipment_data = result.iloc[0]
        dt_entrada = equipment_data.get('Dt entrada')  

        if pd.isna(dt_entrada) or dt_entrada in [None, '']:
            status_msg = "Novo"
            status_desc = "Equipamento novo. Favor incluir datas na BDT."
        else:
            status_msg = "Existente"
            status_desc = f"Equipamento já datado (entrada: {dt_entrada}). Favor verificar."
        
        return {
            "status": status_msg,
            "status_description": status_desc,  # Adicionando descrição mais clara
            "data_entrada": dt_entrada,
            "outros_dados": equipment_data.to_dict()
        }
    
    

    def send_email(self, subject, body):
        config = get_config()
        signature = load_signature()
        try:
            msg = MIMEMultipart('alternative')
            msg['From'] = config['email_from']
            msg['To'] = self.email_recipient
            msg['Subject'] = subject
            
            # Se o body já for HTML, não faz replace de \n para <br>
            # if "<html>" in body.lower():
            body_html = body
            # else:
                # body_html = body.replace('\n', '<br>')

            # Cria a parte HTML do e-mail
            html_text = f"""
                <!DOCTYPE html>
                <html>
                <head>
                    <style>
                        /* Estilos gerais */
                        ul.compact-list {{ margin: 0; padding-left: 20px; list-style: none; }}
                        ul.compact-list li {{ margin-bottom: 3px; padding: 0; }}
                        ul.compact-list li:last-child {{ margin-bottom: 0; }}
                        /* Estilos de tabela opcionais */
                        table {{ border-collapse: collapse; width: 100%; margin-top: 1em; }}
                        th, td {{ border: 1px solid #ddd; padding: 8px; vertical-align: top; text-align: left; }}
                        th {{ background-color: #f2f2f2; }}
                        table {{
                            width: 100%;
                            border-collapse: collapse;
                            font-family: Arial, sans-serif;
                        }}
                        th, td {{
                            padding: 10px;
                            text-align: left;
                            vertical-align: top;
                            border: 1px solid #ddd;
                        }}
                        th {{
                            background-color: #f2f2f2;
                        }}
                        .column {{
                            width: 50%;
                        }}
                        ul {{
                            margin: 0;
                            padding-left: 20px;
                        }}

                        /* Estilos da assinatura (movidos para cá) */
                        .signature {{
                            /* Removido width/max-width/margin para evitar conflito com table geral */
                            /* Ajuste conforme necessário ou use ID/classe mais específica */
                            border-collapse: collapse; /* Já definido acima, pode remover */
                            /* border: none; /* Para remover borda da tabela da assinatura */
                        }}
                        .signature td {{ /* Estilo específico para TD da assinatura */
                            border: none; /* Remove borda dos TDs da assinatura */
                            padding: 0; /* Ajuste o padding se necessário */
                            vertical-align: top;
                        }}
                        .logo-column {{
                            width: 250px; /* Largura da coluna do logo */
                            padding-right: 15px;
                        }}
                        .divider {{
                            width: 1px;
                            background-color: #CCC;
                        }}
                        .info-column {{
                            padding-left: 15px;
                        }}
                        .info-column p {{ /* Estilo para parágrafos dentro da coluna de info */
                            margin: 0 0 5px 0; /* Ajuste margens */
                            line-height: 1.4; /* Ajuste espaçamento entre linhas */
                        }}
                        .info-column strong {{ /* Estilo para nome em negrito */
                            /* Adicione estilos específicos se necessário */
                        }}
                        .social-icons {{
                            margin-top: 10px;
                        }}
                        .social-icons img {{
                            width: 20px;
                            height: 20px;
                            margin-right: 5px;
                            vertical-align: middle; /* Alinha melhor os ícones com texto */
                        }}
                    </style>
                </head>
                <body>
                    {body_html}
                    {signature}
                </body>
                </html>
            """
            html_part = MIMEText(html_text, 'html')
            
            msg.attach(html_part)
            print("DEBUG - Enviando e-mail para:", self.email_recipient, html_text)
            with smtplib.SMTP(config['smtp_server'], config['smtp_port']) as server:
                server.send_message(msg)
            
            return True
        except Exception as e:
            st.error(f"Erro: {e}")
            print(f"DEBUG - Erro completo:\n{traceback.format_exc()}")
            return False      
    
    def process_new_equipments(self, base, df):
        """Processa novos equipamentos encontrados"""
        new_equipments = self.check_new_equipment(df)
        for record_id, equipment in new_equipments:
            equipment_id = equipment['ID eqp']
            tpeqp_id = equipment['Tipo']
            status = self.check_equipment_status(base, equipment_id, tpeqp_id)
            subject, body = format_email_body(equipment_id, equipment, status)
                      
            
            if self.send_email(subject, body):
                self.mark_as_processed(record_id)
                st.success(f"E-mail enviado para {self.email_recipient} sobre o equipamento {equipment_id}")



# Carrega as variáveis do arquivo .env
KEY_FILE = "encryption.key"
PASSWORD_FILE = "password.enc"
def load_key():
    with open(KEY_FILE, "rb") as key_file:
        return key_file.read()


@st.cache_data
# IMPORTANTE: Cache the conversion to prevent computation on every rerun

def convert_df(data, file_type, **kwargs):
    """
    Converte DataFrame para Excel com formatação avançada
    VERSÃO CORRIGIDA - Trata valores NaT/NaN
    """
    
    if file_type == 'csv':
        return data.to_csv(index=False).encode('utf-8')
    
    elif file_type == 'xlsx':
        # Parâmetros opcionais com valores padrão
        sheet_name = kwargs.get('sheet_name', 'Dados')
        table_style = kwargs.get('table_style', 'Table Style Medium 2')
        header_color = kwargs.get('header_color', '#4472C4')
        freeze_panes = kwargs.get('freeze_panes', True)
        auto_filter = kwargs.get('auto_filter', True)
        
        output = BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet(sheet_name)
        
        # === FORMATOS ===
        header_format = workbook.add_format({
            'bold': True,
            'text_wrap': True,
            'valign': 'top',
            'fg_color': header_color,
            'font_color': 'white',
            'border': 1
        })
        
        cell_format = workbook.add_format({
            'border': 1,
            'align': 'left',
            'valign': 'vcenter'
        })
        
        number_format = workbook.add_format({
            'border': 1,
            'align': 'right',
            'num_format': '#,##0.00'
        })
        
        date_format = workbook.add_format({
            'border': 1,
            'align': 'center',
            'num_format': 'dd/mm/yyyy'
        })
        
        # === ESCREVER CABEÇALHOS ===
        for col_num, column in enumerate(data.columns):
            worksheet.write(0, col_num, column, header_format)
        
        # === ESCREVER DADOS COM TRATAMENTO DE NaT/NaN ===
        for row_num, row_data in enumerate(data.itertuples(index=False), 1):
            for col_num, value in enumerate(row_data):
                
                # 🔥 TRATAMENTO PRINCIPAL - Verificar se é NaT ou NaN
                if pd.isna(value) or pd.isnull(value):
                    worksheet.write(row_num, col_num, "", cell_format)
                
                # Verificar se é data/datetime válida
                elif isinstance(value, (pd.Timestamp, pd.DatetimeIndex)) or pd.api.types.is_datetime64_any_dtype(type(value)):
                    # Verificar se não é NaT antes de escrever
                    if pd.notna(value):
                        worksheet.write(row_num, col_num, value, date_format)
                    else:
                        worksheet.write(row_num, col_num, "", cell_format)
                
                # Números
                elif isinstance(value, (int, float, np.integer, np.floating)):
                    if not np.isnan(value) if isinstance(value, float) else True:
                        worksheet.write(row_num, col_num, value, number_format)
                    else:
                        worksheet.write(row_num, col_num, "", cell_format)
                
                # Texto e outros
                else:
                    worksheet.write(row_num, col_num, str(value), cell_format)
        
        # === CRIAR TABELA ===
        if not data.empty:
            worksheet.add_table(0, 0, len(data), len(data.columns) - 1, {
                'columns': [{'header': col} for col in data.columns],
                'style': table_style,
                'autofilter': auto_filter
            })
        
        # === AJUSTAR COLUNAS ===
        for col_num, column in enumerate(data.columns):
            # Calcular largura considerando valores não-nulos
            col_data = data[column].dropna().astype(str) if not data[column].empty else pd.Series([''])
            max_length = max(
                len(str(column)),  # Tamanho do cabeçalho
                col_data.str.len().max() if not col_data.empty else 0
            )
            worksheet.set_column(col_num, col_num, min(max(max_length + 2, 10), 50))
        
        # === CONGELAR PAINÉIS ===
        if freeze_panes:
            worksheet.freeze_panes(1, 0)
        
        workbook.close()
        output.seek(0)
        return output.getvalue()
        
def format_email_body(equipment_id, equipment, status):
    """Formata o corpo do email em duas colunas HTML"""
    # --- Limpe os dados ANTES de montar o HTML ---
    equipment_id_cleaned = str(equipment_id).strip() # Converte para str e remove espaços/quebras de linha
    equipamento_cleaned = str(equipment.get('Equipamento', 'N/A')).strip()
    tipo_cleaned = str(equipment.get('Tipo', 'N/A')).strip()
    data_inicio_cleaned = str(equipment.get('Data início', 'N/A')).strip()
    cos_cleaned = str(equipment.get('COS', 'N/A')).strip()
    observacao_cleaned = str(equipment.get("Observação", 'N/A')).strip()
    
    outros_dados = status.get('outros_dados', {})
    outros_dados_html = "<ul>"
    equipment_html = "<ul>"
    equipment_dict = equipment.to_dict()
    for key, value in equipment_dict.items():
        if pd.isna(value):
            value = "N/A"
        equipment_html += f"<li><strong>{key}:</strong> {value}</li>"    
    equipment_html += "</ul>"
    for key, value in outros_dados.items():
        if pd.isna(value):
            value = "N/A"
        outros_dados_html += f"<li><strong>{key}:</strong> {value}</li>"
    outros_dados_html += "</ul>"
    
    subject = f"Novo Equipamento Detectado RDO do dia {equipment.get('Data início', 'N/A')}:\r\n{equipment.get('Equipamento', 'N/A')} ({equipment_id})"
    
    body = f"""
    <h2>{subject}</h2>
    <table>
        <tr>
            <th class="column">Detalhes do Equipamento RDO</th>
            <th class="column">Dados da Base de Dados</th>
        </tr>
    <tr>
        <td>
            {equipment_html}
        </td>
        <td>
            <p><strong>Status:</strong> {status.get('status_description', 'N/A')}</p>
            {outros_dados_html} 
        </td>
    </tr>
</table>
    """
    
    return subject, body


def decrypt_password():
    """Descriptografa a senha armazenada."""
    try:
        key = load_key()
        fernet = Fernet(key)
        if os.path.exists(PASSWORD_FILE):
            with open(PASSWORD_FILE, "rb") as password_file:
                encrypted = password_file.read()
            return fernet.decrypt(encrypted).decode()
        else:
            print("Arquivo de senha não encontrado.")
            return None
    except Exception as e:
        print(f"Erro ao descriptografar a senha: {e}")
        return None


def load_signature():
    try:
        with open('assinaturaIvan.html', 'r', encoding='windows-1252') as f:
            return f.read()
    except FileNotFoundError:
        return "\n--\nAssinatura padrão (arquivo não encontrado)"

def get_config():
    """Carrega configurações do .env com tratamento especial para senhas criptografadas"""
    load_dotenv()
    
    config = {
        # Configurações de email
        'smtp_server': os.getenv('SMTP_SERVER'),
        'smtp_port': int(os.getenv('SMTP_PORT', 587)),
        'email_recipient': os.getenv('EMAIL_RECIPIENT'),
        'email_from': os.getenv('EMAIL_FROM'),
        
        # Outras configurações
        'environment': os.getenv('ENVIRONMENT', 'production'),
        'debug_mode': os.getenv('DEBUG_MODE', 'False').lower() == 'true'
    }
    
    # Tratamento especial para a senha
    if os.getenv('OUTLOOK_PASSWORD') == 'encrypted':
        config['outlook_password'] = decrypt_password()
    else:
        config['outlook_password'] = os.getenv('OUTLOOK_PASSWORD')
    
    return config
# Ajuste para ignorar warnings do Python
warnings.filterwarnings('ignore')

def calcular_centro(coordenadas):
    # Extrai os valores de X e Y
    """
    Calcula o centro de um dicionário de coordenadas.
    
    Recebe um dicionário de coordenadas no formato {nome: (x, y)} e
    retorna o centro (x, y) do polígono delimitado por essas coordenadas.
    """
    
    x_vals = [coord[0] for coord in coordenadas.values()]
    y_vals = [coord[1] for coord in coordenadas.values()]

    try:
        # Calcula a média dos valores de X e Y
        x_centro = sum(x_vals) / len(x_vals)
        y_centro = sum(y_vals) / len(y_vals)
    except ZeroDivisionError:
        # Se não houver coordenadas, retorna None
        return 0, 0
    
    return x_centro, y_centro


def converter_para_utm(lat, lon, esc=1, fator_reducao=0.0001, dist_max=100000, distancia_minima_ref=200):
    """
    Converte coordenadas geográficas (latitude e longitude em graus decimais) para o sistema de coordenadas UTM (em metros).
    Aplica uma redução quadrática às distâncias e garante uma distância mínima do ponto de referência.
    
    Parameters
    ----------
    lat : float
        Latitude em graus decimais.
    lon : float
        Longitude em graus decimais.
    esc : int, optional
        Escala de ajuste final das coordenadas. Default é 1.
    fator_reducao : float, optional
        Fator que controla a intensidade da redução quadrática. Default é 0.0001.
    dist_max : float, optional
        Distância característica (em metros no espaço UTM) para a fórmula de redução. Default é 100000 (100km).
    distancia_minima_ref : float, optional
        Distância mínima (em metros no espaço UTM, antes da escala 'esc') que um ponto deve ter
        do ponto de referência (x_ref, y_ref) após a redução. Default é 200.
    
    Returns
    -------
    x_adjusted, y_adjusted : tuple of two floats
        Coordenadas em metros, ajustadas para o ponto de referência, com redução quadrática,
        garantia de distância mínima do referência, e escala final.
    """
    # Sistema de coordenadas de entrada (geográficas WGS84)
    in_proj = Proj(init='epsg:4326') # WGS84

    # Sistema de coordenadas de saída (World Mercator - usado pelo Google Maps, OpenStreetMap)
    # Ou você pode usar uma zona UTM específica se todos os seus pontos estiverem em uma.
    # Ex: Proj(proj='utm', zone=23, south=True, ellps='WGS84', preserve_units=False) para zona 23S
    # Usar World Mercator (epsg:3395) é uma escolha comum para visualizações amplas.
    out_proj = Proj(init='epsg:3395')

    # Converta as coordenadas para metros
    x_utm, y_utm = transform(in_proj, out_proj, lon, lat)

    # Ponto de referência (em metros UTM). Atualmente (0,0).
    # Se você tivesse um ponto central diferente, você o definiria aqui.
    x_ref, y_ref = 0, 0 
    
    x_original_rel_ref = (x_utm - x_ref)
    y_original_rel_ref = (y_utm - y_ref)
    
    # Calcula a distância original do ponto ao ponto de referência
    dist_original_from_ref = math.sqrt(x_original_rel_ref**2 + y_original_rel_ref**2)
    
    # Aplica a função quadrática para redução
    x_reduzido = x_original_rel_ref
    y_reduzido = y_original_rel_ref

    if dist_original_from_ref > 0: # Evita divisão por zero se o ponto estiver na referência
        # A fórmula é: dist_reduzida = dist_original_from_ref / (1 + fator_reducao * (dist_original_from_ref/dist_max)^2)
        fator_q = 1 + fator_reducao * (dist_original_from_ref / dist_max)**2
        
        x_reduzido = x_original_rel_ref / fator_q
        y_reduzido = y_original_rel_ref / fator_q
    
    # --- IMPLEMENTAÇÃO DA DISTÂNCIA MÍNIMA DO PONTO DE REFERÊNCIA ---
    dist_reduzida_from_ref = math.sqrt(x_reduzido**2 + y_reduzido**2)
    
    x_com_dist_min = x_reduzido
    y_com_dist_min = y_reduzido

    # Se a distância reduzida for menor que a mínima desejada (e maior que zero)
    if 0 < dist_reduzida_from_ref < distancia_minima_ref:
        # Calcula o fator de escala para "empurrar" o ponto para a distância mínima
        fator_escala_min_dist = distancia_minima_ref / dist_reduzida_from_ref
        x_com_dist_min = x_reduzido * fator_escala_min_dist
        y_com_dist_min = y_reduzido * fator_escala_min_dist
    elif dist_reduzida_from_ref == 0 and distancia_minima_ref > 0:
        # Caso especial: o ponto está exatamente na origem (x_ref, y_ref) após a redução.
        # Precisamos movê-lo para uma direção arbitrária (ou definida) para a distancia_minima_ref.
        # Vamos movê-lo ao longo do eixo x positivo por padrão, mas isso pode ser aleatório.
        # Se você tiver muitos pontos na origem, eles todos irão para o mesmo lugar (dist_min, 0).
        # Uma pequena perturbação aleatória seria melhor se isso for um problema.
        # Por simplicidade, vamos apenas mover para (distancia_minima_ref, 0) em relação à referência.
        # No entanto, se x_original_rel_ref e y_original_rel_ref não eram ambos zero,
        # o ponto não deveria ter chegado a dist_reduzida_from_ref == 0.
        # Esse caso é mais para se o ponto original *era* o ponto de referência.
        # Se o ponto original era (x_ref, y_ref), ele permanecerá lá (0,0 relativo)
        # e a lógica acima `0 < dist_reduzida_from_ref` não o pegaria.
        # Se lat,lon = ref_lat,ref_lon, então x_original_rel_ref e y_original_rel_ref são 0.
        # dist_original_from_ref = 0, x_reduzido = 0, y_reduzido = 0.
        # dist_reduzida_from_ref = 0.
        # O if `0 < dist_reduzida_from_ref < distancia_minima_ref` não é ativado.
        # Se você *realmente* quer que um ponto que *é* o ponto de referência seja movido:
        if x_original_rel_ref == 0 and y_original_rel_ref == 0 and distancia_minima_ref > 0:
             # Mover arbitrariamente, por exemplo, ao longo do eixo x
             x_com_dist_min = distancia_minima_ref 
             y_com_dist_min = 0
        # Caso contrário, se dist_reduzida_from_ref é 0 porque o ponto não é o ponto de referência,
        # mas a redução o levou a 0 (improvável com a fórmula atual se dist_original > 0),
        # ele permaneceria (0,0) relativo.

    # Aplica a escala final
    x_adjusted = x_com_dist_min / esc
    y_adjusted = y_com_dist_min / esc
    
    return x_adjusted, y_adjusted

def make_dynamic_config_dashes(criterio, valores, DASH_PATTERNS):
    
    config = {}
    for i, val in enumerate(valores[:5]):  # Só até 5 valores!
        config[(criterio, val)] = DASH_PATTERNS[i]
    return config

def get_edge_dashes(row, criterio, config_dashes):
    """
    row: Linha do DataFrame (pandas Series).
    criterio: Critério selecionado pelo usuário (string).
    config_dashes: Dict, ex: {(criterio, valor): [pattern]}
    """
    # Pega o valor da coluna referente ao critério
    # st.write(f"DEBUG - Critério: {criterio}, Valor na linha: {row}" )
    val = row[criterio]
    # Regra especial para Dt entrada (pode ser vazio ou preenchido)
    if criterio == 'Dt entrada':
        if pd.isna(val) or val == '':
            val = 'Vazio'
        else:
            val = 'Preenchido'
    padrao = config_dashes.get((criterio, val), None)
    # Retorna o dash encontrado, ou False (linha sólida) se nenhum
    return padrao if padrao is not None else False

def buscar_areas_eletricas(cosr, base='INBOUND'):
    """
    Busca a área elétrica de uma dada cosr.
    
    Parameters
    ----------
    cosr : str
        Código da cosr.
    base : str, optional
        Nome da base de dados do BDT. Default é 'INBOUND'.
    
    Returns
    -------
    str
        Código da área elétrica.
    """
    cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
    if cosr is None or cosr == '':
        where = 'WHERE '
    else:
        where = 'WHERE e.cos_id = ? AND '
    query = f"""
            SELECT DISTINCT ar.ido_areareg as areaelet 
            FROM 
            eqp as e 
            INNER JOIN {schema_2}areareg as ar ON ar.areareg_id=e.areareg_id 
            {where} 
            e.util_id like '%T%'
            ORDER BY ar.ido_areareg
            
    """ 
    areas = pd.read_sql_query(query, cnxn, params=cosr if cosr else None)
    cnxn.close()

    return areas


def execfile(filepath, globals=None, locals=None):
    with open(filepath, 'r', encoding='utf-8') as file:
        exec(compile(file.read(), filepath, 'exec'), globals, locals)

def tp_arranjo_por_estacao(estacao, base='INBOUND'):
    """
    Retorna o tipo de arranjo de uma estação.

    Parameters
    ----------
    estacao : str
        Código da estação.
    base : str, optional
        BDT ou INBOUND. The default is 'INBOUND'.

    Returns
    -------
    str
        Tipo de arranjo da estação.
    """
    cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
    query = f"""
            SELECT est.arranjo_id as tipo FROM {schema_2}est AS est WHERE est.est_id= ?
            
    """
    
    tipo = pd.read_sql_query(query, cnxn, params=estacao)
    cnxn.close

    return tipo.loc[0, 'tipo'].strip()  

def busca_cnc_nao_associado(search_nao_conect, ligs_sba, base='INBOUND', schema_1='', schema_2='', schema_3='', schema_4=''):
    """
    Busca os equipamentos CNC que n o est o associados a uma SBA em uma determinada barra est1 e lig a o ligs.

    Parameters
    ----------
    search_nao_conect : tuple
        Tupla contendo a barra est1, as liga es ligs, e o ID do equipamento principal id_eqp_prin.
    ligs_sba : list
        Lista de liga es que conectam a SBA.
    base : str, optional
        BDT ou INBOUND. The default is 'INBOUND'.

    Returns
    -------
    pandas.DataFrame
        Um Dataframe com as informa es sobre os equipamentos CNC que n o est o associados a uma SBA.
    """
    base='INBOUND'
    cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
    est1, ligs, id_eqp_prin = search_nao_conect
    # schema_1 = 'inbound.bdt.' if base == 'INBOUND' else ''
    # schema_2 = 'inbound.dbo.' if base == 'INBOUND' else ''
    top1 = ' TOP 1 ' if base == 'INBOUND' else ' FIRST 1 ' #não funcionou pois o informix não aceita o FIRST em subconsultas
    ligs_str = "', '".join(ligs)
    query = f"""
            SELECT eqp.eqp_id, 
            eqp.tpeqp_id,
            eqp.fameqp_id,
            eqp.ido_ons, 
            eqp.nomelongo, 
            eqp.tpmalha_id,
            eqp.tprede_id,
            ageprop.nomecurto as age_prop,
            ageoper.nomecurto as age_oper,
            eqp.cod_numoperacionalons as nopo,
            eqp.id_tpfuncaoeqp as ft,
            eqp.est_id_1 as est1,
            eqp.est_id_2 as est2,
            cnc.tpeqp_id_assoc, 
            cnc.eqp_id_assoc, 
            l.lig_id as lig1,
                (SELECT {top1} lig.lig_id 
                    FROM {schema_1}lig as lig 
                    where lig.eqp_id = l.eqp_id and lig.lig_id <> l.lig_id 
                ) as lig2   
        FROM {schema_1}lig as l 
            INNER JOIN {schema_2}eqp AS eqp ON (l.eqp_id = eqp.eqp_id and l.tpeqp_id = eqp.tpeqp_id) 
            LEFT JOIN {schema_2}age ageprop ON (ageprop.age_id=eqp.age_id_prop) 
            LEFT JOIN {schema_2}age ageoper ON (ageoper.age_id=eqp.age_id_oper)
            LEFT JOIN {schema_2}cnc as cnc ON (cnc.eqp_id=eqp.eqp_id)
            where l.est_id = '{est1}' and l.lig_id in ('{ligs_str}') and cnc.eqp_id_assoc is null and l.tpeqp_id = 'CNC' 
        """
    # print(est1, ligs_str, id_eqp_prin)
    # st.write(query)
    
    dados = pd.read_sql_query(query, cnxn) #params=(est1, ligs_str, id_eqp_prin))
    cnxn.close()
    # print('dados:\n', dados)
    if dados.empty:
        return dados
    est1 = dados.loc[0, 'est1']
    lig2 = dados.loc[0, 'lig2']
    ido = dados.loc[0, 'ido_ons']
    while not lig2 in ligs_sba:
        dados2 = busca_cnc_conectados(est1, lig2, ido, base, schema_1, schema_2, schema_3, schema_4)
        # print(lig2, ido)
        # print('dados2', dados2)
        if dados2.shape[0] == 1:
            dados = pd.concat([dados, dados2], ignore_index=True)
            est1 = dados2.loc[0, 'est1']
            lig2 = dados2.loc[0, 'lig2']
            ido = dados2.loc[0, 'ido_ons']
        elif dados2.shape[0] > 1:
            for idx, row in dados2.iterrows():
                est1 = row['est1']
                lig2 = row['lig2']
                ido = row['ido_ons']
                dados3 = busca_cnc_conectados(est1, lig2, ido, base, schema_1, schema_2, schema_3, schema_4)
                # print('busca_cnc_conectados', est1, lig2, ido, dados3.shape[0])
                # print('dados3', dados3)
                if dados3.shape[0] > 0 and dados3.loc[0, 'tpeqp_id'] == 'CNC':
                    # Converta a Series 'row' em um DataFrame antes de concatenar
                    row_df = pd.DataFrame([row])
                    dados = pd.concat([dados, row_df], ignore_index=True)
                    break
    return dados

def busca_cnc_conectados(est1, lig2, ido, base='INBOUND', schema_1='', schema_2='', schema_3='', schema_4=''):
    """
    Busca todos os equipamentos CNC conectados
    a uma determinada barra est1, ligacao lig2 e ido_ons diferente de ido

    Parameters
    ----------
    est1 : str
        Barra de origem
    lig2 : str
        Ligacao de origem
    ido : str
        ido_ons diferente
    base : str, optional
        BDT ou INBOUND. The default is 'INBOUND'.

    Returns
    -------
    pandas.DataFrame
        DataFrame com os equipamentos CNC conectados
    """
    # schema_1 = 'inbound.bdt.' if base == 'INBOUND' else ''
    # schema_2 = 'inbound.dbo.' if base == 'INBOUND' else ''

    query = f"""
            SELECT l.eqp_id, 
            l.tpeqp_id,
            eqp.fameqp_id,
            eqp.ido_ons, 
            eqp.nomelongo,
            eqp.tpmalha_id,
            eqp.tprede_id,
            ageprop.nomecurto as age_prop,
            ageoper.nomecurto as age_oper,
            eqp.cod_numoperacionalons as nopo,
            eqp.id_tpfuncaoeqp as ft,
            eqp.est_id_1 as est1,
            eqp.est_id_2 as est2,
            cnc.tpeqp_id_assoc, 
            cnc.eqp_id_assoc, 
            l.lig_id as lig1,
                (SELECT TOP 1 lig.lig_id 
                    FROM {schema_1}lig as lig 
                    where lig.eqp_id = l.eqp_id and lig.lig_id <> l.lig_id 
                ) as lig2   
        FROM {schema_1}lig as l 
            INNER JOIN {schema_2}eqp AS eqp ON (l.eqp_id = eqp.eqp_id and l.tpeqp_id = eqp.tpeqp_id)
            LEFT JOIN {schema_2}age ageprop ON (ageprop.age_id=eqp.age_id_prop) 
            LEFT JOIN {schema_2}age ageoper ON (ageoper.age_id=eqp.age_id_oper)
            LEFT JOIN {schema_2}cnc as cnc ON (cnc.eqp_id=eqp.eqp_id)
        where l.est_id = ? and l.lig_id = ? and eqp.ido_ons <> ?
    """
    cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
    dados = pd.read_sql_query(query, cnxn, params=(est1, lig2, ido))
    # print(query)
    # print(est1, lig2, ido)
    if ido == 'PRBGI_69P0_DJ524':
        
        frame = inspect.currentframe()
        try:
            caller_frame = frame.f_back
            linha_chamada = caller_frame.f_lineno
            print("A função foi chamada na linha:", linha_chamada)
            print(ido, lig2)
            print(dados, lig2)
        finally:
            del frame
    cnxn.close
    return dados


def pesqger_gera_dfs(dados_pesqger):
    """
    Gera DataFrames para cada n v el de granularidade do Conjunto Gerador:
    - conjuntos_df: agrupa dados por Conjunto Gerador (ID conjunto, Conjunto, Agente Conjunto, Pt conex o CJ)
    - usinas_df: agrupa dados por Usina (ID da usina, Nome descritivo ins, CEG, Modalidade)
    - uges_df: agrupa dados por UGE (ID eqp, IDO ONS, Tp rede, Agente prop, Agente oper, Dt testes, Dt entrada, Dt prevista, Tipo Uge,  Suspens o)
    - dados_pesqger_graf: agrupa dados para gr fico (COS,ID conjunto, Conjunto, ID eqp,Dt entrada CJ, Agente conjunto, Pt conex o CJ, 
                                   ID da usina,Nome descritivo ins, CEG, Modalidade,IDO ONS, Tp rede, Agente prop, Agente oper, Dt testes, Dt entrada, Dt prevista, Tipo Uge,  Suspens o,Pot efetiva)
    """
    dados_pesqger_graf = dados_pesqger[['COS','ID conjunto', 'Conjunto', 'ID eqp','Dt entrada CJ', 'Agente conjunto', 'Pt conexão CJ', 'Pt conexão Usina',
                                        'ID da usina','Nome descritivo ins', 'CEG', 'Modalidade','IDO ONS', 'Tp rede', 'Agente prop', 
                                        'Agente oper', 'Dt testes', 'Dt entrada', 'Dt prevista', 'Tipo Uge',  'Suspensão','Pot efetiva']]
    dados_pesqger_graf = dados_pesqger_graf.drop_duplicates(subset=['ID eqp'])
    dados_pesqger_graf=dados_pesqger_graf.reset_index(drop=True)
    dados_pesqger_graf['UF']=dados_pesqger_graf['IDO ONS'].apply(lambda x: x[0:2])
    
    conjuntos_df = dados_pesqger[['ID conjunto', 'Conjunto', 'ID eqp','Dt entrada CJ', 'Agente conjunto', 'Pt conexão CJ', 'Pot efetiva']]
    conjuntos_df = conjuntos_df.drop_duplicates(subset=['ID eqp'])
    # print("conjutos_df>>>>>>>>", conjuntos_df)
    # conjuntos_df['Dt entrada CJ'] = conjuntos_df['Dt entrada CJ'].fillna('Sem data')
    conjuntos_df['Pot efetiva'] = pd.to_numeric(conjuntos_df['Pot efetiva'], errors='coerce')
    conjuntos_df = conjuntos_df.groupby(['ID conjunto', 'Conjunto', 'Agente conjunto', 'Pt conexão CJ']).agg({'Dt entrada CJ': 'min', 'Pot efetiva': 'sum'}).reset_index()

    # print("conjutos_df>>>>>>>>", conjuntos_df)
    conjuntos_df=conjuntos_df.reset_index(drop=True)

    # Dividir e agrupar dados_pesqger em usinas_df
    usinas_df = dados_pesqger[['ID conjunto','ID da usina','Nome descritivo ins', 'Dt testes Usi','Dt entrada Usi', 'CEG', 'Modalidade', 'ID eqp', 'Pt conexão Usina', 'Pot efetiva']] # 
    # print('usinas_df>>>>>>>', usinas_df)
    usinas_df = usinas_df.drop_duplicates(subset=['ID eqp'])                          
    # usinas_df['Dt testes Usi'] = usinas_df['Dt testes Usi'].fillna('Sem data')                         
    # usinas_df['Dt entrada Usi'] = usinas_df['Dt entrada Usi'].fillna('Sem data') 
    usinas_df['Pot efetiva'] = pd.to_numeric(usinas_df['Pot efetiva'], errors='coerce')                        
    usinas_df = usinas_df.groupby(['ID conjunto','ID da usina','Nome descritivo ins','CEG', 'Modalidade', 'Pt conexão Usina']).agg({'Dt testes Usi': 'min', 'Dt entrada Usi': 'min','Pot efetiva': 'sum'}).reset_index() 
    # print('usinas_df>>>>>>>', usinas_df)
    usinas_df=usinas_df.reset_index(drop=True)
    
    
    # Dividir e agrupar dados_pesqger em outro DataFrame
    uges_df = dados_pesqger[['ID conjunto','ID da usina', 'ID eqp', 'IDO ONS', 'Tp rede', 'Agente prop', 'Agente oper', 'Dt testes', 'Dt entrada', 'Dt prevista', 'Tipo Uge',  'Suspensão', 'Pot efetiva']] #'Inicio suspensão'
    # print('uges_df na função antes do drop', uges_df)
    uges_df = uges_df.drop_duplicates(subset=['ID eqp'])
    uges_df=uges_df.reset_index(drop=True)
   
    #inserir coluna booleana 'Selec'
    conjuntos_df.insert(0, 'Selec', False)
    usinas_df.insert(0, 'Selec', False)
    uges_df.insert(0, 'Selec', False)
    # sgis_df.insert(0, 'Selec', False)
    return conjuntos_df, usinas_df, uges_df, dados_pesqger_graf



# Função para aplicar a formatação condicionalmente
def conditional_formatting(col):
    # lista de campos que devem ser tratados como floats e não  como strings formatadas para Brasil
    """
    Função para aplicar formatação condicional a uma coluna Pandas.
    
    A formatação é feita com base na lista de campos listfloat.
    
    Se a coluna não faz parte da lista de floats e não faz parte da lista de campos numéricos, 
    a formatação é feita com formatar_numeros.
    
    Se a coluna faz parte da lista de floats, a formatação é feita de acordo com o tipo de dado.
    
    :param col: Coluna Pandas a ser formatada
    :return: Coluna formatada
    """
    listfloat=[
                "val_latitude_sindat",
                "val_longitude_sindat",
                "ins1_lat",
                "ins1_lon",
                "ins2_lat",
                "ins2_lon",
                "fp",
                "sn",
                "ext",
                "vn",
                "vn1",
                "vn2",
                "vn3",
                "estado",
                "diferenca",
                "r",
                "x",
                "s",
                "rps",
                "xps", 
                "rpt", 
                "xpt", 
                "rst", 
                "xst", 
                "rps_bdit",
                "VlrHisRct",
                "xps_bdit", 
                "rpt_bdit", 
                "xpt_bdit", 
                "rst_bdit", 
                "xst_bdit", 
                "rps_siger",
                "xps_siger", 
                "rpt_siger", 
                "xpt_siger", 
                "rst_siger", 
                "QtdTorLinTms",
                "xst_siger", 
                "r_bdit",
                "x_bdit",
                "b_bdit",
                "r_siger",
                "x_siger",
                "b_siger",
                "potefe"
                ]
    if col.name not in listfloat: # coluna não faz parte da lista de floats
        # print('Não float',col.name)
        if col.name not in ('de_siger','para_siger' , 'numbaree1', 'numbaree2', 'numbaree3', 'numero_ons'): 
            # print('Não float e fora da lista de numeros',col.name)
            return col.apply(formatar_numeros)
        else:
            return col.astype(str)
    else: #coluna faz parte da lista de floats
        # print(col.name)
        if col.name in ('diferenca', 'r', 'x', 's', 'rps', 'xps', 'rpt', 'xpt', 'rst', 'xst', 'r_bdit', 'x_bdit', 'b_bdit', 'r_siger', 'x_siger', 'b_siger',  
                "rps_bdit",
                "xps_bdit", 
                "rpt_bdit", 
                "xpt_bdit", 
                "rst_bdit", 
                "xst_bdit", 
                "rps_siger",
                "xps_siger", 
                "rpt_siger", 
                "xpt_siger", 
                "rst_siger", 
                "xst_siger" ):
            return col.apply(lambda x: formatar_numeros(x, num_dec=3))
        elif col.name in ('VlrHisRct'):
            # formatar como valor monetário
            col = col.str.replace(',', '.')
            col=pd.to_numeric(col, errors='coerce')
            # print(col.dtype)
            return col.apply(lambda x: formatar_moeda(x, num_dec=2))
        elif col.name in ('QtdTorLinTms'):
            # formatar como número
            col=pd.to_numeric(col, errors='coerce')
            # print(col.dtype)
            return col #.apply(lambda x: formatar_numeros(x, num_dec=0))

    return col
# Função para formatar números no estilo brasileiro
def formatar_numeros(number,num_dec=0):
    """
    Função para formatar um número no estilo brasileiro.

    Args:
        number: Número a ser formatado.
        num_dec: Número de casas decimais. Padrão: 0.

    Returns:
        String com o número formatado.
    """
    if isinstance(number, (int, float)):
        return f"{number:,.{num_dec}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    
    return number
def formatar_moeda(num, num_dec=2):
    # print(num)
    """
    Função para formatar um número como moeda brasileira.

    Args:
        num: Número a ser formatado.
        num_dec: Número de casas decimais. Padrão: 2.

    Returns:
        String com o número formatado com R$ e separador de milhares.
    """

    return "R$ {:,.{}f}".format(num, num_dec).replace(",", "X").replace(".", ",").replace("X", ".")   

def quebra_linha(texto, max_chars):
    
    """
    Quebra um texto em linhas com no máximo max_chars caracteres.

    Procura por espaços em branco e quebra a linha no último espaço encontrado
    antes de atingir o limite de caracteres. Se não encontrar nenhum espaço,
    quebra a linha no caractere max_chars.

    Args:
        texto: Texto a ser quebrado.
        max_chars: Número de caracteres por linha.

    Returns:
        String com o texto quebrado em linhas.
    """
    quebrado = []
    inicio = 0
    fim = max_chars

    while inicio < len(texto):
        if fim < len(texto) and texto[fim] != ' ':
            fim = texto.rfind(' ', inicio, fim)

        if fim == -1:
            fim = inicio + max_chars

        quebrado.append(texto[inicio:fim].strip())
        inicio = fim + 1
        fim = inicio + max_chars

    return '<br>'.join(quebrado)

def conta_vaos(ido):
    query=f"""
            SELECT COUNT(l.eqp_id)-1 as vaos from	bdt.lig as l where 
	            l.lig_id = (SELECT l.lig_id as lig FROM bdt.lig as l WHERE  eqp_id = (SELECT eqp_id FROM eqp where eqp.ido_ons ='{ido}') and tpeqp_id = (SELECT tpeqp_id FROM eqp where eqp.ido_ons ='{ido}'))
            AND 
	            l.est_id = 	(SELECT l.est_id as est FROM bdt.lig as l WHERE  eqp_id = (SELECT eqp_id FROM eqp where eqp.ido_ons ='{ido}') and tpeqp_id = (SELECT tpeqp_id FROM eqp where eqp.ido_ons ='{ido}'))
    """
    cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn('INBOUND')
    nvaos = pd.read_sql_query(query, cnxn, params=ido)
    
    return nvaos



def haversine_distance(lat1, lon1, lat2, lon2):
    # Converter graus decimais em radianos
    """
    Calcular a distância entre dois pontos na superfície da Terra
    utilizando a fórmula de Haversine.

    Args:
        lat1 (float): Latitude do ponto 1 em graus decimais.
        lon1 (float): Longitude do ponto 1 em graus decimais.
        lat2 (float): Latitude do ponto 2 em graus decimais.
        lon2 (float): Longitude do ponto 2 em graus decimais.

    Returns:
        float: Distância entre os dois pontos em quilômetros.
    """
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])

    # Calcular a diferença entre as coordenadas
    dlat = lat2 - lat1
    dlon = lon2 - lon1

    # Aplicar a fórmula de Haversine
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    c = 2 * math.asin(math.sqrt(a))

    # Raio médio da Terra em quilômetros
    earth_radius = 6371

    # Calcular a distância em quilômetros
    distance = earth_radius * c

    return distance

def distance_to_zoom_level(distance):
    # st.write("Distancia:", distance)
    if distance > 2000:
        return 4   # Continental
    elif distance > 1000:
        return 5   # País grande
    elif distance > 500:
        return 6   # País médio
    elif distance > 350:
        return 7   # Estado/região
    elif distance > 200:
        return 8   # Estado pequeno
    elif distance > 80:
        return 9   # Área metropolitana
    elif distance > 45:
        return 10  # Cidade grande
    elif distance > 20:
        return 11  # Cidade média
    elif distance > 10:
        return 12  # Cidade pequena
    elif distance > 5:
        return 13  # Bairro
    elif distance > 2:
        return 14  # Área local
    elif distance > 0.5:
        return 15  # Quarteirão
    else:
        return 16  # Muito próximo

## função diagramas
def get_doc(id_doc, filtrar=['Cancelado']):
    base='INBOUND'
    filtrar_str = ', '.join(f"'{item}'" for item in filtrar)
    query=f"""
        SELECT 
            mpo.id_identificador AS ID 
            ,mpo.id_documentosmpo as link
            ,mpo.revisao as Revisão
            ,mpo.din_vigencia as [Dt Vigencia]
            ,mpo.dsc_situacaodocumento as Status
            ,mpo.dsc_titulo as Título
            ,mpo.dsc_observacoes as [Motivo revisão]
        FROM inbound.mpo.tb_documentosmpo mpo
        WHERE 
            mpo.dsc_situacaodocumento in ({filtrar_str})
            AND mpo.id_identificador like '{id_doc}%'
    """
    cnxn, _,_, _, _ = abrir_cnxn(base)
    dados = pd.read_sql_query(query, cnxn)
    
    # ✅ CONVERTIR A COLUNA PARA DATETIME
    dados['Dt Vigencia'] = pd.to_datetime(dados['Dt Vigencia'], format='%Y-%m-%d %H:%M:%S', errors='coerce')
    
    dados['link'] = dados['link'].apply(lambda x: x.replace('http://adm.','https://'))
    cnxn.close()    
    
    url = f"https://sintegre.ons.org.br/sites/4/50/searchmpo/paginas/resultsmpo.aspx?filename={id_doc}"
    
    return url, dados

# Configurar variável de ambiente ao rodar localmente
# STREAMLIT_LOCAL_ONLY=true streamlit run app.py

class LocalAccessDetector:
    """Classe para detectar acesso local de forma robusta"""
    
    @staticmethod
    def is_local_access() -> bool:
        """Combina múltiplos métodos para detectar acesso local"""
        
        # Método 1: Variável de ambiente
        if os.getenv('STREAMLIT_LOCAL_ONLY', 'false').lower() == 'true':
            return True
            
        # Método 2: Verificar hostname
        try:
            hostname = socket.gethostname()
            local_ip = socket.gethostbyname(hostname)
            
            if local_ip.startswith(('127.', '192.168.', '10.')):
                return True
        except Exception:
            pass
            
        # Método 3: Verificar se está rodando em porta de desenvolvimento
        development_ports = [8501, 8502, 8503]  # Portas comuns do Streamlit
        
        for port in development_ports:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(1)
                result = sock.connect_ex(('127.0.0.1', port))
                sock.close()
                
                if result == 0:
                    return True
            except Exception:
                continue
                
        return False
    
    @staticmethod
    def show_local_only_content():
        """Mostra conteúdo apenas para acesso local"""
        if LocalAccessDetector.is_local_access():
            return True
        else:
            st.error("🚫 Este recurso está disponível apenas para acesso local")
            st.info("💡 Execute o aplicativo localmente para acessar este recurso")
            return False

def get_connections(porta):
    # Executar o comando netstat e filtrar a saída
    netstat_command = f'netstat -ano | findstr :{porta} | find /i "ESTABLISHED"' # netstat -ano | findstr :8501 | find /i "ESTABLISHED"
    netstat_output = subprocess.check_output(netstat_command, shell=True, text=True)
    usuario=os.getlogin()
    # Extrair os endereços IP da saída do netstat
    ip_addresses = set()
    for line in netstat_output.splitlines():
        columns = line.split()
        if len(columns) > 2:
            ip, port = columns[2].rsplit(':', 1)
            ip_addresses.add(ip)

    # Executar o comando nslookup para cada endereço IP encontrado
    for ip in ip_addresses:
        connections={}
        nslookup_command = f'nslookup {ip}'
        nslookup_output = subprocess.check_output(nslookup_command, shell=True, text=True)
        connections[ip] = nslookup_output
    return connections, usuario

def exibir_mensagem_de_erro_tk(erro: Exception, nome_definicao: str):
    mensagem = f"Ocorreu um erro na definição: {nome_definicao}\n\n"
    mensagem += f"Tipo de erro: {type(erro).__name__}\n"
    mensagem += f"Mensagem de erro: {str(erro)}\n"
    mensagem += f"Traceback:\n{traceback.format_exc()}"
    messagebox.showerror("Erro", mensagem)

def exibir_mensagem_de_erro_st(erro: Exception, nome_definicao: str):
    mensagem = f"Ocorreu um erro na definição: {nome_definicao}\n\n"
    mensagem += f"Tipo de erro: {type(erro).__name__}\n"
    mensagem += f"Mensagem de erro: {str(erro)}\n"
    mensagem += f"Traceback:\n{traceback.format_exc()}"
    warning(mensagem, icon="🚨")    

@st.cache_data
def plot_grafico(dados, coluna_agrupar, tipo_grafico):
    # Plota o gráfico utilizando o Plotly Express
    
    if tipo_grafico == 'bar':
         # Agrupa os dados pela coluna selecionada
        # # Ordena os dados pelo número de equipamentos em ordem decrescente
        dados_agrupados = dados.groupby(coluna_agrupar).count().reset_index().sort_values(by=coluna_agrupar, ascending=True)
        fig = px.bar(dados_agrupados, x=coluna_agrupar, y='ID eqp')
    
    elif tipo_grafico == 'pie':
         # Agrupa os dados pela coluna selecionada
        # # Ordena os dados pelo número de equipamentos em ordem decrescente
        dados_agrupados = dados.groupby(coluna_agrupar).count().reset_index().sort_values(by=coluna_agrupar, ascending=False)
        fig = px.pie(dados_agrupados, names=coluna_agrupar, values='ID eqp')
    
    elif tipo_grafico == 'treemap':
         # Agrupa os dados pela coluna selecionada
        # # Ordena os dados pelo número de equipamentos em ordem decrescente
        dados_agrupados = dados.groupby(coluna_agrupar).count().reset_index().sort_values(by=coluna_agrupar, ascending=True)
        fig = px.treemap(dados_agrupados, path=[coluna_agrupar], values='ID eqp', hover_data=[coluna_agrupar])
    
    elif tipo_grafico == 'bar-hor':
        # dados['SGI_str'] = dados['SGI'].apply(lambda x: x.replace('.', '-'))
        dados= dados.sort_values(by='end', ascending=True)
        # dados_sorted = dados
        dados['duração(horas)'] = (dados['end'] - dados['start']).dt.total_seconds() / 3600  # calcula a duração em horas
        dados['hovertext'] = 'SGI: ' + dados['SGI_str'] + '<br>' + \
                                    'Início: ' + dados['start'].dt.strftime('%d/%m/%y %H:%M') + '<br>' + \
                                    'Fim: ' + dados['end'].dt.strftime('%d/%m/%y %H:%M') + '<br>' + \
                                    'Status: ' + dados['status'] + '<br>' + \
                                    'Obs: ' + dados['Observações'].fillna('')
        ############################################ grafico ####################################
        fig = px.bar(dados, x='duração(horas)', y='SGI_str', orientation='h')
        ############################################ grafico ####################################
    elif tipo_grafico == 'timeline':
        # dados['SGI_str'] = dados['SGI'].apply(lambda x: x.replace('.', '-'))
        dados= dados.sort_values(by='end', ascending=True)
        # dados_sorted= dados
        fig = px.timeline(dados, x_start="start", x_end="end", y='SGI_str', hover_data={'start': ':', 'end': ':'})
    else:
        warning('Tipo de gráfico inválido. Escolha "bar-hor","bar", "pie", "treemap" ou "timeline"', icon="🚨")
        return
    
    # Configurações adicionais do gráfico
    if tipo_grafico in ('bar','pie','treemap'):
        fig.update_layout(showlegend=False)
        fig.update_traces(text=dados_agrupados['ID eqp'])
        fig.update_traces(hovertemplate="%{customdata[0]}<br>Nº Eqps=%{value}")
    elif tipo_grafico == ('bar-hor'):
        fig.update_xaxes(showgrid=True, gridwidth=1, gridcolor='lightgrey', tickformat='.0f')
        fig.update_yaxes(showgrid=True, gridwidth=1, gridcolor='lightgrey', title='Número do SGI')
        customdata = np.stack(
                                (dados['SGI_str'], 
                                dados['start'].dt.strftime('%d/%m/%y %H:%M'), 
                                dados['end'].dt.strftime('%d/%m/%y %H:%M'),
                                dados['status'], 
                                dados['Natureza'], 
                                dados['Serviços'], 
                                dados['Observações']), axis=-1)
        hovertemplate="<br><br><br><br>".join([
                            "<b>%{customdata[0]}</b>",
                            "<b>Início:</b> %{customdata[1]}",
                            "<b>Fim:</b> %{customdata[2]}",
                            "<b>Status:</b> %{customdata[3]}",
                            "<b>Natureza:</b> %{customdata[4]}",
                            "<b>Serviços:</b> %{customdata[5]}",
                            "<b>Obs:</b> %{customdata[6]}"
                        ])

        fig.update_traces(customdata=customdata, hovertemplate=hovertemplate)
    elif tipo_grafico == ('timeline'):
        # Adicione linhas de grade cinza claro ao gráfico
        fig.update_xaxes(showgrid=True, gridwidth=1, gridcolor='lightgrey', tickformat="%d/%m/%y")
        fig.update_yaxes(showgrid=True, gridwidth=1, gridcolor='lightgrey', title='Número do SGI')
        fig.update_layout(showlegend=False)
        fig.update_traces(
                        hovertemplate="<b>SGI:</b> %{y}<br><b>IDO ONS:</b> %{customdata[6]}<br><b>Início:</b> %{customdata[0]}<br><b>Fim:</b> %{customdata[1]}<br><b>Status:</b> %{customdata[2]}<br><b>Natureza:</b> %{customdata[3]}<br><b>Serviços:</b> %{customdata[4]}<br><b>Obs:</b> %{customdata[5]}",
                        customdata=np.column_stack((dados['start'].dt.strftime('%d/%m/%y %H:%M'),
                                                    dados['end'].dt.strftime('%d/%m/%y %H:%M'),
                                                    dados['status'],
                                                    dados['Natureza'],
                                                    dados['Serviços'],
                                                    dados['Observações'],
                                                    dados['IDO ONS'],
                                                    ))
                        )
       

       

    return fig


def is_date_column(column_name):
    if column_name not in ['QtdTorLinTms']:
        date_patterns = ['dt','dt ', 'dat_','datefe', 'datcao', 'data', 'date', 'din_', 'Dt ', 'datasn', 'datfim']
        return any(pattern in column_name.lower() for pattern in date_patterns)



def tratar_dados(dados, sist='eqp'):
    tpmalha_mapping = {1: 'Sistêmica', 2: 'Regional', 3: 'Local'} 
    sgi_mapping = {1: 'Sim', 0: 'Não'} 
    tpperiodo_mapping = {1: 'Diário', 2: 'Contínuo'}
    numfas_mapping = {1: 'Monofásico', 3: 'Trifásico'}
    ft_mapping = {1: 'LTR', 2: 'TRF', 3: 'REA', 6: 'MG'}
    sts_associacao_mapping = {1: 'SIM', 2: 'Não'}
    if 'nomelongo' in dados.columns:
        # Remove espaços extras internos e externos do campo 'Nome longo'
        dados['nomelongo'] = (
            dados['nomelongo']
            .astype(str)  # Garante que os dados são strings
            .str.strip()  # Remove espaços no início e no fim
            .str.replace(r'\s+', ' ', regex=True)  # Substitui múltiplos espaços internos por um único
        )
    # Identificar e tratar colunas de data
    for column in dados.columns:
       
       #Tratar colunas datas
        if is_date_column(column):
            dados[column] = pd.to_datetime(dados[column], errors='coerce')
            

    dados.fillna('', inplace=True)
    if sist in ('eqp', 'rdo_eqp', 'reservas','conectores','pesqdatas','checkbdtparltr','checkbdt','checkbdtpartr2','checkbdtpartr3', 'sistcheckee', 'sistredesup', 'sistredesupram','pesqage'):
        # Tratar a coluna 'tpmalha_id' ou 'Tp malha' para conectores'   
        if "tpmalha_id" in dados.columns: 
            dados['tpmalha_id'] = pd.to_numeric(dados['tpmalha_id'], errors='coerce').fillna(0)
            dados['tpmalha_id'] = dados['tpmalha_id'].astype(int)
            dados['tpmalha_id'] = dados['tpmalha_id'].replace(0,'')
            dados['tpmalha_id'] = dados['tpmalha_id'].replace(tpmalha_mapping)
        elif 'Tp malha' in dados.columns:   
            dados['Tp malha'] = dados['Tp malha'].replace(tpmalha_mapping)

        if "id_statusassociacaosiger" in dados.columns: 
            dados['id_statusassociacaosiger'] = pd.to_numeric(dados['id_statusassociacaosiger'], errors='coerce').fillna(0)
            dados['id_statusassociacaosiger'] = dados['id_statusassociacaosiger'].astype(int)
            dados['id_statusassociacaosiger'] = dados['id_statusassociacaosiger'].replace(0,'')
            dados['id_statusassociacaosiger'] = dados['id_statusassociacaosiger'].replace(sts_associacao_mapping)
        elif 'Validado?' in dados.columns:      
            dados['Validado?'] = dados['Validado?'].replace(sts_associacao_mapping)
        
        if "sgi" in dados.columns: 
            dados['sgi'] = dados['sgi'].replace(sgi_mapping)
        elif 'Tem SGI?' in dados.columns:      
            dados['Tem SGI?'] = dados['Tem SGI?'].replace(sgi_mapping)


    if sist in ('infosgi', 'pesqger','checkbdt'):
        if 'estado' in dados.columns: 
            condicoes = [
                        dados['estado'] == 1,
                        dados['estado'] == 2,
                        dados['estado'] == 3,
                        dados['estado'] == 4,
                        dados['estado'] == 5,
                        dados['estado'] == 6,
                        dados['estado'] == 7,
                        dados['estado'] == 8,
                        dados['estado'] == 9,
                        dados['estado'] == 10,
                        dados['estado'] == 11,
                        dados['estado'] == 12
                        ]

            escolhas = [
                        'Informado', #1
                        'Atraso Aprovação', #2
                        'Em Análise', #3
                        'Aprovado', #4
                        'Pendente Revisão', #5
                        'Indeferido', #6
                        'Pendente Aprovação', #7
                        'Em Execução', #8
                        'Concluído', #9
                        'Cancelado', #10
                        'Interrompida', #11
                        'Indisponível' #12
                        ]  
            dados['estado'] = np.select(condicoes, escolhas, default='')
            # filtro = ~dados['estado'].isin(['Cancelado', 'Indeferido', 'Indisponível','Interrompida','Concluído'])
            # if sist=='pesqger': dados = dados[filtro]
            dados['numero_ons'].astype(str)
            if sist=='pesqger': dados.reset_index()
        # Tratar a coluna 'tipo_periodp' 'Tipo período''
        if "tipo_periodo" in dados.columns: 
            dados['tipo_periodo'] = pd.to_numeric(dados['tipo_periodo'], errors='coerce').fillna(0)
            dados['tipo_periodo'] = dados['tipo_periodo'].astype(int)
            dados['tipo_periodo'] = dados['tipo_periodo'].replace(0,'')
            dados['tipo_periodo'] = dados['tipo_periodo'].replace(tpperiodo_mapping)
        else:
             if 'Tipo período' in dados.columns:dados['Tipo período'] = dados['Tipo período'].replace(tpperiodo_mapping)
    if sist in ('infoeqp'):
        # Tratar a coluna 'numfas' ou 'Num fases''
        if "numfas" in dados.columns: 
            dados['numfas'] = pd.to_numeric(dados['numfas'], errors='coerce').fillna(0)
            dados['numfas'] = dados['numfas'].astype(int)
            dados['numfas'] = dados['numfas'].replace(0,'')
            dados['numfas'] = dados['numfas'].replace(numfas_mapping)
    if "id_tpfuncaoeqp" in dados.columns: 
            dados['id_tpfuncaoeqp'] = pd.to_numeric(dados['id_tpfuncaoeqp'], errors='coerce').fillna(0)
            dados['id_tpfuncaoeqp'] = dados['id_tpfuncaoeqp'].astype(int)
            dados['id_tpfuncaoeqp'] = dados['id_tpfuncaoeqp'].replace(0,'')
            dados['id_tpfuncaoeqp'] = dados['id_tpfuncaoeqp'].replace(ft_mapping)
    # Converter todas as colunas numéricas do DataFrame para o formato brasileiro
    dados = dados.apply(conditional_formatting) 

    # Preencher valores ausentes com '' para outras colunas
    if column not in ('Número SGI'): dados.fillna('', inplace=True)
    # Renomear as colunas
    dados = renomear_colunas(dados,sist=sist)
    # print('dados', dados)
    return dados

def abrir_cnxn(base, pwd=None):
    # Carrega todas as credenciais do ambiente
    bdt_dsn = os.getenv('BDT_DSN')
    bdt_user = os.getenv('BDT_USER')
    bdt_password = os.getenv('BDT_PASSWORD')
    
    # Configurações Informix diretas
    informix_server = os.getenv('INFORMIX_SERVER')
    informix_database = os.getenv('INFORMIX_DATABASE')
    informix_host = os.getenv('INFORMIX_HOST')
    informix_port = os.getenv('INFORMIX_PORT')
    informix_protocol = os.getenv('INFORMIX_PROTOCOL')
    informix_user = os.getenv('INFORMIX_USER')
    informix_password = os.getenv('INFORMIX_PASSWORD')
    
    inbound_server = os.getenv('INBOUND_SERVER')
    inbound_database = os.getenv('INBOUND_DATABASE')
    inbound_user = os.getenv('INBOUND_USER')
    inbound_password = os.getenv('INBOUND_PASSWORD')
    
    mapa_server = os.getenv('MAPA_SERVER')
    mapa_database = os.getenv('MAPA_DATABASE')
    mapa_user = os.getenv('MAPA_USER')
    mapa_password = os.getenv('MAPA_PASSWORD')

    # Configurações Athena
    athena_driver = os.getenv('ATHENA_DRIVER')
    athena_region = os.getenv('ATHENA_REGION')
    athena_catalog = os.getenv('ATHENA_CATALOG')
    athena_database = os.getenv('ATHENA_DATABASE')
    athena_workgroup = os.getenv('ATHENA_WORKGROUP')
    athena_s3_output = os.getenv('ATHENA_S3_OUTPUT')
    athena_auth_type = os.getenv('ATHENA_AUTH_TYPE')
    athena_sso_url = os.getenv('ATHENA_SSO_URL')
    athena_sso_region = os.getenv('ATHENA_SSO_REGION')
    athena_account_id = os.getenv('ATHENA_ACCOUNT_ID')
    athena_role_name = os.getenv('ATHENA_ROLE_NAME')
    aws_access_key = os.getenv('AWS_ACCESS_KEY_ID')
    aws_secret_key = os.getenv('AWS_SECRET_ACCESS_KEY')
    
    # Inicializa variáveis de schema
    schema_1 = schema_2 = schema_3 = schema_4 = ''
    cnxn = None
    
    try:
        if platform.system() == 'Darwin':  # macOS
            if base == 'BDT':
                # Conexão direta Informix no macOS
                conn_str = (
                    'DRIVER={IBM INFORMIX ODBC DRIVER (64-bit)};'
                    f'SERVER={informix_server};'
                    f'DATABASE={informix_database};'
                    f'HOST={informix_host};'
                    f'SERVICE={informix_port};'
                    f'PROTOCOL={informix_protocol};'
                    f'UID={informix_user};'
                    f'PWD={informix_password};'
                    'DB_LOCALE=pt_BR.CP1252;'   
                    'CLIENT_LOCALE=pt_BR.CP1252;'                   
                )
                cnxn = pyodbc.connect(conn_str)
                
            elif base == 'INBOUND':
                schema_1 = 'inbound.bdt.'
                schema_2 = 'inbound.dbo.'
                schema_3 = 'inbound.sgiop.'
                schema_4 = 'inbound.servicointegracaodados.'
                
                conn_str = (
                    'DRIVER={SQL Server};'
                    f'SERVER={inbound_server};'
                    f'DATABASE={inbound_database};'
                    f'Uid={inbound_user};'
                    f'Pwd={inbound_password};'
                    'encrypt=true'
                )
                cnxn = pyodbc.connect(conn_str)
                
        elif platform.system() == 'Windows':
            if base == 'BDT':
                conn_str = (
                        'DRIVER={IBM INFORMIX ODBC DRIVER (64-bit)};'
                        f'SERVER={informix_server};'
                        f'DATABASE={informix_database};'
                        f'HOST={informix_host};'
                        f'SERVICE={informix_port};'
                        f'PROTOCOL={informix_protocol};'
                        f'UID={informix_user};'
                        f'PWD={informix_password};'
                        'DB_LOCALE=pt_BR.CP1252;'   
                        'CLIENT_LOCALE=pt_BR.CP1252;'                  
                    )
                # st.write('Conectando ao BDT...:', conn_str)
                cnxn = pyodbc.connect(conn_str)
                
            elif base == 'INBOUND':
                schema_1 = 'inbound.bdt.'
                schema_2 = 'inbound.dbo.'
                schema_3 = 'inbound.sgiop.'
                schema_4 = 'inbound.servicointegracaodados.'
                
                conn_str = (
                    'DRIVER={ODBC Driver 17 for SQL Server};'
                    f'SERVER={inbound_server};'
                    f'DATABASE={inbound_database};'
                    f'Uid={inbound_user};'
                    f'Pwd={inbound_password};'
                )
                cnxn = pyodbc.connect(conn_str)
                
            elif base == 'MapaInformacao':
                conn_str = (
                    'DRIVER={ODBC Driver 17 for SQL Server};'
                    f'SERVER={mapa_server};'
                    f'DATABASE={mapa_database};'
                    f'Uid={mapa_user};'
                    f'Pwd={mapa_password};'
                )
                cnxn = pyodbc.connect(conn_str)

            elif base == 'ATHENA':
                # Se for Athena ou se estivermos migrando INBOUND para Athena
                schema_1 = f'{athena_database}.'
                schema_2 = f'{athena_database}.'
                schema_3 = f'{athena_database}.'
                schema_4 = f'{athena_database}.'

                conn_str = (
                    f'DRIVER={athena_driver};'
                    f'AwsRegion={athena_region};'
                    f'Catalog={athena_catalog};'
                    f'Schema={athena_database};'
                    f'Workgroup={athena_workgroup};'
                    f'S3OutputLocation={athena_s3_output};'
                    f'AuthenticationType={athena_auth_type};'
                )
                
                if athena_auth_type == 'IAM Credentials':
                    conn_str += f'UID={aws_access_key};PWD={aws_secret_key};'
                else:
                    conn_str += (
                        f'sso_oidc_start_url={athena_sso_url};'
                        f'sso_oidc_region={athena_sso_region};'
                        f'sso_oidc_account_id={athena_account_id};'
                        f'sso_oidc_role_name={athena_role_name};'
                    )
                
                cnxn = pyodbc.connect(conn_str, autocommit=True)
                
        elif platform.system() == 'Linux':
            if base == 'BDT':
                # Opção 1: DSN (mantém compatibilidade)
                conn_str = (
                        'DRIVER={IBM INFORMIX ODBC DRIVER (64-bit)};'
                        f'SERVER={informix_server};'
                        f'DATABASE={informix_database};'
                        f'HOST={informix_host};'
                        f'SERVICE={informix_port};'
                        f'PROTOCOL={informix_protocol};'
                        f'UID={informix_user};'
                        f'PWD={informix_password};'
                        'DB_LOCALE=pt_BR.CP1252;'   
                        'CLIENT_LOCALE=pt_BR.CP1252;'                  
                    )
                cnxn = pyodbc.connect(conn_str)
                
            elif base == 'MapaInformacao':
                conn_str = (
                    'DRIVER={ODBC Driver 18 for SQL Server};'
                    f'SERVER={mapa_server};'
                    f'DATABASE={mapa_database};'
                    f'Uid={mapa_user};'
                    f'Pwd={mapa_password};'
                )
                cnxn = pyodbc.connect(conn_str)
                
            elif base == 'INBOUND':
                schema_1 = 'inbound.bdt.'
                schema_2 = 'inbound.dbo.'
                schema_3 = 'inbound.sgiop.'
                schema_4 = 'inbound.servicointegracaodados.'
                
                conn_str = (
                    'DRIVER={ODBC Driver 18 for SQL Server};'
                    f'SERVER={inbound_server};'
                    'Encrypt=no;Packet Size=8192;'
                    f'DATABASE={inbound_database};'
                    f'Uid={inbound_user};'
                    f'Pwd={inbound_password};'
                )
                cnxn = pyodbc.connect(conn_str)
                
        else:
            raise Exception('Sistema operacional não suportado')
            
    except Exception as e:
        st.error(f"Erro na conexão com {base}: {str(e)}")
        raise
        
    return cnxn, schema_1, schema_2, schema_3, schema_4


def dados_vazios(sist, tp='', mensagem=''):
    # st.write('sist', sist)
    if sist in ('eqp', 'rdo_eqp', 'reservas', ):
        # tab_alias = 'E' if sist == 'eqp' else 'ER'
        schema_datas= 'dt' if sist in ('eqp',  'rdo_eqp', 'pesqdatas') else 'dat_'
        COLUNAS = [
                    f"eqp_id", "ido_ons", "tpeqp_id", "nomelongo",
                    f"{schema_datas}entrada", f"{schema_datas}prevista",f"{schema_datas}desativa", "nopage", "cod_numoperacionalons","age_id_prop",
                    "age_id_oper", "tpmalha_id","tprede_id", "ido_areareg",
                    "cos_id",  "util_id", "est_id", "nomelongo_nomedes"
                ]
        dados = pd.DataFrame(columns=COLUNAS)
    elif sist in ('infoeqp', 'infoage', 'infoins', 'infousi', 'infoageenv', 'infosgi','infosgint','conectores','pesqger',
                  'pesqsigla','checkbdt','checkbdtparltr','checkbdtpartr2','checkbdtpartr3','checkbdttop','sbas', 'sistcheckee', 'sistredesup', 'sistredesupram','pesqage'):
        COLUNAS = ["Col1", "Col2", "Col3"]
        dados = pd.DataFrame(columns=COLUNAS)
        # Adiciona uma nova linha ao DataFrame
        if sist == 'infosgint':
            nova_linha = {"Col1": mensagem, "Col2": "", "Col3": ""}
            dados = pd.concat([dados, pd.DataFrame([nova_linha])], ignore_index=True)
    
    elif sist == 'conjuntos_df':
        COLUNAS = ['ID conjunto', 'Conjunto', 'Dt entrada CJ', 'Agente conjunto', 'Pot efetiva']
        dados = pd.DataFrame(columns=COLUNAS)
        #inserir coluna booleana 'Selec'
        dados.insert(0, 'Selec', False)
        
    elif sist == 'usinas_df':
        COLUNAS = ['ID da usina','ID conjunto','Nome descritivo ins', 'CEG', 'Modalidade', 'Pot efetiva']
        dados = pd.DataFrame(columns=COLUNAS)
        dados.insert(0, 'Selec', False)
    elif sist == 'uges_df':
        COLUNAS = ['ID da usina','ID conjunto', 'ID eqp', 'IDO ONS', 'Tp rede', 'Agente prop', 'Agente oper', 'Dt testes', 'Dt entrada', 'Dt prevista', 'Tipo Uge',  'Suspensão', 'Pot efetiva']
        dados = pd.DataFrame(columns=COLUNAS) 
        dados.insert(0, 'Selec', False)   
    elif sist == 'sgis_df':
        COLUNAS = [
                "ID conjunto", 
                "ID da usina",
                "ID eqp",
                "Número SGI",
                "Status SGI",
                "Dt solic",
                "Dt ini prog",
                "Dt fim prog",
                "Dt ini efetivo",
                "Dt fim efetivo",
                "Serviços",
                "Observações",
                "Tipo período"
                ]
        dados = pd.DataFrame(columns=COLUNAS)    
        dados.insert(0, 'Selec', False)
    else:
        dados = pd.DataFrame()
    return dados

def renomear_colunas(dados, sist='eqp'):
    xcamposimportantes_dict = {
        "IdeNucleoCEG": "Núcleo CEG",
        "CodCEG": "CEG",
        "ft": "FT",
        "SigTipoGeracao": "Tipo de Geração",
        "NomUsina": "Nome Usina",
        "SigUFUsina": "UF",
        "DscSistema": "Sistema",
        "NumUgUsina": "UGE",
        "MdaPotenciaOutorgadaUnitaria": "Pot Outorgada",
        "MdaPotenciaLiberadaTeste": "Pot liberada testes",
        "DatLiberOpTesteRealizado": "Dt testes realizado",
        "NumDespachoTeste": "DSP testes",
        "MdaPotenciaLiberadaComercial": "Pot liberada comercial",
        "DatLiberOpComerRealizado": "Dt oper comercial realizada",
        "NumDespachoComercial": "DSP oper comercial",
        "dt_reuniao" : "Dt Ralie",
        "dt_tendencia" : "Dt Tendência",
        "ceg" : "CEG",
        "uf" : "UF",
        "tipo_de_geracao" : "Tipo Geração",
        "nome_empreendimento" : "Nome Empreendimento",
        "n_ug" : "Nº UG",
        "potencia_unitaria" : "Potência Und (kW)",
        "potencia_lib_testes" : "Potência Liberada testes",
        "dsp_testes" : "DSP Testes",
        "dt_oper_outorg" : "Dt Operação Outorgada",
        "DscSitLinTms" : "Situação LT",
        "NomLinTms" : "Nome da LT",
        "NumCcuLinTms" : "Núm do circuito",
        "QtdTorLinTms" : "Quantidade de torres",
        "NumEtnLinTms" : "Extensão da LT",
        "IdeOnsSbeOrigem" : "ID Sub-DE no ONS ",
        "NomSubestacaoOrigem" : "Nomcurto Sub-DE no ONS",
        "NomLongoSubestacaoOrigem" : "Nome longo Sub-DE no ONS",
        "SigUFSubestacaoOrigem" : "UF Sub-DE",
        "IdeOnsSbeDestino" : "ID Sub-PARA no ONS ",
        "NomSubestacaoDestino" : "Nomcurto Sub-PARA no ONS",
        "NomLongoSubestacaoDestino" : "Nome longo Sub-PARA no ONS",
        "SigUFSubestacaoDestino" : "UF Sub-PARA",
        "DscTipEqp" : "Tipo de equipamento",	
        "NumFasMdlEqp" : "Num fases",	
        "IdeOnsSbe" : "ID SE no ONS",	
        "MdaCpeRaiNegMdlEqp" : "Pot Negativa MVAr",	
        "MdaCpeRaivPosMdlEqp" : "Pot Positiva MVAr",	
        "DscIdcExsMdlCnr" : "Mod controle SIM ou Não",	
        "DscFinMdlEqp" : "Finalidade",	
        "MdaPotAtvMdlEqp" : "Pot ativa MVA",	
        "MdaTnsScdMdlEqp" : "Tensão secundário kV",	
        "MdaTnsTiaMdlEqp" : "Tensão terciária kV",	
        "NomSubestacao" : "Nome curto SE",	
        "NomLongoSubestacao" : "Nome longo SE",
        "SigUfSubestacao" : "Sigla UF SE",	
        "SigUFSubestacao" : "",
        "IdeOnsEpd" : "SIGET", 
        "IdeCcd" : "ID Contrato de Concessão", 
        "DscEpd" : "Dsc empreendimento", 
        "DscSituacaoEpd" : "Situação", 
        "DatEfeOprComEpd" : "Dt entrada ANEEL", 
        "DatCaoCgmAtoLgl" : "Dt prevista ANEEL", 
        "NomEpd" : "Nome empreedimento", 
        "NumCNPJ" : "CNPJ", 
        "NumCnaCcd" : "Nº contrato", 
        "DatAsnCcd" : "Dt ass Ccd", 
        "DatFimCcd" : "Dt fim Ccd", 
        "DscRazaoSocial" : "Agente", 
        "IdcTipoCcd" : "Tipo de Contrato", 
        "DscObr" : "Descrição da Obra", 
        "DscItmClfMdl" : "Class Regulamentar",  
        "IdeOnsMdl" : "Cod Id ONS", 
        "VlrHisRct" : "Vlr Atual Receita", 
        "NomMdl" : "Nome módulo",
        "DscMdl" : "Descrição do módulo",
        "DscTipMdl" : "Tipo do módulo", 
        "age_id": "ID do Agente",
        "numero_ons": "Número SGI",
        "cod_numoperacionalons": "Nopo ONS",
        "lig": "Lig",
        "ido_eqp": "IDO eqp ant",
        "cnpj": "CNPJ",
        "util_id": "Utilização",
        "tip_docemissao": "Tipo documento",
        "id_processoraiz": "id_processoraiz",
        "id_documento": "id_documento",
        "id_processo": "id_processo",
        "cod_termodeclaracao": "Descrição",
        "dsc_contratoconcessao": "CCO",
        "dsc_atoautorizativo": "Ato Autorizativo",
        "din_emissao": "Dt emissão",
        "sts_emissao": "Status emissão",
        "nom_processo": "Nome processo",
        "id_cosresponsavel": "COS resp",
        "dsc_obrasautorizadas": "Obras autoriz",
        "nom_tiporecurso": "Tipo recurso",
        "nom_recurso": "Nome recurso",
        "nom_conjunto": "Conjunto",
        "cj_id": "ID conjunto",
        "ponto_conec_cj": "Pt conexão CJ",
        "ponto_conec_usi": "Pt conexão Usina",
        "nom_modalidade": "Modalidade",
        "sgl_classregeqp": "Classe regulamentar",
        "dsc_classregeqp": "Desc classe regulamentar",
        "sgl_agente": "Agente",
        "pais_id": "País",
        "regiao": "Região",
        "ido_ons": "IDO ONS",
        "ido_ons_est1": "IDO ONS est1",
        "ido_ons_est2": "IDO ONS est2",
        "ido_ons_est3": "IDO ONS est3",
        "ido_ons_eqp": "IDO ONS eqp",
        "numfas": "Num Fases",
        "dtentrada": "Dt entrada",
        "dtentrada_usi": "Dt entrada Usi",
        "dtprevista": "Dt prevista",
        "dtdesativa": "Dt desativa",
        "dat_entrada": "Dt entrada",
        "dat_prevista": "Dt prevista",
        "dat_desativa": "Dt desativa",
        "cj_dtentrada": "Dt entrada CJ",
        "dtentcom": "Dt testes",
        "dttestes": "Dt testes",
        "dttestes_usi": "Dt testes Usi",
        "estado": "Status SGI",
        "data_hora_solic": "Dt solic",
        "orgao_solicitante": "Age solic",
        "data_hora_inicio": "Dt ini prog",
        "data_hora_fim": "Dt fim prog",
        "data_hora_ini_efet": "Dt ini efetivo",
        "data_hora_fim_efet": "Dt fim efetivo",
        "caracterizacao": "Característica",
        "natureza": "Natureza",
        "servicos": "Serviços",
        "observacao": "Observações",
        "execucao": "Registros TR",
        "tipo_periodo": "Tipo período",
        "dat_inicio_susp" : "Inicio suspensão",
        "dat_fim_susp" : "Fim suspensão",
        "coment" : "Comentário",
        "flg_cadincorreto" : "Susp cadincorreto",
        "age_id_prop": "Agente prop",
        "age_id_oper": "Agente oper",
        "age_prop": "Agente prop",
        "age_oper": "Agente oper",
        "nomageprin": "Agente prin",
        "conltr": "Conectado a LT?",
        "eqp_id_conec": "Eqpconectado",
        "cod_numbar":"Núm Barra EE",
        "numbaree1":"Num Bar1 BDT",
        "numbaree2":"Num Bar2 BDT",
        "numbaree3":"Num Bar3 BDT",
        "numbar":"Num nó central",
        "ido_estacao":"IDO_estação",
        "id_estacao":"ID_estação",
        "arranjo1":"Arranjo est1",
        "arranjo2":"Arranjo est2",
        "arranjo3":"Arranjo est3",
        "cod_nomebar":"Cód Nome Barra EE",
        "nom_barreger":"Nome Barra REGER",
        "eqp_id": "ID eqp",
        "nopage": "Nop Agente", 
        "nopo": "Nop ONS", 
        "flg_jumper": "Jumper?",
        "sigla": "Sigla",
        "mascar": "Manobrável?",
        "sgi": "Tem SGI?",
        "ins_id": "ID da instalação",
        "usi_id": "ID da usina",
        "est_id": "ID estação 1",
        "est_id_1": "ID estação 1",
        "est_id_2": "ID estação 2",
        "est_id_3": "ID estação 3",
        "ee1" : "Estimar1 (S/N)",
        "ee2" : "Estimar2 (S/N)",
        "ee3" : "Estimar3 (S/N)",
        "tpmon1" : "Monitoração1",
        "tpmon2" : "Monitoração2",
        "tpmon3" : "Monitoração3",
        "freq": "Frequência",
        "ido_ins": "IDO da instalação",
        "area_id": "Área",
        "usdec": "Usina despachada?",
        "usint": "Usina integrada?",
        "tprede_id": "Tp rede",
        "tpmalha_id": "Tp malha",
        "tpins_id": "Tipo Ins",
        "tpeqp_id": "Tipo",
        "fameqp_id": "familia",
        "tpusi_id": "Tipo Usi",
        "tpuge_id": "Tipo Uge",
        "nometpage": "Tipo Agente",
        "estad_id": "UF",
        "dsc_pontoconexaoagente": "Ponto Conexão",
        "nom_agenteconectadoficagente": "Age conectado",
        "dsc_conjuntousinaintegracao": "Conjunto SGINT",
        "cod_cegficagente": "CEG",
        "sme_id": "Submercado",
        "nom_arqdiagunifilar": "Diagrama unifilar",
        "id_dpp": "ID DPP",
        "usi_dpp_id": "Usi DPP ID",
        "id_usinadpp": "ID Usina DPP",
        "nomecurto": "Nome curto",
        "eqp_nomecurto":"Nome curto eqp",
        "usi_nomecurto":"Nome curto usi",
        "ins_nomecurto":"Nome curto ins",
        "ins1_nomecurto":"Nome curto ins1",
        "ins2_nomecurto":"Nome curto ins2",
        "ins1_tpins_id" : "Tp ins1",
        "ins2_tpins_id" : "Tp ins2",
        "age_nomecurto":"Age prop",
        "age_op_nomecurto":"Age oper",
        "nomelongo": "Nome longo",
        "eqp_nomelongo": "Nome longo eqp",
        "ins_nomelongo": "Nome longo ins",
        "cos_id": "COS",
        "ido_areareg": "Área elétrica",
        "id_tpfuncaoeqp": "Tp FT",
        "areareg_id": "ID Área elétrica",
        "id_subsistema": "Subsistema",
        "val_latitude_sindat": "Latitude",
        "val_longitude_sindat": "Longitude",
        "ins1_lat": "Lat ins1",
        "ins1_lon": "Lon ins1",
        "ins2_lat": "Lat ins2",
        "ins2_lon": "Lon ins2",
        "fp": "Fator de potência",
        "sn": "Potência nominal",
        "ext": "Extensão (km)",
        "snpri": "Pot Nom Primário",
        "potefe": "Pot efetiva",
        "id_tpfuncaotr": "Tp função TRF",
        "vn": "Vn",
        "vn1": "Vn1",
        "vn2": "Vn2",
        "vn3": "Vn3",
        "cod_usiplanejamento": "Cod Usi Planej",
        "nom_insmpolimiteoper": "Nome GERLIM",
        "cag": "CAG",
        "cod_modalidadeoperusiconj": "Modalidade",
        "modalidade": "Modalidade BDT",
        "modal_sgint": "Modalidade SGINT",
        "modal": "Modalidade",
        "nom_conjuntousina": "Conjunto",
        "conjunto": "Conjunto",
        "nomedes": "Nome descritivo",
        "nome_desc_instalacao": "Nome descritivo ins",
        "cj_age": "Agente conjunto",
        "id_tpjuridico": "Tipo Jurídico",
        "dp.id_eqpbdtsiger" : "ID eqp SIGER",
        "ts_associacao" : "Associação",
        "nome_de_siger" : "Nome DE - SIGER",
        "nome_para_siger" : "Nome PARA - SIGER",
        "de_siger" : "Barra DE - SIGER",
        "para_siger" : "Barra PARA - SIGER",
        "nc_siger" : "Nº Circuito SIGER",
        "r" : "Resistência",
        "x" : "Reatância",
        "s" : "Susceptância Shunt",
        "rps" : "Res PS", 
        "xps" : "Reat PS", 
        "rpt" : "Res PT", 
        "xpt" : "Reat PT",  
        "rst" : "Res ST", 
        "xst" : "Reat ST",
        "id_statusassociacaosiger" : "Validado?",
        "r_bdit" : "Res  BDT",
        "x_bdit" : "Reat  BDT",
        "b_bdit" : "Suscep BDT",
        "rps_bdit" : "Res PS BDT",
        "xps_bdit" : "Reat PS BDT",
        "rpt_bdit" : "Res PT BDT",
        "xpt_bdit" : "Reat PT BDT",
        "rst_bdit" : "Res ST BDT",
        "xst_bdit" : "Reat ST BDT",
        "rps_siger" : "Res PS SIGER",
        "xps_siger" : "Reat PS SIGER",
        "rpt_siger" : "Res PT SIGER",
        "xpt_siger" : "Reat PT SIGER",
        "rst_siger" : "Res ST SIGER",
        "xst_siger" : "Reat ST SIGER",
        "r_siger" : "Res SIGER",
        "x_siger" : "Reat SIGER",
        "b_siger" : "Suscep SIGER",
        "entrada_siger" : "DT entrada SIGER",
        "saida_siger" : "DT saída SIGER",
        "no_concat" : "Nó concat",
        "diferenca" : "Diferença %",
        "tpage_count" : "Num age tipos",
        "cod_aneel": "CEG",
    }
    colunas = list(dados.columns)
    colunas_para_remover = [coluna for coluna in colunas if coluna not in xcamposimportantes_dict.keys()]
    if sist=='conectores':
        if 'Tp malha' not in dados.columns:
            dados = dados.drop(colunas_para_remover, axis=1)
    else:
        dados = dados.drop(colunas_para_remover, axis=1)
    return dados.rename(columns=xcamposimportantes_dict)



def help_df(lista1, lista2, sist=''):

    if sist in ('eqp', 'rdo_eqp', 'reservas'):
        help_str = """Ex.: "igaporã II" lt -sb'\n\n Em parâmetros use '=' e '<>':\n\n"""
    elif sist in ('pesqger'):
        help_str = """Ex.: "CEPTN1_34P5_UGR1", "seridó" ou "EOL.CV.CE.030329-1.01" '\n\n Em parâmetros use '=' e '<>':\n\n"""
    
    for i in range(len(lista1)):
        termo = lista1[i]
        descricao = lista2[i]
        help_str += "- {}= {}\n".format(termo, descricao)
    
    return help_str

def colunas_tirar_df(lista_importante, listatotal):
    lista_col_tirar = [coluna for coluna in listatotal if coluna not in lista_importante]
    return lista_col_tirar


def listas_Corresp(sist, tp='def'):
    
    if sist in ('eqp', 'rdo_eqp', 'reservas', 'pesqdatas'):
        tab_alias = 'eqp' if sist in ('eqp' 'rdo_eqp') else 'eqpr'
        param_siglas=['AP','AO','AE','TRD','TMA','CT','TEQ','UT', 'BAR']
        param_def=['ag_prop.nomecurto','ag_op.nomecurto',f'ar.ido_areareg',f'{tab_alias}.tprede_id',
                   f'{tab_alias}.tpmalha_id',f'{tab_alias}.cos_id',f'{tab_alias}.tpeqp_id',f'{tab_alias}.util_id', 'est.numbar']
        param_def_help=['Agente Proprietário','Agente Operador','Área Elétrica','Tipo de Rede','Tipo de Malha','COSR','Tipo de Equipamento','Utilização', 'Número da Barra']
        corresp= param_def if tp=='def' else param_def_help
        # print(param_siglas, corresp)
    elif sist in ('infosgint'):
        param_siglas=['NCJ','NRC']
        param_def=['[tb_recurso].nom_conjunto','[tb_recurso].nom_recurso']
        param_def_help=['Nome do conjunto','Nome do recurso']
        corresp= param_def if tp=='def' else param_def_help
    elif sist in ('pesqger'):
        param_siglas=['AP', 'AO', 'PC']
        param_def=['ag_prop.nomecurto','ag_op.nomecurto', 'nt.nom_curto']
        param_def_help=['Agente Proprietário','Agente Operador', 'Ponto de Conexão']
        corresp= param_def if tp=='def' else param_def_help
    elif sist in ('pesqsigla'):
            param_siglas=['INS', 'BAR']
            param_def=['ins.nomelongo', 'e.numbar']
            param_def_help=['Nome Instalação', 'Número Barra']
            corresp= param_def if tp=='def' else param_def_help
    else: # INCLUI O ELSE, POIS ESTAVA DANDO ERRO NO CODIGO
        corresp = []
        param_siglas = []
    return param_siglas, corresp

    
def remove_param(search_term):
    palavras_restantes = []
    palavras = search_term.split()

    for palavra in palavras:
        if '=' not in palavra:
            palavras_restantes.append(palavra)

    return ' '.join(palavras_restantes)
   
def parse_input_string(input_string, sist='eqp'):
    palavras_com_aspas = []
    palavras_restantes = ''
    # input_string para as duas bases BDT e INBOUND
    input_string = input_string.upper()
    listatrocar = ['KV','+','MVAR','/','@','#','$','&','*','(',')']
    for item in listatrocar:
        input_string = input_string.replace(item,'%')
    # padrao = r'"(.*?)"'
    palavras_com_aspas, palavras_restantes = extrair_aspas(input_string)


    # Procurar por '=', para parametros avançados
    parametros = []
    palavras_restantes_nova = []
    operador_encontrado=''

    for palavra in palavras_restantes.split():
        
        for operador in ['=', '<>', '><']:
            if operador in palavra:
                operador_encontrado=operador

        if operador_encontrado != '':
            campo = palavra.split(operador_encontrado)[0]
            if campo not in ('AP', 'AO','NCJ','NRC','INS', 'TEQ', 'PC', 'BAR'):
                operador = operador_encontrado 
            else:
                operador = ' LIKE ' if operador_encontrado=='=' else ' NOT LIKE '
            # print('operador', operador)
            valor = palavra.split(operador_encontrado)[1]
            tupla1 = (campo, valor, operador)
            parametros.append(tupla1)
            operador_encontrado=''
        else:
            palavras_restantes_nova.append(palavra)
        
    if len(palavras_restantes_nova) > 0:
        palavras_restantes_final = palavras_restantes_nova
    else:
        palavras_restantes_final=[]

    
    param_siglas, param_def = listas_Corresp(sist)
    # cria listas separadas para termos de busca e exclusão
    search_terms = []
    exclude_terms = []
    for term in palavras_restantes_final:
        if term.startswith('-'):
            exclude_terms.append(term[1:])
        else:
            search_terms.append(term)

    # junta as duas listas
    include_terms = palavras_com_aspas + search_terms
    # print(parametros)
    for i, parametro in enumerate(parametros):
        if parametro[0] in param_siglas:
            index = param_siglas.index(parametro[0])
            operador= parametro[2]
            valor_corresp = param_def[index]
            nova_tupla = (valor_corresp, parametro[1], operador)
            parametros[i] = nova_tupla
        else:
            param_siglas, param_def = listas_Corresp(sist, tp='help')
            help_param_def=help_df(param_siglas, param_def)
            raise ValueError(f"Parâmetro inválido: '{parametro[0]}'.\n\n{help_param_def}")


    # Constrói a string WHERE com base na lista de tuplas parametros
    OutrosFiltros = ''
    for i, parametro in enumerate(parametros, start=1):
        if sist in ('eqp', 'rdo_eqp',  'reservas', 'infosgint', 'pesqger', 'pesqsigla'): # sistemas com busca parametrizada
            campo = parametro[0]
            operador = parametro[2]
            if campo != 'e.numbar': # Parametro para busca do número da barra (integer)
                valor = (f"'{parametro[1]}'" if operador not in (' LIKE ', ' NOT LIKE ') else
                                                                    (f"'{parametro[1]}%'" if parametro[1] == 'TR' else f"'%{parametro[1]}%'"))
            else:
                valor = f"{parametro[1]}"
                operador = ' = '

            if len(include_terms) != 0  or len(exclude_terms) != 0 or sist in ('eqp', 'rdo_eqp', 'reservas'):
                OutrosFiltros += f" AND {campo}{operador}{valor}"
            else:
                if i < len(parametros):
                    OutrosFiltros += f"{campo}{operador}{valor} AND "
                else:
                    OutrosFiltros += f"{campo}{operador}{valor}"
    
    return include_terms, exclude_terms, OutrosFiltros

def extrair_aspas(input_string):
    padrao = r'"(.*?)"'
    palavras_com_aspas = re.findall(padrao, input_string)
    palavras_restantes = re.sub(padrao, '', input_string)
    return palavras_com_aspas, palavras_restantes

def timer_decorator(func):
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        elapsed_time = end_time - start_time
        elapsed_time_formatted = "{:.3f}".format(elapsed_time)
        return result, elapsed_time_formatted
    return wrapper

# ✅ Cache DENTRO, timer FORA
@st.cache_data
def search(search_term, base, status, sist='eqp', util='Tempo Real'):
    dados_limites=pd.DataFrame()
    # print(search_term, base, sist)
    if sist in ('eqp', 'rdo_eqp', 'reservas', 'pesqdatas','pesqger','pesqage','pesqage_eqp'):print('Search_term---->:',datetime.today().strftime('%d/%m/%y %H:%M'), ': ', search_term,'->',sist)
    
    if sist in ('eqp', 'rdo_eqp', 'reservas', 'pesqdatas', 'pesqage_eqp'):
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        # print(sist, search_term)
        if search_term=='':
            # search_term=''
            dados=dados_vazios(sist)
            # dados = pd.DataFrame(columns=COLUNAS)
            return dados, dados_limites
        else: 
            if sist in ('eqp', 'reservas'):
                # tratar a string search_term
                include_terms, exclude_terms, OutrosFiltros= parse_input_string(search_term, sist=sist)
                # Monta a consulta de acordo com o sistema escolhido
            elif sist in ('rdo_eqp'):
                include_terms=''
                exclude_terms=''
                OutrosFiltros=search_term
            elif sist in ('pesqdatas'):
                include_terms=''
                exclude_terms=''
                OutrosFiltros=search_term
            elif sist == 'pesqage_eqp':
                include_terms=''
                exclude_terms=''
                OutrosFiltros=search_term
                # print('1073',OutrosFiltros)
            
            # if base=='INBOUND': schema_1='INBOUND.bdt.'
            # elif base=='BDT': schema_1=''

            search_query, search_limites_query = monta_consulta(status, util, include_terms, exclude_terms, OutrosFiltros, 
                                          schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
            # print('search_query1819:>>>>', search_query)
            include_terms = ["%" + term + "%" for term in include_terms]
            exclude_terms = ["%" + term + "%" for term in exclude_terms]
            
            dados = pd.read_sql_query(search_query, cnxn, params=include_terms + exclude_terms)
            cnxn.close()

    elif sist in ('infoeqp', 'infoage', 'infoins', 'infousi','infoageenv', 'infosgi', 'pesqger', 'pesqsigla','checkbdt','checkbdtparltr', 'usinas_bdt_sgint', 'checkbdtpartr2','checkbdtpartr3','checkbdttop', 'sistcheckee','sistredesup', 'sistredesupram'):
        
        if sist in ('infosgi', 'checkbdt','checkbdtparltr','checkbdtpartr2','checkbdtpartr3', 'infoageenv',): base='INBOUND' # PESQUISA DE SGI SÓ FUNCIONA PARA INBOUND
       
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        if search_term=='' and sist not in ('chechbdt'):
            search_term=''
            dados=dados_vazios(sist)
            return dados, dados_limites
        else: 
            # Monta a consulta de acordo com o sistema escolhido
            if sist in ('pesqger'):
                include_terms_ger, exclude_terms, OutrosFiltros= parse_input_string(search_term['search_term'], sist=sist)
                include_terms = ' '.join(include_terms_ger)
                status=''
                util=''
                # print('OutrosFiltros>>>>:', OutrosFiltros)
                search_query, search_limites_query = monta_consulta(status, util, include_terms, exclude_terms, OutrosFiltros, metafiltros=search_term, 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
                # st.write('search_query:>>>>', search_query)
            elif sist in ('pesqsigla'):
                include_terms, exclude_terms, OutrosFiltros= parse_input_string(search_term, sist=sist)
                search_query, search_limites_query = monta_consulta(status, util, include_terms, exclude_terms, OutrosFiltros, 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
            elif sist in ('checkbdt'):
                base='INBOUND'
                # schema_1=''
                search_query, search_limites_query = monta_consulta('', '', '', '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
            elif sist in ('usinas_bdt_sgint'):
                # schema_1=''
                search_query, search_limites_query = monta_consulta('', '', '', '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
                
            elif sist in ('checkbdtparltr','checkbdtpartr2','checkbdtpartr3'):
                base='INBOUND'
                # schema_1='INBOUND.bdt.'
                search_query, search_limites_query = monta_consulta('', '', search_term, '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
                if search_query=='Vários tipos':
                    print("Erro: Selecione só um tipo de equipamento")
                    return
            elif sist in ('checkbdttop', 'sistcheckee', 'sistredesup','sistredesupram'):
                # base='BDT'
                # schema_1=''

                search_query, search_limites_query = monta_consulta(status, '', search_term, '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
                # if sist=='sistredesup':
                #     st.write('search_query sistredesup:>>>>', search_query)
            elif sist =='infoeqp':
                # include_terms, exclude_terms, OutrosFiltros= parse_input_string(search_term, sist=sist)
                
                search_query, search_limites_query = monta_consulta('', '', search_term, '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
            else:
                # include_terms, exclude_terms, OutrosFiltros= parse_input_string(search_term, sist=sist)
                
                search_query, search_limites_query = monta_consulta('', '', search_term, '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
                
            # print('aqui ivan>>>>>>', search_query, 'sist>>>>:', sist)
            if search_query != '':
                if sist not in ('infoeqp'):
                    dados = pd.read_sql_query(search_query, cnxn)
                    # if sist == 'usinas_bdt_sgint':
                    #     print('sist>>>>:', sist, 'dados>>>>>>', dados)
                else:
                    dados = pd.read_sql_query(search_query, cnxn)
                    cnxn.close()
                    cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn('INBOUND')
                    if search_limites_query != '':
                        dados_limites = pd.read_sql_query(search_limites_query, cnxn)
                       
            else:
                dados=dados_vazios(sist,'desen')
            cnxn.close()
    elif sist in ('sbas'):
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        # tratar a string search_term
        # print('search_term:>>>', search_term)
        search,_= monta_consulta('', '', search_term, '', '', 
                               schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
        
        dados = pd.read_sql_query(search, cnxn)
        # print('search:>>>', search)
        cnxn.close()
    elif sist in ('conectores'):
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        if search_term=='':
            search_term=''
            dados=dados_vazios('eqp') # para conectores a estrutura é mesma do dataframe original
            return dados, dados_limites
        else: 
            # Monta a consulta de acordo com o sistema escolhido    
            search, _= monta_consulta(status, '', search_term, '', '', 
                                    schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4, sist=sist, base=base)
            search_query=''
            if isinstance(search, str):
                # search é uma string
                # print('aqui ivan..search conectores.....',search)
                dados = pd.read_sql_query(search, cnxn)
            elif isinstance(search, pd.DataFrame):
                # search é um DataFrame
                dados = search
            else:
                # search não é nem uma string nem um DataFrame
                raise ValueError("'search' na def funcoes deve ser uma string ou um DataFrame.")
    elif sist in ('diags'):
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        # print('SIST:>>>>', sist)
        search,_= monta_consulta('', '', search_term, '', '', 
                               schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
        
        dados = pd.read_sql_query(search, cnxn)
        
        cnxn.close()

    elif sist in ('pesqage'):
        # search_query=''
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        # tratar a string search_term
        # include_terms, _, _ = parse_input_string(search_term, sist=sist)
        # Monta a consulta de acordo com o sistema escolhido        
        search,_= monta_consulta('', '', search_term, '', '', 
                               schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
        # include_terms = ["%" + term + "%" for term in include_terms]
        # print('search__sgint:>>>', include_terms,' / ', exclude_terms )
        dados = pd.read_sql_query(search, cnxn) # , params=include_terms + exclude_terms(RETIREI OS PARÂMETROS, POIS A CONSULTA NÃO USA)
        cnxn.close()

    elif sist in ('infosgint'):
        search_query=''
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        # tratar a string search_term
        # include_terms, exclude_terms, OutrosFiltros= parse_input_string(search_term, sist=sist)
        # Monta a consulta de acordo com o sistema escolhido
        base='INBOUND' 
        # schema_1='INBOUND.bdt.'
        search,_= monta_consulta('', '', search_term, '', '', 
                               schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
        # include_terms = ["%" + term + "%" for term in include_terms]
        # exclude_terms = ["%" + term + "%" for term in exclude_terms]
        # print('search__sgint:>>>', include_terms,' / ', exclude_terms )
        if 'SELECT ' in search:
            dados = pd.read_sql_query(search, cnxn)
        else:
            dados=dados_vazios(sist, mensagem=search)
        cnxn.close()
        # print('search_query:>>>', search_query)
    return dados, dados_limites

def search_rdo(search_term, base, status, sist='eqp', util='Tempo Real'):
    dados_limites=pd.DataFrame()
    # print(search_term, base, sist)
    if sist in ('eqp', 'rdo_eqp', 'reservas', 'pesqdatas','pesqger','pesqage','pesqage_eqp'):print('Search_term---->:',datetime.today().strftime('%d/%m/%y %H:%M'), ': ', search_term,'->',sist)
    
    if sist in ('eqp', 'rdo_eqp', 'reservas', 'pesqdatas', 'pesqage_eqp'):
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        # print(sist, search_term)
        if search_term=='':
            # search_term=''
            dados=dados_vazios(sist)
            # dados = pd.DataFrame(columns=COLUNAS)
            return dados, dados_limites
        else: 
            if sist in ('eqp', 'reservas'):
                # tratar a string search_term
                include_terms, exclude_terms, OutrosFiltros= parse_input_string(search_term, sist=sist)
                # Monta a consulta de acordo com o sistema escolhido
            elif sist in ('rdo_eqp'):
                include_terms=''
                exclude_terms=''
                OutrosFiltros=search_term
            elif sist in ('pesqdatas'):
                include_terms=''
                exclude_terms=''
                OutrosFiltros=search_term
            elif sist == 'pesqage_eqp':
                include_terms=''
                exclude_terms=''
                OutrosFiltros=search_term
                # print('1073',OutrosFiltros)
            
            # if base=='INBOUND': schema_1='INBOUND.bdt.'
            # elif base=='BDT': schema_1=''

            search_query, search_limites_query = monta_consulta(status, util, include_terms, exclude_terms, OutrosFiltros, 
                                          schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
            # print('search_query1819:>>>>', search_query)
            include_terms = ["%" + term + "%" for term in include_terms]
            exclude_terms = ["%" + term + "%" for term in exclude_terms]
            
            dados = pd.read_sql_query(search_query, cnxn, params=include_terms + exclude_terms)
            cnxn.close()

    elif sist in ('infoeqp', 'infoage', 'infoins', 'infousi','infoageenv', 'infosgi', 'pesqger', 'pesqsigla','checkbdt','checkbdtparltr', 'usinas_bdt_sgint', 'checkbdtpartr2','checkbdtpartr3','checkbdttop', 'sistcheckee','sistredesup', 'sistredesupram'):
        
        if sist in ('infosgi', 'checkbdt','checkbdtparltr','checkbdtpartr2','checkbdtpartr3', 'infoageenv',): base='INBOUND' # PESQUISA DE SGI SÓ FUNCIONA PARA INBOUND
       
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        if search_term=='' and sist not in ('chechbdt'):
            search_term=''
            dados=dados_vazios(sist)
            return dados, dados_limites
        else: 
            # Monta a consulta de acordo com o sistema escolhido
            if sist in ('pesqger'):
                include_terms_ger, exclude_terms, OutrosFiltros= parse_input_string(search_term['search_term'], sist=sist)
                include_terms = ' '.join(include_terms_ger)
                status=''
                util=''
                # print('OutrosFiltros>>>>:', OutrosFiltros)
                search_query, search_limites_query = monta_consulta(status, util, include_terms, exclude_terms, OutrosFiltros, metafiltros=search_term, 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
                # st.write('search_query:>>>>', search_query)
            elif sist in ('pesqsigla'):
                include_terms, exclude_terms, OutrosFiltros= parse_input_string(search_term, sist=sist)
                search_query, search_limites_query = monta_consulta(status, util, include_terms, exclude_terms, OutrosFiltros, 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
            elif sist in ('checkbdt'):
                base='INBOUND'
                # schema_1=''
                search_query, search_limites_query = monta_consulta('', '', '', '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
            elif sist in ('usinas_bdt_sgint'):
                # schema_1=''
                search_query, search_limites_query = monta_consulta('', '', '', '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
                
            elif sist in ('checkbdtparltr','checkbdtpartr2','checkbdtpartr3'):
                base='INBOUND'
                # schema_1='INBOUND.bdt.'
                search_query, search_limites_query = monta_consulta('', '', search_term, '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
                if search_query=='Vários tipos':
                    print("Erro: Selecione só um tipo de equipamento")
                    return
            elif sist in ('checkbdttop', 'sistcheckee', 'sistredesup','sistredesupram'):
                # base='BDT'
                # schema_1=''

                search_query, search_limites_query = monta_consulta(status, '', search_term, '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
                # if sist=='sistredesup':
                #     st.write('search_query sistredesup:>>>>', search_query)
            elif sist =='infoeqp':
                # include_terms, exclude_terms, OutrosFiltros= parse_input_string(search_term, sist=sist)
                
                search_query, search_limites_query = monta_consulta('', '', search_term, '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
            else:
                # include_terms, exclude_terms, OutrosFiltros= parse_input_string(search_term, sist=sist)
                
                search_query, search_limites_query = monta_consulta('', '', search_term, '', '', 
                                              schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
                
            # print('aqui ivan>>>>>>', search_query, 'sist>>>>:', sist)
            if search_query != '':
                if sist not in ('infoeqp'):
                    dados = pd.read_sql_query(search_query, cnxn)
                    # if sist == 'usinas_bdt_sgint':
                    #     print('sist>>>>:', sist, 'dados>>>>>>', dados)
                else:
                    dados = pd.read_sql_query(search_query, cnxn)
                    cnxn.close()
                    cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn('INBOUND')
                    if search_limites_query != '':
                        dados_limites = pd.read_sql_query(search_limites_query, cnxn)
                       
            else:
                dados=dados_vazios(sist,'desen')
            cnxn.close()
    elif sist in ('sbas'):
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        # tratar a string search_term
        # print('search_term:>>>', search_term)
        search,_= monta_consulta('', '', search_term, '', '', 
                               schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
        
        dados = pd.read_sql_query(search, cnxn)
        # print('search:>>>', search)
        cnxn.close()
    elif sist in ('conectores'):
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        if search_term=='':
            search_term=''
            dados=dados_vazios('eqp') # para conectores a estrutura é mesma do dataframe original
            return dados, dados_limites
        else: 
            # Monta a consulta de acordo com o sistema escolhido    
            search, _= monta_consulta(status, '', search_term, '', '', 
                                    schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4, sist=sist, base=base)
            search_query=''
            if isinstance(search, str):
                # search é uma string
                # print('aqui ivan..search conectores.....',search)
                dados = pd.read_sql_query(search, cnxn)
            elif isinstance(search, pd.DataFrame):
                # search é um DataFrame
                dados = search
            else:
                # search não é nem uma string nem um DataFrame
                raise ValueError("'search' na def funcoes deve ser uma string ou um DataFrame.")
    elif sist in ('diags'):
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        # print('SIST:>>>>', sist)
        search,_= monta_consulta('', '', search_term, '', '', 
                               schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
        
        dados = pd.read_sql_query(search, cnxn)
        
        cnxn.close()

    elif sist in ('pesqage'):
        # search_query=''
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        # tratar a string search_term
        # include_terms, _, _ = parse_input_string(search_term, sist=sist)
        # Monta a consulta de acordo com o sistema escolhido        
        search,_= monta_consulta('', '', search_term, '', '', 
                               schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
        # include_terms = ["%" + term + "%" for term in include_terms]
        # print('search__sgint:>>>', include_terms,' / ', exclude_terms )
        dados = pd.read_sql_query(search, cnxn) # , params=include_terms + exclude_terms(RETIREI OS PARÂMETROS, POIS A CONSULTA NÃO USA)
        cnxn.close()

    elif sist in ('infosgint'):
        search_query=''
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
        # tratar a string search_term
        # include_terms, exclude_terms, OutrosFiltros= parse_input_string(search_term, sist=sist)
        # Monta a consulta de acordo com o sistema escolhido
        base='INBOUND' 
        # schema_1='INBOUND.bdt.'
        search,_= monta_consulta('', '', search_term, '', '', 
                               schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
        # include_terms = ["%" + term + "%" for term in include_terms]
        # exclude_terms = ["%" + term + "%" for term in exclude_terms]
        # print('search__sgint:>>>', include_terms,' / ', exclude_terms )
        if 'SELECT ' in search:
            dados = pd.read_sql_query(search, cnxn)
        else:
            dados=dados_vazios(sist, mensagem=search)
        cnxn.close()
        # print('search_query:>>>', search_query)
    return dados, dados_limites

def monta_consulta(status, util, include_terms, exclude_terms, OutrosFiltros, metafiltros={}, schema_1='', schema_2='', schema_3='', schema_4='', sist='eqp', base='INBOUND'):
    # search_terms não está vazio, ou seja, pagina já foi inicializada
    # st.write('OutrosFiltros:>>>',OutrosFiltros)
    search_limites_query=''
    if sist in ('eqp','reservas', 'pesqdatas'):
        if 'e.numbar=' not in OutrosFiltros:
            tab_alias = 'eqp' if sist in ('eqp', 'rdo_eqp', 'pesqdatas') else 'eqpr'
            schema_datas= 'dt' if sist in ('eqp', 'rdo_eqp', 'pesqdatas') else 'dat_'
            util=util if sist in ('eqp', 'rdo_eqp', 'pesqdatas') else ''
            juntaeqpidinbound= f"COALESCE({tab_alias}.eqp_id, '')" if sist in ('eqp', 'rdo_eqp', 'pesqdatas') else "' - '"
            juntaeqpidbdt= f"NVL({tab_alias}.eqp_id, '')" if sist in ('eqp', 'rdo_eqp', 'pesqdatas') else "' - '"
            
            if sist != 'reservas':
                juntanomeswhere = (f"UPPER(CONCAT(COALESCE(ins.nomedes, ''), COALESCE(ins2.nomedes, ''), RTRIM(COALESCE({tab_alias}.nomelongo, '')), {juntaeqpidinbound}, "
                                f"COALESCE({tab_alias}.ido_ons, '')))" 
                                if base == 'INBOUND'  
                                else f"UPPER(NVL(ins.nomedes, '') || NVL(ins2.nomedes, '') || TRIM(NVL({tab_alias}.nomelongo, '')) || {juntaeqpidbdt} || NVL({tab_alias}.ido_ons, ''))"
                                )
            else:
                juntanomeswhere = (f"UPPER(CONCAT(COALESCE(ins.nomedes, ''),  RTRIM(COALESCE({tab_alias}.nomelongo, '')), {juntaeqpidinbound}, "
                                f"COALESCE({tab_alias}.ido_ons, '')))" 
                                if base == 'INBOUND'  
                                else f"UPPER(NVL(ins.nomedes, '') || TRIM(NVL({tab_alias}.nomelongo, '')) || {juntaeqpidbdt} || NVL({tab_alias}.ido_ons, ''))"
                                )


            if util=='Tempo Real':
                FiltroUtil=f" AND {tab_alias}.util_id LIKE '%T%' " if sist in ('eqp', 'rdo_eqp',  'reservas') else f"{tab_alias}.util_id LIKE '%T%' "
            elif util=='PAR':
                FiltroUtil=f" AND {tab_alias}.util_id = 'PAR' " if sist in ('eqp',  'rdo_eqp', 'reservas') else f"{tab_alias}.util_id LIKE '%T%' "
            elif util=='Outros':
                FiltroUtil=f" AND ({tab_alias}.util_id NOT LIKE '%T%' AND {tab_alias}.util_id <> 'PAR') " if sist in ('eqp',  'rdo_eqp', 'reservas') else f"{tab_alias}.util_id LIKE '%T%' "
            elif util=='':
                FiltroUtil=''
            else:
                raise ValueError("'util' inválido na def funcoes.")
            
            if sist in ('eqp',  'rdo_eqp', 'reservas'):
                # Checar status (ativo, desativado ou futuro)     
                if status=='Em Operação':
                    if include_terms: FiltroDatas=f' AND ({tab_alias}.{schema_datas}desativa IS NULL AND {tab_alias}.{schema_datas}entrada IS NOT NULL) '
                    else: FiltroDatas=f' ({tab_alias}.{schema_datas}desativa IS NULL AND {tab_alias}.{schema_datas}entrada IS NOT NULL) '
                elif status=='Desativados':
                    if include_terms: 
                        FiltroDatas=f" AND ({tab_alias}.{schema_datas}desativa IS NOT NULL OR {tab_alias}.util_id IN ('DES', 'POU')) "
                        FiltroUtil=""
                    else: 
                        FiltroDatas=f" ({tab_alias}.{schema_datas}desativa IS NOT NULL OR {tab_alias}.util_id IN ('DES', 'POU')) "
                        FiltroUtil=""
                elif status=='Futuros':
                    if include_terms: 
                        FiltroDatas=f" AND ({tab_alias}.{schema_datas}entrada IS NULL AND ({tab_alias}.{schema_datas}desativa IS NULL AND {tab_alias}.util_id NOT IN ('DES', 'POU'))) "
                        FiltroUtil=""
                    else: 
                        FiltroDatas=f" ({tab_alias}.{schema_datas}entrada IS NULL AND ({tab_alias}.{schema_datas}desativa IS NULL AND {tab_alias}.util_id NOT IN ('DES','POU'))) "
                        FiltroUtil=""
                elif status=='Todos(-desativados)':
                    if include_terms: 
                        FiltroDatas=f" AND ({tab_alias}.{schema_datas}desativa IS NULL AND {tab_alias}.util_id NOT IN ('DES', 'POU')) "
                        FiltroUtil=""
                    else: 
                        FiltroDatas=f" ({tab_alias}.{schema_datas}desativa IS NULL AND {tab_alias}.util_id NOT IN ('DES','POU')) "
                        FiltroUtil=""

                if include_terms:
                    include_query = " AND ".join([f"{juntanomeswhere} LIKE ?"] * len(include_terms))
                else: 
                    include_query=''
                exclude_query = " AND ".join([f"{juntanomeswhere} NOT LIKE ?"] * len(exclude_terms))
                exclude_query = " AND " + exclude_query if exclude_query else "" 
            elif sist in ('pesqdatas'): 
                
                data_inicio=f"CAST('{OutrosFiltros['data_inicio']}' AS DATE)" if base=='INBOUND' else f"TO_DATE('{OutrosFiltros['data_inicio']}', '%Y-%m-%d')"
                data_fim=f"CAST('{OutrosFiltros['data_fim']}' AS DATE)" if base=='INBOUND' else f"TO_DATE('{OutrosFiltros['data_fim']}', '%Y-%m-%d')"
                COS=OutrosFiltros['COS']
                tprede=OutrosFiltros['tprede']

            
                include_query=''
                exclude_query=''
                FiltroDatas='' 
                filtraCOS=(f"AND {tab_alias}.cos_id = '{COS}' "
                            if COS != 'Todos' else 
                            f"AND {tab_alias}.cos_id IS NOT NULL "
                            ) 
                if tprede == 'Todas':  
                    filtratprede = f"AND {tab_alias}.tprede_id IS NOT NULL "
                elif tprede == 'Operação': 
                    filtratprede = f"AND {tab_alias}.tprede_id IN ('BAS','COM','UDC') "
                else:
                    filtratprede=f"AND {tab_alias}.tprede_id = '{tprede}' "  
                # Checar status (ativo, desativado ou futuro)  

                if status in ('Em Operação','Todos(-desativados)'):
                    filtradatas=f"AND ({tab_alias}.{schema_datas}entrada >= {data_inicio} AND {tab_alias}.{schema_datas}entrada <= {data_fim}) " 
                    filtratpeqp=f"AND {tab_alias}.tpeqp_id NOT IN ('CNC','CAR') "
                elif status=='Desativados':
                    filtradatas=f"AND ({tab_alias}.{schema_datas}desativa >= {data_inicio} AND {tab_alias}.{schema_datas}desativa <= {data_fim}) " 
                    filtratpeqp=f"AND {tab_alias}.tpeqp_id NOT IN ('CNC','CAR') "
                    
                    FiltroUtil= f"{tab_alias}.util_id IS NOT NULL "
                elif status=='Futuros':
                    filtradatas=f"AND ({tab_alias}.{schema_datas}prevista >= {data_inicio} AND {tab_alias}.{schema_datas}prevista <= {data_fim}) " 
                    filtratpeqp=f"AND {tab_alias}.tpeqp_id NOT IN ('CNC','CAR') "
                    FiltroUtil= f"{tab_alias}.util_id IS NOT NULL "
            
                OutrosFiltros= filtraCOS + filtratprede + filtradatas + filtratpeqp 
            search_query=(f"SELECT "
                        "eqp.eqp_id, "
                        "eqp.ido_ons, "
                        "eqp.tpeqp_id, "
                        "eqp.nomelongo, "
                        "eqp.dtentrada, "
                        "eqp.dtprevista, "    
                        "eqp.dtdesativa, "
                        "eqp.nopage, "
                        "eqp.cod_numoperacionalons as nopo, "
                        "ag_prop.nomecurto AS age_prop, "
                        "ag_op.nomecurto AS age_oper, "
                        "eqp.tpmalha_id, "
                        "eqp.tprede_id, "
                        "ar.ido_areareg, "
                        "eqp.cos_id, " 
                        "eqp.util_id, " 
                        "est.est_id, "
                        "ins.nomedes as nome_desc_instalacao " 
                        f"FROM {schema_2}eqp AS eqp "
                        f"LEFT JOIN {schema_2}age as ag_prop ON ag_prop.age_id=eqp.age_id_prop "
                        f"LEFT JOIN {schema_2}age as ag_op ON ag_op.age_id=eqp.age_id_oper "
                        f"INNER JOIN {schema_2}est as est ON eqp.est_id_1 = est.est_id "
                        f"INNER JOIN {schema_2}ins as ins ON est.ins_id = ins.ins_id "
                        f"LEFT JOIN {schema_2}est as est2 ON eqp.est_id_2 = est2.est_id "
                        f"LEFT JOIN {schema_2}ins as ins2 ON est2.ins_id = ins2.ins_id "
                        f"LEFT JOIN {schema_2}areareg ar ON (eqp.areareg_id=ar.areareg_id) "
                        "WHERE "
                        "{}{}{}{}{} "
                    ).format(include_query, exclude_query, FiltroDatas, FiltroUtil, OutrosFiltros) if sist in ('eqp', 'rdo_eqp', 'pesqdatas') else (
                        f"SELECT "
                        "eqpr.id_eqpreserva AS eqp_id, "
                        "eqpr.ido_ons, "  
                        "eqpr.tpeqp_id AS tpeqp_id, "
                        "eqpr.nomelongo AS nomelongo, "
                        "eqpr.dat_entrada AS dtentrada, "
                        "eqpr.dat_prevista AS dtprevista, "
                        "eqpr.dat_desativa AS dtdesativa, "
                        "eqpr.cod_eqpreservaage AS nopage, "
                        "eqpr.dsc_eqpreserva AS nopo, "
                        "ag_prop.nomecurto AS age_prop, "
                        "ag_op.nomecurto AS age_oper, "
                        "eqpr.ido_eqpreserva AS tpmalha_id, "
                        "'Null' AS tprede_id, "
                        "'Null' AS ido_areareg, "
                        "'Null' AS cos_id, "
                        "eqpr.util_id, "
                        "'Null' AS est_id, "
                        "ins.nomedes as nome_desc_instalacao "
                        f"FROM {schema_1}tb_eqpreserva AS eqpr "
                        f"LEFT JOIN {schema_2}age as ag_prop ON ag_prop.age_id=eqpr.age_id_prop "
                        f"LEFT JOIN {schema_2}age as ag_op ON ag_op.age_id=eqpr.age_id_oper "
                        f"INNER JOIN {schema_2}ins as ins ON eqpr.ins_id=ins.ins_id "
                        "WHERE "
                        "{}{}{}{}{} "
                        ).format(include_query, exclude_query, FiltroDatas, FiltroUtil, OutrosFiltros) 
        else:
            match = re.search(r"est\.numbar\s*=\s*\d+", OutrosFiltros)
            if match:
                where = match.group().replace(" ", "")  # Remove espaços se houve
            search_query=f"""
                        SELECT 
                            eqp.eqp_id 
                            ,eqp.ido_ons 
                            ,eqp.tpeqp_id 
                            ,eqp.nomelongo 
                            ,eqp.dtentrada 
                            ,eqp.dtprevista     
                            ,eqp.dtdesativa 
                            ,eqp.nopage 
                            ,eqp.cod_numoperacionalons as nopo 
                            ,ag_prop.nomecurto AS age_prop 
                            ,ag_op.nomecurto AS age_oper 
                            ,eqp.tpmalha_id 
                            ,eqp.tprede_id 
                            ,ar.ido_areareg 
                            ,eqp.cos_id  
                            ,eqp.util_id  
                            ,est.est_id 
                            ,ins.nomedes as nome_desc_instalacao 
                        FROM
                            FROM {schema_2}eqp AS eqp 
                            LEFT JOIN {schema_2}age as ag_prop ON ag_prop.age_id=eqp.age_id_prop 
                            LEFT JOIN {schema_2}age as ag_op ON ag_op.age_id=eqp.age_id_oper 
                            INNER JOIN {schema_2}est as est ON eqp.est_id_1 = est.est_id 
                            INNER JOIN {schema_2}ins as ins ON est.ins_id = ins.ins_id 
                            LEFT JOIN {schema_2}est as est2 ON eqp.est_id_2 = est2.est_id 
                            LEFT JOIN {schema_2}ins as ins2 ON est2.ins_id = ins2.ins_id 
                            LEFT JOIN {schema_2}areareg ar ON (eqp.areareg_id=ar.areareg_id) 
                        WHERE 
                            {where}  
                        """
        
    if sist in ('rdo_eqp',):
        tab_alias = 'eqp' if sist in ('rdo_eqp',) else 'eqpr'
        schema_datas= 'dt' if sist in ('rdo_eqp',) else 'dat_'
        util=util if sist in ('rdo_eqp',) else ''
        juntaeqpidinbound= f"COALESCE({tab_alias}.eqp_id, '')" if sist in ('rdo_eqp',) else "' - '"
        juntaeqpidbdt= f"NVL({tab_alias}.eqp_id, '')" if sist in ('rdo_eqp',) else "' - '"
        
        eqp_id = OutrosFiltros[0]
        tpeqp = OutrosFiltros[1]
        filtratpeqp=f"{tab_alias}.tpeqp_id = '{tpeqp}' AND {tab_alias}.eqp_id = '{eqp_id}'"
        include_query=''
        exclude_query=''
        FiltroDatas=''
        FiltroUtil=''
        
        OutrosFiltros= filtratpeqp 
        search_query=(f"SELECT "
                    "eqp.eqp_id, "
                    "eqp.ido_ons, "
                    "eqp.tpeqp_id, "
                    "eqp.nomelongo, "
                    "eqp.dtentrada, "
                    "eqp.dtprevista, "    
                    "eqp.dtdesativa, "
                    "eqp.nopage, "
                    "eqp.cod_numoperacionalons as nopo, "
                    "ag_prop.nomecurto AS age_prop, "
                    "ag_op.nomecurto AS age_oper, "
                    "eqp.tpmalha_id, "
                    "eqp.tprede_id, "
                    "ar.ido_areareg, "
                    "eqp.cos_id, " 
                    "eqp.util_id, " 
                    "est.est_id, "
                    "ins.nomedes as nome_desc_instalacao " 
                    f"FROM {schema_2}eqp AS eqp "
                    f"LEFT JOIN {schema_2}age as ag_prop ON ag_prop.age_id=eqp.age_id_prop "
                    f"LEFT JOIN {schema_2}age as ag_op ON ag_op.age_id=eqp.age_id_oper "
                    f"INNER JOIN {schema_2}est as est ON eqp.est_id_1 = est.est_id "
                    f"INNER JOIN {schema_2}ins as ins ON est.ins_id = ins.ins_id "
                    f"LEFT JOIN {schema_2}areareg ar ON (eqp.areareg_id=ar.areareg_id) "
                    "WHERE "
                    "{}{}{}{}{} "
                ).format(include_query, exclude_query, FiltroDatas, FiltroUtil, OutrosFiltros) if sist in ('eqp', 'rdo_eqp', 'pesqdatas') else (
                    f"SELECT "
                    "eqpr.id_eqpreserva AS eqp_id, "
                    "eqpr.ido_ons, "  
                    "eqpr.tpeqp_id AS tpeqp_id, "
                    "eqpr.nomelongo AS nomelongo, "
                    "eqpr.dat_entrada AS dtentrada, "
                    "eqpr.dat_prevista AS dtprevista, "
                    "eqpr.dat_desativa AS dtdesativa, "
                    "eqpr.cod_eqpreservaage AS nopage, "
                    "eqpr.dsc_eqpreserva AS nopo, "
                    "ag_prop.nomecurto AS age_prop, "
                    "ag_op.nomecurto AS age_oper, "
                    "eqpr.ido_eqpreserva AS tpmalha_id, "
                    "'Null' AS tprede_id, "
                    "'Null' AS ido_areareg, "
                    "'Null' AS cos_id, "
                    "eqpr.util_id, "
                    "'Null' AS est_id, "
                    "ins.nomedes as nome_desc_instalacao "
                    f"FROM {schema_1}tb_eqpreserva AS eqpr "
                    f"LEFT JOIN {schema_2}age as ag_prop ON ag_prop.age_id=eqpr.age_id_prop "
                    f"LEFT JOIN {schema_2}age as ag_op ON ag_op.age_id=eqpr.age_id_oper "
                    f"INNER JOIN {schema_2}ins as ins ON eqpr.ins_id=ins.ins_id "
                    "WHERE "
                    "{}{}{}{}{} "
                    ).format(include_query, exclude_query, FiltroDatas, FiltroUtil, OutrosFiltros) 
    
    elif sist == 'pesqage_eqp': 
        age_id = OutrosFiltros['age_id']
        age_id_str =  ', '.join(f"'{a}'" for a in age_id)
        modo = OutrosFiltros['modo']
        tipo_pesquisa = OutrosFiltros['tipo']

        # print(include_terms,' / ', OutrosFiltros)
        if modo == 'Ambos': # USUÁRIO QUER PESQUISAR EQUIPAMENTOS OPERADOS eqp DE PROPRIEDADE DO AGE_ID
            include_query_T=f"eqp.age_id_prop in ({age_id_str}) OR eqp.age_id_oper in ({age_id_str}) "
            include_query_R=f"eqpr.age_id_prop in ({age_id_str}) OR eqpr.age_id_oper in ({age_id_str}) "
        else:
            str_age = "age_id_oper" if modo == 'Operador' else "age_id_prop"
            include_query_T=f"eqp.{str_age}  in ({age_id_str}) "
            include_query_R=f"eqpr.{str_age} in ({age_id_str}) "

        exclude_query=''
        filtro_datas='' 
    
        search_query_T=(
                    f"SELECT "
                    "eqp.eqp_id, "
                    "eqp.ido_ons, "
                    "eqp.tpeqp_id, "
                    "eqp.nomelongo, "
                    "eqp.dtentrada, "
                    "eqp.dtprevista, "    
                    "eqp.dtdesativa, "
                    "eqp.nopage, "
                    "eqp.cod_numoperacionalons as nopo, "
                    "ag_prop.nomecurto AS age_prop, "
                    "ag_op.nomecurto AS age_oper, "
                    "eqp.tpmalha_id, "
                    "eqp.tprede_id, "
                    "ar.ido_areareg, "
                    "eqp.cos_id, " 
                    "eqp.util_id, " 
                    "est.est_id, "
                    "ins.nomedes as nome_desc_instalacao " 
                    f"FROM {schema_2}eqp AS eqp "
                    f"LEFT JOIN {schema_2}age as ag_prop ON ag_prop.age_id=eqp.age_id_prop "
                    f"LEFT JOIN {schema_2}age as ag_op ON ag_op.age_id=eqp.age_id_oper "
                    f"INNER JOIN {schema_2}est as est ON eqp.est_id_1 = est.est_id "
                    f"INNER JOIN {schema_2}ins as ins ON est.ins_id = ins.ins_id "
                    f"LEFT JOIN {schema_2}areareg ar ON (eqp.areareg_id=ar.areareg_id) "
                    "WHERE eqp.dtdesativa IS NULL and "
                    "{} "
                ).format(include_query_T)
        search_query_R = (
                    f"SELECT "
                    "'Null' AS eqp_id, "
                    "eqpr.ido_ons, "  
                    "eqpr.tpeqp_id AS tpeqp_id, "
                    "eqpr.nomelongo AS nomelongo, "
                    "eqpr.dat_entrada AS dtentrada, "
                    "eqpr.dat_prevista AS dtprevista, "
                    "eqpr.dat_desativa AS dtdesativa, "
                    "eqpr.cod_eqpreservaage AS nopage, "
                    "eqpr.dsc_eqpreserva AS nopo, "
                    "ag_prop.nomecurto AS age_prop, "
                    "ag_op.nomecurto AS age_oper, "
                    " -1 AS tpmalha_id, "
                    "'Null' AS tprede_id, "
                    "'Null' AS ido_areareg, "
                    "'Null' AS cos_id, "
                    "eqpr.util_id, "
                    "'Null' AS est_id, "
                    "ins.nomedes as nome_desc_instalacao " 
                    f"FROM {schema_1}tb_eqpreserva AS eqpr "
                    f"LEFT JOIN {schema_2}age as ag_prop ON ag_prop.age_id=eqpr.age_id_prop "
                    f"LEFT JOIN {schema_2}age as ag_op ON ag_op.age_id=eqpr.age_id_oper "
                    f"INNER JOIN {schema_2}ins as ins ON eqpr.ins_id=ins.ins_id "
                    "WHERE eqpr.dat_desativa IS NULL and "
                    "{} "
                    ).format(include_query_R) 
            
        if tipo_pesquisa == "Eqp Titular":
            search_query = search_query_T
        elif tipo_pesquisa == "Eqp Reserva": 
            search_query = search_query_R
        else:
            search_query = search_query_T + " UNION ALL " + search_query_R

        # print('search_query1445: ',search_query)
        
    elif sist=='infoeqp':
        eqp_id=str(include_terms[0])
        ido=str(include_terms[1])
        tpeqp=str(include_terms[2]).lower()
        est1=str(include_terms[3])
        
        if tpeqp not in ('car'):
            where= f" {schema_2}{tpeqp}.eqp_id='{eqp_id}' "
            where_limites= f" e.eqp_id='{eqp_id}' "
            _, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn('INBOUND')
            
            search_limites_query=(f"""
                                    SELECT 
                                        e.ido_ons [IDO]
                                        ,tle.dsc_tipolimiteeqp [Tipo]
                                        ,lev.val_operativo [Valor]
                                        ,lov.dsc_fatorlimitante [Fator limitante]
                                        ,lov.obs_limite [Observação]
                                        ,lev.prd_limite [Duração]
                                        ,lov.val_tensaoreferencia [Tensão referência]
                                        ,pd.dsc_periododia [Periodo dia]
                                        ,tslov.dsc_tpstatuslimiteoperversionado [Status limite]
                                        ,dn.cod_docnormativo [Código documento]
                                        ,tsdn.dsc_tpstatusdocnormativo [Status documento]
                                        ,MAX(rdn.num_revdocnormativo) as [Revisão documento]
                                    FROM 
                                        {schema_2}eqp e --TB EQUIPAMENTO
                                    LEFT JOIN 
                                        {schema_1}tb_limiteeqpversionado lev ON (e.eqp_id=lev.eqp_id and e.tpeqp_id=lev.tpeqp_id) -- TB LIMITE EQUIPAMENTO VERSIONADO
                                    LEFT JOIN 
                                        {schema_1}tb_limiteoperversionado lov ON lev.id_limiteoperversionado = lov.id_limiteoperversionado --TB LIMITE OPERATIVO VERSIONADO
                                    LEFT JOIN 
                                        {schema_1}tb_revdocnormativoeqplimite rdnel ON rdnel.id_limiteoperversionado = lov.id_limiteoperversionado  -- TB LIGAÇÃO DOC NORMATIVO EQP LIMITE x LIMITE OPER VERSIONADO
                                    LEFT JOIN 
                                        {schema_1}tb_revdocnormativoeqp rdne ON rdne.id_revdocnormativoeqp = rdnel.id_revdocnormativoeqp   -- TB LIGAÇÃO DOC NORMATIVO EQP LIMITE x REV DOC NORAMTIVO EQP
                                    LEFT JOIN 
                                        {schema_1}tb_revdocnormativo rdn ON rdn.id_revdocnormativo = rdne.id_revdocnormativo    -- TB LIGAÇÃO REV DOC NORMATIVO EQP x REV DOC NORMATIVO
                                    LEFT JOIN
                                        {schema_1}tb_tpstatusdocnormativo tsdn ON tsdn.id_tpstatusdocnormativo  = rdn.id_tpstatusdocnormativo     -- TB DOC NORMATIVO x TIPO STATUS DO DOC NORMATIVO
                                    LEFT JOIN 
                                        {schema_1}tb_docnormativo dn ON dn.id_docnormativo = rdn.id_docnormativo     -- TB REV DOC NORMATIVO x DOC NORMATIVO
                                    LEFT JOIN 
                                        {schema_2}areareg ae ON e.areareg_id=ae.areareg_id AND ae.areareg_id =dn.areareg_id --VINCULO DO DOCUMENTO E EQP COM AREA ELÉTRICA
                                    LEFT JOIN 
                                        {schema_1}tb_tpstatuslimiteoperversionado tslov ON tslov.id_tpstatuslimiteoperversionado = lov.id_tpstatuslimiteoperversionado 
                                    LEFT JOIN 
                                        {schema_1}tb_tipolimiteeqp tle ON lev.id_tipolimiteeqp =tle.id_tipolimiteeqp 
                                    LEFT JOIN 
                                        {schema_1}tb_periododia pd ON lev.id_periododia = pd.id_periododia 
                                    where 
                                        {where_limites}
                                        AND lev.val_operativo IS NOT NULL
                                        AND lov.flg_ativo = 1
                                        AND tslov.dsc_tpstatuslimiteoperversionado = 'Vigenciado'
                                        AND tsdn.dsc_tpstatusdocnormativo = 'Vigente'
                                    GROUP BY 	
                                        e.ido_ons
                                        ,tle.dsc_tipolimiteeqp 
                                        ,lev.val_operativo 
                                        ,lov.dsc_fatorlimitante 
                                        ,lev.prd_limite
                                        ,lov.val_tensaoreferencia
                                        ,lov.obs_limite 
                                        ,pd.dsc_periododia 
                                        ,tslov.dsc_tpstatuslimiteoperversionado 
                                        ,dn.cod_docnormativo 
                                        ,tsdn.dsc_tpstatusdocnormativo   
            """)
            _, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
            search_query=(
                            f"SELECT {schema_2}{tpeqp}.*, "
                            "est1.est_id as est_id_1, "
                            "est2.est_id as est_id_2, "
                            "est3.est_id as est_id_3, "
                            "est1.numbar as numbaree1, "
                            "est2.numbar as numbaree2, "
                            "est3.numbar as numbaree3, "
                            "est1.tpmon as tpmon1,"
                            "est1.ee as ee1,"
                            "est2.tpmon as ee2,"
                            "est2.ee as tpmon2,"
                            "est3.tpmon as ee3,"
                            "est3.ee as tpmon3,"
                            "est1.arranjo_id as arranjo1, "
                            "est2.arranjo_id as arranjo2, "
                            "est3.arranjo_id as arranjo3, "
                            "eqp.id_tpfuncaoeqp, "
                            "clre.sgl_classregeqp "
                            f"FROM {schema_2}{tpeqp} "
                            f"INNER JOIN {schema_2}eqp AS eqp ON {schema_2}{tpeqp}.eqp_id = eqp.eqp_id AND {schema_2}{tpeqp}.tpeqp_id = eqp.tpeqp_id "
                            f"INNER JOIN {schema_2}est AS est1 ON est1.est_id=eqp.est_id_1 "
                            f"LEFT JOIN {schema_2}est AS est2 ON est2.est_id=eqp.est_id_2 "
                            f"LEFT JOIN {schema_2}est AS est3 ON est3.est_id=eqp.est_id_3 "
                            f"LEFT JOIN {schema_1}tb_eqpclassreg  ecr ON (eqp.eqp_id=ecr.id_eqp AND eqp.tpeqp_id=ecr.id_tpeqp) "
	                        f"LEFT JOIN {schema_1}tb_classregeqp  clre ON (ecr.id_classregeqp=clre.id_classregeqp) "
                            f"WHERE "
                            "{}"
                        ).format(where)
        else:
            where= f" eqp.eqp_id='{eqp_id}' AND eqp.tpeqp_id='{tpeqp.upper()}' "
            search_query=(
                        f"SELECT * "
                        f"FROM {schema_2}eqp AS eqp "
                        f"WHERE "
                        "{}"
                        ).format(where)
        
    elif sist=='pesqage':
        termos_pesqage=include_terms
        
        juntanomeswhereBDT = f"""UPPER(CONCAT(RTRIM(COALESCE(age.age_id, '')), 
                                        ' - ',
                                        RTRIM(COALESCE(age.nomecurto, '')), 
                                        ' - ',
                                        RTRIM(COALESCE(age.nomelongo, '')),
                                        ' - ',
                                        RTRIM(COALESCE(ai.dsc_cnpj, ''))
                                        )
                                )""" 
        juntanomeswhereINBOUND =  f"""UPPER(TRIM(NVL(age.age_id, '')) || 
                                ' - ' || 
                                TRIM(NVL(age.nomecurto, '')) || 
                                ' - ' || 
                                NVL(age.nomelongo, '') || 
                                ' - ' || 
                                NVL(ai.dsc_cnpj, '')
                                )"""
        juntanomeswhere = juntanomeswhereBDT if base=='INBOUND' else juntanomeswhereINBOUND
        where= juntanomeswhere + f" LIKE '%{termos_pesqage}%' "
        search_query=(f"""
                        SELECT age.age_id, age.pais_id, age.nomelongo, age.nomecurto,  
                        age.dtentrada, age.dtdesativa, tpage.nome as nometpage, age.ido_age, ai.dsc_cnpj as cnpj 
                        FROM {schema_2}age AS age 
                        LEFT JOIN {schema_1}agetpage agetpage ON (agetpage.age_id = age.age_id)   
                        LEFT JOIN {schema_1}tb_agenteinstituicao ai ON (ai.id_agente_bt = age.age_id)   
                        LEFT JOIN {schema_2}tpage tpage ON (tpage.tpage_id = agetpage.tpage_id) 
                        WHERE 
                        {where} 
                        ORDER BY 3
                    """)
    
    
    elif sist=='infoage':
        nome=include_terms
        
        where= f"age.nomecurto ='{nome}'"
        search_query=(
                    "SELECT age.age_id, age.pais_id, age.nomelongo, age.nomecurto,  "
                    "age.dtentrada, age.dtdesativa, tpage.nome as nometpage, age.ido_age, ai.dsc_cnpj as cnpj "
                    f"FROM {schema_2}age AS age "
                    f"LEFT JOIN {schema_1}agetpage agetpage ON (agetpage.age_id = age.age_id) "  
           	        f"LEFT JOIN {schema_1}tb_agenteinstituicao ai ON (ai.id_agente_bt = age.age_id) "  
	                f"LEFT JOIN {schema_2}tpage tpage ON (tpage.tpage_id = agetpage.tpage_id) "
                    "WHERE "
                    "{} "
                    "ORDER BY 3"
                    ).format(where)
    elif sist=='usinas_bdt_sgint':
        search_query=(f"""
                    SELECT 
                        usi.usi_id, 
                        usi.dtentcom,  
                        usi.dtentrada, 
                        MODAL.cod_modalidadeoperusiconj modalidade, 
                        cj.nom_conjuntousina, 
                        u.cod_cegficagente,
                        m.cod_modalidadeoperusiconj modal_sgint, 
                        tc.dsc_conjuntousinaintegracao,
                        u.cos_id, 
                        u.estad_id, 
                        u.dsc_pontoconexaoagente, 
                        u.nom_agenteficagente age_prop, 
                        u.nom_agenteconectadoficagente
                    FROM {schema_2}usi AS usi 
                    LEFT JOIN {schema_2}ins as ins ON usi.ins_id = ins.ins_id 
                    LEFT JOIN {schema_2}tb_conjuntousina cj ON usi.id_conjuntousina = cj.id_conjuntousina
                    LEFT JOIN {schema_2}tb_modalidadeoperusiconj MODAL ON usi.id_modalidadeoperusiconj = MODAL.id_modalidadeoperusiconj
                    RIGHT JOIN {schema_1}tb_usinaintegracao u ON usi.cod_aneel = u.cod_cegficagente
                    LEFT JOIN {schema_2}tb_modalidadeoperusiconj m on (u.id_modalidadeoperusiconj= m.id_modalidadeoperusiconj)  
                    LEFT JOIN {schema_1}tb_conjuntousinaintegracao tc on u.id_conjuntousinaintegracao = tc.id_conjuntousinaintegracao 
                    WHERE usi.dtdesativa IS NULL
                """)        
    elif sist=='infoins':
        id=str(include_terms[0])
        tpeqp=str(include_terms[1])
        ido=str(include_terms[2])
        # print('monta consulta',id, tpeqp, ido)
        searchinstot=(
                    "SELECT DISTINCT est.ins_id "
                    f"FROM {schema_2}eqp AS eqp "
                    f"INNER JOIN {schema_2}est as est ON (eqp.est_id_1=est.est_id OR eqp.est_id_2=est.est_id) "
                    f"WHERE eqp.ido_ons='{ido}'"
                    ) if tpeqp != 'RES' else (f"""
                                            SELECT DISTINCT ins.ins_id 
                                            FROM {schema_1}tb_eqpreserva eqp  
                                            INNER JOIN {schema_2}ins as ins ON eqp.ins_id=ins.ins_id 
                                            WHERE eqp.ido_ons='{ido}' 
                                            """
                                            ) 
        # print(searchinstot)
        cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)  
        ins_df = pd.read_sql_query(searchinstot, cnxn)
        cnxn.close()
        ins_df_list = ins_df['ins_id'].tolist()
        # print('query:',searchinstot)
        # print('ins_df:',ins_df)
        # print('ins_df_list:',ins_df_list)
        where = "ins.ins_id IN ({})".format(", ".join(str("'" + ins + "'") for ins in ins_df_list))
        search_query=(
                    f"""
                        SELECT ins.ins_id
                        , ins.ido_ins
                        , ins.tpins_id
                        , ins.sigla
                        , ins.area_id
                        , ins.cos_id
                        , ins.nomedes
                        , age.nomecurto nomageprin 
                        , ins.nomecurto
                        , ins.nomelongo
                        , ins.dtentrada
                        , ins.dtprevista
                        , ins.dtdesativa
                        , ins.sme_id
                        , ins.id_subsistema
                        , ar.ido_areareg
                        , ins.nom_arqdiagunifilar
                        , ins.val_latitude_sindat
                        , ins.val_longitude_sindat
                        FROM {schema_2}ins AS ins 
                        LEFT JOIN {schema_2}areareg ar ON (ins.areareg_id=ar.areareg_id) 
                        LEFT JOIN {schema_2}age AS age ON ins.age_id_prin=age_id 
                        WHERE 
                        {where} 
                   """
                    )
        # st.write(search_query)
        
    elif sist=='infousi':
        ido=str(include_terms[0])
        where= f" eqp.ido_ons LIKE '%{ido}%'"
        search_query=(
                    "SELECT "
                    "usi.usi_id, "
                    "usi.ido_usi, "
                    "usi.tpusina_id, "
                    "usi.numusi, "
                    "usi.id_tpempreend, "
                    "usi.id_comercialusina, "
                    "usi.flg_carga,  "
                    "usi.pqu_id, "
                    "usi.dtdesativa, "
                    "usi.dtentrada, "
                    "usi.dtentcom,  "
                    "usi.nomelongo, "
                    "usi.nomecurto AS usi_nomecurto, "
                    "MODAL.cod_modalidadeoperusiconj, "
                    "cj.nom_conjuntousina, "
                    "usi.nomedes, "
                    "usi.id_tpjuridico, "
                    "usi.cod_aneel, "
                    "usi.usint, "
                    "usi.usdec  "
                    f"FROM {schema_2}eqp AS eqp INNER JOIN {schema_2}est as est ON eqp.est_id_1=est.est_id "
                    f"INNER JOIN {schema_2}ins as ins ON est.ins_id=ins.ins_id "
                    f"INNER JOIN {schema_2}usi AS usi ON usi.ins_id=ins.ins_id " 
                    f"LEFT JOIN {schema_2}tb_conjuntousina  cj ON (usi.id_conjuntousina = cj.id_conjuntousina) "
                    f"LEFT JOIN {schema_2}tb_modalidadeoperusiconj MODAL ON (usi.id_modalidadeoperusiconj=MODAL.id_modalidadeoperusiconj) "
                    "WHERE "
                    "{} "
                    ).format(where)
    elif sist=='infoageenv':
        base='INBOUND'  # SÓ FUNCIONA EM UMA BASE
        if base=='BDT':
            schema_1=''
        else:
            schema_1='INBOUND.sgiop.'       
        id=str(include_terms[0])
        # base='BDT' # SÓ FUNCIONA EM UMA BASE POR ENQUANTO
        where= f" ageenv.eqp_id='{id}' "
        search_query=(
                    "SELECT ageenv.eqp_id, ageenv.tpeqp_id, age.nomecurto "
                    f"FROM {schema_1}eqp_ageenv as ageenv "
                    f"INNER JOIN {schema_2}age AS age ON ageenv.age_id=age.age_id "
                    "WHERE "
                    "{} "
                    ).format(where)

    elif sist=='pesqsigla':
        # print('Outrofiltros>>>>', OutrosFiltros, '/ include_terms>>>>', include_terms)
        where=f"ins.sigla = '{include_terms[0]}'" if OutrosFiltros=='' else OutrosFiltros
        if 'e.numbar' not in where:
            search_query=("SELECT "
                        "ins.sigla, "
                        "ins.tpins_id, "
                        "ins.ido_ins, " 
                        "ins.nomecurto, "
                        "ins.nomedes, "
                        "ins.dtentrada, " 
                        "ins.dtprevista, "
                        "ins.dtdesativa, "
                        "age.nomecurto nomageprin, "
                        "ins.cos_id, "
                        "reg.dsc_regiao_geografica AS regiao "
                        f"FROM {schema_2}ins AS ins "
                        f"LEFT JOIN {schema_2}age AS age ON ins.age_id_prin=age.age_id " 
                        f"INNER JOIN {schema_1}tb_estadoregiao estreg ON ins.estad_id=estreg.id_estado "
                        f"INNER JOIN {schema_2}tb_regiaogeografica AS reg ON estreg.id_regiao_geografica=reg.id_regiao_geografica "  
                        f"WHERE "
                        "{} "
            ).format(where)
        else:
            search_query=f"""
                        SELECT 
                            i.nomecurto ins_nomecurto
                            ,e.est_id id_estacao
                            ,e.ido_ons ido_estacao
                        FROM
                            {schema_2}est e
                            INNER JOIN {schema_2}ins i ON i.ins_id = e.ins_id
                        WHERE 
                            {where}  
                        """
    elif sist=='checkbdttop':
        eqp_id=[]
        tpeqp_id=[]
        ido=[]
        for key, lista in include_terms.items():
            if key=='eqp_id':
                eqp_id=lista
                # print('lista eqp_id>>>>>>',lista)
            elif key=='tpeqp_id':
                tpeqp_id = lista 
                # print('lista tpeqp_id>>>>>>',lista)

        # Primeiro crie uma lista de identificadores únicos que combinam eqp_id e tpeqp_id
        unique_ids = ["'{}_{}'".format(e.strip(), t) for e, t in zip(eqp_id, tpeqp_id)]
        unique_ids_str = ', '.join(unique_ids)

        WHERE = f"(TRIM(l.eqp_id) || '_' || l.tpeqp_id) IN ({unique_ids_str})" if base == 'BDT' else f"(LTRIM(RTRIM(l.eqp_id)) + '_' + l.tpeqp_id) IN ({unique_ids_str})"
        # print(unique_ids_str)
        # Agora use a lista de identificadores únicos em sua consulta
        search_query=(
            f"""SELECT 
                e.eqp_id,
                e.ido_ons,
                e.fameqp_id,
                e.tprede_id,
                e.tpmalha_id,
                ageprop.nomecurto as age_prop,
                ageoper.nomecurto as age_oper,
                e.nomelongo,
                e.id_tpfuncaoeqp AS ft,
                e.dtentrada,
                l.lig_id as lig,
                l.est_id,
                ins.ins_id,
                ins.nomedes as nome_desc_instalacao,
                l.tpeqp_id, 
                e.cod_numoperacionalons as nopo, 
                est.vn 
            FROM {schema_2}eqp e 
                INNER JOIN {schema_1}lig l ON (e.eqp_id=l.eqp_id AND e.tpeqp_id=l.tpeqp_id) 
                INNER JOIN {schema_2}est as est ON (l.est_id=est.est_id) 
                INNER JOIN {schema_2}ins as ins ON (ins.ins_id=est.ins_id) 
                LEFT JOIN {schema_2}age ageprop ON (e.age_id_prop=ageprop.age_id)
                LEFT JOIN {schema_2}age ageoper ON (e.age_id_oper=ageoper.age_id)
            WHERE   
                {WHERE} 
            """
        )
    elif sist == 'deparasiger': 
        # if base == 'BDT':
        #     schema_1 = ''
        # else:
        #     schema_1 = 'INBOUND.bdt.'
        ido=[]
        tpeqp_id=[]
        for key, lista in include_terms.items():
            if key=='ido_ons':
                ido=lista
                # print('lista eqp_id>>>>>>',lista)
            elif key=='tpeqp_id':
                tpeqp = [item.lower() for item in lista] # converte cada string para minúsculas
                # print('lista tpeqp_id>>>>>>',lista)
        ido_str = "'" + "', '".join([str(id) for id in ido]) + "'"
        search_query=(f"""
                      SELECT 
                            * 
                      FROM 
                        {schema_2}eqp AS eqp  
                        INNER JOIN {schema_2}est AS est1 ON est1.est_id=eqp.est_id_1 
                        LEFT JOIN {schema_2}est AS est2 ON est2.est_id=eqp.est_id_2 
                        LEFT JOIN {schema_2}est AS est3 ON est3.est_id=eqp.est_id_3 
                        INNER JOIN {schema_1}tb_eqpbdtsiger dp on dp.eqp_id = eqp.eqp_id 
                        WHERE eqp.ido_ons IN ({ido_str}) 
                    """)

    elif sist in ('checkbdtparltr', 'checkbdtpartr2','checkbdtpartr3'):
        eqp_id=[]
        tpeqp_id=[]
        ido=[]
        for key, lista in include_terms.items():
            if key=='eqp_id':
                eqp_id=lista
                # print('lista eqp_id>>>>>>',lista)
            elif key=='tpeqp_id':
                tpeqp = [item.lower() for item in lista] # converte cada string para minúsculas
                # print('lista tpeqp_id>>>>>>',lista)
            elif key=='ido':
                ido = lista
        if sist in ('checkbdtparltr'):

            
            col_dif= f"""
                COALESCE( 
                    (CASE 
                        WHEN SUM(ltr.r + ltr.x + ltr.s) = 0 
                            THEN 100 
                        ELSE 
                            ABS(100.0 * SUM((ltr.r + ltr.x + ltr.s) - (stg.val_r1siger + stg.val_x1siger + stg.val_b1siger)) / SUM(ltr.r + ltr.x + ltr.s)) 
                END), 999) AS diferenca,
            
                    """ 
            ################################ BDT LTR ##########################################################################
            col_param_BDT= f"""
            {schema_2}{tpeqp[0]}.r as r_bdit, 
            {schema_2}{tpeqp[0]}.x as x_bdit, 
            {schema_2}{tpeqp[0]}.s as b_bdit, 
                        """
            col_barras_BDT= f"""
            est1.numbar as numbaree1, 
            est2.numbar as numbaree2, 
                            """
            col_group_barras_BDT= f"""
            est1.numbar, 
            est2.numbar,  
                            """
            col_group_param_BDT= f"""
            {schema_2}{tpeqp[0]}.r, 
            {schema_2}{tpeqp[0]}.x, 
            {schema_2}{tpeqp[0]}.s, 
                            """
            ################################ SIGER LTR ##########################################################################
            col_param_SIGER= f"""
            stg.val_r1siger as r_siger, 
            stg.val_x1siger as x_siger, 
            stg.val_b1siger as b_siger,
                            """
            col_barras_SIGER= f"""
            stg.num_eqbarrade as de_siger, 
            stg.num_eqpbarrapara as para_siger,
            """
            col_group_param_SIGER= f"""
            stg.val_r1siger, 
            stg.val_x1siger,
            stg.val_b1siger,
                                """
            col_group_barras_SIGER= f"""
            stg.num_eqbarrade, 
            stg.num_eqpbarrapara,
                                    """

        elif sist in ('checkbdtpartr2'):
            col_dif= f"""
                COALESCE( 
                    (CASE 
                    WHEN SUM(tr2.rps + tr2.xps) = 0 THEN 100 
                    ELSE ABS(100.0 * SUM((tr2.rps + tr2.xps) - (stg.val_r1siger + stg.val_x1siger)) / SUM(tr2.rps + tr2.xps)) 
                    END), 999) AS diferenca,
                    """ 
            ################################ BDT TR2 ##########################################################################
            col_param_BDT= f"""
            {schema_2}{tpeqp[0]}.rps as rps_bdit, 
            {schema_2}{tpeqp[0]}.xps as xps_bdit, 
                        """
            col_barras_BDT= f"""
            est1.numbar as numbaree1, 
            est2.numbar as numbaree2,  
                            """
            col_group_barras_BDT= f"""
            est1.numbar, 
            est2.numbar,  
                            """
            col_group_param_BDT= f"""
            {schema_2}{tpeqp[0]}.rps, 
            {schema_2}{tpeqp[0]}.xps, 
                            """
            ################################ SIGER TR2 ##########################################################################
            col_param_SIGER= f"""
            stg.val_r1siger as r_siger, 
            stg.val_x1siger as x_siger, 
                            """
            col_barras_SIGER= f"""
            stg.num_eqbarrade as de_siger, 
            stg.num_eqpbarrapara as para_siger,
                                """
            col_group_param_SIGER= f"""
            stg.val_r1siger, 
            stg.val_x1siger,
                                """
            col_group_barras_SIGER= f"""
            stg.num_eqbarrade, 
            stg.num_eqpbarrapara,
                                    """
        elif sist in ('checkbdtpartr3'):
            col_dif= f"""
                COALESCE(    
                    (CASE 
                        WHEN SUM(tr3.rps + tr3.xps + tr3.rpt + tr3.xpt + tr3.rst + tr3.xst) = 0 THEN 100 
                        ELSE ABS(100.0 * SUM((tr3.rps + tr3.xps + tr3.rpt + tr3.xpt + tr3.rst + tr3.xst) - (rps_siger + rpt_siger + rst_siger + xps_siger + xpt_siger + xst_siger)) / SUM(tr3.rps + tr3.xps + tr3.rpt + tr3.xpt + tr3.rst + tr3.xst)) 
                    END), 999) AS diferenca,
                        """ 
            ################################ BDT TR3 ##########################################################################
            col_param_BDT= f"""
            {schema_2}{tpeqp[0]}.rps as rps_bdit, 
            {schema_2}{tpeqp[0]}.xps as xps_bdit, 
            {schema_2}{tpeqp[0]}.rpt as rpt_bdit,
            {schema_2}{tpeqp[0]}.xpt as xpt_bdit, 
            {schema_2}{tpeqp[0]}.rst as rst_bdit, 
            {schema_2}{tpeqp[0]}.xst as xst_bdit,
                        """
            col_barras_BDT= f"""
                est1.numbar as numbaree1, 
                est2.numbar as numbaree2,
                est3.numbar as numbaree3,  
                            """
            col_group_barras_BDT= f"""
                    est1.numbar, 
                    est2.numbar, 
                    est3.numbar, 
                            """
            col_group_param_BDT= f"""
            {schema_2}{tpeqp[0]}.rps, 
            {schema_2}{tpeqp[0]}.xps,
            {schema_2}{tpeqp[0]}.rpt,
            {schema_2}{tpeqp[0]}.xpt, 
            {schema_2}{tpeqp[0]}.rst, 
            {schema_2}{tpeqp[0]}.xst,
                            """
            ################################ SIGER TR3 ##########################################################################
            col_param_SIGER= f"""
            
            CASE 
                WHEN stg.val_basetensaobarrade = est1.vn THEN 'P'
                WHEN stg.val_basetensaobarrade = est2.vn THEN 'S'
                WHEN stg.val_basetensaobarrade = est3.vn THEN 'T'
                WHEN stg.val_basetensaobarrade = 991 THEN 'c'
            END +  
            CASE 
                WHEN stg.val_basetensaobarrapara = est1.vn THEN 'P'
                WHEN stg.val_basetensaobarrapara = est2.vn THEN 'S'
                WHEN stg.val_basetensaobarrapara = est3.vn THEN 'T'
                WHEN stg.val_basetensaobarrapara = 991 THEN 'c'
            END AS no_concat,

        
                            """
            col_barras_SIGER= f"""
            stg.num_eqbarrade as de_siger, 
            stg.num_eqpbarrapara as para_siger,
                                """
            col_group_param_SIGER= f"""
            eqp.ido_ons,
            stg.val_r1siger, 
            stg.val_x1siger,
            rps_siger,
            rpt_siger,
            rst_siger,
            xps_siger,
            xpt_siger,
            xst_siger,
                                """
            col_group_barras_SIGER= f"""
            stg.num_eqbarrade, 
            stg.num_eqpbarrapara,
                                    """
            
        ido_str = "'" + "', '".join([str(id) for id in ido]) + "'"

        search_query=(f"""
                    SELECT 
                    {col_dif}
                    eqp.ido_ons, 
                    eqp.nomelongo, 
                    {col_param_BDT}
                    {col_param_SIGER} 
                    dp.id_statusassociacaosiger, 
                    {col_barras_BDT}
                    {col_barras_SIGER} 
                    stg.dat_eqpsaida as saida_siger 
                FROM {schema_2}eqp AS eqp 
                    INNER JOIN {schema_2}{tpeqp[0]} on {schema_2}{tpeqp[0]}.eqp_id = eqp.eqp_id 
                    INNER JOIN {schema_2}est AS est1 ON est1.est_id=eqp.est_id_1 
                    LEFT JOIN {schema_2}est AS est2 ON est2.est_id=eqp.est_id_2 
                    LEFT JOIN {schema_2}est AS est3 ON est3.est_id=eqp.est_id_3 
                    LEFT JOIN {schema_1}tb_eqpbdtsiger dp on dp.eqp_id = eqp.eqp_id 
                    LEFT JOIN {schema_1}tb_stg_eqpsiger stg on stg.id_eqpguid = dp.id_eqpguid 
                WHERE eqp.ido_ons IN ({ido_str}) AND eqp.dtdesativa is null AND stg.dat_eqpentrada IS NOT NULL 
                
                group by 
                    dp.id_eqpbdtsiger, 
                    dp.id_statusassociacaosiger, 
                    eqp.cos_id, 
                    eqp.tprede_id,
                    eqp.ido_ons,  
                    eqp.nomelongo, 
                    {col_group_barras_BDT}
                    {col_group_barras_SIGER}
                    {col_group_param_BDT}
                    {col_group_param_SIGER} 
                    eqp.dtentrada,
                    stg.dat_eqpentrada, 
                    stg.dat_eqpsaida 
                order by 
                    diferenca desc, ido_ons

                 """) if sist != 'checkbdtpartr3' else (
                    f"""
                    SELECT
                        COALESCE(
                        (CASE 
                            WHEN SUM(rps_siger + xps_siger + rpt_siger + xpt_siger + rst_siger + xst_siger) = 0 THEN 100 
                            ELSE ABS(100.0 * SUM((rps_siger + xps_siger + rpt_siger + xpt_siger + rst_siger + xst_siger) - (rps_bdit + rpt_bdit + rst_bdit + xps_bdit + xpt_bdit + xst_bdit)) / SUM(rps_siger + xps_siger + rpt_siger + xpt_siger + rst_siger + xst_siger)) 
                        END),999) AS diferenca,
                        ido_ons,
                        nomelongo,
                        rps_bdit, 
                        rpt_bdit,
                        rst_bdit, 
                        rps_siger,
                        rpt_siger,
                        rst_siger,
                        xps_bdit, 
                        xpt_bdit, 
                        xst_bdit,
                        xps_siger,
                        xpt_siger,
                        xst_siger,
                        id_statusassociacaosiger,
                        numbaree1,
                        numbaree2,
                        numbaree3,
                        saida_siger 
                    FROM (
                        SELECT
                            ido_ons,
                            nomelongo, 
                            id_statusassociacaosiger,
                            numbaree1, 
                            numbaree2,
                            numbaree3,
                            rps_bdit, 
                            xps_bdit, 
                            rpt_bdit,
                            xpt_bdit, 
                            rst_bdit, 
                            xst_bdit,
                            SUM(CASE WHEN no_concat IN ('Pc', 'Sc', 'cP', 'cS') THEN val_r1siger ELSE 0 END) AS rps_siger,
                            SUM(CASE WHEN no_concat IN ('Pc', 'Tc', 'cP', 'cT') THEN val_r1siger ELSE 0 END) AS rpt_siger,
                            SUM(CASE WHEN no_concat IN ('Sc', 'Tc', 'cS', 'cT') THEN val_r1siger ELSE 0 END) AS rst_siger,
                            SUM(CASE WHEN no_concat IN ('Pc', 'Sc', 'cP', 'cS') THEN val_x1siger ELSE 0 END) AS xps_siger,
                            SUM(CASE WHEN no_concat IN ('Pc', 'Tc', 'cP', 'cT') THEN val_x1siger ELSE 0 END) AS xpt_siger,
                            SUM(CASE WHEN no_concat IN ('Sc', 'Tc', 'cS', 'cT') THEN val_x1siger ELSE 0 END) AS xst_siger,
                            saida_siger 
                                FROM (
                                    SELECT 
                                        eqp.ido_ons, 
                                        eqp.nomelongo, 
                                        dp.id_statusassociacaosiger, 
                                        {col_barras_SIGER} 
                                        {col_param_SIGER} 
                                        {col_barras_BDT}
                                        {col_param_BDT}
                                        stg.val_r1siger,
                                        stg.val_x1siger,
                                        stg.dat_eqpsaida as saida_siger
                                        FROM {schema_2}eqp AS eqp 
                                        INNER JOIN {schema_2}{tpeqp[0]} on {schema_2}{tpeqp[0]}.eqp_id = eqp.eqp_id 
                                        INNER JOIN {schema_2}est AS est1 ON est1.est_id=eqp.est_id_1 
                                        LEFT JOIN {schema_2}est AS est2 ON est2.est_id=eqp.est_id_2 
                                        LEFT JOIN {schema_2}est AS est3 ON est3.est_id=eqp.est_id_3 
                                        LEFT JOIN {schema_1}tb_eqpbdtsiger dp on dp.eqp_id = eqp.eqp_id 
                                        LEFT JOIN {schema_1}tb_stg_eqpsiger stg on stg.id_eqpguid = dp.id_eqpguid 
                                    WHERE eqp.ido_ons IN ({ido_str}) AND eqp.dtdesativa is null AND stg.dat_eqpentrada IS NOT NULL
                                    ) AS subquery1
                                GROUP by 
                                    ido_ons,
                                    nomelongo, 
                                    id_statusassociacaosiger,
                                    numbaree1, 
                                    numbaree2,
                                    numbaree3,
                                    rps_bdit, 
                                    xps_bdit, 
                                    rpt_bdit,
                                    xpt_bdit, 
                                    rst_bdit, 
                                    xst_bdit,
                                    saida_siger) AS subquery2  
                            GROUP by 
                                ido_ons,
                                nomelongo,
                                id_statusassociacaosiger,
                                numbaree1,
                                numbaree2,
                                numbaree3,
                                rps_bdit, 
                                xps_bdit, 
                                rpt_bdit,
                                xpt_bdit, 
                                rst_bdit, 
                                xst_bdit,
                                rps_siger,
                                rpt_siger,
                                rst_siger,
                                xps_siger,
                                xpt_siger,
                                xst_siger,
                                saida_siger 
                            ORDER BY diferenca DESC                             
                            """)
    
    
    elif sist=='checkbdt':
        # print('Outrofiltros>>>>', OutrosFiltros, '/ include_terms>>>>', include_terms)
        # schema_1=''
         ################################ BDT TR3 ##########################################################################
        col_param_BDT= f"""
        tr3.rps as rps_bdit, 
        tr3.xps as xps_bdit, 
        tr3.rpt as rpt_bdit,
        tr3.xpt as xpt_bdit, 
        tr3.rst as rst_bdit, 
        tr3.xst as xst_bdit,
                    """
        col_barras_BDT= f"""
            est1.numbar as numbaree1, 
            est2.numbar as numbaree2,
            est3.numbar as numbaree3,  
                        """
        col_group_barras_BDT= f"""
                est1.numbar, 
                est2.numbar, 
                est3.numbar, 
                        """
        col_group_param_BDT= f"""
        tr3.rps, 
        tr3.xps,
        tr3.rpt,
        tr3.xpt, 
        tr3.rst, 
        tr3.xst,
                        """
        ################################ SIGER TR3 ##########################################################################
        col_param_SIGER= f"""
        CASE 
            WHEN stg.val_basetensaobarrade = est1.vn THEN 'P'
            WHEN stg.val_basetensaobarrade = est2.vn THEN 'S'
            WHEN stg.val_basetensaobarrade = est3.vn THEN 'T'
            WHEN stg.val_basetensaobarrade = 991 THEN 'c'
        END + 
        CASE 
            WHEN stg.val_basetensaobarrapara = est1.vn THEN 'P'
            WHEN stg.val_basetensaobarrapara = est2.vn THEN 'S'
            WHEN stg.val_basetensaobarrapara = est3.vn THEN 'T'
            WHEN stg.val_basetensaobarrapara = 991 THEN 'c'
        END AS no_concat,
                        """
        col_barras_SIGER= f"""
        stg.num_eqbarrade as de_siger, 
        stg.num_eqpbarrapara as para_siger,
                            """
        col_group_param_SIGER= f"""
        eqp.ido_ons,
        stg.val_r1siger, 
        stg.val_x1siger,
        rps_siger,
        rpt_siger,
        rst_siger,
        xps_siger,
        xpt_siger,
        xst_siger,
                            """
        col_group_barras_SIGER= f"""
        stg.num_eqbarrade, 
        stg.num_eqpbarrapara,
                                """

        escolhas = [
                        'Informado', #1
                        'Atraso Aprovação', #2
                        'Em Análise', #3
                        'Aprovado', #4
                        'Pendente Revisão', #5
                        'Indeferido', #6
                        'Pendente Aprovação', #7
                        'Em Execução', #8
                        'Concluído', #9
                        'Cancelado', #10
                        'Interrompida', #11
                        'Indisponível' #12
                        ]  
        estado_excluidos = {'Cancelado':10, 'Indeferido':6, 'Indisponível':12, 'Interrompida':11, 'Concluído':9} # 
        estado_filtro = ', '.join([str(valor) for valor in estado_excluidos.values()])
        filtrosgifut = '' #f" AND tp.data_hora_inicio >= CAST(CURRENT AS DATE) AND i.caracterizacao IN (3) "
        
        sql_siger_ltr = f"""
                        SELECT
                            eqp.ido_ons, 
                            dp.id_statusassociacaosiger as status,
                            COALESCE( 
                                (CASE 
                                    WHEN SUM(ltr.r + ltr.x + ltr.s) = 0 
                                        THEN 100 
                                    ELSE 
                                        ABS(100.0 * SUM((ltr.r + ltr.x + ltr.s) - (stg.val_r1siger + stg.val_x1siger + stg.val_b1siger)) / SUM(ltr.r + ltr.x + ltr.s)) 
                            END), 999) AS diferenca,
                            'LTR' as tpeqp_id
                        FROM 
                            {schema_2}eqp AS eqp 
                                INNER JOIN {schema_2}ltr as ltr on ltr.eqp_id = eqp.eqp_id 
                                LEFT JOIN {schema_1}tb_eqpbdtsiger dp on dp.eqp_id = eqp.eqp_id 
                                LEFT JOIN {schema_1}tb_stg_eqpsiger stg on stg.id_eqpguid = dp.id_eqpguid 
                        WHERE stg.dat_eqpentrada IS NOT NULL  
                        GROUP BY eqp.ido_ons, dp.id_statusassociacaosiger
                    """
                    # AND ((eqp.dtentrada IS NOT NULL AND stg.id_statusassociacaosiger = 1) OR eqp.dtentrada IS NULL) # AND stg.dat_eqpsaida IS NULL
        sql_siger_tr2 = f"""
                        SELECT
                            eqp.ido_ons,
                            dp.id_statusassociacaosiger as status, 
                            COALESCE( 
                                (CASE 
                                    WHEN SUM(tr2.rps + tr2.xps) = 0 
                                            THEN 100 
                                        ELSE 
                                            ABS(100.0 * SUM((tr2.rps + tr2.xps) - (stg.val_r1siger + stg.val_x1siger)) / SUM(tr2.rps + tr2.xps)) 
                                END),999) AS diferenca,
                            'TR2' as tpeqp_id
                        FROM 
                            {schema_2}eqp AS eqp 
                                INNER JOIN {schema_2}tr2 AS tr2 on tr2.eqp_id = eqp.eqp_id 
                                LEFT JOIN {schema_1}tb_eqpbdtsiger dp on dp.eqp_id = eqp.eqp_id 
                                LEFT JOIN {schema_1}tb_stg_eqpsiger stg on stg.id_eqpguid = dp.id_eqpguid 
                        WHERE stg.dat_eqpentrada IS NOT NULL  
                        GROUP BY eqp.ido_ons, dp.id_statusassociacaosiger 
                    """
                    # AND ((eqp.dtentrada IS NOT NULL AND stg.id_statusassociacaosiger = 1) OR eqp.dtentrada IS NULL) # AND stg.dat_eqpsaida IS NULL

        sql_siger_tr3 = f"""
                        SELECT
                            ido_ons,
                            status,  
                            COALESCE(
                                (CASE 
                                    WHEN SUM(rps_siger + xps_siger + rpt_siger + xpt_siger + rst_siger + xst_siger) = 0 THEN 100 
                                        ELSE ABS(100.0 * SUM((rps_siger + xps_siger + rpt_siger + xpt_siger + rst_siger + xst_siger) - (rps_bdit + rpt_bdit + rst_bdit + xps_bdit + xpt_bdit + xst_bdit)) / SUM(rps_siger + xps_siger + rpt_siger + xpt_siger + rst_siger + xst_siger)) 
                                END), 999) AS diferenca,
                            'TR3' as tpeqp_id
                        FROM (
                                SELECT
                                    ido_ons,
                                    status,
                                    rps_bdit, 
                                    xps_bdit, 
                                    rpt_bdit,
                                    xpt_bdit, 
                                    rst_bdit, 
                                    xst_bdit,
                                    SUM(CASE WHEN no_concat IN ('Pc', 'Sc', 'cP', 'cS') THEN val_r1siger ELSE 0 END) AS rps_siger,
                                    SUM(CASE WHEN no_concat IN ('Pc', 'Tc', 'cP', 'cT') THEN val_r1siger ELSE 0 END) AS rpt_siger,
                                    SUM(CASE WHEN no_concat IN ('Sc', 'Tc', 'cS', 'cT') THEN val_r1siger ELSE 0 END) AS rst_siger,
                                    SUM(CASE WHEN no_concat IN ('Pc', 'Sc', 'cP', 'cS') THEN val_x1siger ELSE 0 END) AS xps_siger,
                                    SUM(CASE WHEN no_concat IN ('Pc', 'Tc', 'cP', 'cT') THEN val_x1siger ELSE 0 END) AS xpt_siger,
                                    SUM(CASE WHEN no_concat IN ('Sc', 'Tc', 'cS', 'cT') THEN val_x1siger ELSE 0 END) AS xst_siger,
                                    saida_siger 
                                        FROM (
                                            SELECT 
                                                eqp.ido_ons, 
                                                dp.id_statusassociacaosiger AS status, 
                                                {col_param_SIGER}
                                                {col_param_BDT}
                                                stg.val_r1siger,
                                                stg.val_x1siger,
                                                stg.dat_eqpsaida as saida_siger
                                                FROM {schema_2}eqp AS eqp 
                                                INNER JOIN {schema_2}tr3 AS tr3 on tr3.eqp_id = eqp.eqp_id 
                                                INNER JOIN {schema_2}est AS est1 ON est1.est_id=eqp.est_id_1 
                                                LEFT JOIN {schema_2}est AS est2 ON est2.est_id=eqp.est_id_2 
                                                LEFT JOIN {schema_2}est AS est3 ON est3.est_id=eqp.est_id_3 
                                                LEFT JOIN {schema_1}tb_eqpbdtsiger dp on dp.eqp_id = eqp.eqp_id 
                                                LEFT JOIN {schema_1}tb_stg_eqpsiger stg on stg.id_eqpguid = dp.id_eqpguid 
                                            WHERE stg.dat_eqpentrada IS NOT NULL 
                                            GROUP BY eqp.ido_ons, dp.id_statusassociacaosiger, 
                                                    CASE 
                                                        WHEN stg.val_basetensaobarrade = est1.vn THEN 'P'
                                                        WHEN stg.val_basetensaobarrade = est2.vn THEN 'S'
                                                        WHEN stg.val_basetensaobarrade = est3.vn THEN 'T'
                                                        WHEN stg.val_basetensaobarrade = 991 THEN 'c'
                                                        END + 
                                                        CASE 
                                                        WHEN stg.val_basetensaobarrapara = est1.vn THEN 'P'
                                                        WHEN stg.val_basetensaobarrapara = est2.vn THEN 'S'
                                                        WHEN stg.val_basetensaobarrapara = est3.vn THEN 'T'
                                                        WHEN stg.val_basetensaobarrapara = 991 THEN 'c'
                                                        END,
                                                    tr3.rps, 
                                                    tr3.xps, 
                                                    tr3.rpt,
                                                    tr3.xpt, 
                                                    tr3.rst, 
                                                    tr3.xst,
                                                    stg.val_r1siger, 
                                                    stg.val_x1siger,
                                                    stg.dat_eqpsaida
                                            ) AS subquery1
                                        GROUP by 
                                            ido_ons,
                                            status,
                                            rps_bdit, 
                                            xps_bdit, 
                                            rpt_bdit,
                                            xpt_bdit, 
                                            rst_bdit, 
                                            xst_bdit,
                                            saida_siger) AS subquery2  
                                    GROUP by 
                                        ido_ons,
                                        status
                                         
                                    --ORDER BY diferenca DESC    
                            """
        sql_siger = f"({sql_siger_ltr}) UNION ({sql_siger_tr2}) UNION ({sql_siger_tr3}) " #

        # Usando sql_siger na consulta principal 
        search_query = f"""
                        SELECT DISTINCT 
                            CASE WHEN e.tpeqp_id NOT IN ('LTR','TR2','TR3') THEN 0 ELSE sql_siger.diferenca END AS diferenca, 
                            CASE WHEN e.tpeqp_id NOT IN ('LTR','TR2','TR3') THEN 0 ELSE sql_siger.status END AS status,
                            CASE WHEN sgi_sub.eqp_id IS NOT NULL THEN 1 ELSE 0 END AS sgi,
                            e.cos_id, 
                            e.tpeqp_id, 
                            ins.nomedes AS nome_desc_instalacao, 
                            e.nomelongo, 
                            e.ido_ons, 
                            e.tprede_id, 
                            e.tpmalha_id, 
                            ap.nomecurto AS age_id_prop, 
                            ao.nomecurto AS age_id_oper, 
                            e.dtprevista, 
                            e.dtentrada, 
                            e.eqp_id, 
                            e.est_id_1 
                        FROM {schema_2}eqp e 
                            INNER JOIN {schema_2}est as est ON (est.est_id = e.est_id_1) 
                            INNER JOIN {schema_2}ins as ins ON (est.ins_id = ins.ins_id) 
                            INNER JOIN {schema_2}age ap ON e.age_id_prop=ap.age_id  
                            LEFT JOIN {schema_2}age ao ON e.age_id_oper=ao.age_id  
                            LEFT JOIN {schema_1}agetpage atp ON (atp.age_id = ap.age_id)  
                            LEFT JOIN {schema_2}tpage tpa ON (tpa.tpage_id = atp.tpage_id) 
                            LEFT JOIN ({sql_siger}) AS sql_siger ON e.ido_ons = sql_siger.ido_ons AND e.tpeqp_id = sql_siger.tpeqp_id 
                            LEFT JOIN (
                                SELECT iti.eqpsgi_id AS eqp_id
                                FROM {schema_1}item_intervencao iti 
                                INNER JOIN {schema_1}intervencao i ON iti.intervencao = i.object_id 
                                LEFT JOIN {schema_1}periodo tp ON i.object_id = tp.intervencao  
                                WHERE i.estado NOT IN ({estado_filtro}) ) AS sgi_sub ON e.eqp_id = sgi_sub.eqp_id 
                        WHERE tpa.nome='Transmissão' AND e.tprede_id IN ('BAS','COM') AND e.tpeqp_id NOT IN ('CAR', 'SBA','CNC') AND e.util_id LIKE '%T%' 
                        --AND e.dtentrada IS NULL 
                        ORDER BY 3 DESC, 1 DESC 
                    """
        # st.write("search_query>>>",search_query)
    elif sist=='sistredesupram':
        cos=include_terms['cos']
        tpredes= ', '.join(f"'{tprede}'" for tprede in include_terms['tpredes'])
        tpeqps= ', '.join(f"'{schema_2}{tpeqp}'" for tpeqp in include_terms['tpeqps'])  #', '.join(f"'{c}'" for c in cos) 
        tpages=', '.join(f"'{tpage}'" for tpage in include_terms['tpages'])
        if cos is not None and cos != '':
            where_cos = f"AND eqp.cos_id = '{cos}' "
        else:
            where_cos = ""
        search_query = f"""
                        SELECT DISTINCT 
                        ins1.nomecurto AS ins1_nomecurto
                        ,ins1.val_latitude_sindat AS ins1_lat
                        ,ins1.val_longitude_sindat AS ins1_lon
                        ,est1.ido_ons AS ido_ons_est1
                        ,est1.vn AS vn1
                        ,eqp.eqp_id
                        ,eqp.dtentrada
                        ,eqp.ido_ons AS ido_ons_eqp
                        ,eqp.nomelongo AS eqp_nomelongo
                        ,eqp.tpeqp_id
                        ,eqp.tprede_id
                        ,ar.ido_areareg, 
                        eqp.tpmalha_id
                        ,ram.eqp_id_conec
                        ,age.nomecurto AS age_nomecurto
                        ,age_op.nomecurto AS age_op_nomecurto
                    FROM {schema_2}eqp AS eqp 
                    LEFT JOIN {schema_2}areareg ar ON (eqp.areareg_id=ar.areareg_id) 
                    INNER JOIN {schema_2}est AS est1 ON (est1.est_id=eqp.est_id_1)
                    INNER JOIN {schema_2}ins AS ins1 ON (ins1.ins_id = est1.ins_id)
                    LEFT JOIN {schema_2}ram AS ram ON (eqp.eqp_id=ram.eqp_id)
                    LEFT JOIN {schema_2}age AS age ON eqp.age_id_prop=age.age_id
                    LEFT JOIN {schema_2}age AS age_op ON eqp.age_id_oper=age_op.age_id
                    LEFT JOIN {schema_1}agetpage atp ON (atp.age_id = age.age_id)
                    LEFT JOIN {schema_2}tpage tpa ON (tpa.tpage_id = atp.tpage_id)
                    LEFT JOIN (
                        SELECT 
                            atp.age_id,
                            COUNT(tpa.tpage_id) AS tpage_count
                        FROM {schema_1}agetpage atp  
                        INNER JOIN {schema_2}tpage tpa ON tpa.tpage_id = atp.tpage_id
                        GROUP BY atp.age_id
                    ) AS tpa_counts ON tpa_counts.age_id = age.age_id
                    WHERE 
                        eqp.dtdesativa IS Null 
                        --AND eqp.dtentrada IS NOT Null 
                        AND eqp.util_id like '%T%' 
                        --{where_cos} 
                        AND eqp.tpeqp_id IN ('RAM') 
                        AND eqp.tprede_id IN ({tpredes})
                       -- AND ins1.tpins_id IN ('SUB')
                        --AND (ins2.tpins_id IN ('SUB') OR ins2.tpins_id IS NULL)
                        AND (
                            tpa_counts.tpage_count IS NULL OR 
                            --tpa_counts.tpage_count > 1 AND   
                            tpa.nome IN ({tpages}) --,'Geração'
                        )


                        """                  
    elif sist=='sistredesup':
        cos=include_terms['cos']
        tpredes= ', '.join(f"'{tprede}'" for tprede in include_terms['tpredes'])
        tpeqps= ', '.join(f"'{tpeqp}'" for tpeqp in include_terms['tpeqps'])
        tpages=', '.join(f"'{tpage}'" for tpage in include_terms['tpages'])

        if cos is not None and cos != '':
            where_cos = f"AND eqp.cos_id = '{cos}' "
        else:
            where_cos = ""
        search_query = f"""
                        SELECT DISTINCT 
                        ins1.nomecurto AS ins1_nomecurto
                        ,ins1.val_latitude_sindat AS ins1_lat
                        ,ins1.val_longitude_sindat AS ins1_lon
                        ,ins2.nomecurto AS ins2_nomecurto
                        ,ins2.val_latitude_sindat AS ins2_lat
                        ,ins2.val_longitude_sindat AS ins2_lon
                        ,ins1.tpins_id AS ins1_tpins_id
                        ,ins2.tpins_id AS ins2_tpins_id
                        ,est1.ido_ons AS ido_ons_est1
                        ,est1.numbar as numbaree1
                        ,est2.ido_ons AS ido_ons_est2
                        ,est2.numbar as numbaree2
                        ,est3.ido_ons AS ido_ons_est3
                        ,est3.numbar as numbaree3
                        ,est1.vn AS vn1
                        ,est2.vn AS vn2
                        ,est3.vn AS vn3
                        ,eqp.eqp_id
                        ,eqp.ido_ons AS ido_ons_eqp
                        ,eqp.dtentrada
                        ,eqp.nomelongo AS eqp_nomelongo
                        ,eqp.tpeqp_id
                        ,eqp.tprede_id
                        ,ar.ido_areareg 
                        ,eqp.tpmalha_id
                        ,ltr_ext.ext AS ext
                        ,age.nomecurto AS age_nomecurto
                        ,age_op.nomecurto AS age_op_nomecurto
                    FROM {schema_2}eqp AS eqp 
                    LEFT JOIN {schema_2}areareg ar ON (eqp.areareg_id=ar.areareg_id) 
                    INNER JOIN {schema_2}est AS est1 ON (est1.est_id=eqp.est_id_1)
                    INNER JOIN {schema_2}ins AS ins1 ON (ins1.ins_id = est1.ins_id)
                    LEFT JOIN {schema_2}est AS est2 ON (est2.est_id=eqp.est_id_2)
                    LEFT JOIN {schema_2}ins AS ins2 ON (ins2.ins_id = est2.ins_id)
                    LEFT JOIN {schema_2}est AS est3 ON (est3.est_id=eqp.est_id_3)
                    LEFT JOIN {schema_2}ins AS ins3 ON (ins3.ins_id = est3.ins_id)
                    LEFT JOIN {schema_2}age AS age ON eqp.age_id_prop=age.age_id
                    LEFT JOIN {schema_2}age AS age_op ON eqp.age_id_oper=age_op.age_id
                    LEFT JOIN {schema_1}agetpage atp ON (atp.age_id = age.age_id)
                    LEFT JOIN {schema_2}tpage tpa ON (tpa.tpage_id = atp.tpage_id)
                    LEFT JOIN (
                        SELECT 
                            atp.age_id,
                            COUNT(tpa.tpage_id) AS tpage_count
                        FROM {schema_1}agetpage atp  
                        INNER JOIN {schema_2}tpage tpa ON tpa.tpage_id = atp.tpage_id
                        GROUP BY atp.age_id
                    ) AS tpa_counts ON tpa_counts.age_id = age.age_id
                    LEFT JOIN (
                        SELECT 
                            ltr.eqp_id,
                            ltr.ext
                        FROM ltr  
                    ) AS ltr_ext ON ltr_ext.eqp_id = eqp.eqp_id
                    WHERE 
                        eqp.dtdesativa IS Null 
                        --AND eqp.dtentrada IS NOT Null 
                        AND eqp.util_id like '%T%' 
                        --{where_cos}  
                        AND eqp.tpeqp_id IN ({tpeqps}) 
                        AND eqp.tprede_id IN ({tpredes})
                        AND (
                            tpa_counts.tpage_count IS NULL OR 
                            tpa.nome IN ({tpages})
                        )
                    ORDER BY ins1.nomecurto, est1.vn ASC

                        """                 
    
    elif sist=='sistcheckee':
        
        search_query = f"""
                        SELECT DISTINCT ins.cos_id, 
                        ins.nomecurto, 
                        ins.ido_ins, 
                        est.est_id, 
                        est.vn, 
                        est.dtentrada Dt_Entrada_Estação, 
                        est.tpmon, 
                        est.ee, 
                        est.ido_ons, 
                        est.util_id Utilizacao, 
                        ins.estad_id UF, 
                        MIN(CASE 
                                WHEN eqp.tprede_id = 'BAS' THEN 1
                                WHEN eqp.tprede_id = 'COM' THEN 2
                                WHEN eqp.tprede_id = 'UDC' THEN 3
                                WHEN eqp.tprede_id = 'SUP' THEN 4
                                WHEN eqp.tprede_id = 'ISO' THEN 5
                                WHEN eqp.tprede_id = 'SIM' THEN 6
                                WHEN eqp.tprede_id = 'FIC' THEN 7
                            END) AS Indice		
                        {schema_2}est  AS est  
                        INNER JOIN {schema_2}ins as ins ON (ins.ins_id = est.ins_id) 
                        INNER JOIN {schema_2}eqp AS eqp ON (est.est_id=eqp.est_id_1 
                                OR est.est_id=eqp.est_id_2 
                                OR est.est_id=eqp.est_id_3)
                        WHERE 
                        (est.dtdesativa IS Null) 
                        AND est.dtentrada IS NOT Null 
                        AND (est.util_id like '%T%')
                        GROUP BY ins.cos_id, ins.nomecurto, ins.ido_ins, est.est_id, est.vn, est.dtentrada, 
                        est.tpmon, est.ee, est.ido_ons, est.util_id, ins.estad_id 
                        ORDER BY est_id, Indice

                        """

    elif sist=='pesqger':
        # ajuste para juntar CONJUNTO, NOME INSTALACAO e o CEG
        # juntanomes = f"UPPER(CONCAT(RTRIM(COALESCE(cj.nom_conjuntousina, '')),' - ', RTRIM(COALESCE(ins.nomedes, ''),' - ', RTRIM(COALESCE(ins.nomelongo, '')), ' - ',COALESCE(usi.cod_aneel, ''), ' - ', RTRIM(eqp.ido_ons))) AS string_pesquisa" if base=='INBOUND' else f"UPPER(TRIM(NVL(cj.nom_conjuntousina, '')) || ' - ' || TRIM(NVL(ins.nomedes, '')) || ' - ' || TRIM(NVL(ins.nomelongo, '')) || ' - ' || NVL(usi.cod_aneel, '') || ' - ' || TRIM(eqp.ido_ons)) AS string_pesquisa"
        
        juntanomeswhere = f"""
                    UPPER(CONCAT(RTRIM(COALESCE(cj.nom_conjuntousina, '')),
                ' - ', RTRIM(COALESCE(ins.nomedes, '')),
                ' - ', RTRIM(COALESCE(ins.nomelongo, '')),
                ' - ', COALESCE(usi.cod_aneel, ''),
                ' - ', RTRIM(COALESCE(eqp.ido_ons, ''))))""" if base=='INBOUND' else f"""
                    UPPER(TRIM(NVL(cj.nom_conjuntousina, '')) || 
                ' - ' || TRIM(NVL(ins.nomedes, '')) || 
                ' - ' || TRIM(NVL(ins.nomelongo, '')) || 
                ' - ' || NVL(usi.cod_aneel, '') || 
                ' - ' || TRIM(eqp.ido_ons))"""
      
        if include_terms != '':
            include_query = f" AND {juntanomeswhere} LIKE '%{include_terms.upper()}%' "
        else:
            if OutrosFiltros != '':
                include_query=' AND '
            else:
                include_query=''

        cos=metafiltros['cos']
        tipo=metafiltros['tipo']
        status=metafiltros['status']
        modal=metafiltros['modal']
        campodata = metafiltros['campodata']
        data_min=f"CAST('{metafiltros['data_min']}' AS DATE)" if base=='INBOUND' else f"TO_DATE('{metafiltros['data_min']}', '%Y-%m-%d')"
        data_max=f"CAST('{metafiltros['data_max']}' AS DATE)" if base=='INBOUND' else f"TO_DATE('{metafiltros['data_max']}', '%Y-%m-%d')"
        if len(cos) > 0: 
            cos_str = ', '.join(f"'{c}'" for c in cos) 
            filtraCOS = f"AND eqp.cos_id IN ({cos_str}) " 
        else: 
            filtraCOS = ''

        if len(tipo) > 0:
            tipomap={'HID':1,'TER':2,'EOL':3,'UFV':4}
            conv_tipo = [tipomap[item] for item in tipo]
            conv_tipo_str = ', '.join(map(str, conv_tipo))
            filtratipo = f"AND tpuge.id_tpgeracao IN ({conv_tipo_str}) "
        else:
            filtratipo = ''

        if len(status) in (2,0):
            filtrastatus="" 
        elif len(status) == 1:
            if 'Ativos' in status:
                filtrastatus=f"AND (eqp.dtentrada IS NOT NULL) " 
            else: 
                filtrastatus=f"AND (eqp.dtentrada IS NULL) " 
         
        if len(modal) > 0:
            modal_str = ', '.join(f"'{c}'" for c in modal)
            filtramodal = f"AND mod.cod_modalidadeoperusiconj IN ({modal_str}) "
        else:
            filtramodal = ''

        if campodata:
            filtro_data=f"AND ({campodata} >= {data_min} AND {campodata} <= {data_max}) " 
        else:
            filtro_data=''
        
        escolhas = [
                        'Informado', #1
                        'Atraso Aprovação', #2
                        'Em Análise', #3
                        'Aprovado', #4
                        'Pendente Revisão', #5
                        'Indeferido', #6
                        'Pendente Aprovação', #7
                        'Em Execução', #8
                        'Concluído', #9
                        'Cancelado', #10
                        'Interrompida', #11
                        'Indisponível' #12
                        ]  
        estado_excluidos = {'Cancelado':10, 'Indeferido':6, 'Indisponível':12, 'Interrompida':11, 'Concluído':9}
        estado_filtro = ', '.join([str(valor) for valor in estado_excluidos.values()])

        OutrosFiltros += filtraCOS + filtratipo + filtrastatus + filtramodal + filtro_data
        search_query=(
                # /*WITH SuspensaoMaisRecente AS (
                #     SELECT 
                #         susp2.eqp_id,
                #         MAX(susp2.din_inicio) AS din_inicio_max
                #     FROM {schema_1}tb_suspensaooper susp2
                #     WHERE 
                #         susp2.flg_cadincorreto = 'N'
                #     GROUP BY susp2.eqp_id
                # )*/
                f"""
                SELECT DISTINCT 
                    eqp.cos_id 
                    ,cj.nom_conjuntousina as conjunto 
                    ,cj.dat_entrada AS cj_dtentrada 
                    ,cj.ido_ons cj_id 
                    ,nt.nom_curto ponto_conec_cj 
                    ,age_cj.nomecurto AS cj_age 
                    ,ins.nomedes AS nome_desc_instalacao 
                    ,usi.usi_id 
                    ,usi.cod_aneel 
                    ,usi.dtentrada AS dtentrada_usi 
                    ,usi.dtentcom AS dttestes_usi 
                    ,mod.cod_modalidadeoperusiconj modal 
                    ,nt2.nom_curto ponto_conec_usi
                    ,eqp.eqp_id 
                    ,eqp.ido_ons 
                    ,eqp.tprede_id 
                    ,ag_prop.nomecurto AS age_prop 
                    ,ag_op.nomecurto AS age_oper 
                    ,eqp.dtprevista 
                    ,uge.dtentcom AS dttestes 
                    ,eqp.dtentrada 
                    ,uge.tpuge_id 
                    ,uge.potefe 
                    ,eqp.ido_ons ons_id 
                    ,susp.din_inicio AS dat_inicio_susp 
                    ,susp.din_fim  AS dat_fim_susp 
                    ,susp.cmn_iniciovigencia as coment
                    FROM {schema_2}eqp AS eqp 
                    INNER JOIN {schema_2}est as est ON (est.est_id = eqp.est_id_1) 
                    INNER JOIN {schema_2}uge AS uge ON (uge.eqp_id = eqp.eqp_id AND uge.tpeqp_id=eqp.tpeqp_id) 
                    INNER JOIN {schema_2}usi AS usi  ON (usi.usi_id = uge.usi_id) 
                    INNER JOIN {schema_2}ins as ins ON (est.ins_id = ins.ins_id) 
                    INNER JOIN {schema_2}tpuge AS tpuge ON uge.tpuge_id=tpuge.tpuge_id 
                    LEFT JOIN {schema_2}age as ag_prop ON ag_prop.age_id=eqp.age_id_prop 
                    LEFT JOIN {schema_2}age as ag_op ON ag_op.age_id=eqp.age_id_oper   
                    LEFT JOIN {schema_2}tb_conjuntousina cj ON (usi.id_conjuntousina = cj.id_conjuntousina) 
                    LEFT JOIN {schema_2}tb_modalidadeoperusiconj mod ON (mod.id_modalidadeoperusiconj = usi.id_modalidadeoperusiconj) 
                    LEFT JOIN {schema_2}tb_conjusinaniveltensao pc ON (cj.id_conjuntousina = pc.id_conjuntousina) 
                    LEFT JOIN {schema_2}tb_niveltensao nt ON (pc.id_niveltensao = nt.id_niveltensao) 
                    LEFT JOIN {schema_2}tb_usiniveltensao pcu ON (usi.usi_id = pcu.usi_id) 
                    LEFT JOIN {schema_2}tb_niveltensao nt2 ON (pcu.id_niveltensao = nt2.id_niveltensao) 
                    LEFT JOIN {schema_2}age as age_cj ON age_cj.age_id=cj.age_id   
                    LEFT JOIN {schema_1}tb_suspensaooper AS susp ON (eqp.eqp_id = susp.eqp_id AND eqp.tpeqp_id = susp.tpeqp_id)
                    LEFT JOIN (
                            SELECT
                                susp2.eqp_id,
                                MAX(susp2.din_inicio) AS din_inicio_max
                            FROM
                                {schema_1}tb_suspensaooper susp2
                            WHERE
                                susp2.din_fim IS NULL
                                AND susp2.flg_cadincorreto = 'N'
                            GROUP BY susp2.eqp_id
                        ) AS smr ON (susp.din_inicio = smr.din_inicio_max)
                    WHERE 
                        (susp.din_inicio = smr.din_inicio_max OR susp.din_inicio IS NULL OR (susp.din_inicio IS NOT NULL AND susp.din_fim IS NOT NULL))
                        AND (eqp.dtdesativa IS NULL) 
                        AND eqp.util_id NOT IN ('DES') 
                        {include_query}{OutrosFiltros}
                """
                )
        
    elif sist=='infosgi':
        eqp_id = include_terms[0]
        tpeqp = include_terms[1]
        limite = str(include_terms[2])
        lista_estados = include_terms[3]
        
        escolhas = {
                    'Informado' : 1,
                    'Atraso Aprovação' : 2,
                    'Em Análise' : 3,
                    'Aprovado' : 4,
                    'Pendente Revisão' : 5,
                    'Indeferido' : 6,
                    'Pendente Aprovação' : 7,
                    'Em Execução' : 8,
                    'Concluído' : 9,
                    'Cancelado' : 10,
                    'Interrompida' : 11,
                    'Indisponível' : 12
        }

        # print(eqp_id, tpeqp, limite, lista_estados)
        if len(lista_estados) > 0 :
            # Mapeando a lista para os valores correspondentes no dicionário
            valores_estados = [str(escolhas[estado]) for estado in lista_estados]
            
            #Criando a string da cláusula SQL
            where_estado = f" and i.estado IN ({','.join(valores_estados)}) "
        else:
            where_estado = ""
        
        # Definindo os campos a serem exibidos
        eqp_id_string = ', '.join(f"'{id}'" for id in eqp_id)

        # Agora você pode incorporar essa string na sua cláusula WHERE
        where = f"e.eqp_id IN ({eqp_id_string})" + where_estado

        search_query=(
                    f"SELECT TOP {limite} "
                    "i.numero_ons, "
                    "e.ido_ons, "
                    "i.estado, "
                    "i.data_hora_solic, "
                    "age.nomecurto AS orgao_solicitante, "
                    "inicio.data_hora_inicio, "
                    "fim.data_hora_fim, "
                    "inicio.data_hora_ini_efet, "
                    "fim.data_hora_fim_efet, "
                    f"(select descr FROM {schema_3}item_domain idm where idm.domain in (2) AND idm.code=i.natureza) as natureza, "
                    f"(select descr FROM {schema_3}item_domain idm where idm.domain in (4) AND idm.code=i.caracterizacao) as caracterizacao, "
                    "i.servicos, "
                    "i.observacao, "
                    "inicio.observacao AS execucao, "
                    "i.tipo_periodo "
                    f"FROM {schema_2}eqp e "
                    f"LEFT JOIN {schema_3}item_intervencao iti ON e.eqp_id = iti.eqpsgi_id "
                    f"LEFT JOIN {schema_3}intervencao i ON iti.intervencao = i.object_id "
                    f"LEFT join {schema_3}periodo inicio ON inicio.intervencao = i.object_id and inicio.inicio = 'S' and inicio.situacao = 1 "
                    f"LEFT join {schema_3}periodo fim ON fim.intervencao = i.object_id and fim.termino = 'S' and fim.situacao = 1 "
                    f"LEFT JOIN {schema_2}age AS age ON i.orgao_solicitante = age.age_id  "
                    "WHERE {} "
                    "ORDER BY 6 DESC"
                    ).format(where)
        # st.write(where)   
    elif sist=='diags':
        # print('INCLUDE TERM:>>>>', include_terms)
        if include_terms:
            ido=str(include_terms[0])
            tipo=str(include_terms[1])
            # print('esse é o IDO>>>>', ido)
            search_query=("SELECT ins.nomedes AS ins1, ins.nom_arqdiagunifilar diag1, ins2.nomedes AS ins2, ins2.nom_arqdiagunifilar diag2 "
                f"FROM {schema_2}eqp AS eqp INNER JOIN {schema_2}est as est ON eqp.est_id_1=est.est_id "
                f"INNER JOIN {schema_2}ins as ins ON est.ins_id=ins.ins_id " 
                f"LEFT JOIN {schema_2}est est2 ON eqp.est_id_2=est2.est_id "
                f"LEFT JOIN {schema_2}ins ins2 ON est2.ins_id=ins2.ins_id "
                
                f"Where eqp.ido_ons='{ido}'" if tipo=='Prin' else

                "SELECT ins.nomedes AS ins1, ins.nom_arqdiagunifilar diag1, 'Null' AS ins2, 'Null' AS diag2 "
                f"FROM {schema_1}tb_eqpreserva eqp  "
                f"INNER JOIN {schema_2}ins as ins ON eqp.ins_id=ins.ins_id "
                f"Where eqp.ido_ons = '{ido}'" 
                )  
            # print('search_query:>>>>>>>>>>>', search_query)
            return search_query, search_limites_query

        
    elif sist=='infosgint':
        
        if include_terms:
            eqp_id = include_terms[0]
            tpeqp = include_terms[1]
            tabela = ''
            if '_' in tpeqp:
                tabela = tpeqp.split('_')[1]
                tpeqp = tpeqp.split('_')[0]
            
        
        if tpeqp != 'UGE':
            if tabela=='RES':
                include_query = f" ueqpr.eqp_id = '{eqp_id}' AND ueqpr.tpeqp_id = '{tpeqp}'"
                subq_fteqp_join = f"""LEFT JOIN 
                                        {schema_1}tb_ft ft ON rc.id_ft = ft.id_ft 
                                    LEFT JOIN 
                                        {schema_1}tb_fteqp eft ON ft.id_ft = eft.id_ft 
                            """
                fteqp_join = f"INNER JOIN {schema_1}tb_unieqpeqpreserva AS ueqpr ON ueqpr.eqp_id = std.eqp_id AND ueqpr.tpeqp_id = std.tpeqp_id"
                subq_cols_ft = f"""
                                ,eft.id_eqp AS eqp_id
                                ,eft.id_tpeqp AS tpeqp_id
                                """
                td_join = "(rc.id_processoraiz = std.id_processoraiz AND rc.id_processo = std.id_processo)"
            else:
                include_query = f" eqp.eqp_id = '{eqp_id}' AND eqp.tpeqp_id = '{tpeqp}'"
                subq_fteqp_join = f"""LEFT JOIN 
                                        {schema_1}tb_ft ft ON rc.id_ft = ft.id_ft 
                                    LEFT JOIN 
                                        {schema_1}tb_fteqp eft ON ft.id_ft = eft.id_ft 
                            """
                fteqp_join = f"INNER JOIN {schema_2}eqp AS eqp ON eqp.eqp_id = std.eqp_id AND eqp.tpeqp_id = std.tpeqp_id"
                subq_cols_ft = f"""
                                ,eft.id_eqp AS eqp_id
                                ,eft.id_tpeqp AS tpeqp_id
                                """
                td_join = "(rc.id_processoraiz = std.id_processoraiz AND rc.id_processo = std.id_processo)"

        else:
            cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
            query_ceg = f"""SELECT 
                                cod_aneel 
                            FROM 
                                {schema_2}usi 
                            INNER JOIN
                                 {schema_2}uge ON usi.usi_id = uge.usi_id
                            WHERE uge.eqp_id = '{eqp_id}'
                        """
            subq_fteqp_join=''
            subq_cols_ft = ''
            td_join = "(rc.id_processoraiz = std.id_processoraiz)"
            consulta_ceg=pd.read_sql_query(query_ceg, cnxn)
            
            if not consulta_ceg.empty:
                try:
                    ceg_nucleo = consulta_ceg['cod_aneel'][0].split('.')[3]
                    include_query = f" rc.cod_ceganeel LIKE '%{ceg_nucleo}%'"
                    fteqp_join = ''
                except Exception as e:
                    # ✅ Log do erro e retornar DataFrame vazio
                    print(f"❌ Erro na conexão: {e}")
                    st.warning(f"Erro ao processar dados: {str(e)}")
                    return dados_vazios(sist), ''
            else:
                include_query = f" eqp.eqp_id = '{eqp_id}' AND eqp.tpeqp_id = '{tpeqp}'"
                fteqp_join = f"INNER JOIN {schema_2}eqp AS eqp ON eqp.eqp_id = std.eqp_id AND eqp.tpeqp_id = std.tpeqp_id"
        
        search_query=f"""   
                    SELECT DISTINCT 
                         std.tip_docemissao 
                        ,std.cod_termodeclaracao
                        ,agi.sgl_agente AS sgl_agente 
                        ,std.din_emissao AS din_emissao 
                        ,std.sts_emissao AS sts_emissao 
                        ,pr.nom_processo AS nom_processo 
                        ,pr.id_cosresponsavel AS id_cosresponsavel 
                        ,rc.dsc_obrasautorizadas AS dsc_obrasautorizadas 
                        ,rc.nom_tiporecurso AS nom_tiporecurso 
                        ,rc.nom_recurso AS nom_recurso 
                        ,rc.nom_conjunto AS nom_conjunto 
                        ,rc.nom_modalidade AS nom_modalidade 
                        ,rg.dsc_contratoconcessao
                        ,rg.dsc_atoautorizativo 
                    FROM 
                        {schema_4}tb_processo AS pr 
                    INNER JOIN 
                        {schema_4}tb_recurso AS rc ON (pr.id_processoraiz = rc.id_processoraiz) 
                    LEFT JOIN 
                        {schema_1}tb_agenteinstituicao AS agi ON (pr.id_agente = agi.id_agente) 
                    LEFT JOIN 
                        {schema_2}age age ON (rc.cod_ageconectado = age.age_id) 
                    LEFT JOIN (
                        SELECT 
                        td.id_processoraiz
                        ,td.id_documento
                        ,td.id_processo
                        ,td.pct_rap
                        ,td.cod_termodeclaracao
                        ,CASE WHEN td.din_emissao = '0001-01-01' THEN '1900-01-01' ELSE td.din_emissao END AS din_emissao
                        ,td.din_protocolo
                        ,CASE WHEN td.din_prazoemissao = '0001-01-01' THEN '1900-01-01' ELSE td.din_prazoemissao END AS din_prazoemissao
                        ,CASE WHEN td.din_assinaturatermo = '0001-01-01' THEN '1900-01-01' ELSE td.din_assinaturatermo END AS din_assinaturatermo
                        ,td.din_solicitacao
                        ,td.flg_statusemissao
                        ,td.din_paradaprocesso
                        ,td.din_reabertura
                        ,td.dat_inicioindicador
                        ,td.dat_fimindicador
                        ,td.sts_emissao
                        ,td.tip_docemissao
                        ,td.flg_tpdocumento
                        ,td.din_inclusao
                        ,td.din_alteracao
                        ,td.qtd_diasuteis
                        {subq_cols_ft}
                        FROM 
                            {schema_4}tb_termodeclaracao AS td
                        INNER JOIN 
                            {schema_4}tb_recurso rc ON td.id_processoraiz = rc.id_processoraiz 
                            {subq_fteqp_join} 
                    ) AS std ON {td_join} 
                    {fteqp_join}
                    INNER JOIN 
                        {schema_4}tb_regulatorio AS rg ON (pr.id_processoraiz = rg.id_processoraiz) 
                    WHERE 
                        sts_emissao IN ('EMITIDO', 'EM_AVALIACAO', 'NAO_INICIADO') AND
                        {include_query}
                    """.format(
                            schema_1=schema_1,
                            schema_2=schema_2,
                            schema_4=schema_4,
                            fteqp_join=fteqp_join,
                            include_query=include_query,
                        ) 
        # print('Novo>>>', search_query) 
        # print('INCLUDE TERM:>>>>', include_terms)
        # print('tabela:', tabela)
        # print('tpeqp:', tpeqp)      
    
    if sist == 'sbas':
        query_parts = []

        for eqp in include_terms:
            eqp_id = str(eqp['eqp_id'])
            ido = str(eqp['ido_ons'])
            tpeqp = str(eqp['tpeqp_id'])
            est1 = str(eqp['est1'])


            est1 = f"(SELECT est_id_1 FROM {schema_2}eqp AS eqp WHERE eqp.eqp_id = '{eqp_id}' AND tpeqp_id='{tpeqp.upper()}')"
            est2 = f"(SELECT est_id_2 FROM {schema_2}eqp AS eqp WHERE eqp.eqp_id = '{eqp_id}' AND tpeqp_id='{tpeqp.upper()}')"
            est3 = f"(SELECT est_id_3 FROM {schema_2}eqp AS eqp WHERE eqp.eqp_id = '{eqp_id}' AND tpeqp_id='{tpeqp.upper()}')"

            query_parts.append(
                "SELECT eqp.ido_ons, eqp.tpeqp_id, eqp.nomelongo, eqp.dtentrada, "
                "eqp.dtprevista, eqp.dtdesativa,  "
                "eqp.nopage, eqp.cod_numoperacionalons, eqp.id_tpfuncaoeqp AS ft, eqp.age_id_prop, eqp.age_id_oper, "
                "eqp.tprede_id, eqp.tpmalha_id, "
                "ageprop.nomecurto as age_prop, ageoper.nomecurto as age_oper, "
                "eqp.ido_eqp, ar.ido_areareg, eqp.cos_id, eqp.util_id, eqp.eqp_id, eqp.est_id_1  "
                f"FROM {schema_2}eqp AS eqp "
                f"LEFT JOIN {schema_2}areareg ar ON (eqp.areareg_id=ar.areareg_id) "
                f"LEFT JOIN {schema_2}age ageprop ON (eqp.age_id_prop=ageprop.age_id) "
                f"LEFT JOIN {schema_2}age ageoper ON (eqp.age_id_oper=ageoper.age_id) "
                f"WHERE (eqp.est_id_1 = {est1} OR eqp.est_id_1 = {est2} OR eqp.est_id_1 = {est3}) AND eqp.tpeqp_id = 'SBA'"
            )

        # Junta todas as partes da consulta com UNION
        search_query = " UNION ".join(query_parts)

    
    if sist=='conectores':
        eqp_id=str(include_terms[0])
        ido=str(include_terms[1])
        tpeqp=str(include_terms[2]).lower()
        est1=str(include_terms[3])
        select_basico=("SELECT "
                       "eqp.eqp_id, eqp.ido_ons, eqp.tpeqp_id, eqp.nomelongo, eqp.dtentrada, "
                        "eqp.dtprevista, eqp.dtdesativa,  "
                        "eqp.nopage, eqp.cod_numoperacionalons, eqp.id_tpfuncaoeqp AS ft,  ag_prop.nomecurto AS age_prop, ag_op.nomecurto AS age_oper, "
                        "eqp.tprede_id, eqp.tpmalha_id, eqp.ido_eqp, ar.ido_areareg, eqp.cos_id, eqp.util_id, eqp.est_id_1, ins.nomedes as nome_desc_instalacao "
                        f"FROM {schema_2}eqp AS eqp " 
                        f"LEFT JOIN {schema_2}areareg ar ON (eqp.areareg_id=ar.areareg_id) "
                        f"LEFT JOIN {schema_2}age as ag_prop ON ag_prop.age_id=eqp.age_id_prop "
                        f"LEFT JOIN {schema_2}age as ag_op ON ag_op.age_id=eqp.age_id_oper "
                        f"INNER JOIN {schema_2}est as est ON est.est_id=eqp.est_id_1 "
                        f"INNER JOIN {schema_2}ins as ins ON ins.ins_id=est.ins_id ")
        select_basico_cnc=("SELECT "
                       "eqp.eqp_id, eqp.ido_ons, eqp.tpeqp_id, eqp.nomelongo, eqp.dtentrada, "
                        "eqp.dtprevista, eqp.dtdesativa,  "
                        "eqp.nopage, eqp.cod_numoperacionalons, eqp.id_tpfuncaoeqp AS ft, ag_prop.nomecurto AS age_prop, ag_op.nomecurto AS age_oper, "
                        "eqp.tprede_id, eqp.tpmalha_id, eqp.ido_eqp, ar.ido_areareg, eqp.cos_id, eqp.util_id, eqp.est_id_1, ins.nomedes as nome_desc_instalacao "
                        f"FROM {schema_2}eqp AS eqp " 
                        f"LEFT JOIN {schema_2}areareg ar ON (eqp.areareg_id=ar.areareg_id) "
                        f"INNER JOIN {schema_2}cnc as cnc ON (cnc.eqp_id = eqp.eqp_id) "
                        f"LEFT JOIN {schema_2}age as ag_prop ON ag_prop.age_id=eqp.age_id_prop "
                        f"LEFT JOIN {schema_2}age as ag_op ON ag_op.age_id=eqp.age_id_oper "
                        f"INNER JOIN {schema_2}est as est ON est.est_id=eqp.est_id_1 "
                        f"INNER JOIN {schema_2}ins as ins ON ins.ins_id=est.ins_id ")
        if tpeqp=='ltr':
            reator_union=''
            cse_union=''
            search_query=(select_basico + 
                            f"WHERE (eqp.ido_ons = '{ido.upper()}') "
                            " UNION ALL "
                            + select_basico_cnc + 
                            f"WHERE cnc.tpeqp_id_assoc='{tpeqp.upper()}' AND eqp.dtdesativa IS NULL AND eqp.util_id <> 'DES' "
                            f"AND (cnc.eqp_id_assoc = '{eqp_id}') "
                        )
            
            cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)  
            filtroREA = (
                    "SELECT eqp.eqp_id  "
                    f"FROM {schema_2}eqp AS eqp INNER JOIN {schema_2}rea AS rea ON (rea.eqp_id = eqp.eqp_id) "
                    f"WHERE (rea.eqp_id_conec = '{eqp_id}') " 
                )
            reatores_df = pd.read_sql_query(filtroREA, cnxn) 
            # print('reatores.empty>>>>', reatores_df.empty)
            if not reatores_df.empty:
                
                for reator in reatores_df['eqp_id']:
                    
                    reator_union += (" UNION ALL " 
                                    + select_basico + 
                                    f"WHERE(eqp.eqp_id = '{reator}') "
                                    f"AND (eqp.tpeqp_id = 'REA') "
                                     " UNION ALL "
                                    + select_basico_cnc + 
                                    f"WHERE cnc.tpeqp_id_assoc='REA' "
                                    f"AND (cnc.eqp_id_assoc = '{reator}') "
                                    )
            cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base) 
            filtroCSE = (
                        "SELECT eqp.eqp_id  "
                        f"FROM {schema_2}eqp AS eqp INNER JOIN {schema_2}cse AS cse ON (cse.eqp_id = eqp.eqp_id) "
                        f"WHERE (cse.eqp_id_conec = '{eqp_id}') " 
                        )
             
            cses_df = pd.read_sql_query(filtroCSE, cnxn)
            if not cses_df.empty:
                for cse in cses_df['eqp_id']:
                    cse_union += (" UNION ALL "
                                    + select_basico + 
                                    f"WHERE(eqp.eqp_id = '{cse}') "
                                    f"AND (eqp.tpeqp_id = 'CSE') "
                                     " UNION ALL "
                                    + select_basico_cnc + 
                                    f"WHERE cnc.tpeqp_id_assoc='CSE' "
                                    f"AND (cnc.eqp_id_assoc = '{cse}') "
                                    
                                    )
            # print('reator_union', reator_union)
            search_query += reator_union + cse_union
        elif tpeqp in ('csi', 'cre', 'uge'):
            search_query = (select_basico + 
                                f"WHERE (eqp.ido_ons = '{ido.upper()}') "
                               f"AND (eqp.tpeqp_id = '{tpeqp.upper()}') "
                               "UNION ALL "
                               + select_basico + 
                                f"WHERE eqp.eqp_id = '{eqp_id.upper()}' " 
                               "AND (eqp.tpeqp_id = 'SBA') "
                               "UNION ALL "
                               + select_basico_cnc + 
                                f"WHERE cnc.tpeqp_id_assoc='{tpeqp.upper()}' "
                               f"AND (cnc.eqp_id_assoc = '{eqp_id}') "
                             ) 
            trafo_union = ( 
                            "UNION ALL "
                            + select_basico_cnc + 
                            f"WHERE cnc.tpeqp_id_assoc IN (SELECT eqp.tpeqp_id FROM {schema_2}eqp AS eqp INNER JOIN {schema_2}est as est ON (eqp.est_id_1=est.est_id) OR (eqp.est_id_2=est.est_id) "
                            f"OR (eqp.est_id_3=est.est_id) WHERE (eqp.fameqp_id = 'TRF') AND (est.est_id='{est1}') ) "
                           f" AND EXISTS (SELECT eqp.eqp_id FROM {schema_2}eqp AS eqp INNER JOIN {schema_2}est as est ON (eqp.est_id_1=est.est_id) OR (eqp.est_id_2=est.est_id) "
                                    "OR (eqp.est_id_3=est.est_id) "
                                    f"WHERE (eqp.fameqp_id = 'TRF') AND (est.est_id='{est1}') AND eqp.eqp_id = cnc.eqp_id_assoc)"
                           " UNION ALL "
                            + select_basico + 
                            f"WHERE EXISTS (SELECT 1 FROM {schema_2}est  AS est  WHERE (eqp.est_id_1=est.est_id OR eqp.est_id_2=est.est_id OR eqp.est_id_3=est.est_id) "
                            f"AND est.est_id='{est1}') AND eqp.fameqp_id = 'TRF' "
                            
                            )
            search_query += trafo_union
        elif tpeqp in ('cnc','rea','cse'):
            cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)  
            camponome= 'assoc' if tpeqp =='cnc' else 'conec'
            # Busca equipamento associado se houver
            eqpassoc = (
                        f"SELECT {schema_2}{tpeqp}.eqp_id_{camponome} as eq, {schema_2}{tpeqp}.tpeqp_id_{camponome} as tp "
                        f"FROM {schema_2}{tpeqp} "
                        f"WHERE {schema_2}{tpeqp}.eqp_id = '{eqp_id}' "
                        )
            eqpassoc_df = pd.read_sql_query(eqpassoc, cnxn)
            if not eqpassoc_df.empty:
                cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)  
                search_eqpassoc=[]
                search_eqpassoc.insert(0,eqpassoc_df.loc[0,'eq'])
                search_eqpassoc.insert(1,eqpassoc_df.loc[0, 'tp'])
                infos_eqpassoc= ("SELECT eqp.ido_ons as ido, eqp.est_id_1 as est1 "
                                 f"FROM {schema_2}eqp AS eqp "
                                 f"WHERE eqp.eqp_id='{search_eqpassoc[0]}' AND "
                                 f"eqp.tpeqp_id='{search_eqpassoc[1]}' "
                                )
                infos_eqpassoc_df = pd.read_sql_query(infos_eqpassoc, cnxn)
                if not infos_eqpassoc_df.empty:
                    search_eqpassoc.insert(1, infos_eqpassoc_df.loc[0,'ido'])
                    search_eqpassoc.insert(3, infos_eqpassoc_df.loc[0,'est1'])
                    search_query, search_limites_query = monta_consulta(status, '', search_eqpassoc, '', '',  
                                          schema_1=schema_1, schema_2=schema_2, schema_3=schema_3, schema_4=schema_4,  sist=sist, base=base)
                    
                else:
                    if tpeqp=='CNC': search_query=dados_vazios(sist)
                    else:
                        search_query=(
                            select_basico + 
                            f"WHERE (eqp.ido_ons = '{ido.upper()}') "
                            " UNION ALL "
                            + select_basico_cnc + 
                            f"WHERE cnc.tpeqp_id_assoc='{tpeqp.upper()}' "
                            f"AND (cnc.eqp_id_assoc = '{eqp_id}') "
                        )
            else:
                search_query=dados_vazios(sist)
        elif tpeqp=='sba':
            search_query=(
                            select_basico + 
                            f"WHERE (eqp.ido_ons = '{ido.upper()}') "
                            " UNION ALL "
                            + select_basico + 
                            f"WHERE eqp.est_id_1='{est1}' "
                            "AND eqp.id_tpfuncaoeqp=6"
                            )
        else:
            search_query=(
                            select_basico + 
                            f"WHERE (eqp.ido_ons = '{ido.upper()}') "
                            " UNION ALL "
                            + select_basico_cnc + 
                            f"WHERE cnc.tpeqp_id_assoc='{tpeqp.upper()}' "
                            f"AND (cnc.eqp_id_assoc = '{eqp_id}') "
                        )
    return search_query, search_limites_query

def BDT(base, entidade, param1='eqp', param2='', param3={}):
    
    cnxn, schema_1, schema_2, schema_3, schema_4 = abrir_cnxn(base)
    
    row=[]
    
    xQueryEST=("SELECT DISTINCT est.est_id ido_eqp, est.dtentrada "
            f"FROM {schema_2}eqp INNER JOIN {schema_2}est ON eqp.est_id_1=est.est_id "
            "Where eqp.ido_ons LIKE '" + param2 + "%'") 
            
    xQueryLTR_EST_UGE=("SELECT DISTINCT eqp.ido_ons ido_eqp, eqp.dtentrada "
            f"FROM {schema_2}eqp "
            "Where eqp.tpeqp_id='LTR' AND (eqp.est_id_1 = '" + param2 + "' OR eqp.est_id_2 = '" + param2 + "')")
    
    xQueryLTR_EST_UGE_x=("SELECT DISTINCT eqp.ido_ons ido_eqp, eqp.dtentrada "
            f"FROM {schema_2}eqp "
            "Where eqp.tpeqp_id='LTR' AND eqp.ido_ons = '" + param2 + "'")

    xQueryINS_RES=("SELECT DISTINCT ins.ido_ons ido_eqp, ins.dtentrada, ins.nom_arqdiagunifilar diag1, "
            "ins.estad_id uf1, ins.sigla sigla1 "
            f"FROM {schema_1}tb_eqpreserva eqp  "
            f"INNER JOIN {schema_2}ins ON eqp.ins_id=ins.ins_id "
            "Where eqp.ido_ons LIKE '" + param2 + "%'") 

    xQueryEQP=("SELECT ins.ido_ons ido_eqp, ins.dtentrada, ins.nom_arqdiagunifilar diag1,ins2.nom_arqdiagunifilar diag2, "
            "ins.estad_id uf1, ins.sigla sigla1, ins2.estad_id uf2, ins2.sigla sigla2, eqp.est_id_1 est1, eqp.est_id_2 est2, eqp.eqp_id ideqp, eqp.dtentrada eqpdtentrada, eqp.ido_ons idoeqp "
            f"FROM {schema_2}eqp INNER JOIN {schema_2}est ON eqp.est_id_1=est.est_id "
            f"INNER JOIN {schema_2}ins ON est.ins_id=ins.ins_id " 
            f"LEFT OUTER JOIN {schema_2}est est2 ON eqp.est_id_2=est2.est_id "
            f"LEFT OUTER JOIN {schema_2}ins ins2 ON est2.ins_id=ins2.ins_id "
            "Where eqp.ido_ons LIKE '" + param2 + "%'")
    
    xQueryINS=("SELECT DISTINCT ins.ido_ons ido_eqp, ins.dtentrada "
            f"FROM {schema_2}eqp INNER JOIN {schema_2}est ON eqp.est_id_1=est.est_id "
            f"INNER JOIN {schema_2}ins ON est.ins_id=ins.ins_id " 
            "Where eqp.ido_ons LIKE '" + param2 + "%'")

    xQueryUSI=("SELECT DISTINCT usi.usi_id ido_eqp, ins.dtentrada, usi.cod_aneel CEG, modal.cod_modalidadeoperusiconj mod, usi.id_conjuntousina Idcju "
            f"FROM {schema_2}eqp INNER JOIN {schema_2}est ON eqp.est_id_1=est.est_id "
            f"INNER JOIN {schema_2}ins ON est.ins_id=ins.ins_id "
            f"INNER JOIN {schema_2}usi ON usi.ins_id=ins.ins_id " 
            f"LEFT OUTER JOIN {schema_2}tb_modalidadeoperusiconj modal ON modal.id_modalidadeoperusiconj = usi.id_modalidadeoperusiconj " 
            "Where eqp.ido_ons LIKE '" + param2 + "%'")
    
    xQueryUSI_CJU=("SELECT DISTINCT usi.id_conjuntousina cju "
            f"FROM {schema_2}eqp INNER JOIN {schema_2}est ON eqp.est_id_1=est.est_id "
            f"INNER JOIN {schema_2}ins ON est.ins_id=ins.ins_id "
            f"INNER JOIN {schema_2}usi ON usi.ins_id=ins.ins_id "  
            "Where eqp.ido_ons LIKE '" + param2 + "%'")
    
    xQueryCJU=("SELECT DISTINCT cju.ido_ons ido_eqp, cju.dat_entrada dtentrada "
            f"FROM {schema_2}tb_conjuntousina cju "
            "Where cju.id_conjuntousina = (" + xQueryUSI_CJU + ")")
    # Quando param2 existe quero somente o agente indicado por ele
    whereAge = ""
    whereAreareg = ""
    whereSubsistema = ""
    whereSubmercado = ""
    if param2:
        if entidade=='age':
            whereAge = f"WHERE {entidade}.nomecurto LIKE '{param2}%'" 
        elif entidade=='areareg':
            whereAreareg = f"""
                            WHERE areareg.dtdesativa is null 
                            AND areareg.ido_areareg LIKE '{param2}%'"""
        elif entidade=='subsistema':
            whereSubsistema = f"""WHERE tb_subsistema.dtdesativa is null 
                            AND tb_subsistema.id_subsistema LIKE '{param2}%'"""
        elif entidade=='submercado':
            whereSubmercado = f"""WHERE sme.dtdesativa is null 
                            AND sme.id_submercado LIKE '{param2}%'"""
            
    
        

    xQueryAGE=(f"""SELECT DISTINCT age.age_id, age.nomecurto 
                        FROM {schema_2}age 
                        INNER JOIN {schema_1}agetpage ON (agetpage.age_id = age.age_id) 
                        INNER JOIN {schema_2}tpage ON (tpage.tpage_id = agetpage.tpage_id) 
                        {whereAge}
                        """)
    #'Pega os equipamentos Reativos associados a LT (SE HOUVER)
    xReatAssoc = (f"SELECT eqp.ido_ons ido_eqp, eqp.dtentrada  "
                f"FROM {schema_2}eqp INNER JOIN {schema_2}{param1} ON {param1}.eqp_id = eqp.eqp_id and {param1}.tpeqp_id = eqp.tpeqp_id "
                f"WHERE({param1}.eqp_id_conec = '{param2}')")
    
    #'Pega os equipamentos tipos de equipamentos por agente prop, oper ou prin (para instalações)
    if entidade not in ['LTR_ageDE_agePR']:
        if len(param3) > 0:
            for campo, valor in param3.items():
                where_alt = f" AND eqp.{campo} LIKE '{valor}%'"
        else:
            where_alt=''
    else:
        where_alt=''
    # print("where_alt_712>>>", where_alt)
    xListaTpEqpAge = (f"""
                        SELECT DISTINCT 
                            eqp.tpeqp_id 
                        FROM 
                            eqp 
                        WHERE 
                            eqp.{param1} = '{param2}'{where_alt} and eqp.dtdesativa is null   
                        ORDER BY 1
                    """)
    # print("Linha_5670>>>>", xListaTpEqpAge)
    xListaTpEqpAgeres = (f"""
                        SELECT DISTINCT 
                            eqp.tpeqp_id 
                        FROM 
                            {schema_1}tb_eqpreserva eqp  
                        WHERE 
                            eqp.{param1} ='{param2}'{where_alt} and eqp.dat_desativa is null    
                        ORDER BY 1
                    """)

    xQueryLTR_ageDE_agePR = (f"""
                    SELECT DISTINCT
                        est.est_id
                        ,eqp.age_id_oper
                    FROM 
                        {schema_2}eqp eqp  
                        INNER JOIN {schema_2}est est ON eqp.est_id_1 = est.est_id
                        INNER JOIN {schema_2}cnc cnc ON eqp.eqp_id = cnc.eqp_id
                    WHERE 
                        cnc.eqp_id_assoc = '{param2}'  
                        AND eqp.fameqp_id = 'CHV'     
                        AND eqp.dtdesativa IS NULL
                        AND eqp.est_id_1 = (SELECT DISTINCT eqp.est_id_1 FROM {schema_2}eqp eqp 
                                            WHERE eqp.eqp_id='{param2}'
                                            and eqp.tpeqp_id = '{param3}' and eqp.dtdesativa IS NULL and eqp.util_id not in ('DES'))
                    UNION ALL
                    SELECT DISTINCT
                        est.est_id
                        ,eqp.age_id_oper
                    FROM 
                        {schema_2}eqp eqp  
                        INNER JOIN {schema_2}est est ON eqp.est_id_1 = est.est_id
                        INNER JOIN {schema_2}cnc cnc ON eqp.eqp_id = cnc.eqp_id
                    WHERE 
                        cnc.eqp_id_assoc = '{param2}' 
                        AND eqp.fameqp_id = 'CHV' 
                        AND eqp.dtdesativa IS NULL
                        AND eqp.est_id_1 = (SELECT DISTINCT eqp.est_id_2 FROM {schema_2}eqp eqp 
                                            WHERE eqp.eqp_id='{param2}'
                                            and eqp.tpeqp_id = '{param3}' and eqp.dtdesativa IS NULL and eqp.util_id not in ('DES'))
                    """)
    
    xListaTpEqpTpRede = (f"SELECT DISTINCT eqp.tpeqp_id "
                    f"FROM {schema_2}eqp "
                    f"WHERE eqp.{param1} = '{param2}'{where_alt} and eqp.dtdesativa is null "  
                    f"ORDER BY 1"
                    )
    # Outras consultas
    xListaAreaReg = ("SELECT DISTINCT areareg.ido_areareg ido_eqp, areareg.areareg_id id "
                f"FROM {schema_2}areareg "
                f"{whereAreareg}"  
                "ORDER BY 1")
    xListaSubSistema = ("SELECT sm.id_subsistema ido_eqp, sm.nom_curto nome "
                f"FROM tb_subsistema sm "
                f"{whereSubsistema}"  
                "ORDER BY 1")
    xListaSubMercado = ("SELECT sme.sme_id ido_eqp, sme.nomecurto nome "
                f"FROM sme "
                f"{whereSubmercado}"  
                "ORDER BY 1")
    
    
    if entidade=='eqp':
        if param1=='RES':
            row = pd.read_sql_query(xQueryINS_RES, cnxn) 
        else: 
            row = pd.read_sql_query(xQueryEQP, cnxn)

    elif entidade=='ins':
        if param1=='RES':
            row = pd.read_sql_query(xQueryINS_RES, cnxn)
        else: 
            row = pd.read_sql_query(xQueryINS, cnxn)
    elif entidade=='usi':
        row = pd.read_sql_query(xQueryUSI, cnxn)

    elif entidade=='cju':
        row = pd.read_sql_query(xQueryCJU, cnxn)
    elif entidade=='LTR_ageDE_agePR':
        print("xQueryLTR_ageDE_agePR>>>>", xQueryLTR_ageDE_agePR)
        row = pd.read_sql_query(xQueryLTR_ageDE_agePR, cnxn)
        
    elif entidade=='est':
        row = pd.read_sql_query(xQueryEST, cnxn)
    elif entidade=='ltr_est_uge_x':
        row = pd.read_sql_query(xQueryLTR_EST_UGE_x, cnxn)
    elif entidade=='ltr_est_uge':
        row = pd.read_sql_query(xQueryLTR_EST_UGE, cnxn)
    elif entidade=='age':
        row = pd.read_sql_query(xQueryAGE, cnxn)
    elif entidade=='reat_assoc':
        row = pd.read_sql_query(xReatAssoc, cnxn)
    elif entidade=='listatpeqpage':
        row = pd.read_sql_query(xListaTpEqpAge, cnxn)
    elif entidade=='listatpeqpageres':
        row = pd.read_sql_query(xListaTpEqpAgeres, cnxn)
    elif entidade=='listatpeqptprede':
        row = pd.read_sql_query(xListaTpEqpTpRede, cnxn)
    elif entidade=='areareg':
        row = pd.read_sql_query(xListaAreaReg, cnxn)
    elif entidade=='subsistema':
        row = pd.read_sql_query(xListaSubSistema, cnxn)
    elif entidade=='submercado':
        row = pd.read_sql_query(xListaSubMercado, cnxn)
    else:
        row=[]
    
    return row

