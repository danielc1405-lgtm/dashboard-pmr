import os
import re
import sys
import json
import time
import zipfile
import datetime
import traceback
import urllib.parse
import statistics
import unicodedata
import requests
from playwright.sync_api import sync_playwright
import gspread
from google.oauth2.service_account import Credentials

SHEET_ID = "10jrOsS054n0atMk8GxQilkXqm6LjsnrwPOZnSx8iDek"
INPART_LOGIN_URL = "https://inpart.audatex.com.mx/AudaPartsSite/"
INPART_SEARCH_URL = "https://inpart.audatex.com.mx/AudaPartsWebApp/frmQuotationSupplierSearch.aspx"

HOJA_INPART = "BD_COTIZACIONES_INPART"

ENCABEZADOS_INPART = [
    "ID_Cotizacion", "Fecha_Extraccion", "No_Cotizacion", "Siniestro",
    "Marca", "Vehiculo", "Modelo_Ano", "VIN", "Alerta_VIN", "Tiene_Fotos",
    "Taller", "Ciudad", "Estado", "Partida_Idx", "PartNumber", "Part_Serial",
    "Descripcion_Portal", "Tipos_Disponibles", "Busqueda_Sugerida",
    "Precio_Original", "Precio_Generica", "Precio_Usada", "Precio_Historial",
    "Flete_Estimado", "Fuente_Seleccionada", "Tipo_Cotizar", "Dias_Entrega",
    "Costo_Base", "Margen_Pct", "Precio_Sugerido", "Precio_Minimo",
    "Precio_Libre", "Precio_Final_Enviar", "Link_Referencia",
    "Validar_Envio", "Estatus_Cotizacion"
]

# Códigos internos exactos del portal Inpart
RAZON_COSTO_SUPERIOR = "111277"   # Mi Costo es Superior al Solicitado
RAZON_SIN_INVENTARIO = "112456"   # Sin Inventario
RAZON_NO_COTIZAR = "111276"       # No Cotizar

MAPA_DIAS_INPART = {
    1: "1", 2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7", 8: "8", 9: "9",
    10: "10", 11: "11", 12: "12", 13: "13", 14: "14", 15: "15", 20: "20",
    25: "101", 30: "41", 35: "121", 40: "102"
}

MARCAS_ASIATICAS_20D_DEFAULT = {
    "MG", "ROVER/MG", "SAIC", "CHIREY", "CHERY", "OMODA", "JAECOO",
    "CHANGAN", "JAC", "BYD", "GWM", "HAVAL", "ORA", "TANK", "POER",
    "GEELY", "BAIC", "GAC", "JETOUR", "DFSK", "DONGFENG", "FAW",
    "BESTUNE", "MAXUS", "SOUEAST", "SEV", "FOTON", "JMC", "KAIYI", "EXEED"
}

WMI_MARCAS = {
    "LSJ": {"MG", "ROVER", "ROVER/MG", "SAIC"},
    "LVV": {"CHIREY", "CHERY", "OMODA", "JAECOO"},
    "LS4": {"CHANGAN"}, "LS5": {"CHANGAN"}, "LS6": {"CHANGAN"}, "LSY": {"CHANGAN"},
    "LJ1": {"JAC"}, "L1N": {"JAC"},
    "LC0": {"BYD"}, "LGX": {"BYD"},
    "LGW": {"GWM", "HAVAL", "ORA", "TANK", "POER"},
    "LB3": {"GEELY"}, "L6T": {"GEELY"},
    "LNB": {"BAIC"}, "LBA": {"BAIC"},
    "LMG": {"GAC", "DODGE"},
    "LZW": {"CHEVROLET", "GM"},
    "LSG": {"CHEVROLET", "BUICK", "GM"},
    "LVS": {"FORD"},
    "LJD": {"KIA", "DONGFENG", "DFSK"},
    "LBE": {"HYUNDAI", "DODGE"},
    "L6F": {"MAXUS", "CHEVROLET"},
    "LSF": {"MAXUS", "MG", "SAIC"},
    "LFP": {"FAW", "BESTUNE"},
    "LV2": {"JETOUR", "CHIREY"},
    "L7Z": {"JMC", "FORD"},
    "LE4": {"MERCEDES", "MERCEDES-BENZ"},
    "LFM": {"TOYOTA"}, "LVG": {"TOYOTA"},
    "LHG": {"HONDA"}, "LVH": {"HONDA"},
    "3KP": {"KIA"}, "KNA": {"KIA"}, "KND": {"KIA"}, "5XY": {"KIA"}, "MZB": {"KIA"},
    "KMH": {"HYUNDAI"}, "KM8": {"HYUNDAI"}, "5NP": {"HYUNDAI"}, "3H3": {"HYUNDAI"}, "MAL": {"HYUNDAI"},
    "3N1": {"NISSAN"}, "3N6": {"NISSAN"}, "3N8": {"NISSAN"}, "JN1": {"NISSAN"}, "JN8": {"NISSAN"},
    "1N4": {"NISSAN"}, "5N1": {"NISSAN"}, "MNT": {"NISSAN"}, "MDH": {"NISSAN"},
    "JTD": {"TOYOTA"}, "JTE": {"TOYOTA"}, "JTK": {"TOYOTA"}, "JTM": {"TOYOTA"},
    "3TM": {"TOYOTA"}, "3TY": {"TOYOTA"}, "4T1": {"TOYOTA"}, "5TD": {"TOYOTA"},
    "MR0": {"TOYOTA"}, "MHF": {"TOYOTA"}, "8AJ": {"TOYOTA"}, "2T1": {"TOYOTA"},
    "3HG": {"HONDA"}, "3CZ": {"HONDA"}, "JHM": {"HONDA"}, "1HG": {"HONDA"}, "2HG": {"HONDA"},
    "5J6": {"HONDA"}, "MLH": {"HONDA"}, "19X": {"HONDA"},
    "3MZ": {"MAZDA"}, "JM1": {"MAZDA"}, "JM3": {"MAZDA"}, "MM0": {"MAZDA"},
    "JS2": {"SUZUKI"}, "JS3": {"SUZUKI"}, "MA3": {"SUZUKI"}, "TSM": {"SUZUKI"}, "MHY": {"SUZUKI"},
    "JMB": {"MITSUBISHI"}, "MMB": {"MITSUBISHI"}, "ML3": {"MITSUBISHI"}, "JA4": {"MITSUBISHI"},
    "JF1": {"SUBARU"}, "JF2": {"SUBARU"},
    "3VW": {"VOLKSWAGEN", "VW"}, "WVW": {"VOLKSWAGEN", "VW"}, "9BW": {"VOLKSWAGEN", "VW"},
    "WV1": {"VOLKSWAGEN", "VW"}, "8AW": {"VOLKSWAGEN", "VW"}, "MEX": {"VOLKSWAGEN", "VW"},
    "1FA": {"FORD"}, "1FM": {"FORD"}, "1FT": {"FORD"}, "3FA": {"FORD"}, "3FM": {"FORD"},
    "WF0": {"FORD"}, "MAJ": {"FORD"}, "9BF": {"FORD"},
    "1G1": {"CHEVROLET", "GM"}, "3G1": {"CHEVROLET", "GM"}, "3GC": {"CHEVROLET", "GM"},
    "3GN": {"CHEVROLET", "GM"}, "KL1": {"CHEVROLET", "GM"}, "KL8": {"CHEVROLET", "GM"},
    "MA6": {"CHEVROLET", "GM"}, "9BG": {"CHEVROLET", "GM"},
    "1C4": {"JEEP", "DODGE", "CHRYSLER"}, "2C3": {"DODGE", "CHRYSLER"},
    "3C4": {"DODGE", "JEEP", "FIAT"}, "3C6": {"RAM", "DODGE"}, "3D4": {"DODGE"},
    "ZAC": {"JEEP", "FIAT", "DODGE"}, "9BD": {"FIAT", "RAM"},
    "MEE": {"RENAULT"}, "VF1": {"RENAULT"}, "93Y": {"RENAULT"}, "8A1": {"RENAULT"}, "9FB": {"RENAULT"},
    "VF3": {"PEUGEOT"}, "VR3": {"PEUGEOT"}, "8AD": {"PEUGEOT"},
    "VSS": {"SEAT", "CUPRA"},
    "WAU": {"AUDI"}, "WA1": {"AUDI"},
    "WBA": {"BMW"}, "3MW": {"BMW"}, "5UX": {"BMW"},
    "WDD": {"MERCEDES", "MERCEDES-BENZ"}, "W1K": {"MERCEDES", "MERCEDES-BENZ"}, "3MB": {"MERCEDES", "MERCEDES-BENZ"}
}

MAPA_ANO_VIN = {
    "A": 2010, "B": 2011, "C": 2012, "D": 2013, "E": 2014, "F": 2015,
    "G": 2016, "H": 2017, "J": 2018, "K": 2019, "L": 2020, "M": 2021,
    "N": 2022, "P": 2023, "R": 2024, "S": 2025, "T": 2026, "V": 2027,
    "W": 2028, "X": 2029, "Y": 2030, "9": 2009, "8": 2008, "7": 2007, "6": 2006
}

DICCIONARIO_BASE = {
    "FACIA": "FASCIA",
    "DEL.": "DELANTERA", "DEL": "DELANTERA", "DL.": "DELANTERA", "DL": "DELANTERA",
    "TRA.": "TRASERA", "TRA": "TRASERA", "TRAS.": "TRASERA", "TRAS": "TRASERA",
    "IZQ.": "IZQUIERDA", "IZQ": "IZQUIERDA",
    "DER.": "DERECHA", "DER": "DERECHA", "D.": "DERECHA",
    "SOP.": "SOPORTE", "SOP": "SOPORTE",
    "CEN.": "CENTRAL", "CEN": "CENTRAL",
    "SUP.": "SUPERIOR", "SUP": "SUPERIOR", "SP.": "SUPERIOR", "SP": "SUPERIOR",
    "INF.": "INFERIOR", "INF": "INFERIOR",
    "EXT.": "EXTERIOR", "EXT": "EXTERIOR",
    "INT.": "INTERIOR", "INT": "INTERIOR",
    "PTA.": "PUERTA", "PTA": "PUERTA", "PUER.": "PUERTA", "PUER": "PUERTA",
    "SALP.": "SALPICADERA", "SALP": "SALPICADERA",
    "MOLD.": "MOLDURA", "MOLD": "MOLDURA",
    "ANTIN.": "ANTINIEBLA", "ANTIN": "ANTINIEBLA",
    "BISAG.": "BISAGRA", "BISAG": "BISAGRA",
    "REC.": "RECUBRIMIENTO", "REC": "RECUBRIMIENTO",
    "BRAZ.": "BRAZO", "BRAZ": "BRAZO",
    "SUSP.": "SUSPENSION", "SUSP": "SUSPENSION",
    "ABSORBED.": "ABSORBEDOR", "ABSORB.": "ABSORBEDOR", "ABSORVEDOR": "ABSORBEDOR",
    "DIRECC.": "DIRECCIONAL", "DIRECC": "DIRECCIONAL",
    "LIMPIAPARAB.": "LIMPIAPARABRISAS", "TRAVES.": "TRAVESANO",
    "FRONT.": "FRONTAL", "EMBL.": "EMBLEMA",
    "CERRAD.": "CERRADURA", "REG.": "REGULADOR", "S/LLAVE": "SIN LLAVE"
}

PORTALES_DEFAULT = [
    {"nombre": "RADEC", "url": "radec.com.mx", "categoria": "GENERICA"},
    {"nombre": "MERCADO LIBRE", "url": "mercadolibre.com.mx", "categoria": "TODAS"},
    {"nombre": "EBAY MOTORS", "url": "ebay.com", "categoria": "SEMINUEVA"},
    {"nombre": "PARTSOUQ", "url": "partsouq.com", "categoria": "ORIGINAL"}
]


