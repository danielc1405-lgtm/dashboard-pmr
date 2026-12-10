import os
import re
import time
import datetime
import sys
import base64
import hashlib
import json
from playwright.sync_api import sync_playwright
import gspread
from google.oauth2.service_account import Credentials

# --- CREDENCIALES BASE Y PORTAL ---
SHEET_ID = "10jrOsS054n0atMk8GxQilkXqm6LjsnrwPOZnSx8iDek"
PORTAL_URL = "https://siniestros.bbva.mx/refaccionarias/"
USUARIO_PORTAL = "PMA5816"
PASSWORD_PORTAL = "PmrNov1."

meses_map = {
    'ene': 1, 'jan': 1, 'feb': 2, 'mar': 3, 'abr': 4, 'apr': 4,
    'may': 5, 'jun': 6, 'jul': 7, 'ago': 8, 'aug': 8,
    'sep': 9, 'set': 9, 'oct': 10, 'nov': 11, 'dic': 12, 'dec': 12
}

def cargar_credenciales_dinamicas():
    """Lee el usuario y contraseña vigentes desde BD_CONFIG_BOTS en Google Sheets."""
    user_p = USUARIO_PORTAL
    pass_p = PASSWORD_PORTAL
    try:
        scopes = ['https://www.googleapis.com/auth/spreadsheets', 'https://www.googleapis.com/auth/drive']
        credenciales = Credentials.from_service_account_file('credentials.json', scopes=scopes)
        cliente = gspread.authorize(credenciales)
        doc = cliente.open_by_key(SHEET_ID)
        ws_cfg = doc.worksheet("BD_CONFIG_BOTS")
        for f in ws_cfg.get_all_values()[1:]:
            if len(f) >= 2:
                k, v = str(f[0]).strip().upper(), str(f[1]).strip()
                if k == "MULTI_USER" and v:
                    user_p = v
                elif k == "MULTI_PASS" and v:
                    pass_p = v
    except Exception as e:
        print(f"ℹ️ Usando credenciales de respaldo locales ({e})")
    return user_p, pass_p

def formato_fecha_mex(fecha_obj):
    if not fecha_obj: return ""
    dt_obj = None
    if isinstance(fecha_obj, datetime.datetime):
        dt_obj = fecha_obj
    else:
        fecha_str = str(fecha_obj).strip()
        for fmt in ("%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d-%m-%y", "%Y-%m-%d"):
            try: 
                dt_obj = datetime.datetime.strptime(fecha_str, fmt)
                break
            except ValueError: 
                continue
    if dt_obj:
        meses = {1:'ene', 2:'feb', 3:'mar', 4:'abr', 5:'may', 6:'jun', 7:'jul', 8:'ago', 9:'sep', 10:'oct', 11:'nov', 12:'dic'}
        return f"{dt_obj.day:02d}/{meses[dt_obj.month]}/{dt_obj.strftime('%y')}"
    return str(fecha_obj)

def convertir_a_fecha_excel(fecha_raw):
    if not fecha_raw: return None
    f_str = str(fecha_raw).strip()

    match_num = re.search(r"(\d{1,2})[\s\-/](\d{1,2})[\s\-/](\d{2,4})", f_str)
    if match_num:
        try:
            dia, mes, anio = int(match_num.group(1)), int(match_num.group(2)), int(match_num.group(3))
            if anio < 100: anio += 2000
            return datetime.datetime(anio, mes, dia)
        except: pass

    match = re.search(r"(\d{1,2})[\s\-/]?([a-zA-ZáéíóúÁÉÍÓÚ]{3,4})[\s\-/]?(\d{2,4})", f_str)
    if match:
        try:
            dia, mes_str, anio = int(match.group(1)), match.group(2)[:3].lower(), int(match.group(3))
            mes = meses_map.get(mes_str)
            if not mes:
                return f_str
            if anio < 100: anio += 2000
            return datetime.datetime(anio, mes, dia)
        except: pass

    return f_str

def obtener_frame_derecho(page):
    frame = page.frame(name="middleFrameRight")
    if not frame: frame = page.frame_locator("iframe[name='middleFrameRight']")
    return frame

def limpiar_precio(precio_raw):
    if not precio_raw: return ""
    p = str(precio_raw).replace(" ", "").replace("\xa0", "").strip()
    if not p.startswith("$") and p != "": p = "$" + p
    return p

def obtener_mapa_columnas_lista(encabezados):
    mapa = {}
    for i, val in enumerate(encabezados):
        txt = str(val).strip().upper()
        if not txt: continue
        
        if txt == "ASEGURADORA": mapa['Aseguradora'] = i
        elif txt == "PEDIDO / SINIESTRO": mapa['ID_Principal'] = i
        elif txt == "TALLER": mapa['Taller'] = i
        elif txt == "MARCA": mapa['Marca'] = i
        elif txt in ["MODELO / VEHÍCULO", "MODELO / VEHICULO"]: mapa['Modelo'] = i
        elif txt == "AÑO": mapa['Año'] = i
        elif txt == "VIN / SERIE": mapa['VIN'] = i
        elif txt == "ORIGEN": mapa['Origen'] = i
        elif txt == "CANTIDAD": mapa['Cantidad'] = i
        elif txt in ["DESCRIPCIÓN", "DESCRIPCION"]: mapa['Descripcion'] = i
        elif txt == "PRECIO": mapa['Precio'] = i
        elif txt in ["FECHA ASIGNACIÓN", "FECHA ASIGNACION"]: mapa['Fecha_Asignacion'] = i
        elif txt == "FECHA VENCIMIENTO": mapa['Fecha_Vencimiento'] = i
        elif txt == "ESTATUS": mapa['Estatus'] = i
            
    return mapa

