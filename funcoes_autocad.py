import pyodbc
import pandas as pd
import platform
import warnings
from pyproj import Proj, transform
import geopandas as gpd
from pyautocad import Autocad, APoint, aDouble
import networkx as nx
  

# Ajuste para ignorar warnings do Python
warnings.filterwarnings('ignore')




def abrir_cnxn(base):
    if platform.system() == 'Darwin':
        prefix='bdt.'
        server='prd-inst-bi2.ons.org.br,2058'
        database= 'INBOUND'
        login= 'tableau_sql'
        senha='F1H5oP1O50@y'
        cnxn = pyodbc.connect('DRIVER={SQL Server};SERVER=' + server + ';'
                      'DATABASE=' + database + ';'
                      'Uid=' + login + ';'
                      'Pwd=' + senha + ';encrypt=true')
    elif platform.system() == 'Windows':
        if base=='BDT': 
                prefix=''
                xDSN='BDT'
                cnxn = pyodbc.connect(f'DSN={xDSN};UID=posoper;PWD=prer2CrltH')
        elif base=='INBOUND':
                prefix='bdt.'
                server='prd-inst-bi2.ons.org.br,2058'
                database= 'INBOUND'
                login= 'tableau_sql'
                senha='F1H5oP1O50@y'
                cnxn = pyodbc.connect('DRIVER={ODBC Driver 17 for SQL Server};SERVER=' + server + ';'
                      'DATABASE=' + database + ';'
                      'Uid=' + login + ';'
                      'Pwd=' + senha + ';')

    else:
        raise Exception('Sistema operacional não suportado')
                                    
    return cnxn, prefix

def decimal_to_utm(lat, lon):
    # Calculando a zona UTM
    zone_number = int((lon + 180) / 6) + 1

    # Determinando o hemisfério
    hemisphere = 'S' if lat < 0 else 'N'

    # Definindo a projeção UTM para a zona calculada
    proj_utm = Proj(proj="utm", zone=zone_number, datum="WGS84", south=(hemisphere == 'S'))

    # Convertendo coordenadas
    utm_x, utm_y = proj_utm(lon, lat)
    return f"{zone_number}{hemisphere}", int(utm_x), int(utm_y)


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

def utm(lat,lon):
    
    x, y  = converter_para_utm(lat, lon)
    print(x, y)

def conta_vaos(ido, base='INBOUND'):
    ordena_ligacoes = f"""
                    (SELECT lig.lig_id 
                            from bdt.lig as lig 
                            where lig.eqp_id = l.eqp_id and lig.lig_id <> l.lig_id 
                    ) as lig2
                    """ if base == 'INBOUND' else f"""
                                                    (SELECT lig.lig_id 
                                                    from lig as lig 
                                                    where lig.eqp_id = l.eqp_id and lig.lig_id <> l.lig_id) as lig2          
                                                    """
    query_cnc=f"""
            WITH SelectedEQP AS (
                        SELECT eqp.eqp_id, eqp.tpeqp_id 
                        FROM eqp  
                        WHERE eqp.ido_ons = ?)
                    SELECT 
                        l.eqp_id, 
                        l.tpeqp_id, 
                        cnc.tpeqp_id_assoc, 
                        cnc.eqp_id_assoc, 
                        eqp.ido_ons as ido, 
                        eqp.cod_numoperacionalons as nopo,
                        eqp.est_id_1 est1,
                        eqp.id_tpfuncaoeqp as ft,
                        l.lig_id as lig1, 
                        {ordena_ligacoes}
                    FROM bdt.lig as l 
                        INNER JOIN eqp ON (eqp.eqp_id=l.eqp_id AND eqp.tpeqp_id=l.tpeqp_id)
                        INNER JOIN cnc ON (cnc.eqp_id=eqp.eqp_id) 
                    WHERE eqp.ido_ons <> ? AND 
                        l.lig_id = (SELECT lig_id FROM bdt.lig WHERE eqp_id = (SELECT eqp_id FROM SelectedEQP) AND tpeqp_id = (SELECT tpeqp_id FROM SelectedEQP))
                        AND l.est_id = (SELECT est_id FROM bdt.lig WHERE eqp_id = (SELECT eqp_id FROM SelectedEQP) AND tpeqp_id = (SELECT tpeqp_id FROM SelectedEQP))
                    ORDER BY nopo
  
    """
    query_eqp=f"""
            WITH SelectedEQP AS (
                SELECT eqp.eqp_id, eqp.tpeqp_id 
                FROM eqp  
                WHERE eqp.ido_ons = ?
            )
            SELECT 
                l.eqp_id, 
                l.tpeqp_id, 
                Null as tpeqp_id_assoc,
                Null as eqp_id_assoc,
                eqp.ido_ons as ido, 
                eqp.cod_numoperacionalons as nopo, 
                eqp.est_id_1 as est1,
                eqp.est_id_2 as est2,
                Null as ft,
                l.lig_id as lig1,
                {ordena_ligacoes}
            FROM bdt.lig as l 
                INNER JOIN eqp ON (eqp.eqp_id=l.eqp_id AND eqp.tpeqp_id=l.tpeqp_id)
                --INNER JOIN cnc ON (cnc.eqp_id=eqp.eqp_id) 
            WHERE eqp.ido_ons <> ? AND 
                l.lig_id = (SELECT lig_id FROM bdt.lig WHERE eqp_id = (SELECT eqp_id FROM SelectedEQP) AND tpeqp_id = (SELECT tpeqp_id FROM SelectedEQP))
                AND l.est_id = (SELECT est_id FROM bdt.lig WHERE eqp_id = (SELECT eqp_id FROM SelectedEQP) AND tpeqp_id = (SELECT tpeqp_id FROM SelectedEQP))
            --ORDER BY nopo
  
    """
    cnxn, prefix = abrir_cnxn(base)
    dados = pd.read_sql_query(query_cnc, cnxn, params=(ido, ido))
    
    if not dados.empty:
        cnxn.close
        
        # print('dados query_cnc>>>> ',dados)
        return dados, query_cnc
    else:
        cnxn, prefix = abrir_cnxn(base)
        dados = pd.read_sql_query(query_eqp, cnxn, params=(ido, ido))
        cnxn.close
       
        # print('dados query_eqp>>>> ',dados)
        return dados, query_eqp