def parse_monto_seguro(val):
    try:
        return float(str(val or "0").replace('$', '').replace(',', '').strip() or 0)
    except Exception:
        return 0.0


def sin_acentos(txt):
    s = unicodedata.normalize("NFD", str(txt or ""))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def normalizar_texto(txt):
    return re.sub(r'\s+', ' ', sin_acentos(txt).strip().upper())


def valor_dias_inpart(dias):
    try:
        d_int = int(float(str(dias).strip()))
    except Exception:
        d_int = 7
    if d_int in MAPA_DIAS_INPART:
        return MAPA_DIAS_INPART[d_int]
    disponibles = sorted(MAPA_DIAS_INPART.keys())
    elegido = min(disponibles, key=lambda x: abs(x - d_int))
    return MAPA_DIAS_INPART[elegido]


def normalizar_pieza_match(desc_raw):
    txt = normalizar_texto(desc_raw)
    txt = re.sub(r'^OTROS\s+', '', txt)
    txt = re.sub(r'\.(?=[A-Z])', '. ', txt)
    palabras = re.sub(r'[^A-Z0-9\s\./]', ' ', txt).split()
    out = []
    for pal in palabras:
        p_s = pal.rstrip('.')
        if pal in ["I.", "I"]:
            out.append("IZQUIERDA")
        elif pal in ["D.", "D"]:
            out.append("DERECHA")
        elif pal in DICCIONARIO_BASE:
            if DICCIONARIO_BASE[pal]:
                out.append(DICCIONARIO_BASE[pal])
        elif p_s in DICCIONARIO_BASE:
            if DICCIONARIO_BASE[p_s]:
                out.append(DICCIONARIO_BASE[p_s])
        elif p_s:
            out.append(p_s)
    return re.sub(r'\s+', ' ', " ".join(out)).strip()


def conectar_sheets():
    scopes = ['https://www.googleapis.com/auth/spreadsheets', 'https://www.googleapis.com/auth/drive']
    credenciales = Credentials.from_service_account_file('credentials.json', scopes=scopes)
    cliente = gspread.authorize(credenciales)
    return cliente.open_by_key(SHEET_ID)


def cargar_configuracion_inpart(doc):
    config = {
        "GNP_USER": "MX290679_1",
        "GNP_PASS": "inpart*79",
        "TC_USD": 20.50,
        "GEMINI_API_KEY": "",
        "GEMINI_USAR_SEARCH": False,
        "ESTADOS_EXCLUIDOS": ["DURANGO", "DGO"],
        "TALLERES_AUTOSURTIDO": {"MAZDA LAS TORRES"},
        "DICCIONARIO_EXTRA": {},
        "PORTALES_BUSQUEDA": [],
        "MARCAS_20_DIAS": set(MARCAS_ASIATICAS_20D_DEFAULT),
        "MARGEN_OBJETIVO_GNP": 65,
        "MARGEN_MINIMO_GNP": 35
    }
    try:
        ws_cfg = doc.worksheet("BD_CONFIG_BOTS")
        filas = ws_cfg.get_all_values()
        for f in filas[1:]:
            if len(f) >= 2:
                k, v = str(f[0]).strip().upper(), str(f[1]).strip()
                nota = str(f[2]).strip().upper() if len(f) >= 3 else "TODAS"
                if k in ("GNP_USER", "INPART_USER") and v:
                    config["GNP_USER"] = v
                elif k in ("GNP_PASS", "INPART_PASS") and v:
                    config["GNP_PASS"] = v
                elif k == "TC_USD" and v:
                    try: config["TC_USD"] = float(v)
                    except: pass
                elif k == "GEMINI_API_KEY" and v:
                    config["GEMINI_API_KEY"] = v
                elif k == "GEMINI_USAR_SEARCH" and v:
                    config["GEMINI_USAR_SEARCH"] = v.upper() in ["TRUE", "SI", "1", "VERDADERO"]
                elif k == "ESTADOS_EXCLUIDOS" and v:
                    config["ESTADOS_EXCLUIDOS"] = [x.strip().upper() for x in v.split(",") if x.strip()]
                elif k == "MARCAS_20_DIAS_GNP" and v:
                    config["MARCAS_20_DIAS"] = {x.strip().upper() for x in v.split(",") if x.strip()}
                elif k == "MARGEN_OBJETIVO_GNP" and v:
                    try: config["MARGEN_OBJETIVO_GNP"] = int(float(v))
                    except: pass
                elif k == "MARGEN_MINIMO_GNP" and v:
                    try: config["MARGEN_MINIMO_GNP"] = int(float(v))
                    except: pass
                elif k.startswith("ABREV_") and v:
                    config["DICCIONARIO_EXTRA"][k.replace("ABREV_", "").strip()] = v.upper()
                elif k.startswith("PORTAL_") and v:
                    config["PORTALES_BUSQUEDA"].append({
                        "nombre": k.replace("PORTAL_", "").strip(),
                        "url": v.lower().strip(),
                        "categoria": nota
                    })
    except Exception:
        pass

    if not config["PORTALES_BUSQUEDA"]:
        config["PORTALES_BUSQUEDA"] = PORTALES_DEFAULT

    try:
        ws_t = doc.worksheet("BD_TALLERES")
        datos_t = ws_t.get_all_values()
        if len(datos_t) > 1:
            for r_t in datos_t[1:]:
                fila_str = " ".join([str(c).upper() for c in r_t])
                nombre_t = str(r_t[0]).strip().upper() if r_t else ""
                if len(nombre_t) >= 4 and any(k in fila_str for k in ["AUTO SURTIDO", "AUTOSURTIDO", "AUTO SERVICIO", "AUTOSERVICIO"]):
                    config["TALLERES_AUTOSURTIDO"].add(nombre_t)
    except Exception:
        pass

    return config


def obtener_ws_inpart(doc):
    try:
        ws = doc.worksheet(HOJA_INPART)
        enc = ws.row_values(1)
        if not enc or len(enc) != len(ENCABEZADOS_INPART):
            ws.update(range_name='A1', values=[ENCABEZADOS_INPART], value_input_option='USER_ENTERED')
    except Exception:
        ws = doc.add_worksheet(title=HOJA_INPART, rows=1000, cols=len(ENCABEZADOS_INPART))
        ws.append_row(ENCABEZADOS_INPART, value_input_option='USER_ENTERED')
    return ws


def es_siniestro_excluido(ciudad, estado, taller, cfg):
    t_up = normalizar_texto(taller)
    c_up = normalizar_texto(ciudad)
    e_up = normalizar_texto(estado)
    loc_up = f"{c_up} {e_up}"

    for est_ex in cfg.get("ESTADOS_EXCLUIDOS", ["DURANGO", "DGO"]):
        if est_ex and (re.search(rf'\b{re.escape(est_ex)}\b', loc_up) or f"({est_ex})" in t_up):
            return True, f"Plaza excluida ({c_up or e_up})"

    if len(t_up) >= 4:
        for t_auto in cfg.get("TALLERES_AUTOSURTIDO", set()):
            if len(t_auto) >= 4 and (t_up == t_auto or t_auto in t_up or (len(t_up) >= 8 and t_up in t_auto)):
                return True, f"Taller Auto Surtido ({t_up})"

    return False, ""


def es_pieza_convenio_excluida(desc_raw):
    d = normalizar_texto(desc_raw)
    if "PARABRISAS" in d and "LIMPIA" not in d and "TOLVA" not in d and "DEPOSITO" not in d:
        return True
    if re.search(r'\bLLANTA\b|\bLLANTAS\b|\bNEUMATICO\b', d):
        return True
    return False


def limpiar_modelo_inpart(marca, descripcion_veh, modelo_campo):
    base = normalizar_texto(modelo_campo)
    desc = normalizar_texto(descripcion_veh)
    m = normalizar_texto(marca)

    if not base and desc:
        partes_slash = [p.strip() for p in desc.split("/") if p.strip()]
        base = partes_slash[1] if len(partes_slash) >= 2 else desc

    if "NUEVO J" in base or "JETTA" in base:
        return "JETTA"

    base = re.sub(r'\([^\)]*\)', ' ', base)
    base = re.sub(r'\b(CX|CR|HR|BR|MX|RX|NX|UX|GX|LX|GLC|GLE|GLA|GLB)\s*[\-\s]?\s*([0-9A-Z]{1,3})\b', r'\1-\2', base)
    base = re.sub(r'\b([FS])\s*[\-\s]?\s*(10|150|250|350|450|550)\b', r'\1-\2', base)
    base = re.sub(r'[^A-Z0-9\-\s]', ' ', base)
    if m:
        base = re.sub(rf'\b{re.escape(m)}\b', ' ', base)

    modelos_cortos = {"2", "3", "5", "6", "K3", "K4", "K5", "A1", "A3", "A4", "Q2", "Q3", "Q5", "X1", "X3", "X5", "MG", "GT", "ZS", "HS", "RX5", "J7", "T6", "T8", "X70"}
    palabras = [w for w in base.split() if len(w) >= 3 or w in modelos_cortos]
    return palabras[0] if palabras else ""