def obtener_carpeta_pdfs_multi():
    """Ubica automáticamente la carpeta 'Siniestros Multi' en tu OneDrive local."""
    candidatos = [
        r"C:\Users\dell\OneDrive\PMR\Automatizacion PMR\Siniestros Multi",
        os.path.join(os.path.expanduser("~"), "OneDrive", "PMR", "Automatizacion PMR", "Siniestros Multi"),
        os.path.join(os.environ.get("OneDrive", ""), "PMR", "Automatizacion PMR", "Siniestros Multi"),
        os.path.join(os.environ.get("OneDriveConsumer", ""), "PMR", "Automatizacion PMR", "Siniestros Multi"),
    ]
    for ruta in candidatos:
        if ruta and os.path.isdir(os.path.dirname(ruta)):
            os.makedirs(ruta, exist_ok=True)
            return ruta
    fallback = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Siniestros Multi")
    os.makedirs(fallback, exist_ok=True)
    return fallback

def cargar_control_pdfs_sheets():
    """Lee la pestaña BD_CONTROL_PDFS de Google Sheets para detectar cambios y versiones."""
    control = {}
    try:
        scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        creds = Credentials.from_service_account_file("credentials.json", scopes=scopes)
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(SHEET_ID)
        try:
            ws = sh.worksheet("BD_CONTROL_PDFS")
        except Exception:
            ws = sh.add_worksheet(title="BD_CONTROL_PDFS", rows=1000, cols=5)
            ws.update(range_name="A1", values=[["SINIESTRO", "HUELLA", "VERSION", "ARCHIVO", "ACTUALIZADO"]])
            return control

        filas = ws.get_all_values()
        for f in filas[1:]:
            if len(f) >= 3 and str(f[0]).strip():
                sin_k = str(f[0]).strip().upper()
                control[sin_k] = {
                    "huella": str(f[1]).strip(),
                    "version": int(f[2]) if str(f[2]).strip().isdigit() else 1,
                    "archivo": str(f[3]).strip() if len(f) > 3 else "",
                    "actualizado": str(f[4]).strip() if len(f) > 4 else ""
                }
    except Exception as e:
        print(f"⚠️ No se pudo leer BD_CONTROL_PDFS (se usará control local): {e}")
    return control

def guardar_control_pdfs_sheets(control):
    """Guarda el registro actualizado de huellas y versiones en BD_CONTROL_PDFS."""
    try:
        scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        creds = Credentials.from_service_account_file("credentials.json", scopes=scopes)
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(SHEET_ID)
        try:
            ws = sh.worksheet("BD_CONTROL_PDFS")
        except Exception:
            ws = sh.add_worksheet(title="BD_CONTROL_PDFS", rows=1000, cols=5)

        filas = [["SINIESTRO", "HUELLA", "VERSION", "ARCHIVO", "ACTUALIZADO"]]
        for sin_k in sorted(control.keys()):
            d = control[sin_k]
            filas.append([sin_k, d["huella"], d["version"], d["archivo"], d["actualizado"]])
        ws.clear()
        ws.update(range_name="A1", values=filas, value_input_option="USER_ENTERED")
    except Exception as e:
        print(f"⚠️ No se pudo actualizar BD_CONTROL_PDFS: {e}")

def calcular_huella_siniestro(partidas_sin):
    """Genera una firma única basada en las piezas, cantidades, precios y fechas promesa."""
    items = []
    for p in partidas_sin:
        items.append((
            str(p.get("cantidad", "")).strip(),
            str(p.get("descripcion", "")).strip().upper(),
            str(p.get("precio", "")).strip(),
            str(p.get("fecha_promesa", "")).strip().upper()
        ))
    items.sort()
    return hashlib.md5(json.dumps(items, ensure_ascii=False).encode("utf-8")).hexdigest()