def pega_ido(eqp_id, tpeqp_id, base='INBOUND'):
    query = f"""
        SELECT ido_ons
        FROM eqp
        WHERE eqp_id = ? AND eqp.tpeqp_id = ?
    """
    cnxn, prefix = abrir_cnxn(base)
    dados = pd.read_sql_query(query, cnxn, params=(eqp_id,tpeqp_id))
    cnxn.close
    if not dados.empty:
        return dados.loc[0,'ido_ons']
    else:
        return None

def conta_nao_cnc(est1, lig2, base='INBOUND'):
    query = """
            SELECT l.tpeqp_id
                from bdt.lig as l 
                where l.est_id = ? and l.lig_id = ? 
                and l.tpeqp_id not in ('CNC')
    """
    cnxn, prefix = abrir_cnxn(base)
    dados = pd.read_sql_query(query, cnxn, params=(est1, lig2))
    cnxn.close
    if not dados.empty:
        tp_eqp_extra = dados.loc[0,'tpeqp_id']
        return 'bay_bypass_' + tp_eqp_extra
    else: # REFAZ A QUERY PARA CONTAR O NUMEROS DE EQUIPAMENTOS NÃO CNC, CONECTADOS DIRETAMENTE NA BARRA
        query = """
            SELECT l.tpeqp_id
                from bdt.lig as l 
                where l.est_id = ? and l.lig_id = ? 
                and l.tpeqp_id in ('CNC')
        """
        cnxn, prefix = abrir_cnxn(base)
        dados = pd.read_sql_query(query, cnxn, params=(est1, lig2))
        if not dados.empty:
            if len(dados) == 4: # INDICA EQUIPAMENTO EXCEPCIONAL (CSI, CSE) com 2 trafos ou similar
                return 'bay_bypass_' + 'eqp_except'
            else:
                return 'bay_prin'

def pega_tensoes(ido, tp_eqp, base='INBOUND'):
    query = f"""
                SELECT eq.vbpr, eq.vbse, eq.vbte 
                from {tp_eqp} as eq 
                INNER JOIN eqp ON (eqp.eqp_id = eq.eqp_id and eqp.tpeqp_id = eq.tpeqp_id) 
                where eqp.ido_ons = ?
            """ if tp_eqp.upper() == 'TR3' else  f"""
                                            SELECT eq.vbpr, eq.vbse 
                                            from {tp_eqp} as eq 
                                            INNER JOIN eqp ON (eqp.eqp_id = eq.eqp_id and eqp.tpeqp_id = eq.tpeqp_id) 
                                            where eqp.ido_ons = ?
                                        """

    cnxn, prefix = abrir_cnxn(base)
    dados = pd.read_sql_query(query, cnxn, params=(ido))
    cnxn.close
    if not dados.empty:
        return dados
    else:
        return None
    