def validar_vin_candado(vin_raw, armadora_raw, marca_raw, modelo_limpio, ano_modelo_raw, ano_fab_raw, cfg):
    vin = re.sub(r'[^A-Z0-9]', '', normalizar_texto(vin_raw))
    marca_cat = normalizar_texto(armadora_raw or marca_raw)
    if "/" in marca_cat:
        tokens_marca_cat = {t.strip() for t in marca_cat.split("/") if t.strip()}
    else:
        tokens_marca_cat = {marca_cat} if marca_cat else set()
    if marca_raw:
        tokens_marca_cat.add(normalizar_texto(marca_raw))

    marcas_20d = cfg.get("MARCAS_20_DIAS", MARCAS_ASIATICAS_20D_DEFAULT)
    es_asiatico = any(t in marcas_20d for t in tokens_marca_cat) or (len(vin) >= 1 and vin[0] == "L")

    if len(vin) >= 3 and vin[:3] in {"LZW", "LSG", "LVS"} and any(m in tokens_marca_cat for m in {"CHEVROLET", "FORD", "BUICK", "GM"}):
        es_asiatico = False

    if len(vin) != 17 or any(c in vin for c in "IOQ"):
        return False, f"⚠️ REVISAR FOTOS: VIN inválido o incompleto ('{vin_raw}')", es_asiatico

    wmi = vin[:3]
    char_ano = vin[9]
    ano_vin = MAPA_ANO_VIN.get(char_ano)
    try:
        ano_cat = int(re.sub(r'[^0-9]', '', str(ano_modelo_raw or ""))[:4])
    except Exception:
        ano_cat = 0
    try:
        ano_fab = int(re.sub(r'[^0-9]', '', str(ano_fab_raw or ""))[:4])
    except Exception:
        ano_fab = 0

    if ano_vin and ano_cat:
        if ano_vin != ano_cat and ano_vin != ano_fab:
            return False, f"⚠️ REVISAR FOTOS: Catálogo dice año {ano_cat}, pero VIN ({vin}) corresponde a {ano_vin}", es_asiatico

    marcas_wmi = WMI_MARCAS.get(wmi)
    wmi_txt = "/".join(sorted(marcas_wmi)) if marcas_wmi else "NO_EN_TABLA"
    if marcas_wmi:
        coincide_marca = False
        for mc in tokens_marca_cat:
            if any(mc == mw or mc in mw or mw in mc for mw in marcas_wmi):
                coincide_marca = True
                break
        if not coincide_marca:
            return False, f"⚠️ REVISAR FOTOS: Catálogo dice '{marca_cat}', pero VIN {wmi}... corresponde a {wmi_txt}", True
        if any(mw in marcas_20d for mw in marcas_wmi):
            es_asiatico = True
    else:
        if vin.startswith("L"):
            return False, f"⚠️ REVISAR FOTOS: VIN asiático/chino ({wmi}...) no verificado contra catálogo '{marca_cat} {modelo_limpio}'", True

    nhtsa_resumen = "N/A"
    try:
        resp = requests.get(f"https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/{vin}?format=json", timeout=6)
        if resp.status_code == 200:
            res_list = resp.json().get("Results", [])
            if res_list:
                r0 = res_list[0]
                make_api = normalizar_texto(r0.get("Make", ""))
                model_api = normalizar_texto(r0.get("Model", ""))
                year_api = normalizar_texto(r0.get("ModelYear", ""))
                if make_api or model_api:
                    nhtsa_resumen = f"{make_api} {model_api} {year_api}".strip()

                if make_api and tokens_marca_cat:
                    coincide_api = any(mc in make_api or make_api in mc for mc in tokens_marca_cat)
                    if not coincide_api:
                        alias_ok = (
                            ("VW" in tokens_marca_cat and "VOLKSWAGEN" in make_api) or
                            ("MG" in make_api and any("MG" in t for t in tokens_marca_cat)) or
                            ("GENERAL MOTORS" in make_api and "CHEVROLET" in tokens_marca_cat) or
                            ("CHERY" in make_api and "CHIREY" in tokens_marca_cat)
                        )
                        if not alias_ok:
                            return False, f"⚠️ REVISAR FOTOS: Catálogo dice '{marca_cat}', NHTSA indica '{nhtsa_resumen}'", es_asiatico

                if model_api and modelo_limpio and len(modelo_limpio) >= 3:
                    m_api_c = model_api.replace("-", "")
                    m_cat_c = modelo_limpio.replace("-", "")
                    if m_cat_c not in m_api_c and m_api_c not in m_cat_c:
                        equivalentes = [
                            {"VERSA", "TIIDA", "SUNNY", "ALMERA"},
                            {"SENTRA", "SYLPHY", "PULSAR"},
                            {"VENTO", "POLO", "VIRTUS"},
                            {"JETTA", "BORA", "SAGITAR"},
                            {"AVEO", "SAIL", "SONIC", "KALOS"},
                            {"MARCH", "MICRA"},
                            {"ATTITUDE", "MIRAGE", "G4"},
                            {"KWID", "CLIMBER"},
                            {"RIO", "PRIDE", "K2"},
                            {"FORTE", "CERATO", "K3"},
                            {"ONIX", "PRISMA", "CAVALIER"},
                            {"TRACKER", "TRAX"},
                            {"TAOS", "THARU"},
                            {"KICKS", "JUKE"}
                        ]
                        es_equiv = any(
                            any(e in m_cat_c for e in grp) and any(e in m_api_c for e in grp)
                            for grp in equivalentes
                        )
                        if not es_equiv:
                            return False, f"⚠️ REVISAR FOTOS: Catálogo dice '{modelo_limpio}', pero VIN corresponde a '{nhtsa_resumen}'", es_asiatico
    except Exception:
        pass

    detalle_ok = f"OK - VIN VALIDADO (WMI:{wmi}={wmi_txt} | Año:{ano_vin or 'N/A'} | NHTSA:{nhtsa_resumen})"
    return True, detalle_ok, es_asiatico


def expandir_descripcion(desc_raw, marca, modelo_limpio, ano, dicc_extra=None):
    frase = normalizar_pieza_match(desc_raw)
    if dicc_extra:
        for k, v in dicc_extra.items():
            if k in frase:
                frase = frase.replace(k, v)
    marca_clean = normalizar_texto(marca)
    mod_clean = normalizar_texto(modelo_limpio)
    if marca_clean and frase.endswith(f"{marca_clean} {mod_clean}".strip()):
        return f"{frase} {ano}".strip()
    return re.sub(r'\s+', ' ', f"{frase} {marca_clean} {mod_clean} {ano}").strip()


def estimar_flete(descripcion, ciudad, estado):
    loc_str = f"{ciudad} {estado}".upper()
    if any(k in loc_str for k in ["MONTERREY", "APODACA", "SAN NICOLAS", "GUADALUPE", "SANTA CATARINA", "ESCOBEDO", "SAN PEDRO", "NUEVO LEON"]):
        return 0.0
    es_reg = any(k in loc_str for k in ["SALTILLO", "REYNOSA", "MATAMOROS", "NUEVO LAREDO", "TORREON", "TAMPICO", "CIUDAD VICTORIA", "CD VICTORIA", "COAHUILA", "TAMAULIPAS", "SAN LUIS"])
    d = str(descripcion).upper()
    if any(k in d for k in ["COFRE", "PUERTA", "QUINTA", "CAJUELA", "COSTADO", "PUENTE", "PARABRISAS", "MEDALLON"]):
        return 750.0 if es_reg else 1200.0
    elif any(k in d for k in ["FACIA", "FASCIA", "SALPICADERA", "FARO", "RADIADOR", "CONDENSADOR", "PARRILLA", "ALMA", "MARCO"]):
        return 450.0 if es_reg else 650.0
    else:
        return 300.0 if es_reg else 380.0


def cargar_mapa_historial_completo(doc):
    registros = []
    for nombre_h in ["BD_UNIFICADA", "BD_HISTORICO"]:
        try:
            ws = doc.worksheet(nombre_h)
            datos = ws.get_all_values()
            if len(datos) <= 1:
                continue
            headers = [str(h).strip().upper() for h in datos[0]]
            i_pza = next((i for i, h in enumerate(headers) if "DESCRIP" in h or "REFAC" in h or "PIEZA" in h), -1)
            i_mod = next((i for i, h in enumerate(headers) if "MODELO" in h or "VEH" in h), -1)
            i_pre = next((i for i, h in enumerate(headers) if "PRECIO" in h or "COSTO" in h), -1)
            if i_pza >= 0 and i_pre >= 0 and i_mod >= 0:
                for r in datos[1:]:
                    if len(r) > max(i_pza, i_pre, i_mod):
                        val = parse_monto_seguro(r[i_pre])
                        if val > 100:
                            p_norm = normalizar_pieza_match(r[i_pza])
                            m_txt = normalizar_texto(r[i_mod])
                            if p_norm and m_txt:
                                registros.append((p_norm, m_txt, val))
        except Exception:
            pass

    for hoja_cot, idx_pza, idx_veh, idx_costo in [("BD_COTIZACIONES", 14, 5, 23), (HOJA_INPART, 16, 5, 27)]:
        try:
            ws_c = doc.worksheet(hoja_cot)
            datos_c = ws_c.get_all_values()
            if len(datos_c) > 1:
                for r in datos_c[1:]:
                    if len(r) > max(idx_pza, idx_veh, idx_costo):
                        costo_b = parse_monto_seguro(r[idx_costo])
                        if costo_b > 100:
                            p_norm = normalizar_pieza_match(r[idx_pza])
                            m_txt = normalizar_texto(r[idx_veh])
                            if p_norm and m_txt:
                                registros.append((p_norm, m_txt, costo_b))
        except Exception:
            pass
    return registros


def buscar_en_historial(registros_hist, desc_raw, modelo_limpio):
    if not registros_hist or not modelo_limpio or not desc_raw:
        return 0.0
    mod_up = normalizar_texto(modelo_limpio)
    mod_sin_guion = mod_up.replace("-", "")
    pat_mod = re.compile(rf'(?<![A-Z0-9]){re.escape(mod_up)}(?![A-Z0-9])')
    pat_mod_ng = re.compile(rf'(?<![A-Z0-9]){re.escape(mod_sin_guion)}(?![A-Z0-9])')

    d_norm = normalizar_pieza_match(desc_raw)
    stop = {"DE", "LA", "EL", "LOS", "LAS", "PARA", "CON", "SIN", "EN", "Y", "O"}
    tokens_busq = {t for t in d_norm.split() if len(t) >= 2 and t not in stop}

    precios_exactos, precios_similares = [], []
    for p_norm, m_txt, val in registros_hist:
        m_clean = m_txt.replace("-", "")
        if not (pat_mod.search(m_txt) or pat_mod_ng.search(m_clean)):
            continue
        if d_norm == p_norm:
            precios_exactos.append(val)
        elif tokens_busq:
            tokens_hist = {t for t in p_norm.split() if len(t) >= 2 and t not in stop}
            if tokens_hist:
                score = len(tokens_busq.intersection(tokens_hist)) / max(len(tokens_busq), len(tokens_hist))
                if score >= 0.75:
                    precios_similares.append(val)

    if precios_exactos:
        return round(statistics.median(precios_exactos))
    if precios_similares:
        return round(statistics.median(precios_similares))
    return 0.0


def descubrir_modelos_gemini(gemini_key):
    preferidos = [
        "gemini-flash-lite-latest",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.1-flash-lite-preview",
        "gemini-2.5-flash-lite",
        "gemini-flash-latest",
        "gemma-4-31b-it",
        "gemma-4-26b-a4b-it",
        "gemma-3-27b-it",
        "gemini-2.0-flash-lite",
        "gemini-2.0-flash"
    ]
    if not gemini_key:
        return []
    try:
        r = requests.get(f"https://generativelanguage.googleapis.com/v1beta/models?key={gemini_key}", timeout=12)
        if r.status_code == 200:
            modelos_api = []
            palabras_excluir = [
                "tts", "audio", "image", "imagen", "veo", "embedding", "aqa",
                "robotics", "computer", "learnlm", "thinking", "live",
                "transcribe", "omni", "nano-banana", "lyria", "customtools",
                "gemini-4-", "pro-latest", "3.1-pro", "2.5-pro"
            ]
            for m in r.json().get("models", []):
                if "generateContent" in m.get("supportedGenerationMethods", []):
                    nom = m.get("name", "").replace("models/", "")
                    if ("gemini" in nom or "gemma-4" in nom or "gemma-3" in nom) and not any(ex in nom.lower() for ex in palabras_excluir):
                        modelos_api.append(nom)
            ordenados = [p for p in preferidos if p in modelos_api]
            for m_rest in modelos_api:
                if m_rest not in ordenados:
                    ordenados.append(m_rest)
            return ordenados[:8]
    except Exception:
        pass
    return preferidos[:6]