def guardar_pdf_siniestro_multi(context, frame_derecho, num_siniestro, carpeta_destino, forzar=False, nombre_archivo=None):
    """Intercepta el formulario oficial print_part_pend_action.do y guarda el PDF idéntico a Chrome."""
    os.makedirs(carpeta_destino, exist_ok=True)
    if nombre_archivo:
        nombre_final = re.sub(r'[\\/:*?"<>|]', '_', str(nombre_archivo).strip())
        if not nombre_final.lower().endswith(".pdf"):
            nombre_final += ".pdf"
    else:
        nombre_seguro = re.sub(r'[\\/:*?"<>|]', '_', str(num_siniestro).strip())
        nombre_final = f"SIN {nombre_seguro}.pdf"

    ruta_pdf = os.path.join(carpeta_destino, nombre_final)
    if os.path.exists(ruta_pdf) and os.path.getsize(ruta_pdf) > 2000 and not forzar:
        return "EXISTE", ruta_pdf

    popup = None
    try:
        with context.expect_page(timeout=15000) as popup_info:
            disparado = frame_derecho.evaluate(r"""
                () => {
                    const f = document.forms['frmMain'] || document.querySelector('form[action*="print"]');
                    if (!f) return false;
                    const origTarget = f.getAttribute('target') || '';
                    const origSubmit = f.submit;
                    let submitted = false;
                    f.submit = function() {
                        submitted = true;
                        this.target = '_blank';
                        HTMLFormElement.prototype.submit.call(this);
                        this.target = origTarget;
                    };
                    try {
                        if (typeof printAction === 'function') {
                            printAction();
                        }
                    } catch (e) {}
                    if (!submitted) {
                        f.target = '_blank';
                        HTMLFormElement.prototype.submit.call(f);
                        f.target = origTarget;
                    }
                    f.submit = origSubmit;
                    return true;
                }
            """)
            if not disparado:
                return "ERROR", "No se encontró el formulario frmMain"

        popup = popup_info.value
        popup.on("dialog", lambda dialog: dialog.accept())
        popup.wait_for_load_state("networkidle", timeout=20000)

        # Esperar a que terminen de cargar el logo y la marca de agua "Listado Informativo"
        try:
            popup.evaluate(r"""
                () => {
                    document.querySelectorAll('td').forEach(td => {
                        const txt = (td.textContent || '').trim();
                        if (/^Fecha\s*:?$/i.test(txt) || /^\d{1,2}\s+[A-Z]{3}\s+\d{4}$/i.test(txt)) {
                            td.style.whiteSpace = 'nowrap';
                        }
                    });
                }
            """)
        except Exception:
            pass

        # Igualar exactamente Chrome Windows: sin fondos grises, tamaño Carta 100% y sin tocar fechas de la tabla
        try:
            popup.add_style_tag(content="""
                @page {
                    size: letter portrait;
                    margin: 10mm;
                }
                @media print {
                    body, table, td, th, div, span {
                        background-color: transparent !important;
                        font-family: Arial, "Liberation Sans", Helvetica, sans-serif !important;
                    }
                }
            """)
            popup.evaluate(r"""
                () => {
                    document.querySelectorAll('td').forEach(td => {
                        const txt = (td.textContent || '').trim();
                        if (/^Fecha\s*:?$/.test(txt) || /^\d{1,2}\s+[A-Z]{3}\s+\d{4}$/.test(txt)) {
                            td.style.whiteSpace = 'nowrap';
                        }
                    });
                }
            """)
        except Exception:
            pass
        time.sleep(0.4)

        pdf_bytes = None
        try:
            cdp = context.new_cdp_session(popup)
            res_pdf = cdp.send("Page.printToPDF", {
                "landscape": False,
                "displayHeaderFooter": False,
                "printBackground": False,
                "preferCSSPageSize": True,
                "scale": 1.0,
                "paperWidth": 8.5,
                "paperHeight": 11.0,
                "marginTop": 0.4,
                "marginBottom": 0.4,
                "marginLeft": 0.4,
                "marginRight": 0.4
            })
            pdf_bytes = base64.b64decode(res_pdf["data"])
            try:
                cdp.detach()
            except Exception:
                pass
        except Exception:
            pdf_bytes = popup.pdf(
                format="Letter",
                print_background=False,
                scale=1.0,
                margin={"top": "10mm", "bottom": "10mm", "left": "10mm", "right": "10mm"}
            )

        if pdf_bytes:
            with open(ruta_pdf, "wb") as f_out:
                f_out.write(pdf_bytes)
            return "GUARDADO", ruta_pdf
        return "ERROR", "PDF vacío"
    except Exception as e:
        return "ERROR", str(e)
    finally:
        if popup:
            try:
                popup.close()
            except Exception:
                pass