def busca_cnc_conectados(est1, lig2, ido, base='INBOUND', linha=None):
    query = """
            SELECT l.eqp_id, 
            l.tpeqp_id,
            eqp.fameqp_id,
            cnc.tpeqp_id_assoc, 
            cnc.eqp_id_assoc, 
            eqp.ido_ons as ido, 
            eqp.cod_numoperacionalons as nopo,
            eqp.est_id_1 as est1,
            eqp.est_id_2 as est2,
            l.lig_id as lig1,
                (SELECT TOP 1 lig.lig_id 
                    from bdt.lig as lig 
                    where lig.eqp_id = l.eqp_id and lig.lig_id <> l.lig_id 
                ) as lig2   
        from bdt.lig as l 
            INNER JOIN eqp ON (l.eqp_id = eqp.eqp_id and l.tpeqp_id = eqp.tpeqp_id) 
            LEFT OUTER JOIN cnc ON (cnc.eqp_id=eqp.eqp_id)
        where l.est_id = ? and l.lig_id = ? and eqp.ido_ons <> ?
    """
    cnxn, prefix = abrir_cnxn(base)
    dados = pd.read_sql_query(query, cnxn, params=(est1, lig2, ido))
    
    if ido == 'PRBTV_138_CHL1':
        import inspect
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

    
def tp_arranjo(ido, base='INBOUND'):
    query = """
            SELECT est.arranjo_id as tipo from est WHERE est_id=
            (SELECT est_id_1 from eqp where eqp.ido_ons = ?)
    """
    cnxn, prefix = abrir_cnxn(base)
    tipo = pd.read_sql_query(query, cnxn, params=ido)
    cnxn.close

    return tipo.loc[0, 'tipo'].strip()  # ou tipo.at[0, 'tipo']
def pega_dados_uge(ido, base='INBOUND'):
    query = """
        SELECT uge.potefe 
        FROM uge INNER JOIN eqp ON (uge.eqp_id = eqp.eqp_id and uge.tpeqp_id = eqp.tpeqp_id) 
        WHERE eqp.ido_ons= ? 
    """
    cnxn, prefix = abrir_cnxn(base)
    potencia = pd.read_sql_query(query, cnxn, params=ido)
    cnxn.close

    return potencia

def pega_tipo_sba(ido, base='INBOUND'):
    query = """
        SELECT sba.tipo  
        FROM sba INNER JOIN eqp ON (sba.eqp_id = eqp.eqp_id and sba.tpeqp_id = eqp.tpeqp_id) 
        WHERE eqp.ido_ons= ? 
    """
    cnxn, prefix = abrir_cnxn(base)
    tipo = pd.read_sql_query(query, cnxn, params=ido)
    # print(tipo)
    cnxn.close

    return tipo.loc[0, 'tipo']

def conta_chaves(tp_eqp_assoc, eqp_id_assoc, est1, base='INBOUND'):
    query = """
            SELECT c.eqp_id 
            from cnc as c 
            INNER join eqp e ON e.eqp_id = c.eqp_id and e.tpeqp_id = c.tpeqp_id and e.est_id_1 = ?
            WHERE  c.eqp_id_assoc = ? and c.tpeqp_id_assoc = ? and c.tpconec_id = 'CH'
    """
    cnxn, prefix = abrir_cnxn(base)
    chaves = pd.read_sql_query(query, cnxn, params=( est1, eqp_id_assoc, tp_eqp_assoc))
    n_chaves = len(chaves)
    cnxn.close

    return n_chaves


def isolar_instalacoes(df):
    return df[['ins1_id', 'ins1_ido_ins', 'Nome_Ins1', 'Nomedescritivo_Ins1', 'Age_Prin_Ins1', 'ins1_x', 'ins1_y']].drop_duplicates()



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
    return df[df['tpeqp_id'] == 'LTR'][['eqp_id', 'ido_eqp', 'ins1_x', 'ins1_y', 'ins2_x', 'ins2_y', 'est1_id' , 'est2_id', 'est1_vn','Tipo Malha']].drop_duplicates()

# Função para isolar transformadores 2 enrolamento por instalação e estação
def isolar_transformadores2(df, tamanho_circulo, offset_est=6):
    transformadores2 = []
    for _, row in df[df['tpeqp_id'].str.startswith('TR2')].iterrows():
        ins1_id = row['ins1_id']
        est1_x, est1_y = row['ins1_x'], row['ins1_y']
        est2_x, est2_y = est1_x + offset_est * tamanho_circulo, est1_y
        transformadores2.append([row['eqp_id'], row['ido_eqp'], est1_x, est1_y, est2_x, est2_y])
    return pd.DataFrame(transformadores2, columns=['eqp_id', 'ido_eqp', 'est1_id', 'est1_x', 'est1_y', 'est1_vn',  'est2_x', 'est2_vn', 'est2_y', '[Tipo Malha]'])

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
                        e.util_id LIKE ('%T%') AND 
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
    cnxn, prefix = abrir_cnxn(base)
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