def cotizar_lote_con_gemini_ai(marca, modelo, ano, vin, lista_partidas_query, tc_usd, gemini_key, portales_cfg, estado_ia=None):
    resultados_ia = {}
    if not gemini_key:
        return resultados_ia

    if estado_ia is None:
        estado_ia = {"modelos": None, "agotados_429": set()}
    if estado_ia.get("modelos") is None:
        estado_ia["modelos"] = descubrir_modelos_gemini(gemini_key)

    modelos_disponibles = [m for m in estado_ia["modelos"] if m not in estado_ia["agotados_429"]]
    if not modelos_disponibles:
        return resultados_ia

    lista_portales_txt = ", ".join([f"{p['nombre']} ({p['url']})" for p in portales_cfg])

    for i in range(0, len(lista_partidas_query), 8):
        lote = lista_partidas_query[i:i+8]
        if i > 0:
            time.sleep(1.5)

        lineas_prompt = "\n".join([
            f"- ID {item['idx']}: {item['q']} | Desc Portal: {item['desc']} | PartNumber Ref: {item['part_number'] or 'N/A'}"
            for item in lote
        ])
        prompt = (
            f"Actúa como cotizador senior de refacciones automotrices de colisión en México para GNP.\n"
            f"Vehículo: {marca} {modelo} (Año {ano}) | VIN: {vin}\n"
            f"Tipo de cambio USD/MXN: {tc_usd} | Referencias: {lista_portales_txt}.\n"
            f"IMPORTANTE: Si el PartNumber de referencia no corresponde a {marca} {modelo} (pasa en catálogos genéricos de aseguradora), "
            f"ignora el PartNumber y cotiza usando la descripción real para {marca} {modelo} {ano}.\n\n"
            f"Devuelve precios de costo real de mercado en MXN (enteros > 0):\n"
            f"- 'orig': Pieza ORIGINAL / OEM nueva.\n"
            f"- 'gen': Pieza GENÉRICA / Aftermarket nueva (Radec, TYC, Depo, Tong Yang). Si no existe genérica, pon 0.\n"
            f"- 'usada': Pieza USADA / SEMINUEVA en Mercado Libre o yonke.\n\n"
            f"Piezas:\n{lineas_prompt}\n\n"
            f"Responde ÚNICAMENTE con un arreglo JSON válido sin texto extra:\n"
            f'[{{"idx": numero_id, "orig": entero_mxn, "gen": entero_mxn, "usada": entero_mxn, "fuente": "RAD o ML o EB o AGEN"}}]'
        )

        exito_lote = False
        for mod_name in list(modelos_disponibles):
            if exito_lote or mod_name in estado_ia["agotados_429"]:
                continue
            for intento in range(1, 3):
                try:
                    url_gem = f"https://generativelanguage.googleapis.com/v1beta/models/{mod_name}:generateContent?key={gemini_key}"
                    payload = {
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": 0.2}
                    }
                    resp = requests.post(url_gem, json=payload, timeout=45)
                    if resp.status_code == 200:
                        cand = resp.json().get("candidates", [])
                        if cand:
                            txt = "".join([p.get("text", "") for p in cand[0].get("content", {}).get("parts", [])])
                            m_arr = re.search(r'\[.*\]', txt, re.DOTALL)
                            if m_arr:
                                arr_json = json.loads(m_arr.group(0))
                                cnt = 0
                                for obj in arr_json:
                                    idx_k = int(obj.get("idx", -1))
                                    o_v = round(float(obj.get("orig", 0) or 0))
                                    g_v = round(float(obj.get("gen", 0) or 0))
                                    u_v = round(float(obj.get("usada", 0) or 0))
                                    if o_v > 0 or g_v > 0 or u_v > 0:
                                        cnt += 1
                                    resultados_ia[idx_k] = {
                                        "orig": o_v, "gen": g_v, "usada": u_v,
                                        "fuente": str(obj.get("fuente", "ML")).upper()
                                    }
                                if cnt > 0:
                                    print(f"   ✅ [Capa 1 - IA]: {mod_name} cotizó {cnt}/{len(lote)} piezas.")
                                    exito_lote = True
                                    break
                    elif resp.status_code == 429:
                        estado_ia["agotados_429"].add(mod_name)
                        break
                    elif resp.status_code in (500, 502, 503, 504) and intento == 1:
                        time.sleep(4)
                        continue
                    else:
                        break
                except requests.exceptions.Timeout:
                    if intento == 1:
                        time.sleep(2)
                        continue
                    break
                except Exception:
                    break
    return resultados_ia


def buscar_mercadolibre_directo(page_buscador, query, marca, modelo, part_number=""):
    precios_orig, precios_gen, precios_usada = [], [], []
    link_orig, link_gen, link_usada = "", "", ""

    q_sin_ano = re.sub(r'\s+', ' ', re.sub(r'\b(19|20)\d{2}\b', '', query)).strip()
    intentos_q = []
    pn_clean = re.sub(r'\s+', '', str(part_number or "").strip())
    if len(pn_clean) >= 7:
        intentos_q.append(f"{pn_clean} {marca}")
    intentos_q.append(query)
    if q_sin_ano and q_sin_ano != query:
        intentos_q.append(q_sin_ano)

    mod_clean = normalizar_texto(modelo).replace("-", "")
    marca_clean = normalizar_texto(marca)

    for q_try in intentos_q:
        slug = re.sub(r'\s+', '-', re.sub(r'[^a-zA-Z0-9\s\-]', ' ', q_try).strip()).lower()
        url_ml = f"https://listado.mercadolibre.com.mx/{urllib.parse.quote(slug)}"
        try:
            page_buscador.goto(url_ml, timeout=15000, wait_until="domcontentloaded")
            time.sleep(1.2)
            items = page_buscador.evaluate("""
                () => {
                    const cards = Array.from(document.querySelectorAll('li.ui-search-layout__item, div.poly-card, div.ui-search-result__wrapper'));
                    const out = [];
                    for (const el of cards.slice(0, 16)) {
                        const tEl = el.querySelector('a.poly-component__title, h2.poly-box, h2.ui-search-item__title, h3.poly-component__title-wrapper a');
                        const aEl = el.querySelector('a.poly-component__title, a.ui-search-link, a[href*="mercadolibre.com.mx"]');
                        let pBox = el.querySelector('.poly-price__current, .ui-search-price__second-line');
                        let frac = pBox ? pBox.querySelector('.andes-money-amount__fraction') : null;
                        if (!frac) {
                            const fracs = Array.from(el.querySelectorAll('.andes-money-amount__fraction')).filter(f =>
                                !f.closest('.andes-money-amount--previous, .poly-price__installments, .ui-search-installments, s')
                            );
                            if (fracs.length > 0) frac = fracs[0];
                        }
                        const titulo = tEl ? tEl.textContent.replace(/\\s+/g, ' ').trim() : '';
                        const precioStr = frac ? frac.textContent.replace(/[^0-9]/g, '') : '';
                        const href = aEl ? aEl.href : '';
                        if (titulo && precioStr) {
                            out.push({ titulo, precio: parseInt(precioStr, 10) || 0, href });
                        }
                    }
                    return out;
                }
            """)
            if not items:
                continue

            for it in items:
                val = it.get("precio", 0)
                tit = normalizar_texto(it.get("titulo", ""))
                href = str(it.get("href", ""))
                if not (200 <= val <= 85000):
                    continue
                tit_ng = tit.replace("-", "")
                if mod_clean and len(mod_clean) >= 3 and mod_clean not in tit_ng and marca_clean not in tit_ng:
                    continue

                if any(k in tit for k in ["USADO", "USADA", "SEMINUEV", "YONKE"]):
                    precios_usada.append(val)
                    if not link_usada: link_usada = href
                elif any(k in tit for k in ["ORIGINAL", "OEM", "GENUIN", "AGENCIA"]) and not any(g in tit for g in ["TYC", "DEPO", "TONG YANG", "GENERICA", "RADEC"]):
                    precios_orig.append(val)
                    if not link_orig: link_orig = href
                else:
                    precios_gen.append(val)
                    if not link_gen: link_gen = href

            if precios_orig or precios_gen or precios_usada:
                break
        except Exception:
            continue

    p_o = round(statistics.median(sorted(precios_orig)[:5])) if precios_orig else 0
    p_g = round(statistics.median(sorted(precios_gen)[:5])) if precios_gen else 0
    p_u = round(statistics.median(sorted(precios_usada)[:5])) if precios_usada else 0

    l_o = link_orig or f"https://www.google.com/search?q={urllib.parse.quote((pn_clean or query) + ' OEM original precio')}"
    l_g = link_gen or f"https://www.google.com/search?q={urllib.parse.quote('site:radec.com.mx OR site:mercadolibre.com.mx ' + query)}"
    l_u = link_usada or f"https://listado.mercadolibre.com.mx/{urllib.parse.quote(query.replace(' ', '-'))}"
    return p_o, p_g, p_u, f"{l_o} || {l_g} || {l_u}"


def iniciar_sesion_inpart(page, cfg):
    if not cfg.get("GNP_PASS"):
        raise RuntimeError(
            "Falta la contraseña de Inpart en BD_CONFIG_BOTS. Agrega una fila con llave 'GNP_PASS' (y opcional 'GNP_USER')."
        )

    page.bring_to_front()
    print(f"-> Conectando a Inpart (GNP) con usuario {cfg['GNP_USER']}...")
    page.goto(INPART_LOGIN_URL, timeout=45000, wait_until="domcontentloaded")
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:
        pass
    time.sleep(1.5)

    sel_user = "input#username, input[name*='user' i], input[id*='user' i], input[type='text']"
    page.wait_for_selector(sel_user, timeout=15000)
    page.locator(sel_user).first.fill(cfg["GNP_USER"])
    time.sleep(0.8)

    chk = page.locator("input[type='checkbox']").first
    if chk.count() > 0 and chk.is_visible() and not chk.is_checked():
        chk.click()
        time.sleep(0.8)

    page.locator("input[type='password']").first.fill(cfg["GNP_PASS"])
    time.sleep(0.8)

    sel_btn = "button:has-text('Sign In'), input[value='Sign In'], button.btn-login, input[id*='btnLogin' i], input[type='submit']"
    page.locator(sel_btn).first.click()
    print("   -> Credenciales enviadas, esperando respuesta del portal...")

    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:
        pass
    time.sleep(3)

    try:
        btn_conc = page.locator(
            "#ctl00_cphBody_ucLogin_ucNeoMessageRemoveConcurrentLogin_btnYes, "
            "#cphBody_ucLogin_ucNeoMessageRemoveConcurrentLogin_btnYes"
        ).first
        btn_conc.wait_for(state="visible", timeout=5000)
        print("   🔄 Sesión abierta en otra terminal detectada; haciendo clic en 'Si'...")
        btn_conc.click()
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        time.sleep(3)
    except Exception:
        pass

    if "AudaPartsSite" in page.url and page.locator("input[type='password']").count() > 0:
        page.screenshot(path="evidencia_error_login_inpart.png", full_page=True)
        raise RuntimeError(
            f"❌ No se pudo iniciar sesión en Inpart (sigues en {page.url}). Revisa 'evidencia_error_login_inpart.png'."
        )
    print(f"   ✅ Sesión iniciada correctamente ({page.url})")