def extraer_datos_multi():
    if "--visual" in sys.argv:
        modo_headless = False
    elif "--oculto" in sys.argv:
        modo_headless = True
    else:
        print("¿Deseas ver el proceso de extracción en Chrome? (s/n)")
        respuesta = input("-> ").strip().lower()
        modo_headless = False if respuesta == 's' else True

    print("==================================================")
    print(" AUTOMATIZACIÓN MULTIASISTENCIA -> NUBE (G. SHEETS) ")
    print("==================================================")

    usuario_activo_portal, password_activo_portal = cargar_credenciales_dinamicas()
    print(f"🔑 Credenciales cargadas desde BD_CONFIG_BOTS para usuario: {usuario_activo_portal}")
    carpeta_pdfs_multi = obtener_carpeta_pdfs_multi()
    forzar_pdfs = "--refrescar-pdfs" in sys.argv
    control_pdfs = cargar_control_pdfs_sheets()
    hubo_cambios_control = False
    print(f"📂 Carpeta de respaldo PDFs: {carpeta_pdfs_multi} ({len(control_pdfs)} en historial)")

    partidas_extraidas = []
    ya_procesados = set()
    fallos_siniestro = {}
    intentos_globales = 0

    while intentos_globales < 5:
        intentos_globales += 1
        hubo_timeout = False

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=modo_headless)
            context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
            context.add_init_script("window.print = function() {};")
            page = context.new_page()
            page.on("dialog", lambda dialog: dialog.accept())

            try:
                print(f"\n[Intento {intentos_globales}/5] Accediendo al portal de Multiasistencia...")
                page.goto(PORTAL_URL, timeout=60000)
                page.wait_for_load_state("domcontentloaded")

                page.fill("input[type='text']", usuario_activo_portal)
                page.fill("input[type='password']", password_activo_portal)
                page.click("input[value='Aceptar'], button:has-text('Aceptar')")
                time.sleep(2.5)

                print("-> Entrando a 'Piezas Pendientes de Entregar al Taller'...")
                page.click("text=Piezas Pendientes de Entregar al Taller", timeout=25000)
                time.sleep(3)

                lista_siniestros = []
                for _ in range(6):
                    frame_derecho = obtener_frame_derecho(page)
                    if frame_derecho:
                        try:
                            enlaces = frame_derecho.locator("a").all_inner_texts()
                            for txt in enlaces:
                                t = txt.strip()
                                if re.match(r"^[A-Z0-9\-]{6,20}$", t.upper()) and not t.isalpha():
                                    if t not in lista_siniestros:
                                        lista_siniestros.append(t)
                        except Exception:
                            pass
                    if lista_siniestros:
                        break
                    time.sleep(2)

                if not lista_siniestros:
                    if intentos_globales < 3:
                        print(f"      [!] Lista vacía en Intento {intentos_globales}/5 (portal lento). Reiniciando y reintentando...")
                        hubo_timeout = True
                        continue
                    print("      [!] No se encontraron siniestros en la lista tras 3 intentos.")
                    break

                siniestros_pendientes = [s for s in lista_siniestros if s not in ya_procesados]
                
                if not siniestros_pendientes:
                    print("✅ Todos los siniestros han sido procesados exitosamente.")
                    break

                total_s = len(siniestros_pendientes)
                print(f"-> Quedan {total_s} siniestros por procesar en esta ronda.")

                for idx, num_siniestro in enumerate(siniestros_pendientes):
                    try:
                        time.sleep(1)
                        frame_derecho = obtener_frame_derecho(page)
                        
                        if not frame_derecho.locator(f"a:has-text('{num_siniestro}')").is_visible(timeout=5000):
                            page.click("text=Piezas Pendientes de Entregar al Taller", timeout=15000)
                            time.sleep(2.5)
                            frame_derecho = obtener_frame_derecho(page)

                        frame_derecho.click(f"a:has-text('{num_siniestro}')", timeout=15000)
                        
                        time.sleep(1)
                        frame_derecho = obtener_frame_derecho(page)
                        try:
                            frame_derecho.locator("td:has-text('Cantidad')").first.wait_for(timeout=10000)
                        except:
                            time.sleep(2)

                        datos_raw = frame_derecho.evaluate(r"""
                            () => {
                                function getFullText(el) { 
                                    if (!el) return '';
                                    let text = el.textContent.replace(/[\s\xA0]+/g, ' ').trim();
                                    
                                    let title = el.getAttribute('title');
                                    if (title && title.trim().length > text.length && !title.includes('...')) return title.trim();
                                    
                                    let onmouse = el.getAttribute('onmouseover');
                                    if (onmouse) {
                                        let m = onmouse.match(/['"]([^'"]+)['"]/);
                                        if (m && m[1].trim().length > text.length && !m[1].includes('...')) return m[1].trim();
                                    }
                                    return text;
                                }

                                let taller = '', modelo = '', vin = '', marca = '', ano = '', fecha_asig = '';
                                let celdasTD = Array.from(document.querySelectorAll('td'));
                                
                                for (let i = 0; i < celdasTD.length; i++) {
                                    let t = celdasTD[i].textContent.trim();
                                    if (t === "Nombre:" && celdasTD[i + 1]) taller = getFullText(celdasTD[i + 1]);
                                    if (t.includes("Veh") && t.includes("culo") && celdasTD[i + 1]) modelo = getFullText(celdasTD[i + 1]);
                                    if (t.includes("No. Serie") && celdasTD[i + 1]) vin = getFullText(celdasTD[i + 1]);
                                    if (t === "Marca:" && celdasTD[i + 1]) marca = getFullText(celdasTD[i + 1]).replace(/\./g, "").trim();
                                    if (t === "Modelo:" && celdasTD[i + 1] && !ano) {
                                        let c = getFullText(celdasTD[i + 1]);
                                        if (/^\d{4}$/.test(c)) ano = c;
                                    }
                                }
                                
                                let regexAsig = /Fecha Asignaci[oó]n\s*[:]?\s*([0-9]{1,2}[-\/][a-zA-Z0-9]{2,4}[-\/][0-9]{2,4})/i;
                                let matchTxt = document.body.innerText.match(regexAsig);
                                if(matchTxt) fecha_asig = matchTxt[1];

                                let partidas = [];
                                let trs = Array.from(document.querySelectorAll('tr'));
                                for (let tr of trs) {
                                    let tds = Array.from(tr.querySelectorAll('td'));
                                    if (tds.length >= 8) {
                                        let txt0 = tds[0].textContent.trim();
                                        if (txt0.length > 0 && !isNaN(txt0) && Number(txt0) > 0) {
                                            partidas.push({
                                                cantidad: txt0,
                                                descripcion: getFullText(tds[3]), 
                                                origen: tds[4] ? getFullText(tds[4]) : '',
                                                precio: tds[5] ? tds[5].textContent.trim() : '', 
                                                fecha_promesa: tds[8] ? tds[8].textContent.trim() : ''
                                            });
                                        }
                                    }
                                }
                                return { taller, marca, modelo, ano, vin, fecha_asig, partidas };
                            }
                        """)

                        partidas_siniestro = 0
                        for p_item in datos_raw.get('partidas', []):
                            desc_limpia = str(p_item['descripcion']).replace("...", "").strip()
                            if not desc_limpia or len(desc_limpia) < 3 or desc_limpia.upper() in ["CÓDIGO", "DESCRIPCION", "CANTIDAD"]: continue

                            partidas_extraidas.append({
                                'siniestro': num_siniestro, 'taller': datos_raw.get('taller', '').strip(),
                                'marca': datos_raw.get('marca', '').strip(), 'modelo': datos_raw.get('modelo', '').strip(),
                                'ano': datos_raw.get('ano', '').strip(), 'vin': datos_raw.get('vin', '').strip(),
                                'cantidad': str(p_item.get('cantidad', '1')).strip(),
                                'origen': p_item['origen'], 'descripcion': desc_limpia,
                                'precio': limpiar_precio(p_item['precio']),
                                'fecha_promesa': convertir_a_fecha_excel(p_item['fecha_promesa']),
                                'fecha_asignacion': convertir_a_fecha_excel(datos_raw.get('fecha_asig', ''))
                            })
                            partidas_siniestro += 1
                        
                        if partidas_siniestro == 0:
                            fallos_siniestro[num_siniestro] = fallos_siniestro.get(num_siniestro, 0) + 1
                            if fallos_siniestro[num_siniestro] >= 2:
                                ya_procesados.add(num_siniestro)
                                print(f"[{idx+1}/{total_s}] | Siniestro {num_siniestro} omitido tras 2 intentos sin partidas.")
                            else:
                                print(f"[{idx+1}/{total_s}] | ⚠️ Siniestro {num_siniestro} devolvió 0 partidas (posible atasco). Reiniciando para reintentarlo...")
                                hubo_timeout = True
                                break
                        else:
                            partidas_de_este = [p for p in partidas_extraidas if str(p.get("siniestro", "")).strip() == str(num_siniestro).strip()]
                            huella_actual = calcular_huella_siniestro(partidas_de_este)
                            sin_clave = str(num_siniestro).strip().upper()
                            reg_previo = control_pdfs.get(sin_clave)
                            fallo_pdf_timeout = False

                            if reg_previo and reg_previo.get("huella") == huella_actual and not forzar_pdfs:
                                tag_pdf = " | ⏭️ Sin cambios (omitido)"
                            else:
                                if not reg_previo:
                                    nueva_ver = 1
                                    nom_pdf = f"SIN {sin_clave}.pdf"
                                    motivo = "Nuevo"
                                else:
                                    nueva_ver = int(reg_previo.get("version", 1)) + 1
                                    nom_pdf = f"SIN {sin_clave}-{nueva_ver}.pdf"
                                    motivo = f"Modificado v{nueva_ver}"

                                estado_pdf, info_pdf = guardar_pdf_siniestro_multi(
                                    context,
                                    frame_derecho,
                                    num_siniestro,
                                    carpeta_pdfs_multi,
                                    forzar=True,
                                    nombre_archivo=nom_pdf
                                )
                                fallo_pdf_timeout = (estado_pdf != "GUARDADO" and "Timeout" in str(info_pdf))
                                if estado_pdf == "GUARDADO":
                                    tz_mx_pdf = datetime.timezone(datetime.timedelta(hours=-6))
                                    control_pdfs[sin_clave] = {
                                        "huella": huella_actual,
                                        "version": nueva_ver,
                                        "archivo": nom_pdf,
                                        "actualizado": datetime.datetime.now(tz_mx_pdf).strftime("%Y-%m-%d %H:%M")
                                    }
                                    hubo_cambios_control = True
                                    tag_pdf = f" | 📄 {nom_pdf} ({motivo})"
                                else:
                                    tag_pdf = f" | ⚠️ PDF omitido ({info_pdf})"

                            if fallo_pdf_timeout:
                                fallos_siniestro[num_siniestro] = fallos_siniestro.get(num_siniestro, 0) + 1
                                if fallos_siniestro[num_siniestro] >= 2:
                                    ya_procesados.add(num_siniestro)
                                    print(f"[{idx+1}/{total_s}] | Siniestro {num_siniestro} procesado (PDF omitido tras 2 intentos).{tag_pdf}")
                                else:
                                    partidas_extraidas = [p for p in partidas_extraidas if str(p.get("siniestro", "")).strip() != str(num_siniestro).strip()]
                                    print(f"[{idx+1}/{total_s}] | ⚠️ Timeout en PDF de {num_siniestro}. Reiniciando para reintentarlo...{tag_pdf}")
                                    hubo_timeout = True
                                    break
                            else:
                                ya_procesados.add(num_siniestro)
                                print(f"[{idx+1}/{total_s}] | Siniestro {num_siniestro} procesado.{tag_pdf}")

                        try:
                            btn_regresar = frame_derecho.locator("input[value='Regresar'], button:has-text('Regresar')")
                            if btn_regresar.count() > 0: 
                                btn_regresar.first.click(timeout=10000)
                                time.sleep(2) 
                            else: 
                                page.click("text=Piezas Pendientes de Entregar al Taller", timeout=10000)
                                time.sleep(2)
                        except:
                            page.goto(PORTAL_URL)
                            time.sleep(3)
                            page.click("text=Piezas Pendientes de Entregar al Taller")
                            time.sleep(3)

                    except Exception as e_siniestro:
                        if "Timeout" in str(e_siniestro):
                            print(f"  [!] 🚨 Atasco detectado (Timeout) en siniestro {num_siniestro}. Reiniciando navegador...")
                            hubo_timeout = True
                            break 
                        else:
                            print(f"  [!] Error en siniestro {num_siniestro}: {e_siniestro}")
                            ya_procesados.add(num_siniestro) 
                            continue

            except Exception as e_global: 
                print(f"[!] Error global: {e_global}")
                if "Timeout" in str(e_global): hubo_timeout = True
            finally:
                try: browser.close()
                except: pass
        
        if not hubo_timeout:
            break 
    if hubo_cambios_control:
            guardar_control_pdfs_sheets(control_pdfs)
    return partidas_extraidas