def ir_a_busqueda_cotizaciones(page):
    navegado_menu = False
    if "AudaPartsWebApp" in page.url and "frmQuotationSupplierSearch" not in page.url:
        try:
            menu_cot = page.locator("a:has-text('Cotización'), a:has-text('COTIZACIÓN')").first
            if menu_cot.count() > 0 and menu_cot.is_visible():
                menu_cot.hover()
                time.sleep(0.8)
                sub = page.locator("a[href*='frmQuotationSupplierSearch.aspx' i]").first
                if sub.count() > 0:
                    sub.click()
                    try:
                        page.wait_for_load_state("networkidle", timeout=15000)
                    except Exception:
                        pass
                    time.sleep(2.5)
                    navegado_menu = True
        except Exception:
            pass

    if not navegado_menu:
        page.goto(INPART_SEARCH_URL, timeout=45000, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        time.sleep(2.5)

    if "frmQuotationSupplierSearch" not in page.url:
        page.screenshot(path="evidencia_error_menu_inpart.png", full_page=True)
        raise RuntimeError(
            f"❌ No se pudo abrir Búsqueda de Cotizaciones (URL actual: {page.url}). Revisa 'evidencia_error_menu_inpart.png'."
        )

    sel_est = page.locator("select[id*='status' i], select[id*='estatus' i]").first
    if sel_est.count() > 0:
        try:
            sel_est.select_option(label="Pendiente")
        except Exception:
            pass

    btn_buscar = page.locator("input#cphBody_btnSearch, input[value='Buscar'], button:has-text('Buscar')").first
    if btn_buscar.count() > 0:
        btn_buscar.click()
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        time.sleep(2.8)


def leer_cotizaciones_en_pagina_actual(page):
    return page.evaluate("""
        () => {
            const res = [];
            const filas = Array.from(document.querySelectorAll('table tr'));
            for (let i = 0; i < filas.length; i++) {
                const tds = Array.from(filas[i].querySelectorAll('td'));
                if (tds.length >= 9) {
                    const noCot = (tds[1].textContent || '').trim();
                    if (/^\\d{5,9}$/.test(noCot)) {
                        const link = filas[i].querySelector("a[href*='frmQuotationSupplierAnswer' i], a[id*='lkb' i], input[type='image'], img");
                        const href = (link && link.tagName === 'A' && link.href && link.href.includes('IdQuotation')) ? link.href : '';
                        res.push({
                            no_cot: noCot,
                            taller: (tds[2].textContent || '').replace(/\\s+/g, ' ').trim(),
                            siniestro: (tds[4].textContent || '').replace(/\\s+/g, ' ').trim(),
                            armadora: (tds[6].textContent || '').replace(/\\s+/g, ' ').trim(),
                            pendientes: (tds[8].textContent || '').replace(/\\s+/g, ' ').trim(),
                            href: href
                        });
                    }
                }
            }
            return res;
        }
    """)


def leer_total_paginas_busqueda(page):
    try:
        txt = page.inner_text("body")
        m = re.search(r'P[áa]gina:\s*\d+\s*De\s*(\d+)', txt, re.IGNORECASE)
        if m:
            return int(m.group(1))
    except Exception:
        pass
    return 1


def ir_a_pagina_busqueda(page, num_pagina):
    if num_pagina <= 1:
        return True
    sel_pag = page.locator("select[id*='ddlPage' i], select[id*='page' i]").last
    if sel_pag.count() > 0:
        try:
            sel_pag.select_option(str(num_pagina))
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            time.sleep(2.5)
            return True
        except Exception:
            pass
    return False


def abrir_cotizacion_desde_tabla(page, no_cot, href_directo=""):
    if href_directo:
        page.goto(href_directo, timeout=45000, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        time.sleep(2.5)
        return True

    fila = page.locator(f"tr:has(td:text-is('{no_cot}'))").first
    if fila.count() == 0:
        fila = page.locator(f"tr:has-text('{no_cot}')").first
    if fila.count() == 0:
        return False

    accion = fila.locator("a, input[type='image'], img").last
    if accion.count() > 0:
        accion.click()
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        time.sleep(2.8)
        return True
    return False


JS_HELPER_TIPO = """
function normTxt(el) {
    if (!el) return '';
    return (el.textContent || '').replace(/[\\s\\xA0]+/g, ' ').trim();
}
function sinAcentosUp(s) {
    return (s || '').normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toUpperCase().trim();
}
function detectarTipoFila(tr) {
    const celdas = Array.from(tr.children).filter(el => el.tagName === 'TD' || el.tagName === 'TH');
    for (const td of celdas.slice(0, 3)) {
        let cand = sinAcentosUp(normTxt(td));
        if (!cand) {
            const ctrl = td.querySelector('input, button, a, span, label, img');
            if (ctrl) cand = sinAcentosUp(ctrl.value || ctrl.textContent || ctrl.title || ctrl.alt || '');
        }
        if (cand.includes('ORIGINAL')) return 'ORIGINAL';
        if (cand.includes('GENERICA') || cand.includes('GENERICO')) return 'GENERICA';
        if (cand.includes('USADA') || cand.includes('USADO')) return 'USADA';
    }
    const rowTxt = sinAcentosUp(normTxt(tr));
    if (rowTxt.includes('ORIGINAL')) return 'ORIGINAL';
    if (rowTxt.includes('GENERICA') || rowTxt.includes('GENERICO')) return 'GENERICA';
    if (rowTxt.includes('USADA') || rowTxt.includes('USADO')) return 'USADA';
    return '';
}
function escribirPrecioAutoNumeric(inp, valorNum) {
    if (!inp) return;
    inp.disabled = false;
    const strVal = Number(valorNum).toFixed(2);
    try {
        if (window.jQuery && window.jQuery(inp).data('autoNumeric')) {
            window.jQuery(inp).autoNumeric('set', Number(valorNum));
            window.jQuery(inp).trigger('change').trigger('blur');
            return;
        }
    } catch (e) {}
    inp.focus();
    inp.value = strVal;
    inp.dispatchEvent(new Event('input', { bubbles: true }));
    inp.dispatchEvent(new Event('change', { bubbles: true }));
    inp.dispatchEvent(new Event('blur', { bubbles: true }));
    try {
        if (window.jQuery) window.jQuery(inp).trigger('change').trigger('blur');
    } catch (e) {}
}
"""


def extraer_datos_cotizacion_abierta(page):
    """Lee PRIMERO 'Items Cotización' (ya visible) y DESPUÉS 'Datos Cotización'."""
    datos_items = page.evaluate(
        "() => {" + JS_HELPER_TIPO + """
            const panel = document.querySelector("div[id*='tabItems' i]") || document.body;
            const tablas = Array.from(panel.querySelectorAll("table[id*='gdvPart_' i]"));
            const items = [];

            for (let idx = 0; idx < tablas.length; idx++) {
                const tbl = tablas[idx];
                const mIdx = (tbl.id || '').match(/gdvPart_(\\d+)/i);
                const partIdx = mIdx ? parseInt(mIdx[1], 10) : idx;

                let partNumber = '', partSerial = '', descPieza = '';
                const trContenedor = tbl.parentElement ? tbl.parentElement.closest('tr') : null;
                let candidato = trContenedor ? trContenedor.previousElementSibling : null;

                for (let salto = 0; salto < 4 && candidato; salto++) {
                    const hTds = Array.from(candidato.children)
                        .filter(el => el.tagName === 'TD' || el.tagName === 'TH')
                        .map(td => normTxt(td));
                    const filaUp = sinAcentosUp(hTds.join(' '));

                    if (hTds.length >= 4 && !filaUp.includes('PARTNUMBER') && !filaUp.includes('DESCRIPCION PIEZA') && filaUp.length > 0) {
                        if (hTds.length >= 5) {
                            partNumber = hTds[2] || '';
                            partSerial = hTds[3] || '';
                            descPieza = hTds[4] || '';
                        } else {
                            partNumber = hTds[0] || '';
                            partSerial = hTds[1] || '';
                            descPieza = hTds[2] || hTds[3] || '';
                        }
                        if (descPieza || partNumber) break;
                    }
                    candidato = candidato.previousElementSibling;
                }

                const subfilas = [];
                const trs = Array.from(tbl.querySelectorAll('tr'));
                for (const tr of trs) {
                    const selPlazo = tr.querySelector("select[id*='ddlDeliveryDeadline' i], select[name*='ddlDeliveryDeadline' i]");
                    if (!selPlazo) continue;
                    const tipoTxt = detectarTipoFila(tr);
                    const inpPrecio = tr.querySelector("input[id*='txtItemPrice' i]:not([id*='NoQuote' i]), input[name*='txtItemPrice' i]:not([name*='NoQuote' i])");
                    const chkNoCot = tr.querySelector("input[id*='chkNoQuote' i], input[type='checkbox']");
                    subfilas.push({
                        tipo: tipoTxt,
                        precio_izq: inpPrecio ? (inpPrecio.value || '').trim() : '',
                        no_cotizar: chkNoCot ? chkNoCot.checked : false
                    });
                }

                items.push({
                    part_idx: partIdx,
                    part_number: partNumber,
                    part_serial: partSerial,
                    descripcion: descPieza,
                    tipos: subfilas.map(s => s.tipo).filter(t => t.length > 0),
                    subfilas_cnt: subfilas.length,
                    ya_respondida: subfilas.length > 0 && subfilas.every(s => (s.precio_izq !== '' && s.precio_izq !== '0') || s.no_cotizar)
                });
            }

            const btnZipFotos = document.querySelector("#cphBody_btnDownloadPhotos, input[id*='btnDownloadPhotos' i]");
            const tienePanelFotos = !!btnZipFotos || !!(document.body.textContent || '').match(/Panel de Im[áa]genes/i);
            return { items, tiene_panel_fotos: tienePanelFotos };
        }"""
    )

    tab_datos = page.locator(
        "#__tab_cphBody_tbcAnswerQuotation_tabQuotationData, "
        "span[id*='tabQuotationData' i], "
        "span:text-is('Datos Cotización'), "
        "a:has-text('Datos Cotización')"
    ).first
    if tab_datos.count() > 0:
        try:
            tab_datos.click()
            time.sleep(1.5)
        except Exception:
            pass

    datos_cab = page.evaluate("""
        () => {
            function normTxt(el) {
                if (!el) return '';
                return (el.textContent || '').replace(/[\\s\\xA0]+/g, ' ').trim();
            }
            const panel = document.querySelector("div[id*='tabQuotationData' i]") || document.body;
            const vinEl = panel.querySelector("span[id$='_lblVIN' i], span[id*='lblVIN' i]");
            const vin = vinEl ? normTxt(vinEl) : '';

            function buscarPorEtiqueta(etiquetas) {
                const tds = Array.from(panel.querySelectorAll('td, th'));
                for (let i = 0; i < tds.length - 1; i++) {
                    const t = normTxt(tds[i]).normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toUpperCase();
                    for (const et of etiquetas) {
                        if (t === et || t === et + ':') {
                            const val = normTxt(tds[i+1]);
                            if (val) return val;
                        }
                    }
                }
                return '';
            }

            return {
                no_cotizacion: buscarPorEtiqueta(['NUMERO COTIZACION']).split(' ')[0],
                siniestro: buscarPorEtiqueta(['NUMERO SINIESTRO']),
                referencia: buscarPorEtiqueta(['REFERENCIA INTERNA']),
                descripcion_veh: buscarPorEtiqueta(['DESCRIPCION']),
                armadora: buscarPorEtiqueta(['ARMADORA']),
                marca: buscarPorEtiqueta(['MARCA']),
                modelo: buscarPorEtiqueta(['MODELO']),
                ano_modelo: buscarPorEtiqueta(['ANO MODELO']),
                ano_fabricacion: buscarPorEtiqueta(['ANO FABRICACION']),
                vin: vin || buscarPorEtiqueta(['CHASIS', 'VIN']),
                taller: buscarPorEtiqueta(['TALLER MECANICO']),
                estado: buscarPorEtiqueta(['ESTADO']),
                ciudad: buscarPorEtiqueta(['CIUDAD'])
            };
        }
    """)

    return datos_cab, datos_items


def elegir_tipo_disponible(tipos_disp, p_orig, p_gen, p_usada, p_hist, fuente_ia):
    tipos_up = [normalizar_texto(t) for t in tipos_disp if str(t).strip()]
    if not tipos_up:
        tipos_up = ["ORIGINAL", "GENERICA", "USADA"]

    tiene_gen = any("GEN" in t for t in tipos_up)
    tiene_usa = any("USA" in t for t in tipos_up)
    tiene_ori = any("ORI" in t for t in tipos_up)

    if tiene_gen and p_gen > 0:
        return p_gen, "GENERICA", ("RAD" if "RAD" in fuente_ia else "ML")
    if tiene_usa and p_usada > 0:
        return p_usada, "USADA", ("EB" if "EB" in fuente_ia else "ML")
    if tiene_ori and p_orig > 0:
        return p_orig, "ORIGINAL", "AGEN"
    if p_hist > 0:
        tipo_def = "GENERICA" if tiene_gen else ("USADA" if tiene_usa else "ORIGINAL")
        return p_hist, tipo_def, "LOC"
    tipo_def = "GENERICA" if tiene_gen else ("USADA" if tiene_usa else "ORIGINAL")
    return 0, tipo_def, "MAN"


def ejecutar_extraccion_inpart(modo_headless=True):
    print("=== INICIANDO EXTRACCIÓN INTELIGENTE GNP (INPART) ===")
    if not modo_headless and sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        modo_headless = True

    try:
        doc = conectar_sheets()
        cfg = cargar_configuracion_inpart(doc)
        ws = obtener_ws_inpart(doc)

        filas_todas = ws.get_all_values()
        filas_sanas = [ENCABEZADOS_INPART]
        existentes = set()
        limpiadas_rotas = 0

        if len(filas_todas) > 1:
            for r in filas_todas[1:]:
                if len(r) >= len(ENCABEZADOS_INPART):
                    est_r = normalizar_texto(r[35])
                    desc_r = normalizar_texto(r[16])
                    tipos_r = normalizar_texto(r[17])
                    sug_r = parse_monto_seguro(r[29])
                    lib_r = parse_monto_seguro(r[31])

                    if est_r == "PENDIENTE" and (not desc_r or tipos_r in ("", "N/D") or (sug_r == 0 and lib_r == 0)):
                        limpiadas_rotas += 1
                        continue

                    llave = f"{normalizar_texto(r[2])}|{normalizar_texto(r[13])}|{desc_r}"
                    if llave not in existentes:
                        filas_sanas.append(r[:len(ENCABEZADOS_INPART)])
                        existentes.add(llave)

        if limpiadas_rotas > 0:
            ws.clear()
            ws.update(range_name='A1', values=filas_sanas, value_input_option='USER_ENTERED')
            print(f"🧹 Se limpiaron automáticamente {limpiadas_rotas} fila(s) incompletas/N/D de {HOJA_INPART} para recotizarlas.")

        registros_hist = cargar_mapa_historial_completo(doc)
    except Exception as e_sh:
        print(f"❌ [ERROR GOOGLE SHEETS]: {e_sh}")
        traceback.print_exc()
        return

    nuevas = []
    estado_ia = {"modelos": None, "agotados_429": set()}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=modo_headless, args=["--no-sandbox"])
        ctx = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            viewport={"width": 1366, "height": 900},
            locale="es-MX"
        )
        page = ctx.new_page()
        page_buscador = None
        page.on("dialog", lambda d: d.accept())

        try:
            iniciar_sesion_inpart(page, cfg)
            ir_a_busqueda_cotizaciones(page)

            total_pags = leer_total_paginas_busqueda(page)
            cotizaciones_pendientes = []
            for num_pag in range(1, total_pags + 1):
                if num_pag > 1:
                    ir_a_pagina_busqueda(page, num_pag)
                lista_pag = leer_cotizaciones_en_pagina_actual(page)
                for item_c in lista_pag:
                    item_c["pagina"] = num_pag
                    cotizaciones_pendientes.append(item_c)

            print(f"-> Cotizaciones pendientes encontradas en Inpart: {len(cotizaciones_pendientes)} (en {total_pags} página(s))")

            for idx_c, cot in enumerate(cotizaciones_pendientes, start=1):
                no_cot = cot["no_cot"]
                print(f"\n[{idx_c}/{len(cotizaciones_pendientes)}] Revisando Cotización {no_cot} ({cot['armadora']} | {cot['taller']})...")
                try:
                    if not cot.get("href"):
                        ir_a_busqueda_cotizaciones(page)
                        if cot["pagina"] > 1:
                            ir_a_pagina_busqueda(page, cot["pagina"])

                    if not abrir_cotizacion_desde_tabla(page, no_cot, cot.get("href", "")):
                        print(f"  ⚠️ No se pudo abrir la cotización {no_cot}.")
                        continue

                    cab, det_items = extraer_datos_cotizacion_abierta(page)
                    taller_real = cab.get("taller") or cot["taller"]
                    ciudad_real = cab.get("ciudad", "")
                    estado_real = cab.get("estado", "")

                    ex_det, motivo_ex = es_siniestro_excluido(ciudad_real, estado_real, taller_real, cfg)
                    if ex_det:
                        print(f"  ⏭️ Saltando {no_cot}: {motivo_ex}")
                        continue

                    marca_clean = normalizar_texto(cab.get("armadora") or cab.get("marca") or cot["armadora"])
                    mod_comercial = limpiar_modelo_inpart(marca_clean, cab.get("descripcion_veh", ""), cab.get("modelo", ""))
                    ano_clean = normalizar_texto(cab.get("ano_modelo") or cab.get("ano_fabricacion"))
                    vin_real = normalizar_texto(cab.get("vin", ""))
                    siniestro_real = normalizar_texto(cab.get("siniestro") or cot["siniestro"])
                    tiene_fotos = "SI" if det_items.get("tiene_panel_fotos") else "NO"

                    vin_ok, alerta_vin, es_asiatico = validar_vin_candado(
                        vin_real, cab.get("armadora", ""), cab.get("marca", ""),
                        mod_comercial, ano_clean, cab.get("ano_fabricacion", ""), cfg
                    )
                    dias_entrega = 20 if es_asiatico else 7

                    items_lista = det_items.get("items", [])
                    partidas_por_procesar = []
                    for it in items_lista:
                        if it.get("ya_respondida"):
                            continue
                        if es_pieza_convenio_excluida(it.get("descripcion", "")):
                            print(f"     ⏭️ Omitiendo por convenio: {it.get('descripcion')}")
                            continue
                        llave = f"{no_cot}|{it['part_idx']}|{normalizar_texto(it['descripcion'])}"
                        if llave in existentes:
                            continue
                        q = expandir_descripcion(it["descripcion"], marca_clean, mod_comercial, ano_clean, cfg.get("DICCIONARIO_EXTRA", {}))
                        partidas_por_procesar.append({
                            "idx": it["part_idx"],
                            "part_number": it["part_number"],
                            "part_serial": it["part_serial"],
                            "desc": it["descripcion"],
                            "tipos": it["tipos"],
                            "q": q
                        })

                    if not partidas_por_procesar:
                        print(f"  ℹ️ Cotización {no_cot} sin partidas nuevas por agregar.")
                        continue

                    tz_mx_now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-6)))
                    ahora = tz_mx_now.strftime("%Y-%m-%d %H:%M")

                    if not vin_ok:
                        print(f"  🛑 {alerta_vin} | Se registran {len(partidas_por_procesar)} partida(s) bloqueadas para revisión manual.")
                        for item_p in partidas_por_procesar:
                            nuevas.append([
                                f"INP-{no_cot}-{item_p['idx']+1}", ahora, no_cot, siniestro_real,
                                marca_clean, f"{marca_clean} {mod_comercial}".strip(), ano_clean, vin_real,
                                alerta_vin, tiene_fotos, taller_real, ciudad_real, estado_real,
                                item_p["idx"], item_p["part_number"], item_p["part_serial"],
                                item_p["desc"], "/".join(item_p["tipos"]) or "N/D", item_p["q"],
                                0, 0, 0, 0, estimar_flete(item_p["desc"], ciudad_real, estado_real),
                                "MAN", "GENERICA", dias_entrega, 0, cfg["MARGEN_OBJETIVO_GNP"],
                                0, 0, 0, 0, "", "FALSE", "REVISAR FOTOS - VIN"
                            ])
                            existentes.add(f"{no_cot}|{item_p['idx']}|{normalizar_texto(item_p['desc'])}")
                        continue

                    print(f"  ✅ {alerta_vin}")
                    print(f"     Vehículo: {marca_clean} {mod_comercial} {ano_clean} | Entrega: {dias_entrega}d | Cotizando {len(partidas_por_procesar)} pieza(s)...")

                    precios_ia = cotizar_lote_con_gemini_ai(
                        marca_clean, mod_comercial, ano_clean, vin_real,
                        partidas_por_procesar, cfg["TC_USD"], cfg["GEMINI_API_KEY"],
                        cfg["PORTALES_BUSQUEDA"], estado_ia=estado_ia
                    )

                    margen_obj = cfg["MARGEN_OBJETIVO_GNP"]
                    margen_min = cfg["MARGEN_MINIMO_GNP"]

                    for item_p in partidas_por_procesar:
                        idx_p = item_p["idx"]
                        desc_p = item_p["desc"]
                        q = item_p["q"]
                        d_ia = precios_ia.get(idx_p, {})
                        p_orig = d_ia.get("orig", 0)
                        p_gen = d_ia.get("gen", 0)
                        p_usada = d_ia.get("usada", 0)
                        fuente_ia = d_ia.get("fuente", "ML")
                        links_ref = ""

                        if p_orig == 0 and p_gen == 0 and p_usada == 0:
                            print(f"     🌐 [Capa 2 - ML] Buscando '{q}' (PN: {item_p['part_number']})...")
                            if page_buscador is None:
                                page_buscador = ctx.new_page()
                            p_orig, p_gen, p_usada, links_ref = buscar_mercadolibre_directo(
                                page_buscador, q, marca_clean, mod_comercial, item_p["part_number"]
                            )
                            page.bring_to_front()
                        else:
                            l_o = f"https://partsouq.com/en/search/all?q={urllib.parse.quote(vin_real)}"
                            l_g = f"https://www.google.com/search?q={urllib.parse.quote('site:radec.com.mx OR site:mercadolibre.com.mx ' + q)}"
                            l_u = f"https://listado.mercadolibre.com.mx/{urllib.parse.quote(q.replace(' ', '-'))}"
                            links_ref = f"{l_o} || {l_g} || {l_u}"

                        p_hist = buscar_en_historial(registros_hist, desc_p, mod_comercial)
                        flete = estimar_flete(desc_p, ciudad_real, estado_real)
                        costo, tipo_cot, fuente_cod = elegir_tipo_disponible(
                            item_p["tipos"], p_orig, p_gen, p_usada, p_hist, fuente_ia
                        )

                        sug = max(1000, round((costo + flete) * (1.0 + margen_obj / 100.0))) if costo > 0 else 0
                        p_min = max(800, round((costo + flete) * (1.0 + margen_min / 100.0))) if costo > 0 else 0

                        tipos_lbl = "/".join(item_p["tipos"]) or "N/D"
                        print(f"     💰 #{idx_p+1} {desc_p} (PN:{item_p['part_number']}) [{tipo_cot} de {tipos_lbl} | {dias_entrega}d] ➔ Orig:${p_orig} | Gen:${p_gen} | Usa:${p_usada} | Hist:${p_hist} ➔ Sug:${sug} (Min:${p_min})")

                        nuevas.append([
                            f"INP-{no_cot}-{idx_p+1}", ahora, no_cot, siniestro_real,
                            marca_clean, f"{marca_clean} {mod_comercial}".strip(), ano_clean, vin_real,
                            alerta_vin, tiene_fotos, taller_real, ciudad_real, estado_real,
                            idx_p, item_p["part_number"], item_p["part_serial"],
                            desc_p, tipos_lbl, q,
                            p_orig, p_gen, p_usada, p_hist, flete,
                            fuente_cod, tipo_cot, dias_entrega, costo,
                            margen_obj, sug, p_min, 0, sug,
                            links_ref, "FALSE", "PENDIENTE"
                        ])
                        existentes.add(f"{no_cot}|{idx_p}|{normalizar_texto(desc_p)}")

                except Exception as e_cot:
                    print(f"  ❌ [ERROR Cotización {no_cot}]: {e_cot}")
        finally:
            browser.close()

    if nuevas:
        ws.append_rows(nuevas, value_input_option='USER_ENTERED')
        print(f"\n✅ {len(nuevas)} partidas guardadas en {HOJA_INPART}.")
    else:
        print("\nℹ️ Proceso finalizado sin partidas nuevas en Inpart.")


def llenar_subfila_izquierda(tbl, tipo_objetivo, dias_val, precio_int):
    return tbl.evaluate(
        "(table, args) => {" + JS_HELPER_TIPO + """
            const trs = Array.from(table.querySelectorAll('tr'));
            for (const tr of trs) {
                const selPlazo = tr.querySelector("select[id*='ddlDeliveryDeadline' i], select[name*='ddlDeliveryDeadline' i]");
                if (!selPlazo) continue;
                const tipoTxt = detectarTipoFila(tr);
                const matchTipo = (
                    (args.tipo.includes('GEN') && tipoTxt.includes('GEN')) ||
                    (args.tipo.includes('USA') && tipoTxt.includes('USA')) ||
                    (args.tipo.includes('ORI') && tipoTxt.includes('ORI'))
                );
                if (!matchTipo) continue;

                const chk = tr.querySelector("input[type='checkbox']");
                if (chk && chk.checked) chk.click();

                selPlazo.disabled = false;
                selPlazo.value = args.dias;
                selPlazo.dispatchEvent(new Event('change', { bubbles: true }));

                const inp = tr.querySelector("input[id*='txtItemPrice' i]:not([id*='NoQuote' i]), input[name*='txtItemPrice' i]:not([name*='NoQuote' i])");
                escribirPrecioAutoNumeric(inp, args.precio);
                return true;
            }
            return false;
        }""",
        {"tipo": tipo_objetivo, "dias": dias_val, "precio": precio_int}
    )