def vaciar_a_base_maestra(partidas_web):
    if not partidas_web: return
    
    print("\n[3/3] Conectando a Google Sheets para inyección y validación...")
    try:
        scopes = ['https://www.googleapis.com/auth/spreadsheets', 'https://www.googleapis.com/auth/drive']
        credenciales = Credentials.from_service_account_file('credentials.json', scopes=scopes)
        cliente = gspread.authorize(credenciales)
        doc = cliente.open_by_key(SHEET_ID)
        
        ws_uni = doc.worksheet("BD_UNIFICADA")
        try: ws_hist = doc.worksheet("BD_HISTORICO")
        except: ws_hist = None

        datos_uni = ws_uni.get_all_values()
        datos_hist = ws_hist.get_all_values() if ws_hist else []

        encabezados_uni = datos_uni[0] if datos_uni else []
        mapa_uni = obtener_mapa_columnas_lista(encabezados_uni)

        encabezados_hist = datos_hist[0] if datos_hist else []
        mapa_hist = obtener_mapa_columnas_lista(encabezados_hist)

        existentes = {}

        def registrar_existentes(datos_hoja, nombre_hoja, mapa_c):
            c_id = mapa_c.get('ID_Principal')
            c_desc = mapa_c.get('Descripcion')
            c_aseg = mapa_c.get('Aseguradora')
            if c_id is None or c_desc is None: return
            for i, row in enumerate(datos_hoja):
                if i == 0: continue
                if len(row) > c_id and len(row) > c_desc:
                    aseg = str(row[c_aseg]).upper() if c_aseg is not None and len(row) > c_aseg else ""
                    if aseg == "MULTI":
                        llave = f"{str(row[c_id]).strip()}_{str(row[c_desc]).strip()}"
                        if llave not in existentes:
                            existentes[llave] = (nombre_hoja, i + 1, row, mapa_c)

        registrar_existentes(datos_uni, 'UNI', mapa_uni)
        registrar_existentes(datos_hist, 'HIST', mapa_hist)

        filas_a_insertar = []
        cambios_precio = []
        alertas_precio_1 = []
        piezas_reactivadas = [] 
        reporte_whatsapp = {}
        
        celdas_a_actualizar_uni = []
        celdas_a_actualizar_hist = []

        tz_mx = datetime.timezone(datetime.timedelta(hours=-6))
        hoy = datetime.datetime.now(tz_mx)

        for p in partidas_web:
            llave = f"{p['siniestro']}_{p['descripcion']}"
            
            precio_flotante = 0.0
            try: precio_flotante = float(str(p['precio']).replace('$', '').replace(',', '').strip())
            except: pass

            if precio_flotante == 1.0:
                alertas_precio_1.append(f"⚠️ {p['siniestro']} | {p['taller'][:20]:<20} | 1x {p['descripcion']}")

            if llave in existentes:
                hoja_ext, fila_existente, row_datos, map_cols = existentes[llave]
                
                c_estatus = map_cols.get('Estatus')
                c_vin = map_cols.get('VIN')
                c_modelo = map_cols.get('Modelo')
                c_origen = map_cols.get('Origen')
                c_precio = map_cols.get('Precio')

                def agregar_celda(col_idx, valor):
                    celda = gspread.Cell(row=fila_existente, col=col_idx + 1, value=valor)
                    if hoja_ext == 'UNI': celdas_a_actualizar_uni.append(celda)
                    else: celdas_a_actualizar_hist.append(celda)
                
                if c_estatus is not None:
                    estatus_actual = str(row_datos[c_estatus]).strip().upper() if len(row_datos) > c_estatus else ""
                    if "CANCELADO" in estatus_actual or "REEMBOLSADO" in estatus_actual:
                        agregar_celda(c_estatus, "POR CONFIRMAR")
                        if len(row_datos) > c_estatus: row_datos[c_estatus] = "POR CONFIRMAR"
                        piezas_reactivadas.append(f"🔄 REACTIVADO: {p['siniestro']:<10} | {p['taller'][:20]:<20} | 1x {p['descripcion']}")
                
                if c_vin is not None and p['vin'] and "..." not in p['vin']:
                    vin_actual = str(row_datos[c_vin]).strip() if len(row_datos) > c_vin else ""
                    if "..." in vin_actual or not vin_actual:
                        agregar_celda(c_vin, p['vin'])
                        if len(row_datos) > c_vin: row_datos[c_vin] = p['vin']

                if c_modelo is not None and p['modelo'] and "..." not in p['modelo']:
                    mod_actual = str(row_datos[c_modelo]).strip() if len(row_datos) > c_modelo else ""
                    if "..." in mod_actual or not mod_actual:
                        agregar_celda(c_modelo, p['modelo'])
                        if len(row_datos) > c_modelo: row_datos[c_modelo] = p['modelo']

                if c_origen is not None and p['origen'] and "..." not in p['origen']:
                    ori_actual = str(row_datos[c_origen]).strip() if len(row_datos) > c_origen else ""
                    if "..." in ori_actual or not ori_actual:
                        agregar_celda(c_origen, p['origen'])
                        if len(row_datos) > c_origen: row_datos[c_origen] = p['origen']

                precio_excel_raw = row_datos[c_precio] if c_precio is not None and len(row_datos) > c_precio else 0
                try: precio_actual_excel = float(str(precio_excel_raw).replace('$', '').replace(',', '').strip())
                except: precio_actual_excel = 0.0
                
                if precio_flotante != precio_actual_excel and precio_flotante > 0:
                    cambios_precio.append(f"⚠ {p['siniestro']:<10} | {p['descripcion'][:25]:<25} | De ${precio_actual_excel:,.2f} a ${precio_flotante:,.2f}")
                    if c_precio is not None:
                        agregar_celda(c_precio, precio_flotante)
            else:
                nueva_fila = [""] * len(encabezados_uni) 
                
                if 'Aseguradora' in mapa_uni: nueva_fila[mapa_uni['Aseguradora']] = 'MULTI'
                if 'ID_Principal' in mapa_uni: nueva_fila[mapa_uni['ID_Principal']] = p['siniestro']
                if 'Taller' in mapa_uni: nueva_fila[mapa_uni['Taller']] = p['taller']
                if 'Marca' in mapa_uni: nueva_fila[mapa_uni['Marca']] = p['marca']
                if 'Modelo' in mapa_uni: nueva_fila[mapa_uni['Modelo']] = p['modelo']
                if 'Año' in mapa_uni: nueva_fila[mapa_uni['Año']] = p['ano']
                if 'VIN' in mapa_uni: nueva_fila[mapa_uni['VIN']] = p['vin']
                if 'Origen' in mapa_uni: nueva_fila[mapa_uni['Origen']] = p['origen']
                if 'Cantidad' in mapa_uni: nueva_fila[mapa_uni['Cantidad']] = p.get('cantidad', '1')
                if 'Descripcion' in mapa_uni: nueva_fila[mapa_uni['Descripcion']] = p['descripcion']
                if 'Precio' in mapa_uni: nueva_fila[mapa_uni['Precio']] = precio_flotante
                if 'Fecha_Asignacion' in mapa_uni: nueva_fila[mapa_uni['Fecha_Asignacion']] = formato_fecha_mex(p.get('fecha_asignacion') or hoy)
                if 'Fecha_Vencimiento' in mapa_uni: nueva_fila[mapa_uni['Fecha_Vencimiento']] = formato_fecha_mex(p['fecha_promesa'])
                if 'Estatus' in mapa_uni: nueva_fila[mapa_uni['Estatus']] = 'POR CONFIRMAR'
                
                filas_a_insertar.append(nueva_fila)

                sin_key = p['siniestro']
                if sin_key not in reporte_whatsapp:
                    reporte_whatsapp[sin_key] = {'taller': str(p['taller']).upper() if p['taller'] else 'N/A', 'vehiculo': f"{p['marca']} {p['modelo']} {p['ano']}".upper().strip(), 'piezas': {}}
                
                desc_key = str(p['descripcion']).upper()
                if desc_key in reporte_whatsapp[sin_key]['piezas']: reporte_whatsapp[sin_key]['piezas'][desc_key] += int(p.get('cantidad', '1'))
                else: reporte_whatsapp[sin_key]['piezas'][desc_key] = int(p.get('cantidad', '1'))

        if celdas_a_actualizar_uni:
            ws_uni.update_cells(celdas_a_actualizar_uni, value_input_option='USER_ENTERED')
            print(f"✅ Se aplicaron {len(celdas_a_actualizar_uni)} auto-correcciones en BD_UNIFICADA.")
            
        if celdas_a_actualizar_hist:
            ws_hist.update_cells(celdas_a_actualizar_hist, value_input_option='USER_ENTERED')
            print(f"✅ Se aplicaron {len(celdas_a_actualizar_hist)} auto-correcciones en BD_HISTORICO.")

        if filas_a_insertar:
            ws_uni.append_rows(filas_a_insertar, value_input_option='USER_ENTERED', table_range="A1:B")
            print(f"✅ Se inyectaron {len(filas_a_insertar)} piezas NUEVAS a la nube.")
        else:
            print("✅ No hubo piezas nuevas para inyectar.")

        if reporte_whatsapp:
            print("\n" + "="*50)
            print(" 📱 REPORTES LISTOS PARA COPIAR A WHATSAPP ")
            print("="*50 + "\n")
            for sin, datos_wa in reporte_whatsapp.items():
                mensaje = "🚨 *NUEVA ASIGNACIÓN* 🚨\n"
                mensaje += f"🏢 *Taller:* {datos_wa['taller'].strip()}\n"
                mensaje += f"📄 *Siniestro:* {sin.strip()}\n"
                mensaje += f"🚗 *Vehículo:* {datos_wa['vehiculo'].strip()}\n\n"
                mensaje += "*📦 Piezas:*\n"
                for desc, cant in datos_wa['piezas'].items():
                    mensaje += f"🔹 {cant}x {desc.strip()}\n"
                
                print(mensaje)
                print(" " + "_"*40 + "\n")
            
        if piezas_reactivadas:
            print("\n🔄 PIEZAS REACTIVADAS (Estaban canceladas y regresaron al portal):")
            for r in sorted(set(piezas_reactivadas)): print(r)

        if cambios_precio:
            print("\n🟠 CAMBIOS DE PRECIO DETECTADOS Y ACTUALIZADOS:")
            for c in sorted(set(cambios_precio)): print(c)
            
        if alertas_precio_1:
            print("\n🟡 ALERTAS DE PRECIO $1.00 (Revisar posible error de cotización):")
            for a in sorted(set(alertas_precio_1)): print(a)
            
        print("\n" + "!"*80)
        print(" 🚨 REVISIÓN DE ESTATUS CRÍTICO EN BASE MAESTRA (HOY Y VENCIDOS) 🚨")
        print("!"*80)

        partidas_vencidas_db = []
        partidas_hoy_db = []
        partidas_pend_envio_db = []

        def revisar_criticos(hoja_ws, mapa):
            c_venc = mapa.get('Fecha_Vencimiento')
            c_sin = mapa.get('ID_Principal')
            c_taller = mapa.get('Taller')
            c_est = mapa.get('Estatus')
            c_desc = mapa.get('Descripcion')
            
            if c_est is not None and c_venc is not None and c_sin is not None:
                datos_act = hoja_ws.get_all_values()
                headers_act = [str(h).strip().upper() for h in datos_act[0]] if datos_act else []
                c_com = next((i for i, h in enumerate(headers_act) if "COMENTARIO" in h or "OBSERVACION" in h), None)
                for j, r in enumerate(datos_act):
                    if j == 0: continue
                    def g_val(row_array, index): return str(row_array[index]).strip() if index is not None and index < len(row_array) else ""
                    
                    estatus = g_val(r, c_est).upper()
                    coment_up = g_val(r, c_com).upper() if c_com is not None else ""
                    es_pend_envio = ("PEND. ENV" in coment_up) or (estatus in ["PEND. ENVÍO", "PEND. ENVIO"])
                    if estatus in ["POR CONFIRMAR", "EN PROCESAMIENTO", "EN TRANSITO", "PEND. ENVÍO", "PEND. ENVIO"] and es_pend_envio:
                        sin_val = g_val(r, c_sin).replace('.0','')
                        taller_val = g_val(r, c_taller)[:20] if g_val(r, c_taller) else 'N/A'
                        desc_val = g_val(r, c_desc)
                        partidas_pend_envio_db.append(f"📦 {sin_val:<10} | {taller_val:<20} | 1x {desc_val} ({estatus})")
                    elif estatus in ["POR CONFIRMAR", "EN PROCESAMIENTO", "EN TRANSITO"]:
                        fecha_venc_raw = g_val(r, c_venc)
                        fecha_venc_date = None
                        if fecha_venc_raw:
                            fecha_parsed = convertir_a_fecha_excel(fecha_venc_raw)
                            if isinstance(fecha_parsed, datetime.datetime):
                                fecha_venc_date = fecha_parsed.date()
                        
                        if fecha_venc_date:
                            dias_restantes = (fecha_venc_date - hoy.date()).days
                            if dias_restantes <= 0:
                                sin_val = g_val(r, c_sin).replace('.0','')
                                taller_val = g_val(r, c_taller)[:20] if g_val(r, c_taller) else 'N/A'
                                desc_val = g_val(r, c_desc)
                                
                                if dias_restantes < 0:
                                    partidas_vencidas_db.append(f"❌ {abs(dias_restantes):02d} día(s): {sin_val:<10} | {taller_val:<20} | 1x {desc_val} ({estatus})")
                                elif dias_restantes == 0:
                                    partidas_hoy_db.append(f"⚠️ {sin_val:<10} | {taller_val:<20} | 1x {desc_val} ({estatus})")

        revisar_criticos(ws_uni, mapa_uni)
        if ws_hist: revisar_criticos(ws_hist, mapa_hist)

        if partidas_vencidas_db:
            print("\n🔴 PARTIDAS VENCIDAS (Riesgo de reasignación o cancelación):")
            for v in sorted(set(partidas_vencidas_db), key=lambda x: x.split(': ')[1] if ': ' in x else x): 
                print(v)
            print("-" * 80)
        else:
            print("\n🔴 PARTIDAS VENCIDAS:\n  ✅ No hay partidas vencidas de días anteriores.")
            
        if partidas_hoy_db:
            print("\n⚠️ PARTIDAS POR VENCER (El día de hoy):")
            for h in sorted(set(partidas_hoy_db), key=lambda x: x.split(': ')[1] if ': ' in x else x): 
                print(h)
            print("-" * 80)

        if partidas_pend_envio_db:
            print("\n🟡 COMPROMISOS CON TALLER (Recibidos en portal / Pend. envío):")
            for pe in sorted(set(partidas_pend_envio_db)):
                print(pe)
            print("-" * 80) 

    except Exception as e:
        print(f"\n❌ Error al conectar/procesar en Google Sheets: {e}")

if __name__ == "__main__":
    datos = extraer_datos_multi()
    vaciar_a_base_maestra(datos)