def solo_alfanum(txt):
    return re.sub(r'[^A-Z0-9]', '', normalizar_texto(txt))


def marcar_subfila_no_cotizar(tbl, tipo_objetivo, codigo_razon):
    return tbl.evaluate(
        "(table, args) => {" + JS_HELPER_TIPO + """
            const trs = Array.from(table.querySelectorAll('tr'));
            for (const tr of trs) {
                const selPlazo = tr.querySelector("select[id*='ddlDeliveryDeadline' i], select[name*='ddlDeliveryDeadline' i]");
                if (!selPlazo) continue;
                const tipoTxt = detectarTipoFila(tr);
                const matchTipo = (
                    (args.tipo.includes('GEN') && tipoTxt.includes('GEN')) ||
                    (args.tipo.includes('USA') && tipoTxt.includes('USA')) ||
                    (args.tipo.includes('ORI') && tipoTxt.includes('ORI'))
                );
                if (!matchTipo) continue;

                // Limpiar plazo y precio (incluyendo autoNumeric)
                selPlazo.value = '';
                selPlazo.dispatchEvent(new Event('change', { bubbles: true }));
                const inpIzq = tr.querySelector("input[id*='txtItemPrice' i], input[name*='txtItemPrice' i]");
                if (inpIzq) {
                    try {
                        if (window.jQuery && window.jQuery(inpIzq).data('autoNumeric')) {
                            window.jQuery(inpIzq).autoNumeric('set', '');
                        }
                    } catch (e) {}
                    inpIzq.value = '';
                    inpIzq.dispatchEvent(new Event('change', { bubbles: true }));
                }

                // Marcar No Cotizar y seleccionar razón
                const chk = tr.querySelector("input[id*='chkNoQuote' i], input[type='checkbox']");
                if (chk && !chk.checked) chk.click();

                const selRaz = tr.querySelector("select[id*='ddlReasonNoQuote' i], select[name*='ddlReasonNoQuote' i]");
                if (selRaz) {
                    selRaz.disabled = false;
                    selRaz.value = args.razon;
                    selRaz.dispatchEvent(new Event('change', { bubbles: true }));
                }
                return true;
            }
            return false;
        }""",
        {"tipo": tipo_objetivo, "razon": codigo_razon}
    )


def cerrar_subfilas_vacias_sin_inventario(tbl, tipo_cotizado):
    tbl.evaluate(
        "(table, args) => {" + JS_HELPER_TIPO + """
            const trs = Array.from(table.querySelectorAll('tr'));
            for (const tr of trs) {
                const selPlazo = tr.querySelector("select[id*='ddlDeliveryDeadline' i], select[name*='ddlDeliveryDeadline' i]");
                if (!selPlazo) continue;
                const tipoTxt = detectarTipoFila(tr);
                const esCotizada = args.tipo && (
                    (args.tipo.includes('GEN') && tipoTxt.includes('GEN')) ||
                    (args.tipo.includes('USA') && tipoTxt.includes('USA')) ||
                    (args.tipo.includes('ORI') && tipoTxt.includes('ORI'))
                );
                if (esCotizada) continue;

                const chk = tr.querySelector("input[type='checkbox']");
                if (chk && !chk.checked) chk.click();

                const selRaz = tr.querySelector("select[id*='ddlReasonNoQuote' i], select[name*='ddlReasonNoQuote' i]");
                if (selRaz) {
                    selRaz.disabled = false;
                    selRaz.value = args.razon;
                    selRaz.dispatchEvent(new Event('change', { bubbles: true }));
                }
            }
        }""",
        {"tipo": tipo_cotizado, "razon": RAZON_SIN_INVENTARIO}
    )


def leer_errores_limite_inpart(page):
    """Extrae PartNumber + Part_Serial de cada alerta de límite de precios y cierra el modal."""
    txt = page.evaluate("() => document.body.innerText || ''")
    raw_matches = re.findall(
        r'exceder el l[íi]mite de precios\.\s*Part Number:\s*(.{3,160}?)\s*(?:/\s*)?Precio:',
        txt,
        re.IGNORECASE | re.DOTALL
    )
    if not raw_matches:
        raw_matches = re.findall(
            r'exceder el l[íi]mite de precios\.\s*Part Number:\s*([^\n]+)',
            txt,
            re.IGNORECASE
        )

    excedidos = []
    for m in raw_matches:
        limpio = normalizar_texto(m)
        partes = [p.strip() for p in limpio.split("/") if p.strip()]
        pn_parte = partes[0] if partes else limpio
        serial_parte = partes[1] if len(partes) > 1 else ""
        excedidos.append({
            "raw": limpio,
            "pn_alnum": solo_alfanum(pn_parte),
            "serial_alnum": solo_alfanum(serial_parte),
            "full_alnum": solo_alfanum(limpio)
        })

    faltantes = bool(re.search(r'debe ser informado\.\s*Part Number:', txt, re.IGNORECASE))

    # Cerrar el modal de alertas antes de modificar celdas
    if excedidos or faltantes:
        cerrado = False
        for sel_x in [
            "img[src*='close' i]", "img[id*='close' i]", "a[id*='close' i]",
            "input[id*='close' i]", "span[id*='close' i]",
            "a:text-is('X')", "span:text-is('X')", "input[value='X']", "button:text-is('X')"
        ]:
            loc_x = page.locator(sel_x).first
            if loc_x.count() > 0 and loc_x.is_visible():
                try:
                    loc_x.click()
                    time.sleep(0.6)
                    cerrado = True
                    break
                except Exception:
                    pass
        if not cerrado:
            try:
                page.keyboard.press("Escape")
                time.sleep(0.4)
            except Exception:
                pass

    return excedidos, faltantes


def partida_coincide_error(it, excedidos_lista):
    pn_it = solo_alfanum(it["part_number"])
    ser_it = solo_alfanum(it.get("part_serial", ""))
    for ex in excedidos_lista:
        if ser_it and len(ser_it) >= 8 and (
            ser_it in ex["full_alnum"] or (ex["serial_alnum"] and ser_it == ex["serial_alnum"])
        ):
            return True
        if pn_it and len(pn_it) >= 4 and (
            pn_it == ex["pn_alnum"] or
            (ex["pn_alnum"] and (pn_it in ex["pn_alnum"] or ex["pn_alnum"] in pn_it))
        ):
            return True
    return False


def ejecutar_envio_inpart(modo_headless=True, solo_guardar=True):
    modo_txt = "BORRADOR (GUARDAR)" if solo_guardar else "ENVÍO DEFINITIVO (ENVIAR)"
    print(f"=== INICIANDO {modo_txt} EN GNP (INPART) ===")
    if not modo_headless and sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        modo_headless = True

    try:
        doc = conectar_sheets()
        cfg = cargar_configuracion_inpart(doc)
        ws = obtener_ws_inpart(doc)
        datos = ws.get_all_values()
        if len(datos) <= 1:
            print(f"⚠️ {HOJA_INPART} está vacía.")
            return
    except Exception as e_sh:
        print(f"❌ [ERROR GOOGLE SHEETS]: {e_sh}")
        return

    headers = [str(h).strip() for h in datos[0]]
    idx_cot = headers.index("No_Cotizacion")
    idx_pidx = headers.index("Partida_Idx")
    idx_pn = headers.index("PartNumber")
    idx_ps = headers.index("Part_Serial") if "Part_Serial" in headers else -1
    idx_tipo = headers.index("Tipo_Cotizar")
    idx_dias = headers.index("Dias_Entrega")
    idx_min = headers.index("Precio_Minimo")
    idx_lib = headers.index("Precio_Libre")
    idx_fin = headers.index("Precio_Final_Enviar")
    idx_sug = headers.index("Precio_Sugerido")
    idx_val = headers.index("Validar_Envio")
    idx_est = headers.index("Estatus_Cotizacion")

    por_enviar = {}
    for r_num, r in enumerate(datos[1:], start=2):
        if len(r) <= idx_est:
            continue
        est = normalizar_texto(r[idx_est])
        val = normalizar_texto(r[idx_val])
        if val in ["TRUE", "SI", "1", "VERDADERO"] and est == "PENDIENTE":
            p_lib = int(round(parse_monto_seguro(r[idx_lib])))
            p_fin = int(round(parse_monto_seguro(r[idx_fin])))
            p_sug = int(round(parse_monto_seguro(r[idx_sug])))
            p_min = int(round(parse_monto_seguro(r[idx_min])))
            precio_obj = p_lib if p_lib > 0 else (p_fin if p_fin > 0 else p_sug)
            if precio_obj <= 0:
                continue
            no_cot = normalizar_texto(r[idx_cot])
            p_idx = int(str(r[idx_pidx]).strip())
            por_enviar.setdefault(no_cot, {})[p_idx] = {
                "gs_row": r_num,
                "part_idx": p_idx,
                "part_number": normalizar_texto(r[idx_pn]),
                "part_serial": normalizar_texto(r[idx_ps]) if idx_ps >= 0 and idx_ps < len(r) else "",
                "tipo": normalizar_texto(r[idx_tipo]) or "GENERICA",
                "dias_val": valor_dias_inpart(r[idx_dias]),
                "precio_obj": precio_obj,
                "precio_min": p_min,
                "table_id": "",
                "paso_derecha": False,
                "intento_minimo": False
            }

    if not por_enviar:
        print("⚠️ No hay partidas en PENDIENTE con Validar_Envio=TRUE y precio > $0.")
        return

    actualizar_celdas = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=modo_headless, args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 1366, "height": 950}, locale="es-MX")
        page = ctx.new_page()
        page.on("dialog", lambda d: d.accept())

        try:
            iniciar_sesion_inpart(page, cfg)

            for no_cot, mapa_partidas in por_enviar.items():
                print(f"\n-> Procesando Cotización {no_cot} ({len(mapa_partidas)} partida(s) validadas)...")
                try:
                    ir_a_busqueda_cotizaciones(page)
                    inp_ncot = page.locator("input[id*='QuotationNumber' i], input[id*='Cotizacion' i]").first
                    if inp_ncot.count() > 0:
                        inp_ncot.fill(no_cot)
                        btn_b = page.locator("input#cphBody_btnSearch, input[value='Buscar'], button:has-text('Buscar')").first
                        if btn_b.count() > 0:
                            btn_b.click()
                            try:
                                page.wait_for_load_state("networkidle", timeout=15000)
                            except Exception:
                                pass
                            time.sleep(2.5)

                    if not abrir_cotizacion_desde_tabla(page, no_cot):
                        print(f"   ℹ️ Cotización {no_cot} ya no aparece pendiente en Inpart.")
                        continue

                    tablas = page.locator("table[id*='gdvPart_' i]")
                    total_tablas = tablas.count()

                    for i_t in range(total_tablas):
                        tbl = tablas.nth(i_t)
                        t_id = tbl.get_attribute("id") or ""
                        m_idx = re.search(r'gdvPart_(\d+)', t_id, re.IGNORECASE)
                        p_idx = int(m_idx.group(1)) if m_idx else i_t

                        if p_idx in mapa_partidas:
                            it = mapa_partidas[p_idx]
                            it["table_id"] = t_id
                            ok = llenar_subfila_izquierda(tbl, it["tipo"], it["dias_val"], it["precio_obj"])
                            cerrar_subfilas_vacias_sin_inventario(tbl, it["tipo"] if ok else "")
                            estado_ll = "-> Izquierda" if ok else "⚠️ NO encontró subfila (marcada Sin Inventario)"
                            print(f"   ✔ Partida #{p_idx+1} ({it['part_number']}): ${it['precio_obj']} [{it['tipo']} | {it['dias_val']}d] {estado_ll}")
                        else:
                            cerrar_subfilas_vacias_sin_inventario(tbl, "")

                    page.screenshot(path=f"evidencia_inpart_{no_cot}_antes.png", full_page=True)

                    btn_selector = "#cphBody_btnSave, input[value='Guardar']" if solo_guardar else "#cphBody_btnSend, input[value='Enviar']"

                    exito = False
                    for pasada in range(1, 5):
                        btn_accion = page.locator(btn_selector).first
                        if btn_accion.count() == 0:
                            break
                        btn_accion.click()
                        try:
                            page.wait_for_load_state("networkidle", timeout=15000)
                        except Exception:
                            pass
                        time.sleep(2.5)

                        excedidos_pn, faltantes = leer_errores_limite_inpart(page)
                        if not excedidos_pn and not faltantes:
                            exito = True
                            break

                        if excedidos_pn:
                            print(f"   ⚠️ Pasada {pasada}: {len(excedidos_pn)} partida(s) excedieron el límite de precios de GNP.")
                            ajustadas_cnt = 0
                            for p_idx, it in sorted(mapa_partidas.items()):
                                if not partida_coincide_error(it, excedidos_pn):
                                    continue

                                tbl_p = None
                                if it.get("table_id"):
                                    cand = page.locator(f"table[id='{it['table_id']}']").first
                                    if cand.count() > 0:
                                        tbl_p = cand
                                if tbl_p is None:
                                    cand = page.locator(f"table[id$='gdvPart_{p_idx}' i]").first
                                    if cand.count() > 0:
                                        tbl_p = cand
                                if tbl_p is None:
                                    print(f"     ⚠️ No se encontró tabla HTML para #{p_idx+1} ({it['part_number']}).")
                                    continue

                                if not it["intento_minimo"] and 0 < it["precio_min"] < it["precio_obj"]:
                                    it["intento_minimo"] = True
                                    llenar_subfila_izquierda(tbl_p, it["tipo"], it["dias_val"], it["precio_min"])
                                    print(f"     ↘️ Ajustando #{p_idx+1} ({it['part_number']}) a piso rentable ${it['precio_min']}...")
                                    ajustadas_cnt += 1
                                else:
                                    it["paso_derecha"] = True
                                    marcar_subfila_no_cotizar(tbl_p, it["tipo"], RAZON_COSTO_SUPERIOR)
                                    print(f"     🚫 Marcando #{p_idx+1} ({it['part_number']}) como No Cotizar (Razón 111277 - Costo Superior).")
                                    ajustadas_cnt += 1

                            if ajustadas_cnt == 0:
                                muestra = [e["raw"] for e in excedidos_pn[:5]]
                                print(f"   🔎 Ninguna partida empató con el modal. Muestra detectada: {muestra}")
                                break
                        else:
                            print("   ⚠️ Inpart reportó campos faltantes en alguna partida; revisa evidencia_inpart_despues.png.")
                            break

                    page.screenshot(path=f"evidencia_inpart_{no_cot}_despues.png", full_page=True)

                    if exito:
                        print(f"   💾 Cotización {no_cot} procesada ({modo_txt}).")
                        for it in mapa_partidas.values():
                            if solo_guardar:
                                est_nuevo = "GUARDADA BORRADOR"
                            elif it["paso_derecha"]:
                                est_nuevo = "NO COTIZADA (TOPE)"
                            else:
                                est_nuevo = "ENVIADA PORTAL"
                            actualizar_celdas.append(gspread.Cell(row=it["gs_row"], col=idx_est + 1, value=est_nuevo))
                    else:
                        print(f"   ❌ No se completó el guardado/envío de la cotización {no_cot}.")

                except Exception as e_env:
                    print(f"❌ [ERROR enviando {no_cot}]: {e_env}")
        finally:
            browser.close()

    if actualizar_celdas:
        ws.update_cells(actualizar_celdas, value_input_option='USER_ENTERED')
        print(f"\n✅ {len(actualizar_celdas)} partida(s) actualizadas en {HOJA_INPART}.")


def extraer_fotos_cotizacion_inpart(no_cot, carpeta_destino, modo_headless=True):
    """Descarga el .zip nativo del botón 'Descargar Fotografías' y extrae las imágenes."""
    if not modo_headless and sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        modo_headless = True
    os.makedirs(carpeta_destino, exist_ok=True)
    no_cot = str(no_cot).strip()

    doc = conectar_sheets()
    cfg = cargar_configuracion_inpart(doc)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=modo_headless, args=["--no-sandbox"])
        ctx = browser.new_context(
            viewport={"width": 1366, "height": 900},
            locale="es-MX",
            accept_downloads=True
        )
        page = ctx.new_page()
        page.on("dialog", lambda d: d.accept())

        try:
            iniciar_sesion_inpart(page, cfg)
            ir_a_busqueda_cotizaciones(page)

            inp_ncot = page.locator("input[id*='QuotationNumber' i], input[id*='Cotizacion' i]").first
            if inp_ncot.count() > 0:
                inp_ncot.fill(no_cot)
                btn_b = page.locator("input#cphBody_btnSearch, input[value='Buscar']").first
                if btn_b.count() > 0:
                    btn_b.click()
                    try:
                        page.wait_for_load_state("networkidle", timeout=15000)
                    except Exception:
                        pass
                    time.sleep(2.5)

            if not abrir_cotizacion_desde_tabla(page, no_cot):
                print(f"⚠️ No se encontró la cotización {no_cot} pendiente en Inpart.")
                return

            btn_zip = page.locator("#cphBody_btnDownloadPhotos, input[value='Descargar Fotografías']").first
            if btn_zip.count() == 0 or not btn_zip.is_visible():
                print(f"⚠️ La cotización {no_cot} no tiene disponible el botón 'Descargar Fotografías'.")
                return

            print(f"-> Descargando ZIP de fotografías de la cotización {no_cot}...")
            ruta_zip = os.path.join(carpeta_destino, f"fotos_inpart_{no_cot}.zip")
            with page.expect_download(timeout=30000) as dl_info:
                btn_zip.click()
            dl_info.value.save_as(ruta_zip)

            extraidas = 0
            if os.path.exists(ruta_zip) and zipfile.is_zipfile(ruta_zip):
                with zipfile.ZipFile(ruta_zip, 'r') as zf:
                    for nombre in zf.namelist():
                        if nombre.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                            base_nom = os.path.basename(nombre)
                            if base_nom:
                                with open(os.path.join(carpeta_destino, base_nom), "wb") as f_out:
                                    f_out.write(zf.read(nombre))
                                extraidas += 1
                os.remove(ruta_zip)
            print(f"✅ Se extrajeron {extraidas} fotografías de la cotización {no_cot}.")
        finally:
            browser.close()


def depurar_cotizaciones_cerradas_inpart(modo_headless=True):
    print("=== DEPURANDO COTIZACIONES CERRADAS EN GNP (INPART) ===")
    if not modo_headless and sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        modo_headless = True

    doc = conectar_sheets()
    cfg = cargar_configuracion_inpart(doc)
    ws = obtener_ws_inpart(doc)
    datos = ws.get_all_values()
    if len(datos) <= 1:
        print(f"ℹ️ {HOJA_INPART} está vacía.")
        return

    headers = [str(h).strip() for h in datos[0]]
    idx_cot = headers.index("No_Cotizacion")
    idx_val = headers.index("Validar_Envio")
    idx_est = headers.index("Estatus_Cotizacion")

    pendientes_sheet = []
    for r_num, r in enumerate(datos[1:], start=2):
        if len(r) > idx_est:
            est_r = normalizar_texto(r[idx_est])
            if est_r in ("PENDIENTE", "REVISAR FOTOS - VIN"):
                pendientes_sheet.append((r_num, normalizar_texto(r[idx_cot])))

    if not pendientes_sheet:
        print("✅ No hay partidas pendientes por depurar en BD_COTIZACIONES_INPART.")
        return

    activas_portal = set()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=modo_headless, args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 1366, "height": 900}, locale="es-MX")
        page = ctx.new_page()
        page.on("dialog", lambda d: d.accept())
        try:
            iniciar_sesion_inpart(page, cfg)
            ir_a_busqueda_cotizaciones(page)
            total_pags = leer_total_paginas_busqueda(page)
            for num_pag in range(1, total_pags + 1):
                if num_pag > 1:
                    ir_a_pagina_busqueda(page, num_pag)
                for item_c in leer_cotizaciones_en_pagina_actual(page):
                    activas_portal.add(normalizar_texto(item_c["no_cot"]))
        finally:
            browser.close()

    print(f"-> Cotizaciones activas ahorita en Inpart: {len(activas_portal)}")

    celdas_arch = []
    cots_archivadas = set()
    for r_num, no_cot in pendientes_sheet:
        if no_cot and no_cot not in activas_portal:
            celdas_arch.append(gspread.Cell(row=r_num, col=idx_est + 1, value="HISTORIAL / CERRADA"))
            celdas_arch.append(gspread.Cell(row=r_num, col=idx_val + 1, value="FALSE"))
            cots_archivadas.add(no_cot)

    if celdas_arch:
        ws.update_cells(celdas_arch, value_input_option='USER_ENTERED')
        print(f"🧹 Se archivaron {len(cots_archivadas)} cotización(es) cerrada(s) ({len(celdas_arch)//2} partidas) a HISTORIAL / CERRADA.")
    else:
        print("✅ Todas las cotizaciones en tu mesa siguen vigentes en Inpart.")


if __name__ == "__main__":
    oculto = False if "--visual" in sys.argv else True
    if "--depurar" in sys.argv:
        depurar_cotizaciones_cerradas_inpart(modo_headless=oculto)
    elif "--fotos" in sys.argv:
        idx_f = sys.argv.index("--fotos")
        no_cot_arg = sys.argv[idx_f + 1] if len(sys.argv) > idx_f + 1 else ""
        carpeta_arg = sys.argv[idx_f + 2] if len(sys.argv) > idx_f + 2 else f"fotos_inpart_{no_cot_arg}"
        if no_cot_arg:
            extraer_fotos_cotizacion_inpart(no_cot_arg, carpeta_arg, modo_headless=oculto)
        else:
            print("❌ Uso: python cotizador_inpart.py --fotos <NO_COTIZACION> <CARPETA_DESTINO>")
    elif "--enviar" in sys.argv:
        ejecutar_envio_inpart(modo_headless=oculto, solo_guardar=False)
    elif "--guardar" in sys.argv:
        ejecutar_envio_inpart(modo_headless=oculto, solo_guardar=True)
    else:
        ejecutar_extraccion_inpart(modo_headless=oculto)