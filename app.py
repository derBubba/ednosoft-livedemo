from pydoc import doc

from streamlit_calendar import calendar as st_calendar
import streamlit as st
import streamlit.components.v1 as components
import sys
import pandas as pd
import google.generativeai as genai
import os
import tempfile
import base64
import math
import sqlite3
import numpy as np
import shutil
import re
from pypdf import PdfReader
import io
import hashlib
import calendar
import zipfile
from PIL import Image
from datetime import datetime, date, timedelta
from fpdf import FPDF
from streamlit_drawable_canvas import st_canvas

# --- BASIS-KONFIGURATION ---
try:
    app_icon = Image.open("icon.ico")
except:
    try:
        app_icon = Image.open("icon.ico")
    except:
        app_icon = "🏥"

st.set_page_config(page_title="EdNoSoft", page_icon=app_icon, layout="wide")

# --- FARBSCHEMA INITIALISIEREN ---
if "wg_colors" not in st.session_state:
    st.session_state.wg_colors = {
        "Sonstige": "#e91e63",   
        "Mitarbeiter": "#ffeb3b" 
    }

# --- DESIGN & CSS ---
st.markdown("""
<style>
a.header-anchor { display: none !important; }
[data-testid="stHeaderActionElements"] { display: none !important; }
iframe[title*="canvas"] { background-color: #f4f6f8 !important; border-radius: 8px !important; }
[data-testid="stAppViewContainer"] { background: linear-gradient(135deg, #E3F2FD 0%, #F8FDFF 50%, #FFFFFF 100%); }
[data-testid="stSidebar"] { background-color: #F4F7F9; border-right: 1px solid #E0E6ED; }
div[data-testid="stButton"] > button { min-height: 3.5rem; border-radius: 8px; font-weight: 600; border: 1px solid #ccc; box-shadow: 0 2px 4px rgba(0,0,0,0.05); transition: all 0.2s ease-in-out; }
div[data-testid="stButton"] > button:hover { box-shadow: 0 4px 8px rgba(0,0,0,0.1); transform: translateY(-1px); }
.chat-bubble { border-radius: 12px; padding: 10px 15px; margin-bottom: 5px; box-shadow: 1px 2px 5px rgba(0,0,0,0.05); color: #000; font-family: sans-serif; }
.chat-bubble-info { border: 1px solid #e0e0e0; }
.pinned-msg { border: 2px solid #ffb300; }
.pinned-header { color: #f57f17 !important; }
.chat-header { font-size: 0.8rem; font-weight: bold; margin-bottom: 6px; display: flex; justify-content: space-between; border-bottom: 1px solid rgba(0,0,0,0.05); padding-bottom: 4px; }
.chat-msg { font-size: 0.95rem; line-height: 1.4; }
.budget-card { background-color: #ffffff; padding: 20px; border-radius: 10px; border: 1px solid #e0e0e0; margin-bottom: 20px; box-shadow: 0 4px 10px rgba(0,0,0,0.05); }
[data-stale="true"], [data-stale="false"], [data-stale] { opacity: 1 !important; transition: none !important; filter: none !important; }
.stApp, .stApp > main, [data-testid="stAppViewContainer"], [data-testid="stAppViewBlockContainer"] { opacity: 1 !important; transition: none !important; }
input:disabled, textarea:disabled, select:disabled, button:disabled { opacity: 1 !important; background-color: transparent !important; color: inherit !important; -webkit-text-fill-color: inherit !important; }
[data-testid="stStatusWidget"] div { display: none !important; }
[data-testid="stStatusWidget"] { background-color: #ffffff !important; padding: 8px 16px !important; border-radius: 20px !important; box-shadow: 0 4px 10px rgba(0,0,0,0.1) !important; border: 1px solid #e0e6ed !important; display: flex !important; align-items: center !important; justify-content: center !important; flex-direction: row !important; gap: 10px !important; opacity: 1 !important; }
[data-testid="stStatusWidget"]::before { content: ""; display: block; width: 14px; height: 14px; border: 3px solid rgba(15, 76, 129, 0.2); border-top-color: #0f4c81; border-radius: 50%; animation: edno-spin 0.8s linear infinite; }
[data-testid="stStatusWidget"]::after { content: "lädt..."; font-family: sans-serif; font-size: 13px; font-weight: 600; color: #0f4c81; }
@keyframes edno-spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }
[data-testid="stTextInput"] div[data-baseweb="input"], [data-testid="stTextArea"] div[data-baseweb="textarea"], [data-testid="stSelectbox"] div[data-baseweb="select"] { opacity: 1 !important; background-color: white !important; filter: none !important; transition: none !important; }
</style>
""", unsafe_allow_html=True)

# --- DEMO-DATENBANK (SANDKASTEN-LOGIK) ---
if "demo_db_path" not in st.session_state:
    temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
    st.session_state.demo_db_path = temp_db.name
    temp_db.close()
    if os.path.exists("edno_databank.db"):
        shutil.copy("edno_databank.db", st.session_state.demo_db_path)

def get_conn():
    return sqlite3.connect(st.session_state.demo_db_path)

def lade_daten(tabelle, spalten):
    conn = get_conn()
    try:
        df = pd.read_sql_query(f"SELECT * FROM {tabelle}", conn)
        for col in spalten:
            if col not in df.columns:
                df[col] = ""
        return df
    except Exception:
        return pd.DataFrame(columns=spalten)
    finally:
        conn.close()

def speichere_daten(df, tabelle):
    conn = get_conn()
    df.to_sql(tabelle, conn, if_exists="replace", index=False)
    conn.close()

UPLOAD_FOLDER = "medikationsplaene"
QM_FOLDER = "qm_dokumente"
ITP_FOLDER = "itp_dokumente"
ARZT_FOLDER = "arzt_dokumente"
MA_FOLDER = "ma_dokumente"
ARCHIV_FOLDER = "archiv_dokumente"
PROTOKOLL_FOLDER = "protokolle_dokumente"

for f in [UPLOAD_FOLDER, QM_FOLDER, ITP_FOLDER, ARZT_FOLDER, MA_FOLDER, ARCHIV_FOLDER, PROTOKOLL_FOLDER]:
    if not os.path.exists(f):
        os.makedirs(f)

# --- GLOBALE LISTEN & EINSTELLUNGEN ---
TRAEGER_LISTE = ["Lebenshilfe e.V.", "AWO", "Caritas", "Diakonie", "DRK", "ASB", "Pflegedienst", "Sonstige"]
ROLLEN_LISTE = ["Leitung", "stellv. Leitung", "Fachkraft", "Hilfskraft", "Auszubildende:r", "Praktikant:in", "Sonstige"]
LEISTUNGSARTEN = ["Fachleistung (Einzel)", "Fachleistung (Gruppe)", "Ersetzende Leistung (Einzel)", "Ersetzende Leistung (Gruppe)", "Ausfallzeit", "Sonstiges"]
MA_KATEGORIEN = ["Arbeitsvertrag", "Zeugnisse", "Fortbildungen", "Belehrungen", "Sonstiges"]
QM_KATEGORIEN = ["Konzepte", "Formulare", "Richtlinien", "Protokolle", "Sonstiges"]
ARZT_KATEGORIEN = ["Befund", "Verordnung", "Medikationsplan", "Krankenhausbericht", "Blutdrucktabelle", "Gewichtstabelle", "Sonstiges"]

LANDKREISE_MV = {
    "Landkreis Rostock": "Landkreis Rostock\nSozialamt\nAm Wall 3-5\n18273 Güstrow",
    "Nordwestmecklenburg": "Landkreis Nordwestmecklenburg\nSozialamt\nRostocker Str. 76\n23970 Wismar",
    "Ludwigslust-Parchim": "Landkreis Ludwigslust-Parchim\nSozialamt\nPutlitzer Str. 25\n19370 Parchim",
    "Mecklenburgische Seenplatte": "Landkreis Mecklenburgische Seenplatte\nSozialamt\nPlatanenstraße 43\n17033 Neubrandenburg",
    "Vorpommern-Rügen": "Landkreis Vorpommern-Rügen\nSozialamt\nCarl-Heydemann-Ring 67\n18437 Stralsund",
    "Vorpommern-Greifswald": "Landkreis Vorpommern-Greifswald\nSozialamt\nFeldstraße 85a\n17489 Greifswald",
    "Schwerin (Stadt)": "Landeshauptstadt Schwerin\nSozialamt\nAm Packhof 2-6\n19053 Schwerin",
    "Rostock (Stadt)": "Hanse- und Universitätsstadt Rostock\nSozialamt\nSt.-Georg-Straße 109\n18055 Rostock",
    "Sonstiges": ""
}

cols_settings = ["Traeger_Name", "Traeger_Standort", "Lizenzschluessel", "Traeger_IBAN", "Traeger_BIC", "Traeger_Bank", "Standard_Stundensatz", "Standard_Landkreis", "Landkreis_Adresse"]
df_settings = lade_daten("einstellungen", cols_settings)
if df_settings.empty:
    df_settings = pd.DataFrame([{"Traeger_Name": "EdNoSoft Muster-Träger", "Traeger_Standort": "", "Lizenzschluessel": "", "Traeger_IBAN": "", "Traeger_BIC": "", "Traeger_Bank": "", "Standard_Stundensatz": "65.50", "Standard_Landkreis": "Landkreis / Kostenträger", "Landkreis_Adresse": ""}])
    speichere_daten(df_settings, "einstellungen")

global_traeger = str(df_settings.iloc[0]["Traeger_Name"])

# --- INTELLIGENTE PDF KLASSE ---
class EdNoSoftPDF(FPDF):
    def header(self):
        self.set_font("Arial", "I", 8)
        self.set_text_color(150, 150, 150) 
        logo_w = 22 
        logo_x = self.w - logo_w - 10 
        logo_y = 8 
        text_w = 20
        text_x = logo_x - text_w - 2 
        if os.path.exists("custom_logo.png"):
            self.image("custom_logo.png", x=logo_x, y=logo_y, w=logo_w)
        elif os.path.exists("ednosoft_logo.png"):
            self.image("ednosoft_logo.png", x=logo_x, y=logo_y, w=logo_w)
            self.set_xy(text_x, logo_y + 2) 
            self.cell(text_w, 5, "erstellt mit", align='R')
        else:
            self.set_xy(text_x, logo_y + 2)
            self.cell(text_w, 5, "erstellt mit", align='R')
            self.set_font("Arial", "B", 8)
            self.set_xy(logo_x, logo_y + 2)
            self.cell(logo_w, 5, "EdNoSoft", align='L')
        self.set_text_color(0, 0, 0)
        self.set_y(22)

df_wg = lade_daten("wohngruppen", ["Name"])
WOHNGRUPPEN = df_wg["Name"].tolist()

wg_colors = {"Sonstige": "gray"}
_farben = ["#007bff", "#28a745", "#fd7e14", "#6f42c1", "#e83e8c", "#17a2b8"]
for i, wg_name in enumerate(WOHNGRUPPEN):
    wg_colors[wg_name] = _farben[i % len(_farben)]

def erstelle_pdf(row):
    pdf = EdNoSoftPDF()
    pdf.add_page()
    pdf.set_fill_color(240, 240, 240)
    pdf.set_font("Arial", "B", 16)
    pdf.cell(0, 15, "STAMMDATEN KLIENT:IN", ln=True, align='C', fill=True)
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 10, str(row['Name']).encode('latin-1', 'replace').decode('latin-1'), ln=True, align='C')
    
    def draw_section(title, content_dict):
        pdf.ln(5)
        pdf.set_font("Arial", "B", 11)
        pdf.cell(0, 7, title, ln=True)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.set_font("Arial", "", 9)
        for k, v in content_dict.items():
            if v and str(v).strip() != "":
                pdf.set_font("Arial", "B", 9)
                pdf.write(6, f"{k}: ")
                pdf.set_font("Arial", "", 9)
                safe_val = str(v).encode('latin-1', 'replace').decode('latin-1')
                pdf.write(6, f"{safe_val}\n")
                
    draw_section("BASISDATEN & KONTAKT", {
        "Geburtsdatum": row.get('Geburtsdatum',''), 
        "Wohnort": row.get('Wohnort',''), 
        "Sonstige Anschriften": row.get('Sonstige_Anschriften',''),
        "Träger": f"{row.get('Traeger','')} ({row.get('Traeger_Detail','')})", 
        "Standort": row.get('Traeger_Standort',''), 
        "Kontakt": f"Tel: {row.get('Traeger_Tel','')} / Mail: {row.get('Traeger_Mail','')}"
    })
    
    kasse_info = f"{row.get('Krankenkasse','')}"
    if row.get('Versicherungsnummer'): kasse_info += f" (Vers-Nr: {row['Versicherungsnummer']})"
    draw_section("MEDIZINISCHE DETAILS & VERSORGUNG", {
        "Pflegegrad": row.get('Pflegegrad',''), 
        "Körpergröße": row.get('Koerpergroesse', ''), 
        "Krankenkasse": kasse_info, 
        "Ext. Pflegedienst": row.get('Pflegedienst', ''), 
        "Hausarzt & Fachärzte": row.get('Aktuelle_Aerzte', ''),
        "Diagnosen": row.get('Diagnosen',''), 
        "Hilfsmittel": row.get('Hilfsmittel', '')
    })
    
    if row.get('Allergien_Notfall'):
        pdf.ln(2); pdf.set_fill_color(255, 230, 230); pdf.set_font("Arial", "B", 10); pdf.set_text_color(200, 0, 0)
        pdf.cell(0, 7, "WICHTIG: ALLERGIEN / NOTFALL", ln=True, fill=True)
        pdf.set_font("Arial", "", 9); pdf.multi_cell(0, 6, str(row['Allergien_Notfall']).encode('latin-1', 'replace').decode('latin-1'))
        pdf.set_text_color(0, 0, 0)
        
    draw_section("ARBEITSVERHÄLTNIS / BESCHÄFTIGUNG", {
        "Status": row.get('Arbeit_Status',''), 
        "Zeiten zuhause / Anwesenheit": row.get('Arbeit_Zeiten',''),
        "Ort / Bereich": row.get('Arbeit_Ort',''), 
        "Wochentage": row.get('Arbeit_Tage',''), 
        "Anschrift": row.get('Arbeit_Anschrift',''), 
        "Telefon": row.get('Arbeit_Tel',''), 
        "Gruppenbetreuer:in": row.get('Arbeit_Betreuer',''), 
        "Fahrdienst": row.get('Arbeit_Fahrdienst','')
    })

    aufg = []
    if str(row.get('Betreuung_Gesundheit'))=="True": aufg.append("Gesundheitsfürsorge")
    if str(row.get('Betreuung_Vermoegen'))=="True": aufg.append("Vermögenssorge")
    if str(row.get('Betreuung_Aemter'))=="True": aufg.append("Vertretung Ämter/Behörden")
    if str(row.get('Betreuung_Sonstiges'))=="True": aufg.append(f"Sonstiges ({row.get('Betreuung_Sonstiges_Text','')})")

    draw_section("GESETZLICHE BETREUUNG & ANGEHÖRIGE", {
        "Betreuer:in Name": row.get('Betreuer_Name',''), 
        "Anschrift": row.get('Betreuer_Anschrift',''),
        "Telefon": row.get('Betreuer_Nummer',''), 
        "E-Mail": row.get('Betreuer_Mail',''),
        "Aufgabenkreise": ", ".join(aufg) if aufg else "",
        "Vollmachten": row.get('Betreuung_Vollmachten',''),
        "Angehörige (Kontakte)": row.get('Angehoerige_Text','')
    })
    
    docs = []
    if str(row.get("Doc_Ausweis"))=="True": docs.append(f"Personalausweis (Ablauf: {row.get('Doc_Ausweis_Ablauf','-')})")
    if str(row.get("Doc_Schwerb"))=="True": docs.append(f"Schwerbehindertenausweis (GdB {row.get('Doc_Schwerb_Prozent','-')} | Ablauf: {row.get('Doc_Schwerb_Ablauf','-')})")
    if str(row.get("Doc_Verskarte"))=="True": docs.append(f"Versichertenkarte (Ablauf: {row.get('Doc_Verskarte_Ablauf','-')})")
    if str(row.get("Doc_Impfpass"))=="True": docs.append(f"Impfpass (Ablauf: {row.get('Doc_Impfpass_Ablauf','-')})")
    if str(row.get("Doc_Sonstiges"))=="True": docs.append(f"Sonstiges: {row.get('Doc_Sonstiges_Text','-')} (Ablauf: {row.get('Doc_Sonstiges_Ablauf','-')})")
    
    draw_section("VORHANDENE DOKUMENTE", {"Hinterlegt": "\n".join(docs) if docs else "Keine Dokumente markiert"})

    if row.get("Medikamente_Datei"):
        f_path = os.path.join(UPLOAD_FOLDER, str(row["Medikamente_Datei"]))
        if os.path.exists(f_path):
            ext = f_path.split('.')[-1].lower()
            pdf.add_page()
            pdf.set_font("Arial", "B", 14)
            pdf.cell(0, 10, "ANHANG: MEDIKATIONSPLAN", ln=True, align='C')
            pdf.ln(5)
            if ext in ['png', 'jpg', 'jpeg']:
                try: pdf.image(f_path, x=10, y=30, w=190)
                except: pass
            elif ext in ['xlsx', 'xls']:
                try:
                    df_medi = pd.read_excel(f_path)
                    df_medi = df_medi.dropna(how='all')
                    cols_to_keep = [c for c in df_medi.columns if not str(c).startswith("Unnamed")]
                    df_medi = df_medi[cols_to_keep].fillna("")
                    if not df_medi.empty:
                        pdf.set_font("Arial", "", 7) 
                        num_cols = len(df_medi.columns)
                        col_w = 190 / num_cols if num_cols > 0 else 190
                        def draw_excel_row(row_data, is_header=False):
                            x = 10; y = pdf.get_y()
                            if y > 270: pdf.add_page(); y = pdf.get_y()
                            max_lines = 1
                            for txt in row_data:
                                if is_header: pdf.set_font("Arial", "B", 7)
                                else: pdf.set_font("Arial", "", 7)
                                txt_width = pdf.get_string_width(txt)
                                lines = math.ceil(txt_width / (col_w - 2)) if txt_width > 0 else 1
                                lines = max(lines, txt.count('\n') + 1)
                                if lines > max_lines: max_lines = lines
                            h = max_lines * 4 
                            for txt in row_data:
                                if is_header:
                                    pdf.set_fill_color(220, 220, 220)
                                    pdf.set_font("Arial", "B", 7)
                                    pdf.rect(x, y, col_w, h, 'DF') 
                                else:
                                    pdf.set_font("Arial", "", 7)
                                    pdf.rect(x, y, col_w, h) 
                                pdf.set_xy(x, y)
                                pdf.multi_cell(col_w, 4, txt, align='C') 
                                x += col_w
                            pdf.set_y(y + h)
                        headers = [str(c).encode('latin-1', 'replace').decode('latin-1') for c in df_medi.columns]
                        draw_excel_row(headers, is_header=True)
                        for _, d_row in df_medi.iterrows():
                            r_data = [str(d_row[c]).encode('latin-1', 'replace').decode('latin-1') for c in df_medi.columns]
                            draw_excel_row(r_data, is_header=False)
                except Exception as e:
                    pdf.set_font("Arial", "", 10)
                    pdf.cell(0, 10, f"Die Excel-Datei konnte nicht auf das PDF gedruckt werden. Fehler: {e}", ln=True)
            elif ext == 'pdf':
                pdf.set_font("Arial", "", 10)
                pdf.cell(0, 10, "Hinweis: Der Medikationsplan liegt digital als separates PDF vor.", ln=True, align='C')
                
    p_name = f"Stammdaten_{str(row['Name']).replace(' ', '_')}.pdf"
    pdf.output(p_name)
    return p_name

def erstelle_leistungsnachweis(row, monat_str, jahr_str, df_leis, bescheid_datum=""):
    pdf = EdNoSoftPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page(); pdf.set_fill_color(255, 255, 255); pdf.set_font("Arial", "B", 11)
    pdf.cell(0, 8, "Anlage 2: Leistungsquittung/ Surrogat (Anlage 9 LRV M-V)", ln=True, align='L'); pdf.ln(2)
    pdf.set_font("Arial", "", 9)
    pdf.cell(35, 8, "Name, Vorname", border=1); pdf.set_font("Arial", "B", 9)
    pdf.cell(90, 8, str(row['Name']).encode('latin-1','replace').decode('latin-1'), border=1); pdf.set_font("Arial", "", 9)
    pdf.cell(35, 8, "Bescheid vom:", border=1)
    pdf.cell(117, 8, str(bescheid_datum).encode('latin-1','replace').decode('latin-1'), border=1, ln=True)
    pdf.cell(35, 8, "Geburtsdatum", border=1)
    pdf.cell(90, 8, str(row.get('Geburtsdatum', '')).encode('latin-1','replace').decode('latin-1'), border=1)
    pdf.cell(35, 8, "FLS-Budgetzeitraum:", border=1)
    zeitraum_str = f"{row.get('Budget_Start', '')} - {row.get('Budget_Ende', '')}"
    pdf.cell(117, 8, zeitraum_str.encode('latin-1','replace').decode('latin-1'), border=1, ln=True)
    x1, y1 = pdf.get_x(), pdf.get_y()
    pdf.cell(35, 12, "Leistung:", border=1); pdf.set_font("Arial", "", 8)
    pdf.set_xy(x1+35, y1); pdf.cell(90, 6, "Soziale Teilhabe: Assistenzleistungen in der", border="LTR")
    pdf.set_xy(x1+35, y1+6); traeger_name = str(row['Traeger']).encode('latin-1','replace').decode('latin-1')
    pdf.cell(90, 6, f"Besonderen Wohnform der {traeger_name}", border="LBR")
    pdf.set_xy(x1+125, y1); pdf.set_font("Arial", "", 9); pdf.cell(35, 12, "FLS- Budget:", border=1)
    x_b = pdf.get_x()
    pdf.cell(29.25, 6, "Bef. EL", border=1, align='C'); pdf.cell(29.25, 6, "Bef. GL", border=1, align='C')
    pdf.cell(29.25, 6, "Ers. EL", border=1, align='C'); pdf.cell(29.25, 6, "Ers. GL", border=1, align='C')
    pdf.set_xy(x_b, y1+6)
    pdf.cell(29.25, 6, str(int(float(row.get('Budget_Einzel', 0)))), border=1, align='C'); pdf.cell(29.25, 6, str(int(float(row.get('Budget_Gruppe', 0)))), border=1, align='C')
    pdf.cell(29.25, 6, str(int(float(row.get('Budget_Ersetzend_E', 0)))), border=1, align='C'); pdf.cell(29.25, 6, str(int(float(row.get('Budget_Ersetzend_G', 0)))), border=1, align='C')
    pdf.set_xy(10, y1+12); pdf.ln(3); pdf.set_font("Arial", "", 9)
    pdf.cell(0, 6, "Ich, der/die Leistungsberechtigte (LB), habe Leistungen zur Sozialen Teilhabe in folgendem Umfang in Anspruch genommen:", ln=True); pdf.ln(1)
    
    y_start = pdf.get_y()
    def draw_head_cell(x, y, w, h, text):
        pdf.set_xy(x, y); pdf.cell(w, h, "", border=1, fill=True); pdf.set_xy(x, y)
        lines = text.split('\n'); offset = (h - (len(lines)*3.5)) / 2
        pdf.set_xy(x, y + offset - 1); pdf.multi_cell(w, 3.5, text.encode('latin-1','replace').decode('latin-1'), align='C')
        
    def draw_quittung_headers(y_pos):
        pdf.set_fill_color(160, 190, 220); pdf.set_font("Arial", "B", 7)
        draw_head_cell(10, y_pos, 20, 12, "Datum")
        pdf.set_xy(30, y_pos); pdf.cell(40, 6, "Dauer", border=1, align='C', fill=True)
        pdf.set_xy(30, y_pos+6); pdf.cell(10, 6, "bef. EL", border=1, align='C', fill=True); pdf.cell(10, 6, "bef. GL", border=1, align='C', fill=True); pdf.cell(10, 6, "ers. EL", border=1, align='C', fill=True); pdf.cell(10, 6, "ers. GL", border=1, align='C', fill=True)
        pdf.set_xy(70, y_pos); pdf.set_font("Arial", "B", 5.5); pdf.cell(30, 6, "Der/die LB hat die Leistung", border=1, align='C', fill=True)
        pdf.set_xy(70, y_pos+6); pdf.cell(15, 6, "abgenommen", border=1, align='C', fill=True); pdf.cell(15, 6, "bewertet", border=1, align='C', fill=True)
        pdf.set_font("Arial", "B", 7) 
        draw_head_cell(100, y_pos, 25, 12, "Wenn nicht,\nweil:"); draw_head_cell(125, y_pos, 20, 12, "Unterschrift\nLE (Kürzel)")
        draw_head_cell(145, y_pos, 42, 12, "Ich war mit der\nAssistenz zufrieden"); draw_head_cell(187, y_pos, 42, 12, "Die Mitarbeitenden\nhaben mir geholfen"); draw_head_cell(229, y_pos, 58, 12, "Unterschrift\nLB")
        return y_pos + 12
        
    y_current = draw_quittung_headers(y_start)
    pdf.set_font("Arial", "", 8)
    df_calc = df_leis.copy()
    df_calc['ParsedDate'] = pd.to_datetime(df_calc['Datum'], dayfirst=True, errors='coerce')
    df_calc = df_calc.dropna(subset=['ParsedDate']).sort_values(by=['ParsedDate', 'Zeitstempel'])
    sum_bel = sum_bgl = sum_eel = sum_egl = 0
    
    for date_val, group in df_calc.groupby(df_calc['ParsedDate'].dt.date):
        datum_str = date_val.strftime("%d.%m.%y")
        b_el = group.apply(lambda r: float(pd.to_numeric(r['Dauer_Minuten'], errors='coerce') or 0) if "Fachleistung (Einzel)" in str(r['Leistungsart']) else 0.0, axis=1).sum()
        b_gl = group.apply(lambda r: float(pd.to_numeric(r['Dauer_Minuten'], errors='coerce') or 0) if "Fachleistung (Gruppe)" in str(r['Leistungsart']) else 0.0, axis=1).sum()
        e_el = group.apply(lambda r: float(pd.to_numeric(r['Dauer_Minuten'], errors='coerce') or 0) if "Ersetzende Leistung (Einzel)" in str(r['Leistungsart']) else 0.0, axis=1).sum()
        e_gl = group.apply(lambda r: float(pd.to_numeric(r['Dauer_Minuten'], errors='coerce') or 0) if "Ersetzende Leistung (Gruppe)" in str(r['Leistungsart']) else 0.0, axis=1).sum()
        sum_bel += b_el; sum_bgl += b_gl; sum_eel += e_el; sum_egl += e_gl
        d_bel = str(b_el).replace('.0', '') if b_el > 0 else ""; d_bgl = str(b_gl).replace('.0', '') if b_gl > 0 else ""
        d_eel = str(e_el).replace('.0', '') if e_el > 0 else ""; d_egl = str(e_gl).replace('.0', '') if e_gl > 0 else ""
        kuerzel_list = group['Unterschrift'].replace("", float("NaN")).dropna().unique()
        kuerzel_str = ", ".join(kuerzel_list)
        last_row = group.iloc[-1]
        chk_abg = "[ X ]" if str(last_row.get('LB_Abgenommen', 'True')) == 'True' else "[   ]"
        chk_bew = "[ X ]" if str(last_row.get('LB_Bewertet', 'True')) == 'True' else "[   ]"
        grund = str(last_row.get('LB_Grund', '')).encode('latin-1','replace').decode('latin-1')
        str_zufrieden = "[ X ] Ja   [   ] Nein" if str(last_row.get('LB_Zufrieden', 'Ja')) == 'Ja' else "[   ] Ja   [ X ] Nein"
        str_geholfen = "[ X ] Ja   [   ] Nein" if str(last_row.get('LB_Geholfen', 'Ja')) == 'Ja' else "[   ] Ja   [ X ] Nein"
        
        pdf.set_xy(10, y_current); pdf.cell(20, 8, datum_str, border=1, align='C')
        pdf.cell(10, 8, d_bel, border=1, align='C'); pdf.cell(10, 8, d_bgl, border=1, align='C'); pdf.cell(10, 8, d_eel, border=1, align='C'); pdf.cell(10, 8, d_egl, border=1, align='C')
        pdf.cell(15, 8, chk_abg, border=1, align='C'); pdf.cell(15, 8, chk_bew, border=1, align='C'); pdf.cell(25, 8, grund[:15], border=1, align='C')
        pdf.set_font("Arial", "", 7 if len(kuerzel_str) > 10 else 8)
        pdf.cell(20, 8, kuerzel_str, border=1, align='C'); pdf.set_font("Arial", "", 8)
        pdf.cell(42, 8, str_zufrieden, border=1, align='C'); pdf.cell(42, 8, str_geholfen, border=1, align='C'); pdf.cell(58, 8, "", border=1, align='C')
        sig_file = ""
        for s in group['LB_Unterschrift']:
            if pd.notna(s) and str(s).strip():
                sig_file = str(s); break
        
        if sig_file == "Befreit":
            pdf.set_font("Arial", "I", 7); pdf.set_xy(231, y_current+3); pdf.cell(54, 4, "Unterschrift befreit", align='C'); pdf.set_font("Arial", "", 8)
        elif sig_file:
            sig_path = os.path.join(UPLOAD_FOLDER, sig_file)
            if os.path.exists(sig_path):
                try: pdf.image(sig_path, x=231, y=y_current+1, w=54, h=6)
                except: pass
        y_current += 8
        if y_current > 185: 
            pdf.add_page(); y_current = draw_quittung_headers(20); pdf.set_font("Arial", "", 8)
        
    if not df_calc.empty:
        pdf.set_font("Arial", "B", 8); pdf.set_fill_color(240, 240, 240); pdf.set_xy(10, y_current)
        pdf.cell(20, 8, "SUMME", border=1, align='C', fill=True)
        pdf.cell(10, 8, str(sum_bel).replace('.0', '') if sum_bel > 0 else "", border=1, align='C', fill=True); pdf.cell(10, 8, str(sum_bgl).replace('.0', '') if sum_bgl > 0 else "", border=1, align='C', fill=True)
        pdf.cell(10, 8, str(sum_eel).replace('.0', '') if sum_eel > 0 else "", border=1, align='C', fill=True); pdf.cell(10, 8, str(sum_egl).replace('.0', '') if sum_egl > 0 else "", border=1, align='C', fill=True)
        pdf.cell(15+15+25+20+42+42+58, 8, "", border=1, align='C', fill=True)
        pdf.ln(12); gesamtsumme_min = sum_bel + sum_bgl + sum_eel + sum_egl; gesamtsumme_std = round(gesamtsumme_min / 60, 2)
        pdf.set_font("Arial", "B", 10)
        pdf.cell(0, 8, f"Gesamtsumme aller abgerechneten Leistungen: {gesamtsumme_min} Minuten (entspricht {gesamtsumme_std} Stunden)", ln=True)
        
    f_name = f"Leistungsquittung_{str(row['Name']).replace(' ', '_')}_{monat_str}_{jahr_str}.pdf"
    pdf.output(f_name)
    return f_name

def erstelle_doku_protokoll(klient_name, monat_str, jahr_str, df_leis):
    pdf = EdNoSoftPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page()
    pdf.set_font("Arial", "B", 14)
    pdf.cell(180, 8, "Arbeit an den Zielen ITP und Verlaufsdokumentation", ln=0, align='L')
    pdf.set_font("Arial", "", 12)
    pdf.cell(90, 8, global_traeger.encode('latin-1', 'replace').decode('latin-1'), ln=1, align='R')
    geb_datum = ""
    try: geb_datum = df_kl[df_kl["Name"] == klient_name].iloc[0].get("Geburtsdatum", "")
    except: pass
    pdf.set_font("Arial", "", 10)
    pdf.cell(0, 8, f"Klient:in: {str(klient_name).encode('latin-1', 'replace').decode('latin-1')} (Geb.: {geb_datum}) | {monat_str} {jahr_str}", ln=1, align='L')
    pdf.ln(5)
    headers = [("Datum", 18), ("Zeit", 12), ("ITP-Ziel Nr.", 20), ("E", 8), ("G", 8), ("ers. E", 8), ("ers. G", 8),
               ("Heilpädagogisches Handeln/ Methoden/Maßnahmen", 87), ("Beobachtung", 92), ("Kzl.", 15)]
    def draw_headers():
        pdf.set_fill_color(220, 220, 220)
        for h_text, w in headers:
            if h_text in ["ers. E", "ers. G", "E", "G"]: pdf.set_font("Arial", "B", 6)
            else: pdf.set_font("Arial", "B", 8)
            pdf.cell(w, 8, h_text.encode('latin-1', 'replace').decode('latin-1'), border=1, fill=True, align='C')
        pdf.ln()
    draw_headers()
    pdf.set_font("Arial", "", 8)
    df_calc = df_leis.copy()
    df_calc['ParsedDate'] = pd.to_datetime(df_calc['Datum'], dayfirst=True, errors='coerce')
    df_calc = df_calc.dropna(subset=['ParsedDate']).sort_values(by=['ParsedDate', 'Zeitstempel'])
    for _, r in df_calc.iterrows():
        datum_str = str(r['Datum'])[:10]
        zeit = f"{str(float(r['Dauer_Minuten'])).replace('.0', '')} m"
        itp_full = str(r.get('ITP_Ziel', '')).encode('latin-1', 'replace').decode('latin-1')
        itp = itp_full.split(')')[0].strip() if ')' in itp_full else itp_full
        is_e = "X" if "Fachleistung (Einzel)" in str(r['Leistungsart']) else ""
        is_g = "X" if "Fachleistung (Gruppe)" in str(r['Leistungsart']) else ""
        is_ers_e = "X" if "Ersetzende Leistung (Einzel)" in str(r['Leistungsart']) else ""
        is_ers_g = "X" if "Ersetzende Leistung (Gruppe)" in str(r['Leistungsart']) else ""
        massnahmen = str(r['Bericht']).encode('latin-1', 'replace').decode('latin-1')
        beobachtung = str(r.get('Beobachtung', '')).encode('latin-1', 'replace').decode('latin-1')
        kzl = str(r.get("Unterschrift", "")).encode('latin-1', 'replace').decode('latin-1')
        lines_m = math.ceil(max(1, len(massnahmen)) / 50.0)
        lines_b = math.ceil(max(1, len(beobachtung)) / 55.0)
        lines = max(1, lines_m, lines_b)
        h = lines * 5
        if pdf.get_y() + h > 190:
            pdf.add_page(); draw_headers(); pdf.set_font("Arial", "", 8)
        x, y = pdf.get_x(), pdf.get_y()
        pdf.rect(x, y, 18, h); pdf.set_xy(x, y); pdf.cell(18, h, datum_str, align='C')
        x += 18; pdf.rect(x, y, 12, h); pdf.set_xy(x, y); pdf.cell(12, h, zeit, align='C')
        x += 12; pdf.rect(x, y, 20, h); pdf.set_xy(x, y); pdf.cell(20, h, itp, align='C')
        x += 20; pdf.rect(x, y, 8, h); pdf.set_xy(x, y); pdf.cell(8, h, is_e, align='C')
        x += 8; pdf.rect(x, y, 8, h); pdf.set_xy(x, y); pdf.cell(8, h, is_g, align='C')
        x += 8; pdf.rect(x, y, 8, h); pdf.set_xy(x, y); pdf.cell(8, h, is_ers_e, align='C')
        x += 8; pdf.rect(x, y, 8, h); pdf.set_xy(x, y); pdf.cell(8, h, is_ers_g, align='C')
        x += 8; pdf.rect(x, y, 87, h); pdf.set_xy(x, y+1)
        pdf.multi_cell(87, 4, massnahmen, align='L')
        x += 87; pdf.rect(x, y, 92, h); pdf.set_xy(x, y+1)
        pdf.multi_cell(92, 4, beobachtung, align='L')
        x += 92; pdf.rect(x, y, 15, h); pdf.set_xy(x, y); pdf.cell(15, h, kzl, align='C')
        pdf.set_xy(10, y + h)

    f_name = f"Protokoll_{str(klient_name).replace(' ', '_')}_{monat_str}_{jahr_str}.pdf"
    pdf.output(f_name)
    return f_name

def erstelle_ueberleitungs_pdf(row, df_arzt):
    pdf = EdNoSoftPDF()
    pdf.add_page(); pdf.set_fill_color(0, 78, 146); pdf.set_text_color(255, 255, 255); pdf.set_font("Arial", "B", 16)
    pdf.cell(0, 12, "PFLEGEUEBERLEITUNGSBERICHT (DAN 2030)", ln=True, align='C', fill=True); pdf.set_text_color(0, 0, 0)
    def block_title(txt):
        pdf.ln(4); pdf.set_fill_color(230, 230, 230); pdf.set_font("Arial", "B", 10); pdf.cell(0, 7, f" {txt}", ln=True, fill=True)
    def data_row(k, v):
        pdf.set_font("Arial", "B", 9); pdf.cell(55, 6, f"{k}:", 0); pdf.set_font("Arial", "", 9); pdf.cell(0, 6, f"{str(v).encode('latin-1', 'replace').decode('latin-1')}", 0, 1)
        
    block_title("KLIENT:INNENDATEN"); data_row("Name, Vorname", row['Name']); data_row("Geburtsdatum", row['Geburtsdatum']); data_row("Pflegegrad", row['Pflegegrad']); data_row("Krankenkasse / Nr.", f"{row['Krankenkasse']} ({row['Versicherungsnummer']})")
    block_title("SOZIALE SITUATION / BETREUUNG"); data_row("Gesetzl. Betreuung", f"{row['Betreuer_Name']} (Tel: {row['Betreuer_Nummer']})")
    block_title("MEDIZINISCHE INFOS"); pdf.set_font("Arial", "B", 9); pdf.cell(0, 6, "Diagnosen:", ln=True); pdf.set_font("Arial", "", 9); pdf.multi_cell(0, 5, str(row['Diagnosen']).encode('latin-1', 'replace').decode('latin-1'))
    if row['Allergien_Notfall']:
        pdf.set_text_color(200, 0, 0); pdf.set_font("Arial", "B", 9); pdf.cell(0, 6, "Allergien/Notfall:", ln=True); pdf.set_font("Arial", "", 9); pdf.multi_cell(0, 5, str(row['Allergien_Notfall']).encode('latin-1', 'replace').decode('latin-1')); pdf.set_text_color(0, 0, 0)
        
    block_title("AKTUELLE VITALWERTE & GEWICHT")
    pdf.set_font("Arial", "I", 9); pdf.cell(0, 6, "Die aktuellen Vitalwerte und das Gewicht entnehmen Sie bitte dem Anhang.", ln=True)
    block_title("FUNKTIONELLE STATUS & PFLEGE (DAN 2030)")
    data_row("Mobilität", row.get('UE_Mobilitaet', '')); data_row("Kognition/Orientierung", row.get('UE_Kognition', '')); data_row("Kommunikation", row.get('UE_Kommunikation', '')); data_row("Selbstversorgung", row.get('UE_Selbstversorgung', '')); data_row("Besonderheiten/Wunden", row.get('UE_Wunden', ''))
    block_title("HILFSMITTEL & RISIKEN"); data_row("Vorhandene Hilfsmittel", row.get('Hilfsmittel', '')); data_row("Risikofaktoren", row.get('UE_Risiken', ''))
    block_title("ÜBERLEITUNGS-DETAILS"); data_row("Datum der Überleitung", row.get('UE_Datum', '')); data_row("Ziel (Klinik/Station)", row.get('UE_Ziel', '')); data_row("Grund für Einweisung", row.get('UE_Grund', ''))
    pdf.ln(15); pdf.line(10, pdf.get_y(), 80, pdf.get_y()); pdf.line(110, pdf.get_y(), 190, pdf.get_y()); pdf.set_font("Arial", "I", 8); pdf.text(10, pdf.get_y()+4, "Datum, Unterschrift Wohngruppe"); pdf.text(110, pdf.get_y()+4, "Unterschrift Klient:in / Bevollmächtigte:r")
    
    if row.get("Medikamente_Datei"):
        f_path = os.path.join(UPLOAD_FOLDER, str(row["Medikamente_Datei"]))
        if os.path.exists(f_path):
            ext = f_path.split('.')[-1].lower()
            pdf.add_page(); pdf.set_font("Arial", "B", 14); pdf.cell(0, 10, "ANHANG: MEDIKATIONSPLAN", ln=True, align='C'); pdf.ln(5)
            if ext in ['png', 'jpg', 'jpeg']:
                try: pdf.image(f_path, x=10, y=30, w=190)
                except: pass
            elif ext in ['xlsx', 'xls']:
                try:
                    df_medi = pd.read_excel(f_path)
                    df_medi = df_medi.dropna(how='all')
                    cols_to_keep = [c for c in df_medi.columns if not str(c).startswith("Unnamed")]
                    df_medi = df_medi[cols_to_keep].fillna("")
                    if not df_medi.empty:
                        pdf.set_font("Arial", "", 7)
                        num_cols = len(df_medi.columns)
                        col_w = 190 / num_cols if num_cols > 0 else 190
                        def draw_excel_row(row_data, is_header=False):
                            x = 10; y = pdf.get_y()
                            if y > 270: pdf.add_page(); y = pdf.get_y()
                            max_lines = 1
                            for txt in row_data:
                                if is_header: pdf.set_font("Arial", "B", 7)
                                else: pdf.set_font("Arial", "", 7)
                                txt_width = pdf.get_string_width(txt)
                                lines = math.ceil(txt_width / (col_w - 2)) if txt_width > 0 else 1
                                lines = max(lines, txt.count('\n') + 1)
                                if lines > max_lines: max_lines = lines
                            h = max_lines * 4
                            for txt in row_data:
                                if is_header:
                                    pdf.set_fill_color(220, 220, 220)
                                    pdf.set_font("Arial", "B", 7)
                                    pdf.rect(x, y, col_w, h, 'DF')
                                else:
                                    pdf.set_font("Arial", "", 7)
                                    pdf.rect(x, y, col_w, h)
                                pdf.set_xy(x, y)
                                pdf.multi_cell(col_w, 4, txt, align='C')
                                x += col_w
                            pdf.set_y(y + h)
                        headers = [str(c).encode('latin-1', 'replace').decode('latin-1') for c in df_medi.columns]
                        draw_excel_row(headers, is_header=True)
                        for _, d_row in df_medi.iterrows():
                            r_data = [str(d_row[c]).encode('latin-1', 'replace').decode('latin-1') for c in df_medi.columns]
                            draw_excel_row(r_data, is_header=False)
                except Exception as e:
                    pdf.set_font("Arial", "", 10)
                    pdf.cell(0, 10, f"Die Excel-Datei konnte nicht auf das PDF gedruckt werden. Fehler: {e}", ln=True)
            elif ext == 'pdf':
                pdf.set_font("Arial", "", 10); pdf.cell(0, 10, "Hinweis: Der Medikationsplan liegt digital als separates PDF vor.", ln=True, align='C')
            
    def attach_latest_doc(kategorie, title):
        docs = df_arzt[(df_arzt["Klient"] == row["Name"]) & (df_arzt["Kategorie"] == kategorie)]
        if not docs.empty:
            latest_file = docs.iloc[-1]["Pfad"]
            f_path = os.path.join(ARZT_FOLDER, latest_file)
            if os.path.exists(f_path):
                pdf.add_page(); pdf.set_font("Arial", "B", 14); pdf.cell(0, 10, title, ln=True, align='C'); pdf.ln(5)
                ext = os.path.splitext(latest_file)[1].lower()
                if ext in [".jpg", ".jpeg", ".png"]:
                    try: pdf.image(f_path, x=10, y=30, w=190)
                    except: pass
                else:
                    pdf.set_font("Arial", "", 10); pdf.cell(0, 10, f"Hinweis: Das Dokument liegt als {ext.upper()}-Datei vor.", ln=True, align='C'); pdf.cell(0, 10, "Bitte separat aus der digitalen Arztmappe drucken.", ln=True, align='C')

    attach_latest_doc("Blutdrucktabelle", "ANHANG: AKTUELLE BLUTDRUCKTABELLE")
    attach_latest_doc("Gewichtstabelle", "ANHANG: AKTUELLE GEWICHTSTABELLE")

    f_name = f"Ueberleitung_{str(row['Name']).replace(' ', '_')}.pdf"
    pdf.output(f_name); return f_name

def erstelle_uebergabebuch_pdf(df_entries, titel, standort=""):
    pdf = EdNoSoftPDF()
    pdf.add_page(); pdf.set_fill_color(240, 240, 240); pdf.set_font("Arial", "B", 16)
    pdf.cell(0, 15, "Dienstübergabebuch", ln=True, align='C', fill=True)
    pdf.set_font("Arial", "B", 12); pdf.cell(0, 10, titel.encode('latin-1', 'replace').decode('latin-1'), ln=True, align='C')
    pdf.set_font("Arial", "", 10)
    pdf.cell(0, 6, f"Träger: {global_traeger.encode('latin-1', 'replace').decode('latin-1')}", ln=True, align='L')
    if standort: pdf.cell(0, 6, f"Standort: {standort.encode('latin-1', 'replace').decode('latin-1')}", ln=True, align='L')
    pdf.ln(5)

    df_entries['parsed_date'] = pd.to_datetime(df_entries['Datum'], format='%d.%m.%Y %H:%M', errors='coerce')
    df_entries = df_entries.sort_values(by='parsed_date', ascending=True)

    for _, r in df_entries.iterrows():
        datum = str(r['Datum']); von = str(r['Von']).encode('latin-1', 'replace').decode('latin-1'); an = str(r['An']).encode('latin-1', 'replace').decode('latin-1'); msg = str(r['Nachricht']).encode('latin-1', 'replace').decode('latin-1')
        pdf.set_font("Arial", "B", 10); pdf.set_fill_color(220, 230, 240); pdf.cell(0, 8, f"{datum} | Von: {von} -> An: {an}", ln=True, fill=True)
        pdf.set_font("Arial", "", 10); pdf.multi_cell(0, 6, msg); pdf.ln(3)

    file_name = f"Dienstuebergabebuch_{titel.replace(' ', '_')}.pdf"
    pdf.output(file_name)
    return file_name
    
def erstelle_protokoll_pdf(klient, titel, typ, datum, text, signatures_dict):
    pdf = EdNoSoftPDF()
    pdf.add_page(); pdf.set_fill_color(240, 240, 240); pdf.set_font("Arial", "B", 16)
    pdf.cell(0, 15, f"{typ}: {titel.encode('latin-1', 'replace').decode('latin-1')}", ln=True, align='C', fill=True)
    pdf.set_font("Arial", "I", 10)
    if typ == "Belehrung": pdf.cell(0, 8, f"Datum: {datum}", ln=True, align='C')
    else: pdf.cell(0, 8, f"Datum: {datum} | Betreffende Akte: {klient.encode('latin-1', 'replace').decode('latin-1')}", ln=True, align='C')
    pdf.ln(10); pdf.set_font("Arial", "", 11); pdf.multi_cell(0, 6, text.encode('latin-1', 'replace').decode('latin-1')); pdf.ln(15)
    pdf.set_font("Arial", "B", 12); pdf.cell(0, 10, "Unterschriften:", ln=True); pdf.set_font("Arial", "", 10)
    
    y_pos = pdf.get_y(); x_pos = 10
    for name, sig_file in signatures_dict.items():
        if x_pos > 150: y_pos += 30; x_pos = 10
        if y_pos > 260: pdf.add_page(); y_pos = 20; x_pos = 10
        pdf.set_xy(x_pos, y_pos); pdf.cell(60, 5, name.encode('latin-1', 'replace').decode('latin-1'), align='C')
        if sig_file and os.path.exists(os.path.join(UPLOAD_FOLDER, sig_file)):
            pdf.image(os.path.join(UPLOAD_FOLDER, sig_file), x=x_pos+5, y=y_pos+5, w=50, h=15)
        pdf.line(x_pos+5, y_pos+20, x_pos+55, y_pos+20); x_pos += 65 
        
    f_name = f"{typ}_{klient.replace(' ','_')}_{datetime.now().strftime('%Y%m%d%H%M%S')}.pdf"
    full_path = os.path.join(PROTOKOLL_FOLDER, f_name)
    pdf.output(full_path); return f_name

def erstelle_rechnung_pdf(klient_name, monat_str, jahr_str, summe_stunden, rechnungs_nr, r_datum, kostentraeger, k_adresse, stundensatz, iban, bic, bank, traeger_name, traeger_standort):
    pdf = EdNoSoftPDF()
    pdf.add_page(); pdf.set_font("Arial", "U", 8)
    pdf.cell(0, 5, f"{traeger_name} | {traeger_standort}".encode('latin-1', 'replace').decode('latin-1'), ln=True); pdf.ln(5)
    pdf.set_font("Arial", "", 11); pdf.multi_cell(80, 5, f"{kostentraeger}\n{k_adresse}".encode('latin-1', 'replace').decode('latin-1'))
    pdf.set_y(40); pdf.set_x(130); pdf.set_font("Arial", "", 10); pdf.cell(0, 5, f"Rechnungsdatum: {r_datum}", ln=True)
    pdf.set_x(130); pdf.cell(0, 5, f"Rechnungsnummer: {rechnungs_nr}", ln=True)
    pdf.ln(20); pdf.set_font("Arial", "B", 14); pdf.cell(0, 10, f"Rechnung Nr. {rechnungs_nr}", ln=True)
    pdf.set_font("Arial", "", 11); pdf.ln(5)
    pdf.multi_cell(0, 6, f"Sehr geehrte Damen und Herren,\n\nfür die im Zeitraum {monat_str} {jahr_str} erbrachten Leistungen zur Sozialen Teilhabe für {klient_name} stellen wir Ihnen folgende Positionen in Rechnung:".encode('latin-1', 'replace').decode('latin-1'))
    pdf.ln(5); pdf.set_fill_color(220, 220, 220); pdf.set_font("Arial", "B", 10)
    pdf.cell(80, 8, "Leistungsbeschreibung", border=1, fill=True); pdf.cell(30, 8, "Stunden", border=1, align="C", fill=True); pdf.cell(40, 8, "Stundensatz", border=1, align="C", fill=True); pdf.cell(40, 8, "Gesamtbetrag", border=1, align="C", fill=True); pdf.ln()
    pdf.set_font("Arial", "", 10); pdf.cell(80, 8, f"Fachleistungsstunden ({monat_str} {jahr_str})".encode('latin-1', 'replace').decode('latin-1'), border=1)
    pdf.cell(30, 8, f"{summe_stunden:.2f}", border=1, align="C"); pdf.cell(40, 8, f"{stundensatz:.2f} EUR", border=1, align="C")
    gesamt = summe_stunden * stundensatz
    pdf.cell(40, 8, f"{gesamt:.2f} EUR", border=1, align="C"); pdf.ln()
    pdf.set_font("Arial", "B", 11); pdf.cell(150, 10, "Rechnungsbetrag:", align="R"); pdf.cell(40, 10, f"{gesamt:.2f} EUR", align="C"); pdf.ln(20)
    pdf.set_font("Arial", "", 10); pdf.multi_cell(0, 6, f"Bitte überweisen Sie den fälligen Betrag innerhalb von 14 Tagen ohne Abzug auf das untenstehende Konto.\n\nBankverbindung:\nKontoinhaber: {traeger_name}\nBank: {bank}\nIBAN: {iban}\nBIC: {bic}".encode('latin-1', 'replace').decode('latin-1'))
    f_name = f"Rechnung_{klient_name.replace(' ','_')}_{monat_str}_{jahr_str}.pdf"
    pdf.output(f_name); return f_name

cols_kl = ["Name", "WG", "Wohnort", "Traeger", "Traeger_Detail", "Traeger_Standort", "Traeger_Tel", "Traeger_Mail", "Geburtsdatum", "Koerpergroesse", "Pflegegrad", "Krankenkasse", "Versicherungsnummer", "Krankenkasse_Adresse", "Krankenkasse_Tel", "Diagnosen", "Hilfsmittel", "Pflegedienst", "Betreuer_Name", "Betreuer_Anschrift", "Betreuer_Nummer", "Betreuer_Mail", "Betreuung_Gesundheit", "Betreuung_Vermoegen", "Betreuung_Aemter", "Betreuung_Sonstiges", "Betreuung_Sonstiges_Text", "Betreuung_Vollmachten", "Angehoerige_Text", "Sonstige_Anschriften", "Medikamente_Datei", "ITP_Datei", "Allergien_Notfall", "Aktuelle_Aerzte", "Budget_Einzel", "Budget_Gruppe", "Budget_Ersetzend_E", "Budget_Ersetzend_G", "ITP_Start", "ITP_Ende", "Budget_Start", "Budget_Ende", "UE_Datum", "UE_Ziel", "UE_Grund", "UE_Mobilitaet", "UE_Kognition", "UE_Kommunikation", "UE_Selbstversorgung", "UE_Wunden", "UE_Hilfsmittel", "UE_Risiken", "Doc_Ausweis", "Doc_Ausweis_Ablauf", "Doc_Schwerb", "Doc_Schwerb_Prozent", "Doc_Schwerb_Ablauf", "Doc_Verskarte", "Doc_Verskarte_Ablauf", "Doc_Impfpass", "Doc_Impfpass_Ablauf", "Doc_Sonstiges", "Doc_Sonstiges_Text", "Doc_Sonstiges_Ablauf", "Arbeit_Status", "Arbeit_Ort", "Arbeit_Tage", "Arbeit_Zeiten", "Arbeit_Anschrift", "Arbeit_Tel", "Arbeit_Betreuer", "Arbeit_Fahrdienst", "Landkreis", "Landkreis_Adresse"]
cols_doku = ["Klient", "Datum", "Mitarbeiter", "Leistungsart", "Dauer_Minuten", "Bericht", "Zeitstempel", "Unterschrift", "LB_Abgenommen", "LB_Bewertet", "LB_Zufrieden", "LB_Geholfen", "LB_Grund", "LB_Unterschrift", "LB_Befreit", "ITP_Ziel", "Beobachtung"]
cols_kalender = ["Datum", "Uhrzeit", "Titel", "WG", "Klient", "Mitarbeiter", "Zustaendige_MA", "Serien_ID"]
cols_ma = ["Name", "Rolle", "Kuerzel", "PIN", "Stamm_WG"]
cols_itp_ziele = ["Klient", "Ziel_Nummer", "Ziel_Text"]
cols_ma_docs = ["Mitarbeiter", "Dateiname", "Kategorie", "Pfad", "Datum"]
cols_log = ["Datum", "Von", "An", "Nachricht", "Pinned"]
cols_protokolle = ["Klient", "Dateiname", "Kategorie", "Pfad", "Datum"]
cols_klebchen = ["Inhalt", "Von", "Datum"]

df_kl = lade_daten("klienten", cols_kl)

# --- NEU: LEERE BUDGETS SOFORT REPARIEREN ---
for b_col in ["Budget_Einzel", "Budget_Gruppe", "Budget_Ersetzend_E", "Budget_Ersetzend_G"]:
    if b_col in df_kl.columns:
        df_kl[b_col] = pd.to_numeric(df_kl[b_col], errors='coerce').fillna(0.0)

df_ma = lade_daten("mitarbeiter", cols_ma)
df_ma_docs = lade_daten("ma_dokumente", cols_ma_docs)
df_log = lade_daten("uebergabebuch", cols_log)
df_qm = lade_daten("qm_liste", ["Dateiname", "Kategorie", "Pfad", "Datum"])
df_doku = lade_daten("dokumentation", cols_doku)
df_arzt = lade_daten("arzt_dokumente", ["Klient", "Dateiname", "Kategorie", "Pfad", "Datum"])
df_kalender = lade_daten("kalender", cols_kalender)
df_itp_ziele = lade_daten("itp_ziele", cols_itp_ziele)
df_protokolle = lade_daten("protokolle", cols_protokolle)
df_klebchen = lade_daten("klebchen", cols_klebchen)

# --- NUR FÜR DEMO: AUTOMATISCHE TESTDATEN ---
if df_ma.empty:
    demo_ma = pd.DataFrame([
        {
            "Name": "Max Mustermann", "Rolle": "Leitung", 
            "Kuerzel": "MAX", "PIN": "1234", "Stamm_WG": "WG 1"
        },
        {
            "Name": "Demo Mitarbeiter", "Rolle": "Fachkraft", 
            "Kuerzel": "DEMO", "PIN": "1234", "Stamm_WG": "WG 1"
        }
    ])
    speichere_daten(demo_ma, "mitarbeiter")
    df_ma = demo_ma 

if df_kl.empty:
    demo_kl = pd.DataFrame([{
        "Name": "Erika Mustermann", "WG": "WG 1", "Wohnort": "Güstrow",
        "Traeger": "Lebenshilfe e.V.", "Geburtsdatum": "01.01.1950",
        "Pflegegrad": "3", "Diagnosen": "Beispiel-Diagnose", 
        "Budget_Einzel": 52.0, "Budget_Gruppe": 10.0,
        "Budget_Start": "01.01.2026", "Budget_Ende": "31.12.2026"
    }])
    speichere_daten(demo_kl, "klienten")
    df_kl = demo_kl 

if df_wg.empty:
    demo_wg = pd.DataFrame([{"Name": "WG 1"}, {"Name": "WG 2"}])
    speichere_daten(demo_wg, "wohngruppen")
    df_wg = demo_wg

ma_namen = df_ma["Name"].tolist() if not df_ma.empty else ["Bitte Mitarbeitende anlegen"]

if not df_log.empty:
    df_log['parsed_date'] = pd.to_datetime(df_log['Datum'], format='%d.%m.%Y %H:%M', errors='coerce')
    aktuelles_jahr = datetime.now().year
    mask_alt = df_log['parsed_date'].dt.year < aktuelles_jahr
    if mask_alt.any():
        df_alt = df_log[mask_alt].drop(columns=['parsed_date'])
        df_neu = df_log[~mask_alt].drop(columns=['parsed_date'])
        df_archiv = lade_daten("uebergabebuch_archiv", cols_log)
        speichere_daten(pd.concat([df_archiv, df_alt], ignore_index=True), "uebergabebuch_archiv")
        df_log = df_neu
        speichere_daten(df_log, "uebergabebuch")
    else:
        df_log = df_log.drop(columns=['parsed_date'])

def check_and_post_reminders():
    if df_kalender.empty: return
    morgen_obj = date.today() + timedelta(days=1)
    morgen_dt = morgen_obj.strftime("%Y-%m-%d")
    df_rem_log = lade_daten("reminder_log", ["Event_ID"])
    termine_morgen = df_kalender[df_kalender["Datum"].astype(str) == morgen_dt]
    if not termine_morgen.empty:
        neue_eintraege = []
        neue_log_ids = []
        df_m_alt = lade_daten("uebergabebuch", ["Datum", "Von", "An", "Nachricht", "Pinned"])
        for idx, row in termine_morgen.iterrows():
            event_id = f"{row['Datum']}_{row['Uhrzeit']}_{row['Titel']}"
            if event_id not in df_rem_log["Event_ID"].values:
                mitarbeiter = row.get('Mitarbeiter', 'Personal')
                klient = row.get('Klient', 'Klient:in')
                titel = row.get('Titel', 'Termin')
                zeit = row.get('Uhrzeit', '00:00')
                wg = row.get('WG', 'Alle')
                inhalt = f"🔔 **AUTOMATISCHE ERINNERUNG:**\n@{mitarbeiter}: Morgen Termin mit **{klient}** ({titel}) um **{zeit} Uhr**."
                neue_eintraege.append({
                    "Datum": datetime.now().strftime("%d.%m.%Y %H:%M"), 
                    "Von": "Terminerinnerung",
                    "An": wg,
                    "Nachricht": inhalt,
                    "Pinned": "False"
                })
                neue_log_ids.append({"Event_ID": event_id})
        if neue_eintraege:
            df_m_neu = pd.concat([df_m_alt, pd.DataFrame(neue_eintraege)], ignore_index=True)
            speichere_daten(df_m_neu, "uebergabebuch")
            df_log_neu = pd.concat([df_rem_log, pd.DataFrame(neue_log_ids)], ignore_index=True)
            speichere_daten(df_log_neu, "reminder_log")
            st.rerun()

# --- SESSION STATE & BERECHTIGUNGEN ---
if 'logged_in' not in st.session_state: st.session_state.logged_in = False
if 'user' not in st.session_state: st.session_state.user = None
if 'role' not in st.session_state: st.session_state.role = None
if 'kuerzel' not in st.session_state: st.session_state.kuerzel = None
if 'current_wg' not in st.session_state: st.session_state.current_wg = None
if 'page' not in st.session_state: st.session_state.page = "Startseite"
if 'sel' not in st.session_state: st.session_state.sel = None
if 'delete_conf' not in st.session_state: st.session_state.delete_conf = None
if 'edit_ma' not in st.session_state: st.session_state.edit_ma = None
if 'edit_doc' not in st.session_state: st.session_state.edit_doc = None
if 'log_page' not in st.session_state: st.session_state.log_page = 0
if 'kal_page' not in st.session_state: st.session_state.kal_page = 0
if 'doku_page' not in st.session_state: st.session_state.doku_page = 0

# --- FÜR DIE DEMO: PIN-ABFRAGEN IMMER AUF TRUE SETZEN ---
def check_ist_leitung(eingabe_pin=None):
    return True # In der Demo darf jeder alles

def verify_delete_pin(author_name, entered_pin=None):
    return True # In der Demo darf jeder löschen

# --- LOGIN-BILDSCHIRM (TÜRSTEHER) ---
if not st.session_state.logged_in:
    st.markdown("<br><br>", unsafe_allow_html=True)
    l_col1, l_col2, l_col3 = st.columns([1, 2, 1])
    
    with l_col2:
        st.markdown("""
            <div style='text-align: center; background-color: white; padding: 25px; border-radius: 10px; border: 1px solid #ddd; box-shadow: 0 4px 10px rgba(0,0,0,0.05);'>
                <h2 style='color: #0f4c81;'>🔐 Demo-Anmeldung</h2>
                <p>Nutze die Test-Daten, um die Software auszuprobieren.</p>
            </div>
        """, unsafe_allow_html=True)
        
        st.info("💡 **Demo-Zugang:** Wähle 'Max Mustermann' (vorausgefüllt) und klicke auf Einloggen.")
        
        with st.form("login_maske"):
            user_auswahl = st.selectbox("Mitarbeiter:in", df_ma["Name"].tolist(), index=0)
            pin_eingabe = st.text_input("PIN", value="1234", type="password")
            submitted = st.form_submit_button("Einloggen", use_container_width=True)
            
            if submitted:
                treffer = df_ma[(df_ma["Name"] == user_auswahl) & (df_ma["PIN"] == pin_eingabe)]
                if not treffer.empty:
                    st.session_state.logged_in = True
                    st.session_state.user = treffer.iloc[0]["Name"]
                    st.session_state.role = treffer.iloc[0]["Rolle"]
                    st.session_state.kuerzel = treffer.iloc[0]["Kuerzel"]
                    st.session_state.current_wg = treffer.iloc[0]["Stamm_WG"]
                    st.rerun()
                else:
                    st.error("❌ Falscher PIN!")
    st.stop()

def nav(page, sel=None):
    st.session_state.page = page
    st.session_state.sel = sel
    st.session_state.clicked_event_id = None
    st.session_state.delete_conf = None

if st.session_state.logged_in:
    st.markdown("""
    <div style='background-color: #ffebee; border-left: 5px solid #f44336; padding: 10px 15px; margin-bottom: 15px; border-radius: 4px;'>
        <strong style='color: #d32f2f;'>⚠️ LIVE-DEMO MODUS AKTIV</strong><br>
        <span style='color: #b71c1c; font-size: 0.9em;'>Du befindest dich in einer sicheren Testumgebung. Alle Daten, die du hier einträgst, sind fiktiv und werden nach dem Schließen deines Browsers automatisch gelöscht. <b>Die echte EdNoSoft-Vollversion läuft später zu 100 % offline auf deinen eigenen Geräten!</b></span>
    </div>
    """, unsafe_allow_html=True)
    
    c_space, c_right_cluster = st.columns([4.5, 1.5]) 
    with c_right_cluster:
        c_help, c_logout, c_profile = st.columns([1, 1, 5])
        with c_help:
            st.markdown("<div style='margin-top: 6px;'></div>", unsafe_allow_html=True)
            if st.button("❓", help="Hilfe & Support", key="help_top_btn", use_container_width=True): nav("Support"); st.rerun()
        with c_logout:
            st.markdown("<div style='margin-top: 6px;'></div>", unsafe_allow_html=True)
            if st.button("🚪", help="Sicher abmelden", key="logout_top_btn", use_container_width=True):
                st.session_state.logged_in = False
                st.session_state.user = None
                st.rerun()
        with c_profile:
            st.markdown(f"""
            <div style='background-color: #f8f9fa; padding: 6px 12px; border-radius: 6px; border: 1px solid #e0e6ed; box-shadow: 0 1px 2px rgba(0,0,0,0.02); text-align: right; line-height: 1.2;'>
                <span style='font-size: 0.75em; color: #888;'>Angemeldet als: </span>
                <strong style='font-size: 0.85em; color: #0f4c81;'>{st.session_state.user}</strong><br>
                <span style='font-size: 0.7em; color: #555;'>{st.session_state.role}</span>
            </div>
            """, unsafe_allow_html=True)
            
    st.markdown("<div style='margin-bottom: 10px;'></div>", unsafe_allow_html=True)

    inaktivitaets_minuten = 15
    js_timer = f"""
    <script>
    const timeout_ms = {inaktivitaets_minuten} * 60 * 1000; 
    let logoutTimer;
    function resetTimer() {{
        clearTimeout(logoutTimer);
        logoutTimer = setTimeout(function() {{ window.parent.location.reload(); }}, timeout_ms);
    }}
    window.parent.document.addEventListener('mousemove', resetTimer, true);
    window.parent.document.addEventListener('mousedown', resetTimer, true);
    window.parent.document.addEventListener('keypress', resetTimer, true);
    window.parent.document.addEventListener('scroll', resetTimer, true);
    window.parent.document.addEventListener('touchstart', resetTimer, true); 
    resetTimer();
    </script>
    """
    components.html(js_timer, height=0, width=0)

with st.sidebar:
    st.write("🌍 Navigation")
    if st.button("🏠 Zur Startseite", use_container_width=True, type="secondary"): nav("Startseite"); st.rerun()
    if st.button("🔄 Ansicht aktualisieren", use_container_width=True, type="secondary", help="Lädt die Seite neu"): st.rerun()
    st.divider()
    st.write("🔧 Systemsteuerung")
    if st.button("📁 Verwaltung & Abrechnung", use_container_width=True, type="secondary"): nav("Verwaltung"); st.rerun()
    if st.button("⚙️ System-Einstellungen", use_container_width=True, type="secondary"): nav("System"); st.rerun()
    if st.button("🔌 System komplett beenden", type="primary", use_container_width=True):
        st.success("Server wird heruntergefahren. Du kannst das Fenster jetzt schließen.")
        import os
        os._exit(0)
    st.markdown("""
    <div style='margin-top: 50px; text-align: center; color: #999; font-size: 0.85em; border-top: 1px solid #E0E6ED; padding-top: 15px;'>
        <b>EdNoSoft</b><br>Version 1.0.1 (Pilot)
    </div>
    """, unsafe_allow_html=True)

def render_uebergabebuch_list(search_query):
    df_log_live = lade_daten("uebergabebuch", cols_log)
    if df_log_live.empty: return
    df_log_live['Pinned'] = df_log_live['Pinned'].astype(str).replace({'': 'False', 'nan': 'False'})
    df_log_live['ParsedDate'] = pd.to_datetime(df_log_live['Datum'], format='%d.%m.%Y %H:%M', errors='coerce')
    df_log_live['is_pinned'] = df_log_live['Pinned'] == 'True'
    df_log_show = df_log_live.sort_values(by=['is_pinned', 'ParsedDate'], ascending=[False, False])
    if search_query:
        mask = (df_log_show["Datum"].astype(str).str.contains(search_query, case=False, na=False) | df_log_show["Nachricht"].astype(str).str.contains(search_query, case=False, na=False))
        df_log_show = df_log_show[mask]

    ITEMS_PER_PAGE = 10
    total_pages = max(1, math.ceil(len(df_log_show) / ITEMS_PER_PAGE))
    if st.session_state.log_page >= total_pages: st.session_state.log_page = 0
    start_idx = st.session_state.log_page * ITEMS_PER_PAGE
    df_page = df_log_show.iloc[start_idx:start_idx + ITEMS_PER_PAGE]

    for orig_i, r in df_page.iterrows():
        with st.container():
            col_t, col_p, col_b = st.columns([5, 0.5, 0.5])
            is_pinned = (str(r.get('Pinned', 'False')) == 'True')
            pin_icon = "📌 " if is_pinned else ""
            an_wer = r['An']
            if an_wer == "Alle": bg_color = "#DCF8C6"
            elif an_wer == "Info": bg_color = "#E3F2FD"
            elif an_wer in WOHNGRUPPEN: bg_color = "#FFF9C4"
            else: bg_color = "#F3E5F5"
            if is_pinned:
                bg_color = "#FFFDE7"; border_css = "border: 2px solid #ffb300;"; header_color = "#f57f17"
            else:
                border_css = "border: 1px solid rgba(0,0,0,0.05);"; header_color = "#075E54"
            
            chat_html = f"""
            <div style="background-color: {bg_color}; {border_css} border-radius: 12px; padding: 10px 15px; margin-bottom: 5px; box-shadow: 1px 1px 3px rgba(0,0,0,0.1); color: #000; font-family: sans-serif;">
                <div style="font-size: 0.8rem; color: {header_color}; font-weight: bold; margin-bottom: 6px; display: flex; justify-content: space-between; border-bottom: 1px solid rgba(0,0,0,0.05); padding-bottom: 4px;">
                    <span>{pin_icon}{r['Von']} ➡️ {r['An']}</span>
                    <span style="color:#888; font-weight:normal;">{r['Datum']}</span>
                </div>
                <div style="font-size: 0.95rem; line-height: 1.4;">{r['Nachricht']}</div>
            </div>
            """
            col_t.markdown(chat_html, unsafe_allow_html=True)
            if is_pinned:
                if col_p.button("📍", key=f"unpin_{orig_i}", help="Entpinnen"):
                    df_log_live.at[orig_i, 'Pinned'] = 'False'
                    speichere_daten(df_log_live.drop(columns=['ParsedDate', 'is_pinned'], errors='ignore'), "uebergabebuch"); st.rerun()
            else:
                if col_p.button("📌", key=f"pin_{orig_i}", help="Anpinnen"):
                    df_log_live.at[orig_i, 'Pinned'] = 'True'
                    speichere_daten(df_log_live.drop(columns=['ParsedDate', 'is_pinned'], errors='ignore'), "uebergabebuch"); st.rerun()
            
            if col_b.button("🗑️", key=f"del_log_{orig_i}"): st.session_state.delete_conf = ("log", orig_i); st.rerun()
                
            if st.session_state.delete_conf == ("log", orig_i):
                st.warning("Eintrag wirklich löschen?")
                c_w2, c_w3 = st.columns([2, 2])
                if c_w2.button("🗑️ Endgültig Löschen", key=f"conf_log_{orig_i}", type="primary"):
                    speichere_daten(df_log_live.drop(orig_i).drop(columns=['ParsedDate', 'is_pinned'], errors='ignore'), "uebergabebuch")
                    st.session_state.delete_conf = None; st.rerun()
                if c_w3.button("Abbrechen", key=f"canc_log_{orig_i}"): 
                    st.session_state.delete_conf = None; st.rerun()

    c_prev, c_page, c_next = st.columns([1, 2, 1])
    if c_prev.button("⬅️", disabled=(st.session_state.log_page == 0), use_container_width=True): st.session_state.log_page -= 1; st.rerun()
    c_page.markdown(f"<div style='text-align: center; color: gray; margin-top: 6px;'>Seite {st.session_state.log_page + 1} / {total_pages}</div>", unsafe_allow_html=True)
    if c_next.button("➡️", disabled=(st.session_state.log_page >= total_pages - 1), use_container_width=True): st.session_state.log_page += 1; st.rerun()

if hasattr(st, "fragment"):
    @st.fragment(run_every="60s")
    def uebergabebuch_live(search_query): render_uebergabebuch_list(search_query)
else:
    def uebergabebuch_live(search_query): render_uebergabebuch_list(search_query)

@st.dialog("📌 Klebchen in Doku umwandeln", width="medium")
def klebchen_zu_doku(inhalt):
    st.write("In welche Akte soll diese Notiz kopiert werden?")
    kl_liste = df_kl["Name"].tolist() if not df_kl.empty else []
    kl_name = st.selectbox("Klient:in wählen", kl_liste)
    art = st.selectbox("Leistungsart", LEISTUNGSARTEN)
    dur = st.number_input("Dauer (Minuten)", 5, 120, 15)
    
    if st.button("🚀 In Akte speichern", type="primary", use_container_width=True):
        kzl = st.session_state.kuerzel if st.session_state.kuerzel else "???"
        neuer_eintrag = {
            "Klient": kl_name, "Datum": date.today().strftime("%d.%m.%Y"), 
            "Mitarbeiter": st.session_state.user, "Leistungsart": art, 
            "Dauer_Minuten": dur, "Bericht": inhalt, 
            "Zeitstempel": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 
            "Unterschrift": kzl.upper(),
            "LB_Abgenommen": "True", "LB_Bewertet": "True", "LB_Zufrieden": "Ja", "LB_Geholfen": "Ja",
            "LB_Grund": "", "LB_Unterschrift": "", "LB_Befreit": "False", "ITP_Ziel": "", "Beobachtung": ""
        }
        df_d_aktuell = lade_daten("dokumentation", cols_doku)
        speichere_daten(pd.concat([pd.DataFrame([neuer_eintrag]), df_d_aktuell], ignore_index=True), "dokumentation")
        st.success("Erfolgreich in Doku übertragen!"); st.rerun()

@st.dialog("📅 Klebchen in Kalender umwandeln", width="medium")
def klebchen_zu_kalender(inhalt):
    st.write("Wann findet dieser Termin statt?")
    c1, c2 = st.columns(2)
    k_dat = c1.date_input("Datum", date.today())
    k_uhr = c2.time_input("Uhrzeit", datetime.now().time())
    k_wg = st.selectbox("Gruppe", ["Sonstige", "Mitarbeitende"] + WOHNGRUPPEN)
    
    if st.button("🗓️ Im Kalender eintragen", type="primary", use_container_width=True):
        neu_t = {
            "Datum": k_dat.strftime("%Y-%m-%d"), "Uhrzeit": k_uhr.strftime("%H:%M"),
            "Titel": inhalt, "WG": k_wg, "Klient": "Alle / Keiner",
            "Mitarbeiter": st.session_state.user, "Zustaendige_MA": "", "Serien_ID": ""
        }
        df_k_aktuell = lade_daten("kalender", cols_kalender)
        speichere_daten(pd.concat([df_k_aktuell, pd.DataFrame([neu_t])], ignore_index=True), "kalender")
        st.success("Termin erstellt!"); st.rerun()

# --- SEITEN-LOGIK ---

if st.session_state.page == "Startseite":   
    check_and_post_reminders()
    with st.container():
        col_logo_l, col_logo_m, col_logo_r = st.columns([1, 2, 1])
        with col_logo_m:
            try: st.image("image_2.png", use_container_width=True)
            except: st.warning("Logo 'image_2.png' nicht gefunden.")
        st.markdown("""
        <h3 style="text-align: center; color: #6c757d; margin-top: -10px; font-weight: 400; font-size: 1.4rem; font-family: 'Georgia', serif; font-style: italic;">
            Von der Basis, für die Basis.
        </h3>
        <div style="margin-bottom: 30px;"></div>
        """, unsafe_allow_html=True)

    col_menu1, col_menu2, col_menu3, col_menu4 = st.columns(4)
    if col_menu1.button("👥 Klient:innen", use_container_width=True): nav("WG"); st.rerun()
    if col_menu2.button("👨‍💼 Mitarbeitende", use_container_width=True): nav("Mitarbeiter"); st.rerun()
    if col_menu3.button("📋 QM & Dokumente", use_container_width=True): nav("QM"); st.rerun()
    if col_menu4.button("📊 Budgetliste", use_container_width=True): nav("Budgetliste"); st.rerun()
    
    c_head, c_leer = st.columns([3, 1])
    c_head.markdown("### 📌 Meine Notizen & Klebchen")
    df_klebchen_live = lade_daten("klebchen", cols_klebchen)
    
    with st.expander("➕ Neues Klebchen anheften", expanded=False):
        c_k1, c_k2 = st.columns([4, 1])
        neu_notiz = c_k1.text_input("Was möchtest du dir merken?", placeholder="Notiz hier tippen...", label_visibility="collapsed", key="input_klebchen")
        if c_k2.button("📌 Anheften", use_container_width=True) and neu_notiz:
            df_k_neu = pd.concat([df_klebchen_live, pd.DataFrame([{"Inhalt": neu_notiz, "Von": st.session_state.user, "Datum": datetime.now().strftime("%d.%m.%Y %H:%M")}])], ignore_index=True)
            speichere_daten(df_k_neu, "klebchen"); st.rerun()

    meine_klebchen = pd.DataFrame()
    if not df_klebchen_live.empty:
        meine_klebchen = df_klebchen_live[df_klebchen_live["Von"] == st.session_state.user]

    if not meine_klebchen.empty:
        k_cols = st.columns(4) 
        winkel = [-2, 3, -1, 2, -3, 1]
        st.markdown("""
        <style>
        .post-it { background: linear-gradient(135deg, #ffff88 81%, #ffff88 82%, #ffff88 82%, #ffffc6 100%); padding: 15px 20px 10px 20px; box-shadow: 2px 4px 6px rgba(0,0,0,0.15), inset 0 0 40px rgba(0,0,0,0.05); margin: 10px 10px 0px 10px; position: relative; transition: transform 0.2s ease, box-shadow 0.2s ease; color: #333; min-height: 110px; }
        .post-it:hover { transform: scale(1.05) rotate(0deg) !important; box-shadow: 5px 8px 12px rgba(0,0,0,0.2), inset 0 0 20px rgba(0,0,0,0.02); z-index: 10; }
        .post-it::after { content: ""; position: absolute; top: -10px; left: 50%; transform: translateX(-50%); width: 40px; height: 20px; background-color: rgba(255, 255, 255, 0.4); box-shadow: 0 1px 2px rgba(0,0,0,0.2); border-radius: 2px; }
        </style>
        """, unsafe_allow_html=True)
        js_buttons = """
        <script>
        const btns = window.parent.document.querySelectorAll('button');
        btns.forEach(btn => {
            const p = btn.querySelector('p');
            if (p && (p.innerText === '📝' || p.innerText === '📅' || p.innerText === '✉️' || p.innerText === '🗑️')) {
                btn.style.minHeight = '35px'; btn.style.height = '35px'; btn.style.padding = '0'; btn.style.border = 'none'; btn.style.background = 'transparent'; btn.style.boxShadow = 'none'; p.style.fontSize = '1.4rem';
                btn.onmouseover = function() { btn.style.transform = 'scale(1.2)'; btn.style.filter = 'drop-shadow(0px 2px 2px rgba(0,0,0,0.2))'; };
                btn.onmouseout = function() { btn.style.transform = 'scale(1)'; btn.style.filter = 'none'; };
            }
        });
        </script>
        """
        components.html(js_buttons, height=0, width=0)

        for idx, (orig_i, r_k) in enumerate(meine_klebchen.iterrows()):
            with k_cols[idx % 4]:
                rot = winkel[idx % len(winkel)]
                st.markdown(f"""
                <div class="post-it" style="transform: rotate({rot}deg);">
                    <div style="font-size: 0.7em; color: #999; margin-bottom: 5px; font-family: sans-serif; text-align: right;">{r_k['Datum']}</div>
                    <div style="font-size: 1.1em; font-family: 'Comic Sans MS', 'Chalkboard SE', cursive, sans-serif; line-height: 1.4; min-height: 60px;">{r_k['Inhalt']}</div>
                </div>
                <div style="margin-top: -5px;"></div>
                """, unsafe_allow_html=True)
                b_space1, b1, b2, b3, b4, b_space2 = st.columns([1.5, 1, 1, 1, 1, 1.5])
                if b1.button("📝", key=f"k_to_d_{orig_i}", help="In Doku kopieren"): klebchen_zu_doku(r_k['Inhalt'])
                if b2.button("📅", key=f"k_to_k_{orig_i}", help="Als Termin"): klebchen_zu_kalender(r_k['Inhalt'])
                if b3.button("✉️", key=f"k_to_u_{orig_i}", help="Ins Übergabebuch"):
                    neu_msg = pd.DataFrame([{"Datum": datetime.now().strftime("%d.%m.%Y %H:%M"), "Von": st.session_state.user, "An": "Alle", "Nachricht": f"📌 NOTIZ: {r_k['Inhalt']}", "Pinned": "False"}])
                    speichere_daten(pd.concat([neu_msg, lade_daten("uebergabebuch", cols_log)], ignore_index=True), "uebergabebuch"); st.toast("Ins Übergabebuch kopiert! ✉️")
                if b4.button("🗑️", key=f"k_del_{orig_i}", help="Löschen"):
                    speichere_daten(df_klebchen_live.drop(orig_i), "klebchen"); st.rerun()
    else:
        st.caption("Du hast aktuell keine Notizen. Klicke auf das Plus, um ein Klebchen anzulegen.")
    
    st.divider()
    col_dienst, col_kal = st.columns([1.5, 1])
    
    with col_dienst:
        st.subheader("📝 Übergabebuch")
        an_opt = ["Alle", "Info"] + WOHNGRUPPEN + ma_namen
        c_v, c_a = st.columns([2, 2])
        von_val = st.session_state.user
        c_v.markdown(f"**Von:**<br>{von_val}", unsafe_allow_html=True)
        an_val = c_a.selectbox("An", an_opt)
        c_n, c_btn = st.columns([5, 1])
        msg_val = c_n.text_input("Nachricht", placeholder="Hier Nachricht eingeben...", label_visibility="collapsed")
        
        if c_btn.button("Senden", type="primary", use_container_width=True):
            if not msg_val: st.error("Bitte eine Nachricht eingeben!")
            else:
                neu_entry = pd.DataFrame([{"Datum": datetime.now().strftime("%d.%m.%Y %H:%M"), "Von": von_val, "An": an_val, "Nachricht": msg_val, "Pinned": "False"}])
                speichere_daten(pd.concat([neu_entry, df_log], ignore_index=True), "uebergabebuch"); st.success("Gesendet!"); st.rerun()
        
        st.write("")
        c_head, c_search = st.columns([1, 1])
        c_head.markdown("<h4 style='margin-bottom: 0px;'>Mitteilungen (Live-Sync 🟢)</h4>", unsafe_allow_html=True)
        log_search = c_search.text_input("Suchen", label_visibility="collapsed", placeholder="🔍 Suchen...")
        
        if st.session_state.delete_conf is not None and st.session_state.delete_conf[0] == "log":
            st.warning("⏸️ Live-Update pausiert (Bearbeitungsmodus aktiv)")
            render_uebergabebuch_list(log_search)
        else:
            uebergabebuch_live(log_search)

        st.divider()
        st.markdown("#### 🗄️ Dienstbuch Archiv & Export")
        df_archiv_full = lade_daten("uebergabebuch_archiv", cols_log)
        df_live_full = lade_daten("uebergabebuch", cols_log)
        df_all_logs = pd.concat([df_archiv_full, df_live_full], ignore_index=True)
        df_all_logs['parsed_date'] = pd.to_datetime(df_all_logs['Datum'], format='%d.%m.%Y %H:%M', errors='coerce')
        c_standort, _ = st.columns([2, 1])
        export_standort = c_standort.text_input("Standort für Export (z.B. Wohnstätte XY):", key="export_standort")
        tab_arch1, tab_arch2 = st.tabs(["📅 Jahresarchiv (Automatisch)", "⚙️ Manueller Zeitraum"])

        with tab_arch1:
            st.write("Die jährlichen Einträge werden hier zum Jahreswechsel automatisch abgelegt.")
            if not df_archiv_full.empty:
                df_archiv_full['year'] = pd.to_datetime(df_archiv_full['Datum'], format='%d.%m.%Y %H:%M', errors='coerce').dt.year
                available_years = sorted(df_archiv_full['year'].dropna().unique(), reverse=True)
                available_years_str = [str(int(y)) for y in available_years]
                if available_years_str:
                    sel_year = st.selectbox("Archiviertes Jahr auswählen", available_years_str)
                    df_export_year = df_archiv_full[df_archiv_full['year'] == int(sel_year)]
                    if not df_export_year.empty:
                        pdf_file_year = erstelle_uebergabebuch_pdf(df_export_year, sel_year, export_standort)
                        with open(pdf_file_year, "rb") as f: st.download_button(f"📥 PDF für {sel_year} herunterladen", f, file_name=pdf_file_year, use_container_width=True)
                else: st.info("Noch keine archivierten Jahre vorhanden.")
            else: st.info("Noch keine alten Einträge im Archiv.")

        with tab_arch2:
            st.write("Einen spezifischen Zeitraum (auch aus dem laufenden Jahr) als PDF exportieren.")
            c_d1, c_d2 = st.columns(2)
            start_export = c_d1.date_input("Von Datum", date.today() - timedelta(days=30))
            end_export = c_d2.date_input("Bis Datum", date.today())
            mask_range = (df_all_logs['parsed_date'].dt.date >= start_export) & (df_all_logs['parsed_date'].dt.date <= end_export)
            df_export_range = df_all_logs[mask_range]
            if not df_export_range.empty:
                titel_range = f"{start_export.strftime('%d.%m.%Y')}_{end_export.strftime('%d.%m.%Y')}"
                pdf_file_range = erstelle_uebergabebuch_pdf(df_export_range, titel_range, export_standort)
                with open(pdf_file_range, "rb") as f: st.download_button("📥 Gewählten Zeitraum als PDF exportieren", f, file_name=pdf_file_range, use_container_width=True)
            else: st.warning("Keine Einträge in diesem Zeitraum gefunden.")

    with col_kal:
        st.subheader("📅 Terminkalender")
        if "kal_key" not in st.session_state: st.session_state.kal_key = 0
        if "last_cal_state" not in st.session_state: st.session_state.last_cal_state = ""
        st.markdown("<div style='margin-bottom: 15px;'></div>", unsafe_allow_html=True)

        @st.dialog("📅 Neuen Termin eintragen", width="large")
        def neuer_termin_dialog(datum_iso):
            try:
                dt_obj = datetime.fromisoformat(str(datum_iso).replace('Z', '+00:00'))
                k_datum_def = dt_obj.date(); k_zeit_def = dt_obj.time()
            except:
                k_datum_def = date.today(); k_zeit_def = datetime.now().time()

            with st.form("neuer_termin_modal_form", clear_on_submit=True):
                c_kd, c_kt = st.columns(2)
                k_datum = c_kd.date_input("Datum", k_datum_def)
                k_zeit = c_kt.time_input("Uhrzeit", k_zeit_def)
                c_km, c_kp = st.columns(2)
                k_ma = st.session_state.user
                c_km.markdown(f"**Eingetragen von:**<br>{k_ma}", unsafe_allow_html=True)
                k_titel = st.text_input("Titel / Beschreibung (z.B. Arztbesuch / Termin)")
                c_kw, c_kk = st.columns(2)
                akt_wg = st.session_state.get('current_wg', 'Sonstige')
                wg_liste = ["Sonstige", "Mitarbeitende"] + WOHNGRUPPEN
                idx_wg = wg_liste.index(akt_wg) if akt_wg in wg_liste else 0
                k_wg = c_kw.selectbox("Zuständige Gruppe", wg_liste, index=idx_wg)
                alle_klienten = df_kl["Name"].tolist() if not df_kl.empty else []
                k_klient = c_kk.selectbox("Betreffende:r Bewohner:in", ["Alle / Keiner"] + alle_klienten)
                k_zustaendige_ma = st.multiselect("Zuständige Begleitung (Mitarbeitende)", ma_namen)
                
                st.write("**Wiederholung (Optional):**")
                c_rep1, c_rep2 = st.columns([1, 1])
                k_wiederholen = c_rep1.selectbox("Intervall", ["Keine", "Täglich", "Wöchentlich", "Monatlich", "Quartalsweise (3 Monate)"])
                k_wochen = c_rep2.number_input("Anzahl der weiteren Termine", min_value=1, max_value=365, value=4)
                
                if st.form_submit_button("Termin speichern", type="primary", use_container_width=True):
                    if not k_titel: st.error("Bitte einen Titel eingeben.")
                    else:
                        import uuid; import calendar as pycal
                        zustaendig_str = ", ".join(k_zustaendige_ma) if k_zustaendige_ma else ""
                        neu_termine = []
                        loops = k_wochen + 1 if k_wiederholen != "Keine" else 1
                        serien_id = str(uuid.uuid4()) if k_wiederholen != "Keine" else ""
                        
                        for w in range(loops):
                            if k_wiederholen == "Täglich": t_datum = k_datum + timedelta(days=1 * w)
                            elif k_wiederholen == "Wöchentlich": t_datum = k_datum + timedelta(days=7 * w)
                            elif k_wiederholen == "Monatlich": 
                                month = k_datum.month - 1 + (1 * w)
                                year = int(k_datum.year + month / 12)
                                month = month % 12 + 1
                                day = min(k_datum.day, pycal.monthrange(year, month)[1])
                                t_datum = date(year, month, day)
                            elif k_wiederholen == "Quartalsweise (3 Monate)":
                                month = k_datum.month - 1 + (3 * w)
                                year = int(k_datum.year + month / 12)
                                month = month % 12 + 1
                                day = min(k_datum.day, pycal.monthrange(year, month)[1])
                                t_datum = date(year, month, day)
                            else: t_datum = k_datum
                                
                            neu_termine.append({
                                "Datum": t_datum.strftime("%Y-%m-%d"), "Uhrzeit": k_zeit.strftime("%H:%M"), 
                                "Titel": k_titel, "WG": k_wg, "Klient": k_klient, 
                                "Mitarbeiter": k_ma, "Zustaendige_MA": zustaendig_str, "Serien_ID": serien_id
                            })
                        global df_kalender
                        df_kalender = pd.concat([df_kalender, pd.DataFrame(neu_termine)], ignore_index=True)
                        speichere_daten(df_kalender, "kalender")
                        st.session_state.kal_key += 1; st.rerun()

        @st.dialog("🔍 Termindetails", width="large")
        def zeige_termin_modal(idx_kal_raw):
            try: idx_kal = int(idx_kal_raw)
            except: return
            if idx_kal not in df_kalender.index: return
            r_kal = df_kalender.loc[idx_kal]
            
            color = st.session_state.wg_colors.get(r_kal.get('WG', 'Sonstige'), "#3788d8")
            datum_str = pd.to_datetime(r_kal['Datum']).strftime("%d.%m.%Y")
            klient_text = f"👤 Klient:in: {r_kal['Klient']}" if r_kal['Klient'] != "Alle / Keiner" else ""
            begleit_text = f"👥 Zuständig: {r_kal.get('Zustaendige_MA', '')}" if r_kal.get('Zustaendige_MA', '') != "" else ""
            has_serie = str(r_kal.get('Serien_ID', '')).strip() not in ["", "nan", "None"]
            serie_icon = " 🔄 (Serie)" if has_serie else ""

            html_card = f"""
            <div style="border-left: 6px solid {color}; padding: 20px; background-color: #f8f9fa; border-radius: 8px; margin-bottom: 20px;">
                <div style="font-size: 0.9em; color: gray; margin-bottom: 6px;">📅 {datum_str} | 🕒 {r_kal['Uhrzeit']} Uhr | <b>{r_kal['WG']}</b><span style="color:#004e92;font-weight:bold;">{serie_icon}</span></div>
                <div style="font-size: 1.3em; font-weight: bold; color: #333;">{r_kal['Titel']}</div>
                <div style="font-size: 1.05em; margin-top: 10px; color: #004e92;">{klient_text}</div>
                <div style="font-size: 1.05em; margin-top: 5px; color: #28a745;">{begleit_text}</div>
                <div style="font-size: 0.85em; color: #aaa; text-align: right; margin-top: -10px;">✍️ Angelegt von: {r_kal.get('Mitarbeiter', '-')}</div>
            </div>
            """
            st.markdown(html_card, unsafe_allow_html=True)
            
            c_btn_a, c_btn_s, c_btn_d, c_btn_x = st.columns(4)
            if r_kal['Klient'] != "Alle / Keiner" and r_kal['Klient'] in df_kl["Name"].values:
                if c_btn_a.button(f"📂 Zur Akte", use_container_width=True):
                    st.session_state.kal_key += 1; nav("Akte", r_kal['Klient']); st.rerun()
            if has_serie:
                if c_btn_s.button("🚫 Serie stoppen", help="Löscht alle ZUKÜNFTIGEN Termine", use_container_width=True):
                    st.session_state.delete_conf = ("serie", idx_kal, r_kal['Serien_ID'], r_kal['Datum'])
            if c_btn_d.button("🗑️ Löschen", use_container_width=True): 
                st.session_state.delete_conf = ("kal", idx_kal)
            if c_btn_x.button("✖️ Schließen", use_container_width=True):
                st.session_state.delete_conf = None; st.session_state.kal_key += 1; st.rerun()
                
            if st.session_state.get("delete_conf") is not None and st.session_state.delete_conf[0] == "kal" and st.session_state.delete_conf[1] == idx_kal:
                st.warning("Diesen Termin wirklich löschen?")
                if st.button("🗑️ Endgültig Löschen", type="primary", use_container_width=True):
                    df_ue_clean = lade_daten("uebergabebuch", ["Datum", "Von", "An", "Nachricht", "Pinned"])
                    such_text = f"({r_kal['Titel']})" 
                    maske = ~((df_ue_clean["Von"] == "Terminerinnerung") & (df_ue_clean["Nachricht"].str.contains(such_text, na=False, regex=False)))
                    df_ue_clean = df_ue_clean[maske]
                    speichere_daten(df_ue_clean, "uebergabebuch")
                    event_id = f"{r_kal['Datum']}_{r_kal['Uhrzeit']}_{r_kal['Titel']}"
                    df_rem_log = lade_daten("reminder_log", ["Event_ID"])
                    df_rem_log = df_rem_log[df_rem_log["Event_ID"] != event_id]
                    speichere_daten(df_rem_log, "reminder_log")
                    speichere_daten(df_kalender.drop(idx_kal), "kalender")
                    st.session_state.delete_conf = None; st.session_state.kal_key += 1; st.rerun()
            
            if st.session_state.get("delete_conf") is not None and st.session_state.delete_conf[0] == "serie" and st.session_state.delete_conf[1] == idx_kal:
                st.error("🚨 Alle ZUKÜNFTIGEN Termine löschen?")
                if st.button("🚫 Serie beenden", type="primary", use_container_width=True):
                    s_id = st.session_state.delete_conf[2]; s_datum = st.session_state.delete_conf[3]
                    df_kal_temp = lade_daten("kalender", cols_kalender)
                    mask_to_delete = (df_kal_temp['Serien_ID'] == s_id) & (df_kal_temp['Datum'] > s_datum)
                    df_kal_temp = df_kal_temp[~mask_to_delete]
                    df_kal_temp.loc[df_kal_temp['Serien_ID'] == s_id, 'Serien_ID'] = ""
                    speichere_daten(df_kal_temp, "kalender")
                    st.session_state.delete_conf = None; st.session_state.kal_key += 1; st.rerun()

        calendar_events = []
        if not df_kalender.empty:
            for idx_kal, r_kal in df_kalender.iterrows():
                start_dt = f"{r_kal['Datum']}T{r_kal['Uhrzeit']}:00"
                gruppe = r_kal.get('WG', 'Sonstige')
                color = st.session_state.wg_colors.get(gruppe, "#3788d8")
                has_serie = str(r_kal.get('Serien_ID', '')).strip() not in ["", "nan", "None"]
                titel_icon = "🔄 " if has_serie else ""
                text_color = "#000000" if gruppe == "Mitarbeitende" else "#ffffff"
                klient_info = f" | 👤 {r_kal['Klient']}" if r_kal['Klient'] != "Alle / Keiner" else ""
                ma_info = f" | ✍️ {r_kal.get('Mitarbeiter', '-')}"
                anzeige_titel = f"{titel_icon}{r_kal['Uhrzeit']} - {r_kal['Titel']}{klient_info}{ma_info}"
                
                calendar_events.append({
                    "id": str(idx_kal), "title": anzeige_titel, "start": start_dt,
                    "backgroundColor": color, "borderColor": color, "textColor": text_color
                })
            
        cal_options = {
            "headerToolbar": {"left": "today prev,next", "center": "title", "right": "dayGridMonth,timeGridWeek,timeGridDay"},
            "buttonText": { "today": "Heute", "month": "Monat", "week": "Woche", "day": "Tag" },
            "initialView": "timeGridWeek", "locale": "de", "firstDay": 1,
            "slotMinTime": "06:00:00", "slotMaxTime": "22:00:00", "allDaySlot": False, "height": 650, "selectable": True,
            "displayEventTime": False, "eventDisplay": "block"
        }

        st.markdown("""
        <style>
        .fc-event-main, .fc-event-title-container, .fc-event-title {
            white-space: normal !important; overflow-wrap: break-word !important; 
            font-size: 0.85em !important; line-height: 1.2 !important;
        }
        </style>
        """, unsafe_allow_html=True)

        cal_res = st_calendar(events=calendar_events, options=cal_options, key=f"outlook_kal_{st.session_state.kal_key}")
        current_cal_str = str(cal_res)
        if current_cal_str != st.session_state.last_cal_state:
            st.session_state.last_cal_state = current_cal_str
            if cal_res.get("eventClick"): zeige_termin_modal(cal_res["eventClick"]["event"]["id"])
            elif cal_res.get("dateClick"): neuer_termin_dialog(cal_res["dateClick"]["date"])

elif st.session_state.page == "Budgetliste":
    if st.button("⬅️ Zurück"): nav("Startseite"); st.rerun()
    c_title, c_export = st.columns([3, 1])
    c_title.title("📊 FLS-Budget Dashboard")
    c_title.write("Kompakte und smarte Übersicht aller Fachleistungsstunden.")

    valid_leistungsarten = ["Fachleistung (Einzel)", "Fachleistung (Gruppe)", "Ersetzende Leistung (Einzel)", "Ersetzende Leistung (Gruppe)"]
    df_doku_valid = df_doku[df_doku["Leistungsart"].isin(valid_leistungsarten)].copy() if not df_doku.empty and "Leistungsart" in df_doku.columns else pd.DataFrame(columns=["Klient", "Dauer_Minuten", "Leistungsart", "Datum"])
    df_doku_valid['Dauer_Minuten'] = pd.to_numeric(df_doku_valid['Dauer_Minuten'], errors='coerce').fillna(0)
    df_doku_valid['ParsedDate'] = pd.to_datetime(df_doku_valid['Datum'], dayfirst=True, errors='coerce')
    
    if not df_doku_valid.empty:
        df_doku_valid['Monat'] = df_doku_valid['ParsedDate'].dt.strftime('%m / %Y')
        df_doku_valid['Monat_Sort'] = df_doku_valid['ParsedDate'].dt.to_period('M')

    tab_matrix, tab_details, tab_admin = st.tabs(["📊 Matrix-Übersicht", "👤 Klienten-Details & Diagramme", "⚙️ Budgetverwaltung"])

    with tab_matrix:
        st.subheader("Aktueller Stand & Monatsmatrix")
        wg_auswahl = st.selectbox("Wohngruppe filtern:", ["Alle"] + WOHNGRUPPEN)
        klienten_df = df_kl if wg_auswahl == "Alle" else df_kl[df_kl["WG"] == wg_auswahl]
        
        if not klienten_df.empty:
            uebersicht_data = []; alarm_ueberzogen = []; alarm_knapp = []
            for _, r in klienten_df.iterrows():
                kn = r["Name"]
                b_e = float(r.get('Budget_Einzel', 0)); b_g = float(r.get('Budget_Gruppe', 0))
                b_ee = float(r.get('Budget_Ersetzend_E', 0)); b_eg = float(r.get('Budget_Ersetzend_G', 0))
                b_ges = b_e + b_g + b_ee + b_eg
                
                c_doku = df_doku_valid[df_doku_valid["Klient"] == kn]
                def get_ist(art): return round(c_doku[c_doku["Leistungsart"] == art]["Dauer_Minuten"].sum() / 60.0, 1) if not c_doku.empty else 0.0

                i_e = get_ist("Fachleistung (Einzel)"); i_g = get_ist("Fachleistung (Gruppe)")
                i_ee = get_ist("Ersetzende Leistung (Einzel)"); i_eg = get_ist("Ersetzende Leistung (Gruppe)")
                ist_ges = i_e + i_g + i_ee + i_eg
                diff = b_ges - ist_ges; status = "✅ OK"
                
                if b_ges == 0: status = "⚪ Kein Budget"
                elif diff < -0.1: status = "❌ Überzogen"; alarm_ueberzogen.append(kn)
                elif -0.1 <= diff <= 0.1: status = "🟢 Perfekt"
                elif diff < (b_ges * 0.1): status = "⚠️ Knapp"; alarm_knapp.append(kn)

                pg_val = str(r.get("Pflegegrad", "")).replace(".0", "")
                uebersicht_data.append({
                    "Klient": kn, "WG": r["WG"], "PG": pg_val,
                    "Soll E": b_e, "Ist E": i_e, "Soll G": b_g, "Ist G": i_g,
                    "Soll Ers.E": b_ee, "Ist Ers.E": i_ee, "Soll Ers.G": b_eg, "Ist Ers.G": i_eg,
                    "Soll (Ges)": round(b_ges, 1), "Ist (Ges)": round(ist_ges, 1), "Diff": round(diff, 1), "Status": status
                })
            
            if alarm_ueberzogen: st.error(f"🚨 **ACHTUNG! Budget überzogen bei:** {', '.join(alarm_ueberzogen)}")
            if alarm_knapp: st.warning(f"⚠️ **Hinweis! Budget fast aufgebraucht bei:** {', '.join(alarm_knapp)}")

            df_uebersicht = pd.DataFrame(uebersicht_data)
            st.dataframe(df_uebersicht, use_container_width=True, hide_index=True)
            st.divider(); st.write("**Monatliche FLS-Verteilung (Ist-Stunden)**")
            if not df_doku_valid.empty:
                doku_filtered = df_doku_valid[df_doku_valid["Klient"].isin(klienten_df["Name"].tolist())]
                if not doku_filtered.empty:
                    pivot = doku_filtered.pivot_table(index=['Monat_Sort', 'Monat'], columns='Klient', values='Dauer_Minuten', aggfunc='sum').fillna(0) / 60.0
                    pivot = pivot.reset_index(level='Monat_Sort', drop=True).round(1)
                    st.dataframe(pivot, use_container_width=True)
                    output = io.BytesIO()
                    with pd.ExcelWriter(output, engine='openpyxl') as writer:
                        df_uebersicht.to_excel(writer, index=False, sheet_name='Übersicht')
                        pivot.to_excel(writer, sheet_name='Monatsmatrix')
                    c_export.download_button("📥 Excel Export", data=output.getvalue(), file_name=f"Budget_Matrix_{datetime.now().strftime('%Y%m%d')}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
                else: st.info("Noch keine dokumentierten Stunden für diese Auswahl.")
        else: st.info("Keine Klient:innen gefunden.")

    with tab_details:
        c_wg, c_kl, c_btn = st.columns([2, 2, 1])
        det_wg = c_wg.selectbox("WG wählen:", WOHNGRUPPEN, key="det_wg")
        kl_in_wg = df_kl[df_kl["WG"] == det_wg]["Name"].tolist()
        
        if kl_in_wg:
            det_kl = c_kl.selectbox("Klient:in wählen:", kl_in_wg, key="det_kl")
            c_btn.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
            if c_btn.button("📂 Zur Akte", help="Öffnet die Akte des Klienten."):
                nav("Akte", det_kl); st.rerun()

            kl_row = df_kl[df_kl["Name"] == det_kl].iloc[0]
            b_e = float(kl_row.get('Budget_Einzel', 0)); b_g = float(kl_row.get('Budget_Gruppe', 0))
            b_ee = float(kl_row.get('Budget_Ersetzend_E', 0)); b_eg = float(kl_row.get('Budget_Ersetzend_G', 0))
            pg_anzeige = str(kl_row.get('Pflegegrad', '')).replace('.0', '')
            c_doku_kl = df_doku_valid[df_doku_valid["Klient"] == det_kl]
            
            def get_h(art): 
                if c_doku_kl.empty: return 0.0
                return round(c_doku_kl[c_doku_kl["Leistungsart"] == art]["Dauer_Minuten"].sum() / 60.0, 1)

            i_e = get_h("Fachleistung (Einzel)"); i_g = get_h("Fachleistung (Gruppe)")
            i_ee = get_h("Ersetzende Leistung (Einzel)"); i_eg = get_h("Ersetzende Leistung (Gruppe)")

            st.markdown(f"### Auswertung für {det_kl} (Pflegegrad: {pg_anzeige})")
            st.write("**Fortschritt Gesamtbudget**")
            
            def get_bar_color(ist, soll):
                if soll == 0 and ist == 0: return "#BDD7EE"
                if soll == 0 and ist > 0: return "#FF4B4B"
                diff = soll - ist
                if diff < -0.1: return "#FF4B4B"
                if -0.1 <= diff <= 0.1: return "#28a745"
                if ist >= soll * 0.9: return "#ffc107"
                return "#BDD7EE"

            def draw_budget_bar(label, ist, soll):
                color = get_bar_color(ist, soll)
                pct = min(100, int((ist / soll) * 100)) if soll > 0 else (100 if ist > 0 else 0)
                st.markdown(f"""
                <div style="display: flex; align-items: center; margin-bottom: 12px;">
                    <div style="width: 160px; font-size: 0.95em; color: #333; font-weight: 600;">{label}</div>
                    <div style="flex-grow: 1; background-color: #e9ecef; border-radius: 6px; height: 24px; margin-right: 15px; border: 1px solid #ccc; position: relative;">
                        <div style="width: {pct}%; background-color: {color}; height: 100%; border-radius: 5px; transition: width 0.3s ease;"></div>
                    </div>
                    <div style="width: 100px; text-align: right; font-size: 0.95em; font-weight: bold; color: #333;">{ist} / {soll} h</div>
                </div>
                """, unsafe_allow_html=True)

            draw_budget_bar("Fachkraft Einzel", i_e, b_e); draw_budget_bar("Fachkraft Gruppe", i_g, b_g)
            draw_budget_bar("Hilfskraft Einzel", i_ee, b_ee); draw_budget_bar("Hilfskraft Gruppe", i_eg, b_eg)
            st.write("---")
            
            monats_daten = []
            if not c_doku_kl.empty:
                for (msort, mstr), group in c_doku_kl.groupby(['Monat_Sort', 'Monat']):
                    m_e = group[group["Leistungsart"] == "Fachleistung (Einzel)"]["Dauer_Minuten"].sum() / 60.0
                    m_g = group[group["Leistungsart"] == "Fachleistung (Gruppe)"]["Dauer_Minuten"].sum() / 60.0
                    m_ee = group[group["Leistungsart"] == "Ersetzende Leistung (Einzel)"]["Dauer_Minuten"].sum() / 60.0
                    m_eg = group[group["Leistungsart"] == "Ersetzende Leistung (Gruppe)"]["Dauer_Minuten"].sum() / 60.0
                    monats_daten.append({
                        "Monat": mstr, "Befähigend Einzel": round(m_e, 1), "Befähigend Gruppe": round(m_g, 1),
                        "Ersetzend Einzel": round(m_ee, 1), "Ersetzend Gruppe": round(m_eg, 1), "Summe Monat": round(m_e + m_g + m_ee + m_eg, 1)
                    })

            if monats_daten:
                st.write("**Detaillierter Monatsverlauf (Tabelle)**")
                df_monate = pd.DataFrame(monats_daten)
                st.dataframe(df_monate, use_container_width=True, hide_index=True)
            else: st.caption("Noch keine Leistungen dokumentiert.")
        else: st.info("Keine Klient:innen in dieser Gruppe.")

    with tab_admin:
        is_leitung_budget = True 
        st.success("✅ Admin-Modus aktiv! Du kannst nun die Budgets anpassen (Demo-Modus).")
        
        wg_edit = st.selectbox("Wohngruppe wählen:", WOHNGRUPPEN, key="wg_edit")
        for idx, row in df_kl[df_kl["WG"] == wg_edit].iterrows():
            with st.expander(f"✏️ FLS-Budget für {row['Name']} anpassen"):
                cb1, cb2, cb3, cb4 = st.columns(4)
                be_neu = cb1.number_input("Einzel (befähigend)", value=float(row.get("Budget_Einzel", 0.0)), key=f"be_{idx}")
                bg_neu = cb2.number_input("Gruppe (befähigend)", value=float(row.get("Budget_Gruppe", 0.0)), key=f"bg_{idx}")
                bee_neu = cb3.number_input("Ers. Einzel", value=float(row.get("Budget_Ersetzend_E", 0.0)), key=f"bee_{idx}")
                beg_neu = cb4.number_input("Ers. Gruppe", value=float(row.get("Budget_Ersetzend_G", 0.0)), key=f"beg_{idx}")
                
                cd1, cd2 = st.columns(2)
                d_bs, d_be = date.today(), date.today() + timedelta(days=365)
                try:
                    if row.get("Budget_Start") and str(row.get("Budget_Start")).strip() not in ["", "-", "nan", "NaT"]:
                        p_bs = pd.to_datetime(row["Budget_Start"], dayfirst=True)
                        if pd.notna(p_bs): d_bs = p_bs.date()
                    if row.get("Budget_Ende") and str(row.get("Budget_Ende")).strip() not in ["", "-", "nan", "NaT"]:
                        p_be = pd.to_datetime(row["Budget_Ende"], dayfirst=True)
                        if pd.notna(p_be): d_be = p_be.date()
                except: pass
                
                bs_neu = cd1.date_input("Bewilligt Von", d_bs, format="DD.MM.YYYY", key=f"bs_{idx}")
                be_neu_d = cd2.date_input("Bewilligt Bis", d_be, format="DD.MM.YYYY", key=f"bend_{idx}")
                
                if st.button("💾 Speichern", key=f"save_bud_{idx}"):
                    df_kl.at[idx, "Budget_Einzel"] = be_neu
                    df_kl.at[idx, "Budget_Gruppe"] = bg_neu
                    df_kl.at[idx, "Budget_Ersetzend_E"] = bee_neu
                    df_kl.at[idx, "Budget_Ersetzend_G"] = beg_neu
                    df_kl.at[idx, "Budget_Start"] = bs_neu.strftime("%d.%m.%Y")
                    df_kl.at[idx, "Budget_Ende"] = be_neu_d.strftime("%d.%m.%Y")
                    speichere_daten(df_kl, "klienten")
                    st.success("Gespeichert!"); st.rerun()

elif st.session_state.page == "Mitarbeiter":
    if st.button("⬅️ Zurück"): nav("Startseite"); st.rerun()
    st.title("👨‍💼 Mitarbeitendenverwaltung")
    st.write("Klicke auf deinen Namen, um zu deinem persönlichen Mitarbeitenden-Raum zu gelangen.")
    
    is_leitung_ma = True 
    
    if is_leitung_ma:
        with st.expander("➕ Neue:n Mitarbeiter:in anlegen", expanded=False):
            c_m1, c_m2, c_m3 = st.columns([2, 2, 2])
            m_name = c_m1.text_input("Name")
            m_rolle = c_m2.selectbox("Rolle", ROLLEN_LISTE)
            m_wg = c_m3.selectbox("Stamm-Wohngruppe", [""] + WOHNGRUPPEN)
            
            c_m4, c_m5 = st.columns([2, 2])
            m_kuerzel = c_m4.text_input("Kürzel", max_chars=5)
            m_pin = c_m5.text_input("PIN", type="password", max_chars=10)
            if st.button("Hinzufügen") and m_name and m_kuerzel and m_pin:
                speichere_daten(pd.concat([df_ma, pd.DataFrame([{"Name": m_name, "Rolle": m_rolle, "Kuerzel": m_kuerzel, "PIN": m_pin, "Stamm_WG": m_wg}])], ignore_index=True), "mitarbeiter"); st.rerun()
            
    st.write("### Aktuelles Team")
    h1, h2, h3, h4, h5 = st.columns([2, 1.5, 1.5, 1, 1])
    h1.write("**Mitarbeitende:r (Klicken für MA-Raum)**")
    h2.write("**Rolle**")
    h3.write("**Stamm-WG**")
    h4.write("**Kürzel**")
    
    for i, r in df_ma.iterrows():
        if st.session_state.get('edit_ma') == i:
            st.markdown("""<div style='background-color: #f8f9fa; padding: 15px; border-radius: 8px; border: 1px solid #ccc; margin-bottom: 10px;'>""", unsafe_allow_html=True)
            st.markdown(f"**✏️ Profil bearbeiten: {r['Name']}**")
            
            c_ed1, c_ed2, c_ed3, c_ed4 = st.columns(4)
            e_name = c_ed1.text_input("Name", value=r['Name'], key=f"e_name_{i}")
            e_rolle = c_ed2.selectbox("Rolle", ROLLEN_LISTE, index=ROLLEN_LISTE.index(r['Rolle']) if r['Rolle'] in ROLLEN_LISTE else 0, key=f"e_rolle_{i}")
            e_wg = c_ed3.selectbox("Stamm-WG", [""] + WOHNGRUPPEN, index=([""] + WOHNGRUPPEN).index(r.get('Stamm_WG', '')) if r.get('Stamm_WG', '') in [""] + WOHNGRUPPEN else 0, key=f"e_wg_{i}")
            e_kuerzel = c_ed4.text_input("Kürzel", value=r.get('Kuerzel', ''), key=f"e_kuerzel_{i}")
            
            c_ed5, c_ed6, c_ed7 = st.columns([2, 1, 1])
            e_pin = c_ed5.text_input("PIN ändern (Leer lassen für alten PIN)", type="password", placeholder="Neuer PIN...", key=f"e_pin_{i}")
            
            c_ed6.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
            if c_ed6.button("💾 Speichern", key=f"save_ma_{i}", type="primary", use_container_width=True):
                df_ma.at[i, 'Name'] = e_name; df_ma.at[i, 'Rolle'] = e_rolle; df_ma.at[i, 'Stamm_WG'] = e_wg; df_ma.at[i, 'Kuerzel'] = e_kuerzel
                if e_pin.strip(): df_ma.at[i, 'PIN'] = e_pin
                speichere_daten(df_ma, "mitarbeiter"); st.session_state.edit_ma = None; st.rerun()
                
            c_ed7.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
            if c_ed7.button("❌ Abbrechen", key=f"canc_ma_edit_{i}", use_container_width=True):
                st.session_state.edit_ma = None; st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)
            
        else:
            c1, c2, c3, c4, c5, c6 = st.columns([2, 1.5, 1.5, 1, 0.5, 0.5])
            if c1.button(f"🚪 {r['Name']}", key=f"ma_btn_{i}", use_container_width=True):
                nav("MA_Raum", r['Name']); st.rerun()
            c2.write(r['Rolle'])
            c3.write(r.get('Stamm_WG', '-') if r.get('Stamm_WG') else '-')
            c4.write(r.get('Kuerzel', '-'))
            
            if is_leitung_ma:
                if c5.button("✏️", key=f"edit_btn_{i}", help="Profil bearbeiten"): st.session_state.edit_ma = i; st.rerun()
                if c6.button("🗑️", key=f"del_ma_{i}", help="Mitarbeiter löschen"): st.session_state.delete_conf = ("ma", i); st.rerun()
                    
                if st.session_state.delete_conf == ("ma", i):
                    st.warning(f"{r['Name']} wirklich löschen?")
                    if st.button("Ja, Löschen", key=f"conf_ma_{i}", type="primary"): 
                        speichere_daten(df_ma.drop(i), "mitarbeiter"); st.session_state.delete_conf = None; st.rerun()
                    if st.button("Abbrechen", key=f"canc_del_ma_{i}"): st.session_state.delete_conf = None; st.rerun()

elif st.session_state.page == "MA_Raum":
    ma_name = st.session_state.sel
    if st.button("⬅️ Zurück zu Mitarbeitenden"): nav("Mitarbeiter"); st.rerun()
    st.title(f"🚪 Mitarbeitenden-Tresor: {ma_name}")
    st.write("Dies ist dein geschützter Bereich für Projektplanungen, Berichte und eigene Dokumente.")
    
    if True: 
        st.success("Zugang gewährt (Demo-Modus).")
        tab_ma1, tab_ma2 = st.tabs(["📂 Meine Dokumente", "⬆️ Datei hochladen"])
        with tab_ma1:
            eigene_docs = df_ma_docs[df_ma_docs["Mitarbeiter"] == ma_name] if not df_ma_docs.empty else pd.DataFrame()
            c_sf1, c_sf2 = st.columns(2)
            such_text = c_sf1.text_input("🔍 Dokument suchen", placeholder="Dateiname eingeben...", key="ma_such")
            kat_filter = c_sf2.selectbox("📂 Nach Kategorie filtern", ["Alle"] + MA_KATEGORIEN, key="ma_kat_filter")
            
            if not eigene_docs.empty:
                if kat_filter != "Alle": eigene_docs = eigene_docs[eigene_docs["Kategorie"] == kat_filter]
                if such_text: eigene_docs = eigene_docs[eigene_docs["Dateiname"].str.contains(such_text, case=False, na=False)]
            
            st.divider()
            if eigene_docs.empty:
                st.info("Keine Dokumente gefunden.")
            else:
                for i, doc_row in eigene_docs.iterrows():
                    with st.container():
                        c_d1, c_d2, c_d3, c_d4 = st.columns([3, 2, 1, 0.5])
                        ext = os.path.splitext(doc_row['Dateiname'])[1].lower()
                        icon = "📕" if "pdf" in ext else "📄"
                        c_d1.markdown(f"**{icon} {doc_row['Dateiname']}**")
                        kat_anzeige = doc_row.get('Kategorie', 'Ohne Kategorie')
                        c_d2.caption(f"{kat_anzeige} | {doc_row['Datum']}")
                        doc_path = os.path.join(MA_FOLDER, doc_row["Pfad"])
                        
                        if os.path.exists(doc_path):
                            with open(doc_path, "rb") as f: c_d3.download_button("⬇️", f, file_name=doc_row["Dateiname"], key=f"dl_ma_{i}")
                            
                        if c_d4.button("🗑️", key=f"d_ma_{i}"): st.session_state.delete_conf = ("ma_doc", i); st.rerun()
                        if st.session_state.delete_conf == ("ma_doc", i):
                            if st.button("Wirklich löschen?", key=f"c_ma_{i}"):
                                try: os.remove(doc_path)
                                except: pass
                                speichere_daten(df_ma_docs.drop(i), "ma_dokumente"); st.session_state.delete_conf = None; st.rerun()
                                
        with tab_ma2:
            up_ma = st.file_uploader("Datei auswählen", type=["pdf", "docx", "xlsx", "doc"])
            ukat_ma = st.selectbox("Kategorie", MA_KATEGORIEN)
            uname_ma = st.text_input("Name der Datei (optional)")
            if st.button("In meinen Tresor hochladen") and up_ma:
                name_ma = uname_ma if uname_ma else up_ma.name
                path_ma = f"{ma_name.replace(' ','_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{up_ma.name}"
                full_p = os.path.join(MA_FOLDER, path_ma)
                with open(full_p, "wb") as f: f.write(up_ma.getbuffer())
                neuer_doc_eintrag = pd.DataFrame([{"Mitarbeiter": ma_name, "Dateiname": name_ma, "Kategorie": ukat_ma, "Pfad": path_ma, "Datum": datetime.now().strftime("%d.%m.%Y")}])
                speichere_daten(pd.concat([df_ma_docs, neuer_doc_eintrag], ignore_index=True), "ma_dokumente")
                st.success("Gespeichert!"); st.rerun()

elif st.session_state.page == "QM":
    if st.button("⬅️ Zurück"): nav("Startseite"); st.rerun()
    st.title("📋 Qualitätsmanagement & Dokumente")
    tab_qm1, tab_qm2 = st.tabs(["📂 Dokumente suchen", "⬆️ Hochladen"])
    with tab_qm1:
        c_f, c_s = st.columns(2)
        kat = c_f.selectbox("Kategorie:", ["Alle"] + QM_KATEGORIEN)
        search = c_s.text_input("Suche:")
        df_show = df_qm if kat == "Alle" else df_qm[df_qm["Kategorie"] == kat]
        if search: df_show = df_show[df_show["Dateiname"].str.contains(search, case=False, na=False)]
        for i, row in df_show.iterrows():
            with st.container():
                c1, c2, c3, c4 = st.columns([3, 2, 1, 0.5])
                ext = os.path.splitext(row['Dateiname'])[1].lower()
                icon = "📕" if "pdf" in ext else "📄"
                c1.markdown(f"**{icon} {row['Dateiname']}**"); c2.caption(f"{row['Kategorie']} | {row['Datum']}")
                path = os.path.join(QM_FOLDER, row["Pfad"])
                if os.path.exists(path):
                    with open(path, "rb") as f: c3.download_button("⬇️", f, file_name=row["Dateiname"], key=f"dl_{i}")
                if c4.button("🗑️", key=f"dq_{i}"): st.session_state.delete_conf = ("qm", i); st.rerun()
                if st.session_state.delete_conf == ("qm", i):
                    if st.button("Löschen?", key=f"cq_{i}"):
                        try: os.remove(path)
                        except: pass
                        speichere_daten(df_qm.drop(df_qm[df_qm["Pfad"] == row["Pfad"]].index), "qm_liste"); st.session_state.delete_conf = None; st.rerun()
    with tab_qm2:
        up = st.file_uploader("Datei", type=["pdf", "docx", "xlsx", "doc"])
        ukat = st.selectbox("Kategorie", QM_KATEGORIEN); uname = st.text_input("Name (optional)")
        if st.button("Hochladen") and up:
            name = uname if uname else up.name
            path = os.path.join(QM_FOLDER, f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{up.name}")
            with open(path, "wb") as f: f.write(up.getbuffer())
            speichere_daten(pd.concat([df_qm, pd.DataFrame([{"Dateiname": name, "Kategorie": ukat, "Pfad": os.path.basename(path), "Datum": datetime.now().strftime("%d.%m.%Y")}])], ignore_index=True), "qm_liste"); st.success("Gespeichert!"); st.rerun()

elif st.session_state.page == "WG":
    if st.button("⬅️ Zurück"): nav("Startseite"); st.rerun()
    st.header("🏢 Wohngruppen")
    
    if not WOHNGRUPPEN:
        st.info("Noch keine Wohngruppen angelegt. Bitte erstelle unten eine neue Gruppe.")
    else:
        wg_cols = st.columns(2)
        color_mapping = {}
        for i, wg in enumerate(WOHNGRUPPEN):
            with wg_cols[i % 2]:
                if st.button(wg, use_container_width=True, key=f"wg_btn_{i}"): 
                    nav("Liste", wg); st.rerun()
                color_mapping[wg] = st.session_state.wg_colors.get(wg, "#3788d8")
                
        import json
        farben_json = json.dumps(color_mapping)
        script = f"""
        <script>
        const wgColors = {farben_json};
        const buttons = window.parent.document.querySelectorAll('button');
        buttons.forEach(btn => {{
            const p = btn.querySelector('p');
            if (p && wgColors[p.innerText]) {{
                btn.style.borderLeft = '8px solid ' + wgColors[p.innerText];
                btn.style.backgroundColor = '#fafafa'; 
                btn.style.boxShadow = '0 2px 4px rgba(0,0,0,0.05)';
            }}
        }});
        </script>
        """
        components.html(script, height=0, width=0)
        
    st.divider()
    with st.expander("⚙️ Wohngruppen verwalten"):
        is_leitung_wg = True 
        if is_leitung_wg:
            c_w1, c_w2 = st.columns([3, 1])
            neu_wg = c_w1.text_input("Neue Wohngruppe erstellen")
            if c_w2.button("➕ Hinzufügen") and neu_wg:
                if neu_wg not in WOHNGRUPPEN:
                    speichere_daten(pd.concat([df_wg, pd.DataFrame([{"Name": neu_wg}])], ignore_index=True), "wohngruppen")
                    st.success("Gruppe erfolgreich hinzugefügt!"); st.rerun()

            st.write("---")
            st.subheader("🎨 Farben der Wohngruppen")
            st.write("Wähle hier die Farben für den Kalender und die digitale Akte.")
            alle_gruppen = WOHNGRUPPEN + ["Sonstige", "Mitarbeiter"]
            neue_farben = {}
            col_c1, col_c2 = st.columns(2)
            for i, gruppe in enumerate(alle_gruppen):
                target_col = col_c1 if i % 2 == 0 else col_c2
                aktuelle_farbe = st.session_state.wg_colors.get(gruppe, "#3788d8")
                neue_farben[gruppe] = target_col.color_picker(f"{gruppe}", aktuelle_farbe, key=f"cp_{gruppe}")
            
            if st.button("💾 Farben anwenden", type="primary"):
                st.session_state.wg_colors = neue_farben
                st.success("Farben wurden erfolgreich für diese Sitzung angewendet!")
                st.rerun()
            
            st.write("Aktuelle Gruppen:")
            for i, r_wg in df_wg.iterrows():
                cw1, cw2 = st.columns([4, 1])
                cw1.write(f"🏢 {r_wg['Name']}")
                if cw2.button("🗑️", key=f"del_wgg_{i}"): st.session_state.delete_conf = ("wgg", i); st.rerun()
                if st.session_state.delete_conf == ("wgg", i):
                    if not df_kl[df_kl["WG"] == r_wg['Name']].empty:
                        st.error("⚠️ Diese Gruppe enthält noch Klient:innen! Bitte zuerst alle Klient:innen verschieben oder löschen.")
                        if st.button("Abbrechen"): st.session_state.delete_conf = None; st.rerun()
                    else:
                        if st.button(f"'{r_wg['Name']}' wirklich löschen?", key=f"conf_wgg_{i}"):
                            speichere_daten(df_wg.drop(i), "wohngruppen"); st.session_state.delete_conf = None; st.rerun()

elif st.session_state.page == "Liste":
    if st.button("⬅️ Zurück"): nav("WG"); st.rerun()
    st.header(f"Klient:innen: {st.session_state.sel}")
    
    is_leitung_klient = True
    curr = df_kl[df_kl["WG"] == st.session_state.sel]
    kl_cols = st.columns(2)
    
    for idx_counter, r in enumerate(curr.iterrows()):
        orig_i = r[0] 
        row = r[1]
        n = row["Name"]
        btn_text = f"👤 {n}"
        itp_ende = row.get("ITP_Ende", "")
        if str(itp_ende).strip() != "" and str(itp_ende).strip() != "-":
            try:
                ende_date = pd.to_datetime(itp_ende, dayfirst=True).date()
                if ende_date - timedelta(weeks=8) <= date.today():
                    if ende_date < date.today(): btn_text = f"👤 {n} (❌ ITP abgelaufen)"
                    else: btn_text = f"👤 {n} (⚠️ ITP fällig)"
            except: pass

        with kl_cols[idx_counter % 2]:
            if is_leitung_klient:
                c1, c2 = st.columns([4, 1])
                if c1.button(btn_text, use_container_width=True, key=f"btn_{orig_i}"): nav("Akte", n); st.rerun()
                if c2.button("🗑️", key=f"del_kl_{orig_i}"): st.session_state.delete_conf = ("kl", orig_i); st.rerun()
            else:
                if st.button(btn_text, use_container_width=True, key=f"btn_{orig_i}"): nav("Akte", n); st.rerun()
                
            if st.session_state.delete_conf == ("kl", orig_i):
                st.warning(f"⚠️ {n} unwiderruflich löschen?")
                c_conf1, c_conf2 = st.columns(2)
                if c_conf1.button("Ja, löschen", key=f"conf_kl_{orig_i}"): speichere_daten(df_kl.drop(orig_i), "klienten"); st.session_state.delete_conf = None; st.rerun()
                if c_conf2.button("Abbrechen", key=f"canc_kl_{orig_i}"): st.session_state.delete_conf = None; st.rerun()

    with st.expander("➕ Klient:in anlegen"):
        nn = st.text_input("Name")
        if st.button("Anlegen") and nn:
            nr = {c: "" for c in cols_kl}; nr["Name"], nr["WG"] = nn, st.session_state.sel
            for b in ["Budget_Einzel", "Budget_Gruppe", "Budget_Ersetzend_E", "Budget_Ersetzend_G"]: nr[b] = 0.0
            speichere_daten(pd.concat([df_kl, pd.DataFrame([nr])], ignore_index=True), "klienten"); st.rerun()

elif st.session_state.page == "Akte":
    idx = df_kl[df_kl["Name"] == st.session_state.sel].index[0]
    row = df_kl.loc[idx]
    
    c_back, c_pdf = st.columns([4, 1])
    if c_back.button(f"⬅️ Zurück ({row['WG']})"): nav("Liste", row['WG']); st.rerun()
    pdf_file = erstelle_pdf(row)
    with open(pdf_file, "rb") as f: c_pdf.download_button("📄 PDF Export", f, file_name=pdf_file, use_container_width=True)

    c_title, c_switch = st.columns([3, 1])
    gruppe_klient = row.get("WG", "Sonstige")
    farbe_klient = st.session_state.wg_colors.get(gruppe_klient, "#3788d8")
    
    st.markdown(f"""
        <div style="display: flex; align-items: center; gap: 15px; margin-bottom: 20px;">
            <div style="width: 25px; height: 25px; background-color: {farbe_klient}; border-radius: 50%; border: 2px solid #ddd; box-shadow: 0 2px 4px rgba(0,0,0,0.1);"></div>
            <h1 style="margin: 0; padding: 0;">Digitale Akte: {row['Name']}</h1>
        </div>
    """, unsafe_allow_html=True)
    
    itp_ende_check = row.get("ITP_Ende", "")
    if str(itp_ende_check).strip() != "" and str(itp_ende_check).strip() != "-":
        try:
            ende_date = pd.to_datetime(itp_ende_check, dayfirst=True).date()
            if ende_date - timedelta(weeks=8) <= date.today():
                if ende_date < date.today(): st.error(f"❌ **Achtung:** Der ITP Bewilligungszeitraum ist am {itp_ende_check} abgelaufen! Auswertung ist überfällig.")
                else: st.warning(f"⚠️ **Achtung:** Der ITP läuft am {itp_ende_check} ab! Bitte jetzt die Auswertung vorbereiten (8-Wochen-Frist).")
        except: pass

    alle_klienten = sorted(df_kl["Name"].tolist())
    akt_idx = alle_klienten.index(st.session_state.sel) if st.session_state.sel in alle_klienten else 0
    wechsel = c_switch.selectbox("⚡ Schnellwechsel:", alle_klienten, index=akt_idx)
    if wechsel != st.session_state.sel:
        st.session_state.sel = wechsel; st.rerun()
    
    with st.expander("🔄 Wohngruppe des/der Klient:in wechseln"):
        neu_wg_select = st.selectbox("Aktuelle Wohngruppe:", WOHNGRUPPEN, index=WOHNGRUPPEN.index(row["WG"]) if row["WG"] in WOHNGRUPPEN else 0)
        if st.button("WG Speichern") and neu_wg_select != row["WG"]:
            df_kl.at[idx, "WG"] = neu_wg_select; speichere_daten(df_kl, "klienten"); st.success("Erfolgreich verschoben!"); nav("Akte", row["Name"]); st.rerun()

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["📑 Stammdaten", "📄 ITP (Teilhabeplan)", "📝 Dokumentation & FLS", "🏥 Überleitung", "🩺 Medizinische Unterlagen / Arztmappe", "📋 Protokolle & Belehrungen"])
    
    with tab1:
        with st.form(key=f"form_stamm_{idx}"):
            st.subheader("👤 Basisdaten & Kontakt")
            c_t1, c_t2 = st.columns(2)
            with c_t1:
                geb = st.text_input("Geburtstag", value=row.get("Geburtsdatum",""), key=f"geb_{idx}")
                w_ort = st.text_input("Wohnort", value=row.get("Wohnort",""), key=f"wort_{idx}")
                sonst_ans = st.text_area("Sonstige Anschriften", value=row.get("Sonstige_Anschriften",""), height=68, key=f"sans_{idx}")
            with c_t2:
                t_v = st.selectbox("Träger", TRAEGER_LISTE, index=TRAEGER_LISTE.index(row["Traeger"]) if row["Traeger"] in TRAEGER_LISTE else 0, key=f"tv_{idx}")
                t_d = st.text_input("Detail", value=row.get("Traeger_Detail",""), key=f"td_{idx}")
                t_s = st.text_input("Standort", value=row.get("Traeger_Standort",""), key=f"ts_{idx}")
            st.divider()
            
            st.subheader("🩺 Medizinische Details & Versorgung")
            c_m1, c_m2 = st.columns(2)
            with c_m1:
                pg = st.selectbox("Pflegegrad", [0,1,2,3,4,5], index=int(float(row.get("Pflegegrad",0))) if str(row.get("Pflegegrad","")).strip() else 0, key=f"pg_{idx}")
                pdienst = st.text_input("Ext. Pflegedienst", value=row.get("Pflegedienst",""), key=f"pd_{idx}")
                kk = st.text_input("Krankenkasse", value=row.get("Krankenkasse",""), key=f"kk_{idx}")
                vnr = st.text_input("Vers.Nr.", value=row.get("Versicherungsnummer",""), key=f"vnr_{idx}")
                groe = st.text_input("Körpergröße", value=row.get("Koerpergroesse",""), key=f"groe_{idx}")
                arz = st.text_area("Hausarzt & Fachärzte", value=row.get("Aktuelle_Aerzte",""), height=100, key=f"arz_{idx}")
            with c_m2:
                dia = st.text_area("Diagnosen", value=row.get("Diagnosen",""), height=100, key=f"dia_{idx}")
                notf = st.text_area("Allergien/Notfall", value=row.get("Allergien_Notfall",""), height=100, key=f"notf_{idx}")
                hm = st.text_area("Hilfsmittel", value=row.get("Hilfsmittel",""), height=100, key=f"hm_{idx}")

            st.divider()
            st.subheader("💼 Arbeitsverhältnis / Beschäftigung")
            c_a1, c_a2 = st.columns(2)
            with c_a1:
                arb_stat_opts = ["", "ganztägig", "Teilzeit", "Vormittags", "nachmittags", "in Rente", "ohne Beschäftigung"]
                arb_stat = st.selectbox("Status", arb_stat_opts, index=arb_stat_opts.index(row.get("Arbeit_Status","")) if row.get("Arbeit_Status","") in arb_stat_opts else 0, key=f"arbs_{idx}")
                arb_zeit = st.text_input("Zeiten zuhause / Anwesenheit in WG", value=row.get("Arbeit_Zeiten",""), key=f"arbz_{idx}")
                arb_ort = st.text_input("Ort und Bereich", value=row.get("Arbeit_Ort",""), key=f"arbo_{idx}")
                arb_tage = st.text_input("Wochentage", value=row.get("Arbeit_Tage",""), key=f"arbt_{idx}")
            with c_a2:
                arb_ans = st.text_input("Anschrift der Arbeit", value=row.get("Arbeit_Anschrift",""), key=f"arba_{idx}")
                arb_tel = st.text_input("Telefon Arbeit", value=row.get("Arbeit_Tel",""), key=f"arbtel_{idx}")
                arb_betr = st.text_input("Gruppenbetreuer:in", value=row.get("Arbeit_Betreuer",""), key=f"arbb_{idx}")
                arb_fahr = st.text_input("Fahrdienst", value=row.get("Arbeit_Fahrdienst",""), key=f"arbf_{idx}")

            st.divider()
            c_t3, c_t4 = st.columns(2)
            with c_t3:
                st.subheader("⚖️ Gesetzliche Betreuung")
                bn = st.text_input("Name Betreuung", value=row.get("Betreuer_Name",""), key=f"bn_{idx}")
                ba = st.text_input("Anschrift Betreuung", value=row.get("Betreuer_Anschrift",""), key=f"ba_{idx}")
                bt = st.text_input("Tel Betreuung", value=row.get("Betreuer_Nummer",""), key=f"bt_{idx}")
                bm = st.text_input("Mail Betreuung", value=row.get("Betreuer_Mail",""), key=f"bm_{idx}")
                st.write("**Aufgabenkreise:**")
                cb1, cb2 = st.columns(2)
                b_ges = cb1.checkbox("Gesundheitsfürsorge", value=str(row.get("Betreuung_Gesundheit"))=="True", key=f"bges_{idx}")
                b_verm = cb2.checkbox("Vermögenssorge", value=str(row.get("Betreuung_Vermoegen"))=="True", key=f"bverm_{idx}")
                b_amt = cb1.checkbox("Ämter/Behörden", value=str(row.get("Betreuung_Aemter"))=="True", key=f"bamt_{idx}")
                b_son = cb2.checkbox("Sonstiges", value=str(row.get("Betreuung_Sonstiges"))=="True", key=f"bson_{idx}")
                b_son_txt = st.text_input("Wenn sonstiges, was?", value=row.get("Betreuung_Sonstiges_Text",""), key=f"bsont_{idx}")
                b_voll = st.text_area("Vollmachten", value=row.get("Betreuung_Vollmachten",""), key=f"bvoll_{idx}")
                st.write("---")
                st.subheader("👥 Angehörige")
                ang = st.text_area("Angehörige (Kontakte)", value=row.get("Angehoerige_Text",""), height=100, key=f"ang_{idx}")

            with c_t4:
                st.subheader("📄 Vorhandene Dokumente")
                cd1, cd2 = st.columns([1.5, 1])
                d_aus = cd1.checkbox("Personalausweis", value=str(row.get("Doc_Ausweis"))=="True", key=f"daus_{idx}")
                d_aus_abl = cd2.text_input("Ablaufdatum PA", value=row.get("Doc_Ausweis_Ablauf",""), key=f"dausa_{idx}")
                cs1, cs2, cs3 = st.columns([1.5, 1, 1])
                d_sb = cs1.checkbox("Schwerbehindertenausweis", value=str(row.get("Doc_Schwerb"))=="True", key=f"dsb_{idx}")
                d_sb_prz = cs2.text_input("GdB (%)", value=row.get("Doc_Schwerb_Prozent",""), key=f"dsbp_{idx}")
                d_sb_abl = cs3.text_input("Ablauf SB", value=row.get("Doc_Schwerb_Ablauf",""), key=f"dsba_{idx}")
                cv1, cv2 = st.columns([1.5, 1])
                d_vers = cv1.checkbox("Versichertenkarte", value=str(row.get("Doc_Verskarte"))=="True", key=f"dvers_{idx}")
                d_vers_abl = cv2.text_input("Ablauf Vers.", value=row.get("Doc_Verskarte_Ablauf",""), key=f"dversa_{idx}")
                ci1, ci2 = st.columns([1.5, 1])
                d_impf = ci1.checkbox("Impfpass", value=str(row.get("Doc_Impfpass"))=="True", key=f"dimpf_{idx}")
                d_impf_abl = ci2.text_input("Ablauf Impf.", value=row.get("Doc_Impfpass_Ablauf",""), key=f"dimpfa_{idx}")
                cso1, cso2, cso3 = st.columns([1.5, 1.5, 1])
                d_sonst = cso1.checkbox("Sonstiges", value=str(row.get("Doc_Sonstiges"))=="True", key=f"dsonst_{idx}")
                d_sonst_txt = cso2.text_input("Welches?", value=row.get("Doc_Sonstiges_Text",""), key=f"dsonstt_{idx}")
                d_sonst_abl = cso3.text_input("Ablauf Sonst.", value=row.get("Doc_Sonstiges_Ablauf",""), key=f"dsonsta_{idx}")

            st.write("---")
            submitted = st.form_submit_button("💾 ALLE STAMMDATEN SPEICHERN", type="primary", use_container_width=True)

        if submitted:
            updates = {
                "Geburtsdatum": geb, "Wohnort": w_ort, "Traeger": t_v, "Traeger_Detail": t_d, "Traeger_Standort": t_s,
                "Pflegegrad": pg, "Pflegedienst": pdienst, "Krankenkasse": kk, "Versicherungsnummer": vnr,
                "Koerpergroesse": groe, "Diagnosen": dia, "Hilfsmittel": hm, "Allergien_Notfall": notf, 
                "Betreuer_Name": bn, "Betreuer_Anschrift": ba, "Betreuer_Nummer": bt, "Betreuer_Mail": bm, 
                "Angehoerige_Text": ang, "Aktuelle_Aerzte": arz, "Sonstige_Anschriften": sonst_ans,
                "Doc_Ausweis": str(d_aus), "Doc_Ausweis_Ablauf": d_aus_abl,
                "Doc_Schwerb": str(d_sb), "Doc_Schwerb_Prozent": d_sb_prz, "Doc_Schwerb_Ablauf": d_sb_abl,
                "Doc_Verskarte": str(d_vers), "Doc_Verskarte_Ablauf": d_vers_abl,
                "Doc_Impfpass": str(d_impf), "Doc_Impfpass_Ablauf": d_impf_abl,
                "Doc_Sonstiges": str(d_sonst), "Doc_Sonstiges_Text": d_sonst_txt, "Doc_Sonstiges_Ablauf": d_sonst_abl,
                "Betreuung_Gesundheit": str(b_ges), "Betreuung_Vermoegen": str(b_verm), 
                "Betreuung_Aemter": str(b_amt), "Betreuung_Sonstiges": str(b_son), "Betreuung_Sonstiges_Text": b_son_txt,
                "Betreuung_Vollmachten": b_voll,
                "Arbeit_Status": arb_stat, "Arbeit_Ort": arb_ort, "Arbeit_Tage": arb_tage, "Arbeit_Zeiten": arb_zeit,
                "Arbeit_Anschrift": arb_ans, "Arbeit_Tel": arb_tel, "Arbeit_Betreuer": arb_betr, "Arbeit_Fahrdienst": arb_fahr
            }
            for k, v in updates.items(): df_kl.at[idx, k] = v
            speichere_daten(df_kl, "klienten"); st.success("Stammdaten erfolgreich gespeichert!"); st.rerun()

        st.write("---")
        st.subheader("💊 Medikationsplan & Dateien")
        if row.get("Medikamente_Datei"):
            pth = os.path.join(UPLOAD_FOLDER, str(row["Medikamente_Datei"]))
            if os.path.exists(pth):
                st.success(f"✅ Ein aktueller Plan ist hinterlegt: {str(row['Medikamente_Datei'])}")
                ext = pth.split('.')[-1].lower()
                with st.expander("👁️ Vorschau öffnen"):
                    if ext in ['png', 'jpg', 'jpeg']: st.image(pth, use_container_width=True)
                    elif ext in ['xlsx', 'xls']:
                        try:
                            df_medi = pd.read_excel(pth); st.dataframe(df_medi, use_container_width=True)
                        except Exception as e: st.error(f"Konnte Excel nicht laden: {e}")
                    elif ext == 'pdf': st.info("PDF-Vorschau nicht direkt möglich. Bitte lade die Datei herunter.")
                with open(pth, "rb") as f:
                    st.download_button("⬇️ Plan herunterladen", f, file_name=str(row["Medikamente_Datei"]), key=f"dl_medi_{idx}")

        up_file = st.file_uploader("Neuen Medikationsplan hochladen (z.B. Excel, Bild, PDF)", type=['png','jpg','jpeg', 'xlsx', 'xls', 'pdf'], key=f"up_medi_{idx}")
        if up_file:
            fn = f"{row['Name']}_plan.{up_file.name.split('.')[-1]}"
            with open(os.path.join(UPLOAD_FOLDER, fn), "wb") as f: f.write(up_file.getbuffer())
            df_kl.at[idx, "Medikamente_Datei"] = fn; speichere_daten(df_kl, "klienten"); st.success("Erfolgreich hochgeladen!"); st.rerun()

    with tab2:
        st.header(f"ITP: {row['Name']}")
        if "itp_upload_success" in st.session_state:
            msg = st.session_state.itp_upload_success
            if "Erfolgreich" in msg: st.success(msg)
            else:
                st.warning(msg)
                with st.expander("🛠️ Entwickler-Info: Was hat das Programm gelesen?"): st.write(st.session_state.get("debug_text", "Konnte keinen Text finden."))
            del st.session_state.itp_upload_success
        
        with st.container():
            st.markdown("### 📅 ITP Bewilligungszeitraum & Kostenträger")
            c_itp_s, c_itp_e = st.columns(2)
            def_s, def_e = date.today(), date.today() + timedelta(days=365)
            try:
                if row.get("ITP_Start") and str(row.get("ITP_Start")).strip() not in ["", "-", "nan", "NaT"]:
                    p_s = pd.to_datetime(row["ITP_Start"], dayfirst=True)
                    if pd.notna(p_s): def_s = p_s.date()
                if row.get("ITP_Ende") and str(row.get("ITP_Ende")).strip() not in ["", "-", "nan", "NaT"]:
                    p_e = pd.to_datetime(row["ITP_Ende"], dayfirst=True)
                    if pd.notna(p_e): def_e = p_e.date()
            except: pass

            itp_s_input = c_itp_s.date_input("Von (Startdatum)", def_s, format="DD.MM.YYYY", key="itp_start_t2")
            itp_e_input = c_itp_e.date_input("Bis (Enddatum)", def_e, format="DD.MM.YYYY", key="itp_ende_t2")
            
            st.markdown("<br>**Kostenträger / Landkreis**", unsafe_allow_html=True)
            akt_lk = str(row.get("Landkreis", "")).strip()
            idx_lk = list(LANDKREISE_MV.keys()).index(akt_lk) if akt_lk in LANDKREISE_MV else (len(LANDKREISE_MV)-1 if akt_lk else 0)
            lk_auswahl = st.selectbox("Zuständiger Landkreis", list(LANDKREISE_MV.keys()), index=idx_lk, key="itp_lk_sel")
            
            if lk_auswahl == "Sonstiges":
                c_man_1, c_man_2 = st.columns(2)
                final_lk_name = c_man_1.text_input("Name des Landkreises (Manuell)", value=akt_lk if akt_lk not in LANDKREISE_MV else "")
                final_lk_adr = c_man_2.text_area("Adresse des Landkreises", value=row.get("Landkreis_Adresse", ""))
            else:
                final_lk_name = lk_auswahl; final_lk_adr = LANDKREISE_MV[lk_auswahl]
                st.info(f"**Hinterlegte Adresse für die Rechnung:**\n{final_lk_adr}")

            st.markdown("<div style='margin-top: 15px;'></div>", unsafe_allow_html=True)
            if st.button("💾 Zeitraum & Kostenträger speichern", use_container_width=True, type="secondary"):
                df_kl.at[idx, "ITP_Start"] = itp_s_input.strftime("%d.%m.%Y"); df_kl.at[idx, "ITP_Ende"] = itp_e_input.strftime("%d.%m.%Y")
                df_kl.at[idx, "Landkreis"] = final_lk_name; df_kl.at[idx, "Landkreis_Adresse"] = final_lk_adr
                speichere_daten(df_kl, "klienten")
                if "itp_start_t2" in st.session_state: del st.session_state["itp_start_t2"]
                if "itp_ende_t2" in st.session_state: del st.session_state["itp_ende_t2"]
                st.session_state.itp_upload_success = "Erfolgreich! Zeitraum und Landkreis gesichert."
                st.rerun()

        st.divider()
        with st.expander("➕ ITP Upload / Aktualisieren", expanded=not bool(row["ITP_Datei"])):
            itp = st.file_uploader("PDF", type=["pdf"], key="itp_up")
            if st.button("ITP Speichern") and itp:
                n = f"ITP_{row['Name'].replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}.pdf"
                saved_path = os.path.join(ITP_FOLDER, n)
                with open(saved_path, "wb") as f: f.write(itp.getbuffer())
                extracted_msg = "Dokument hochgeladen. Datum konnte nicht automatisch gelesen werden. Bitte manuell eintragen."
                try:
                    reader = PdfReader(saved_path)
                    raw_text = ""
                    if len(reader.pages) > 0: raw_text += reader.pages[0].extract_text() + " "
                    st.session_state.debug_text = raw_text 
                    dates = re.findall(r'\b\d{2}\.\d{2}\.\d{4}\b', raw_text)
                    itp_dates = []
                    for d in dates:
                        try:
                            jahr = int(d.split('.')[-1])
                            if jahr >= 2020: itp_dates.append(d)
                        except: pass
                    if len(itp_dates) >= 2:
                        start_d = itp_dates[0]; ende_d = itp_dates[1]
                        df_kl.at[idx, "ITP_Start"] = start_d; df_kl.at[idx, "ITP_Ende"] = ende_d
                        extracted_msg = f"Erfolgreich! Zeitraum {start_d} bis {ende_d} wurde automatisch aus dem PDF erkannt."
                        if "itp_start_t2" in st.session_state: del st.session_state["itp_start_t2"]
                        if "itp_ende_t2" in st.session_state: del st.session_state["itp_ende_t2"]
                    reader.close()
                except Exception as e:
                    extracted_msg = f"Fehler beim Analysieren des Formulars: {e}"
                    st.session_state.debug_text = str(e)
                df_kl.at[idx, "ITP_Datei"] = n
                speichere_daten(df_kl, "klienten")
                st.session_state.itp_upload_success = extracted_msg; st.rerun()
                
        if row["ITP_Datei"]:
            p = os.path.join(ITP_FOLDER, row["ITP_Datei"])
            if os.path.exists(p):
                st.markdown("### 👁️ ITP Dokumenten-Vorschau")
                with open(p, "rb") as f:
                    pdf_data = f.read()
                    st.download_button("⬇️ ITP Datei herunterladen / öffnen", pdf_data, file_name=row["ITP_Datei"], type="primary")
                    b64 = base64.b64encode(pdf_data).decode('utf-8')
                pdf_display = f'<embed src="data:application/pdf;base64,{b64}#view=FitH" width="100%" height="800px" type="application/pdf">'
                st.markdown(pdf_display, unsafe_allow_html=True)

        st.divider()
        st.markdown("### 🎯 ITP Zielliste (Für Dropdowns in der Doku)")
        c_z1, c_z2, c_z3 = st.columns([1, 3, 1])
        neu_z_nr = c_z1.text_input("Ziel-Nr. (z.B. 1a)", key="neu_z_nr")
        neu_z_txt = c_z2.text_input("Ziel-Text (z.B. Kochen)", key="neu_z_txt")
        c_z3.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
        if c_z3.button("➕ Ziel speichern", use_container_width=True):
            if neu_z_nr and neu_z_txt:
                df_itp_ziele_temp = lade_daten("itp_ziele", cols_itp_ziele)
                neues_ziel = pd.DataFrame([{"Klient": row["Name"], "Ziel_Nummer": neu_z_nr, "Ziel_Text": neu_z_txt}])
                speichere_daten(pd.concat([df_itp_ziele_temp, neues_ziel], ignore_index=True), "itp_ziele")
                st.success("Ziel gespeichert!"); st.rerun()
            else: st.error("Bitte Nummer und Text eingeben.")
                
        df_ziele_show = lade_daten("itp_ziele", cols_itp_ziele)
        aktuelle_ziele = df_ziele_show[df_ziele_show["Klient"] == row["Name"]] if not df_ziele_show.empty else pd.DataFrame()
        if not aktuelle_ziele.empty:
            st.write("**Hinterlegte Ziele:**")
            for i_z, z_row in aktuelle_ziele.iterrows():
                cz1, cz2, cz3 = st.columns([1, 4, 0.5])
                cz1.write(f"**{z_row['Ziel_Nummer']})**"); cz2.write(z_row['Ziel_Text'])
                if cz3.button("🗑️", key=f"del_z_{i_z}"): speichere_daten(df_ziele_show.drop(i_z), "itp_ziele"); st.rerun()
        else: st.write("Noch keine Ziele hinterlegt.")

    def render_history_list(k_name, show_missing=False):
        doku_aktuell = lade_daten("dokumentation", cols_doku)
        c_doku = doku_aktuell[doku_aktuell["Klient"] == k_name]
        
        if not c_doku.empty:
            if show_missing:
                check_arten = ["Fachleistung (Einzel)", "Fachleistung (Gruppe)", "Ersetzende Leistung (Einzel)", "Ersetzende Leistung (Gruppe)"]
                mask = c_doku["Leistungsart"].isin(check_arten) & c_doku["LB_Unterschrift"].astype(str).str.strip().str.lower().isin(["", "nan", "none"])
                c_doku = c_doku[mask]
                
            c_doku_sorted = c_doku.sort_values(by="Zeitstempel", ascending=False)
            ITEMS_PER_PAGE_DOKU = 5
            total_doku_pages = max(1, math.ceil(len(c_doku_sorted) / ITEMS_PER_PAGE_DOKU))
            if st.session_state.doku_page >= total_doku_pages: st.session_state.doku_page = 0
            start_idx = st.session_state.doku_page * ITEMS_PER_PAGE_DOKU
            df_page = c_doku_sorted.iloc[start_idx:start_idx + ITEMS_PER_PAGE_DOKU]
            
            if df_page.empty and show_missing: st.success("🎉 Super! Es fehlen aktuell keine Unterschriften.")
            elif df_page.empty: st.info("Keine Einträge gefunden.")
            else:
                for i, d_row in df_page.iterrows():
                    real_idx = doku_aktuell[(doku_aktuell["Zeitstempel"] == d_row["Zeitstempel"]) & (doku_aktuell["Klient"] == k_name)].index
                    if not real_idx.empty:
                        real_i = real_idx[0]
                        with st.container():
                            c_txt, c_edit, c_del = st.columns([5, 0.5, 0.5])
                            try: datum_anzeige = pd.to_datetime(d_row['Datum'], dayfirst=True).strftime("%d.%m.%Y")
                            except: datum_anzeige = str(d_row['Datum'])[:10]
                            kuerzel_text = f" | ✍️ {d_row['Unterschrift']}" if d_row.get("Unterschrift") else ""
                            lb_u_val = str(d_row.get("LB_Unterschrift")).strip()
                            has_sig = (lb_u_val != "" and lb_u_val.lower() != "nan" and lb_u_val.lower() != "none")
                            sig_icon = " | ✅ Signiert" if has_sig else " | ⚠️ Unterschrift fehlt"
                            itp_anzeige = f" | Ziel: {d_row.get('ITP_Ziel', '-')}" if str(d_row.get('ITP_Ziel', '')).strip() != "" else ""
                            info_text = f"**{datum_anzeige} | {d_row['Mitarbeiter']} ({d_row['Leistungsart']} - {d_row['Dauer_Minuten']} min){itp_anzeige}{kuerzel_text}{sig_icon}**"
                            if str(d_row['Bericht']).strip() != "": info_text += f"\n\n**Maßnahmen:** {d_row['Bericht']}"
                            if str(d_row.get('Beobachtung', '')).strip() != "": info_text += f"\n\n**Beobachtung:** {d_row.get('Beobachtung', '')}"
                            c_txt.info(info_text)
                            
                            if c_edit.button("✏️", key=f"edit_btn_{real_i}"): st.session_state.edit_doc = real_i; st.rerun()
                            if c_del.button("🗑️", key=f"del_doc_{real_i}"): st.session_state.delete_conf = ("doc", real_i); st.rerun()
                            
                            if st.session_state.delete_conf == ("doc", real_i):
                                st.warning("Eintrag wirklich löschen?")
                                c_w2, c_w3 = st.columns([2, 2])
                                if c_w2.button("🗑️ Löschen", key=f"conf_doc_{real_i}", type="primary"):
                                    speichere_daten(doku_aktuell.drop(real_i), "dokumentation"); st.session_state.delete_conf = None; st.rerun()
                                if c_w3.button("Abbrechen", key=f"canc_doc_{real_i}"): 
                                    st.session_state.delete_conf = None; st.rerun()

                st.markdown("<div style='margin-bottom: 10px;'></div>", unsafe_allow_html=True)
                c_prev, c_page, c_next, c_empty = st.columns([1, 3, 1, 1])
                if c_prev.button("⬅️", key=f"doku_prev_{k_name}", disabled=(st.session_state.doku_page == 0), use_container_width=True): st.session_state.doku_page -= 1; st.rerun()
                c_page.markdown(f"<div style='text-align: center; color: gray; margin-top: 6px;'>Seite {st.session_state.doku_page + 1} / {total_doku_pages}</div>", unsafe_allow_html=True)
                if c_next.button("➡️", key=f"doku_next_{k_name}", disabled=(st.session_state.doku_page >= total_doku_pages - 1), use_container_width=True): st.session_state.doku_page += 1; st.rerun()

    if hasattr(st, "fragment"):
        @st.fragment(run_every="60s")
        def verlauf_live(k_name, show_missing=False): render_history_list(k_name, show_missing)
    else:
        def verlauf_live(k_name, show_missing=False): render_history_list(k_name, show_missing)

    with tab3:
        st.header("Dokumentation & Fachleistungsstunden")
        total_wochen = 26.0 
        start_str, end_str = str(row.get("Budget_Start", "")).strip(), str(row.get("Budget_Ende", "")).strip()
        if start_str and end_str and start_str not in ["", "-", "nan", "NaT"] and end_str not in ["", "-", "nan", "NaT"]:
            try:
                s_d = pd.to_datetime(start_str, dayfirst=True)
                e_d = pd.to_datetime(end_str, dayfirst=True)
                if pd.notna(s_d) and pd.notna(e_d):
                    tage = (e_d - s_d).days
                    if tage > 0: total_wochen = max(1.0, round(tage / 7.0, 1))
            except: pass 
        
        ziel_e_woche = round(float(row.get('Budget_Einzel', 0)) / total_wochen, 2)
        ziel_g_woche = round(float(row.get('Budget_Gruppe', 0)) / total_wochen, 2)
        ziel_ee_woche = round(float(row.get('Budget_Ersetzend_E', 0)) / total_wochen, 2)
        ziel_eg_woche = round(float(row.get('Budget_Ersetzend_G', 0)) / total_wochen, 2)
        
        client_doku = df_doku[df_doku["Klient"] == row["Name"]]
        akt_kw, akt_jahr = datetime.now().isocalendar()[1], datetime.now().year
        
        def ist_diese_woche(date_val):
            try:
                d = pd.to_datetime(date_val, dayfirst=True)
                return d.isocalendar()[1] == akt_kw and d.year == akt_jahr
            except: return False
                
        doku_diese_woche = client_doku if client_doku.empty else client_doku[client_doku['Datum'].apply(ist_diese_woche)]
            
        def get_hours_week(kw): 
            if doku_diese_woche.empty or "Leistungsart" not in doku_diese_woche.columns: return 0.0
            treffer = doku_diese_woche[doku_diese_woche["Leistungsart"].str.contains(kw, case=False, na=False, regex=False)]
            return round(pd.to_numeric(treffer["Dauer_Minuten"], errors='coerce').fillna(0).sum() / 60, 2)

        ist_e_woche, ist_g_woche = get_hours_week("Fachleistung (Einzel)"), get_hours_week("Fachleistung (Gruppe)")
        ist_ee_woche, ist_eg_woche = get_hours_week("Ersetzende Leistung (Einzel)"), get_hours_week("Ersetzende Leistung (Gruppe)")
        
        c_head, c_togg = st.columns([3, 1])
        c_head.subheader(f"🎯 Wochen-Kompass (KW {akt_kw} | Berechneter Zeitraum: {total_wochen} Wochen)")
        show_min = c_togg.toggle("⏱️ Werte in Minuten anzeigen", key=f"togg_min_{idx}")

        def f_time(h): return f"{int(round(h * 60))} Min" if show_min else f"{round(h, 2)} Std"
        def f_delta(h): 
            suffix = "übrig" if h >= 0 else "überzogen"
            val = int(round(abs(h) * 60)) if show_min else round(abs(h), 2)
            unit = "Min" if show_min else "Std"
            return f"{val if h >= 0 else -val} {unit} ({suffix})"

        c_wk1, c_wk2, c_wk3, c_wk4 = st.columns(4)
        with c_wk1:
            st.metric("Einzel", f"{f_time(ist_e_woche)} / {f_time(ziel_e_woche)}", delta=f_delta(ziel_e_woche - ist_e_woche))
            if ziel_e_woche > 0: st.progress(min(ist_e_woche / ziel_e_woche, 1.0))
        with c_wk2:
            st.metric("Gruppe", f"{f_time(ist_g_woche)} / {f_time(ziel_g_woche)}", delta=f_delta(ziel_g_woche - ist_g_woche))
            if ziel_g_woche > 0: st.progress(min(ist_g_woche / ziel_g_woche, 1.0))
        with c_wk3:
            st.metric("Ers. Einzel", f"{f_time(ist_ee_woche)} / {f_time(ziel_ee_woche)}", delta=f_delta(ziel_ee_woche - ist_ee_woche))
            if ziel_ee_woche > 0: st.progress(min(ist_ee_woche / ziel_ee_woche, 1.0))
        with c_wk4:
            st.metric("Ers. Gruppe", f"{f_time(ist_eg_woche)} / {f_time(ziel_eg_woche)}", delta=f_delta(ziel_eg_woche - ist_eg_woche))
            if ziel_eg_woche > 0: st.progress(min(ist_eg_woche / ziel_eg_woche, 1.0))

        ueberzogen_woche = []
        if ziel_e_woche > 0 and ist_e_woche > ziel_e_woche: ueberzogen_woche.append("Einzel")
        if ziel_g_woche > 0 and ist_g_woche > ziel_g_woche: ueberzogen_woche.append("Gruppe")
        if ziel_ee_woche > 0 and ist_ee_woche > ziel_ee_woche: ueberzogen_woche.append("Ers. Einzel")
        if ziel_eg_woche > 0 and ist_eg_woche > ziel_eg_woche: ueberzogen_woche.append("Ers. Gruppe")
        
        if ueberzogen_woche: st.error(f"🚨 **Achtung:** Sie haben das Budget für diese Woche überzogen! ({', '.join(ueberzogen_woche)})")
        st.divider()

        def get_hours_total(kw): 
            if client_doku.empty or "Leistungsart" not in client_doku.columns: return 0.0
            treffer = client_doku[client_doku["Leistungsart"].str.contains(kw, case=False, na=False, regex=False)]
            return round(pd.to_numeric(treffer["Dauer_Minuten"], errors='coerce').fillna(0).sum() / 60, 2)
            
        b_e = float(row.get('Budget_Einzel', 0)); b_g = float(row.get('Budget_Gruppe', 0))
        b_ee = float(row.get('Budget_Ersetzend_E', 0)); b_eg = float(row.get('Budget_Ersetzend_G', 0))

        used_e = get_hours_total("Fachleistung (Einzel)")
        used_g = get_hours_total("Fachleistung (Gruppe)")
        used_ee = get_hours_total("Ersetzende Leistung (Einzel)")
        used_eg = get_hours_total("Ersetzende Leistung (Gruppe)")

        c_ges_head, c_ges_togg = st.columns([3, 1])
        show_monthly = c_ges_togg.toggle("📅 Auf Monatswert herunterrechnen", key=f"togg_monat_{idx}")
        
        if show_monthly:
            c_ges_head.subheader("📊 Monats-Stand (Laufender Monat vs. Monatsbudget)")
            divisor = max(1.0, total_wochen / 4.333)
            b_e_disp = b_e / divisor; b_g_disp = b_g / divisor; b_ee_disp = b_ee / divisor; b_eg_disp = b_eg / divisor
            curr_month = datetime.now().month; curr_year = datetime.now().year
            
            def get_hours_curr_month(kw):
                if client_doku.empty or "Leistungsart" not in client_doku.columns: return 0.0
                treffer = client_doku[client_doku["Leistungsart"].str.contains(kw, case=False, na=False, regex=False)].copy()
                if treffer.empty: return 0.0
                treffer['ParsedD'] = pd.to_datetime(treffer['Datum'], dayfirst=True, errors='coerce')
                treffer = treffer[(treffer['ParsedD'].dt.month == curr_month) & (treffer['ParsedD'].dt.year == curr_year)]
                return round(pd.to_numeric(treffer["Dauer_Minuten"], errors='coerce').fillna(0).sum() / 60, 2)

            used_e_disp = get_hours_curr_month("Fachleistung (Einzel)")
            used_g_disp = get_hours_curr_month("Fachleistung (Gruppe)")
            used_ee_disp = get_hours_curr_month("Ersetzende Leistung (Einzel)")
            used_eg_disp = get_hours_curr_month("Ersetzende Leistung (Gruppe)")
        else:
            c_ges_head.subheader("📊 Gesamt-Stand (Kompletter Bewilligungszeitraum)")
            b_e_disp, b_g_disp, b_ee_disp, b_eg_disp = b_e, b_g, b_ee, b_eg
            used_e_disp, used_g_disp, used_ee_disp, used_eg_disp = used_e, used_g, used_ee, used_eg
        
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Einzel", f"{f_time(used_e_disp)} / {f_time(b_e_disp)}", delta=f_delta(b_e_disp - used_e_disp))
        m2.metric("Gruppe", f"{f_time(used_g_disp)} / {f_time(b_g_disp)}", delta=f_delta(b_g_disp - used_g_disp))
        m3.metric("Ers. Einzel", f"{f_time(used_ee_disp)} / {f_time(b_ee_disp)}", delta=f_delta(b_ee_disp - used_ee_disp))
        m4.metric("Ers. Gruppe", f"{f_time(used_eg_disp)} / {f_time(b_eg_disp)}", delta=f_delta(b_eg_disp - used_eg_disp))
        
        ueberzogen_gesamt = []; knapp_gesamt = []
        if b_e_disp > 0:
            if used_e_disp > b_e_disp: ueberzogen_gesamt.append("Einzel")
            elif used_e_disp >= b_e_disp * 0.9: knapp_gesamt.append("Einzel")
        if b_g_disp > 0:
            if used_g_disp > b_g_disp: ueberzogen_gesamt.append("Gruppe")
            elif used_g_disp >= b_g_disp * 0.9: knapp_gesamt.append("Gruppe")
        if b_ee_disp > 0:
            if used_ee_disp > b_ee_disp: ueberzogen_gesamt.append("Ers. Einzel")
            elif used_ee_disp >= b_ee_disp * 0.9: knapp_gesamt.append("Ers. Einzel")
        if b_eg_disp > 0:
            if used_eg_disp > b_eg_disp: ueberzogen_gesamt.append("Ers. Gruppe")
            elif used_eg_disp >= b_eg_disp * 0.9: knapp_gesamt.append("Ers. Gruppe")
            
        if ueberzogen_gesamt: st.error(f"🚨 **Achtung:** Das Budget ist aufgebraucht oder überzogen für: {', '.join(ueberzogen_gesamt)}!")
        if knapp_gesamt: st.warning(f"⚠️ **Hinweis:** Das Budget neigt sich dem Ende (über 90% verbraucht bei: {', '.join(knapp_gesamt)}).")

        st.divider()
        col_doku_left, col_doku_right = st.columns([1.2, 1]) 
        
        with col_doku_left:
            if st.session_state.edit_doc is not None:
                doku_aktuell = lade_daten("dokumentation", cols_doku)
                real_i = st.session_state.edit_doc
                if real_i in doku_aktuell.index:
                    d_row = doku_aktuell.loc[real_i]
                    st.markdown("<div style='background-color: #fff3cd; padding: 20px; border-radius: 8px; border: 2px solid #ffc107; margin-bottom: 15px;'>", unsafe_allow_html=True)
                    st.markdown(f"#### ✏️ Bearbeitungsmodus (Eintrag vom {d_row['Datum']})")
                    
                    akt_ziele_edit = lade_daten("itp_ziele", cols_itp_ziele)
                    c_ziele_edit = akt_ziele_edit[akt_ziele_edit["Klient"] == row["Name"]] if not akt_ziele_edit.empty else pd.DataFrame()
                    ziel_opt_edit = ["-"] + [f"{r['Ziel_Nummer']}) {r['Ziel_Text']}" for _, r in c_ziele_edit.iterrows()]
                    
                    saved_ziel = str(d_row.get('ITP_Ziel', ''))
                    if saved_ziel not in ziel_opt_edit and saved_ziel not in ["", "-"]: ziel_opt_edit.append(saved_ziel)
                    idx_ziel = ziel_opt_edit.index(saved_ziel) if saved_ziel in ziel_opt_edit else 0

                    e_itp_sel = st.selectbox("ITP-Ziel", ziel_opt_edit, index=idx_ziel, key=f"e_itp_{real_i}")
                    e_itp = "" if e_itp_sel == "-" else e_itp_sel
                    e_art = st.selectbox("Art", LEISTUNGSARTEN, index=LEISTUNGSARTEN.index(d_row['Leistungsart']) if d_row['Leistungsart'] in LEISTUNGSARTEN else 0, key=f"e_art_{real_i}")
                    e_dur = st.number_input("Minuten", 0.0, 999.0, float(d_row['Dauer_Minuten']), step=0.5, format="%.1f", key=f"e_dur_{real_i}")
                    e_txt = st.text_area("Maßnahmen", value=str(d_row['Bericht']), key=f"e_txt_{real_i}")
                    e_beob = st.text_area("Beobachtung", value=str(d_row.get('Beobachtung', '')), key=f"e_beob_{real_i}")
                    
                    st.write("**Nachträgliche Unterschrift:**")
                    has_sig_already = (str(d_row.get("LB_Unterschrift")).strip() not in ["", "nan", "None"])
                    if has_sig_already: st.success("Dieser Eintrag hat bereits eine Unterschrift. Wenn du neu malst, wird sie überschrieben.")
                    
                    e_canvas = None
                    try: e_canvas = st_canvas(stroke_width=3, stroke_color="#000000", background_color="#eeeeee", height=150, width=400, drawing_mode="freedraw", key=f"e_canvas_{real_i}")
                    except Exception as e: st.error(f"Canvas Fehler: {e}")
                    
                    c_save, c_canc = st.columns([1, 1])
                    if c_save.button("💾 Änderungen Speichern", key=f"save_edit_{real_i}", type="primary"):
                        doku_aktuell.at[real_i, 'ITP_Ziel'] = e_itp
                        doku_aktuell.at[real_i, 'Leistungsart'] = e_art
                        doku_aktuell.at[real_i, 'Dauer_Minuten'] = e_dur
                        doku_aktuell.at[real_i, 'Bericht'] = e_txt
                        doku_aktuell.at[real_i, 'Beobachtung'] = e_beob
                        
                        if e_canvas is not None and e_canvas.json_data is not None and "objects" in e_canvas.json_data and len(e_canvas.json_data["objects"]) > 0 and e_canvas.image_data is not None:
                            img = Image.fromarray(e_canvas.image_data.astype('uint8'), 'RGBA')
                            bg = Image.new("RGB", img.size, (255, 255, 255))
                            bg.paste(img, mask=img.split()[3])
                            bg = bg.convert("L").point(lambda x: 0 if x < 200 else 255, '1').convert("RGB")
                            new_sig = f"sig_{row['Name'].replace(' ','_')}_{datetime.now().strftime('%Y%m%d%H%M%S')}.jpg"
                            bg.save(os.path.join(UPLOAD_FOLDER, new_sig), "JPEG")
                            doku_aktuell.at[real_i, 'LB_Unterschrift'] = new_sig
                            doku_aktuell.at[real_i, 'LB_Abgenommen'] = "True"
                            doku_aktuell.at[real_i, 'LB_Bewertet'] = "True"
                            doku_aktuell.at[real_i, 'LB_Zufrieden'] = "Ja"
                            doku_aktuell.at[real_i, 'LB_Geholfen'] = "Ja"
                            
                        speichere_daten(doku_aktuell, "dokumentation"); st.session_state.edit_doc = None; st.rerun()
                        
                    if c_canc.button("❌ Abbrechen", key=f"canc_edit_{real_i}"): st.session_state.edit_doc = None; st.rerun()
                    st.markdown("</div>", unsafe_allow_html=True)
                else: st.session_state.edit_doc = None; st.rerun()

            else:
                st.subheader("📝 Neuer Tagesbericht / Leistung")

                c1, c2 = st.columns(2)
                d_date = c1.date_input("Datum", datetime.now(), key="d_date_neu")
                d_ma = st.session_state.user
                c2.markdown(f"**Dokumentiert von:**<br>{d_ma}", unsafe_allow_html=True)
                
                c3, c4, c5 = st.columns([2, 1, 2])
                d_art = c3.selectbox("Art", LEISTUNGSARTEN, key="d_art_neu")
                d_dur = c4.number_input("Minuten", 0.0, 999.0, 15.0, step=0.5, format="%.1f", key="d_dur_neu")
                
                akt_ziele_neu = lade_daten("itp_ziele", cols_itp_ziele)
                klient_ziele = akt_ziele_neu[akt_ziele_neu["Klient"] == row["Name"]] if not akt_ziele_neu.empty else pd.DataFrame()
                ziel_opt_neu = ["-"] + [f"{r['Ziel_Nummer']}) {r['Ziel_Text']}" for _, r in klient_ziele.iterrows()]
                
                d_itp_sel = c5.selectbox("ITP-Ziel", ziel_opt_neu, key="d_itp_neu")
                d_itp = "" if d_itp_sel == "-" else d_itp_sel

                weitere_teilnehmer = []
                if "Gruppe" in d_art:
                    alle_anderen = [k for k in df_kl["Name"].tolist() if k != row["Name"]]
                    weitere_teilnehmer = st.multiselect("👥 Weitere Teilnehmer der Gruppe (Erhalten denselben Text, müssen aber später separat signieren)", alle_anderen, key="grp_teilnehmer")

                with st.expander("🤖 KI-Doku-Assistent (Zeit sparen!)", expanded=False):
                    st.info("💡 Schreibe hier nur grobe Stichworte rein. Die KI formuliert daraus einen professionellen Bericht.")
                    stichpunkte = st.text_area("Schnelle Stichpunkte:", placeholder="z.B. Klient sehr unruhig, weinte viel. Arzt angerufen, Medis nach Plan. Danach besser.", height=80, key="ki_stichpunkte")
                    
                    if st.button("✨ Bericht durch KI formulieren", type="secondary"):
                        if len(stichpunkte) < 5: st.warning("Bitte gib ein paar mehr Stichpunkte ein.")
                        else:
                            with st.spinner("Bericht wird formuliert... bitte warten ⏳"):
                                try:
                                    genai.configure(api_key="AIzaSyAgKh-nZ06lwmyab8TneI27hzr1jX95ui0")
                                    model = genai.GenerativeModel('gemini-2.5-flash')
                                    ki_auftrag = f"""
                                    Du bist eine professionelle Fachkraft in der Betreuung und Pflege. 
                                    Deine Aufgabe ist es, aus kurzen Stichpunkten einen sachlichen, professionellen und objektiven Verlaufsbericht für eine digitale Akte zu schreiben.
                                    Regeln:
                                    - Schreibe in der 3. Person oder im Passiv.
                                    - Bleibe absolut sachlich und wertfrei.
                                    - achte auf Methodisches Handeln und Maßnahmen.
                                    - Erfinde keine medizinischen Fakten oder Medikamente, die nicht in den Stichpunkten stehen.
                                    - Fasse dich kurz und prägnant (maximal 3-4 Sätze).
                                    Hier sind die Stichpunkte der Mitarbeitenden:
                                    {stichpunkte}
                                    """
                                    response = model.generate_content(ki_auftrag)
                                    st.session_state["d_txt_neu"] = response.text.strip(); st.rerun()
                                except Exception as e: st.error(f"Fehler bei der Verbindung: {e}")

                d_txt = st.text_area("Heilpädagogisches Handeln / Methoden / Maßnahmen", key="d_txt_neu")
                d_beob = st.text_area("Beobachtung", key="d_beob_neu")
                
                st.write("---")
                st.write("### ✍️ Bestätigung & Unterschrift Klient:in")
                col_chk1, col_chk2 = st.columns(2)
                lb_abg = col_chk1.checkbox("Leistung abgenommen", value=True, key="lb_abg_neu")
                lb_bew = col_chk2.checkbox("Leistung bewertet", value=True, key="lb_bew_neu")
                
                col_rad1, col_rad2 = st.columns(2)
                lb_zuf = col_rad1.radio("Mit Assistenz zufrieden:", ["Ja", "Nein"], horizontal=True, key="lb_zuf_neu")
                lb_geh = col_rad2.radio("Mitarbeitende haben geholfen:", ["Ja", "Nein"], horizontal=True, key="lb_geh_neu")
                
                lb_grund = st.text_input("Wenn nicht abgenommen/bewertet, weil:", placeholder="Hier Grund eintragen", key="lb_grund_neu")
                st.write("---")
                c_sig1, c_sig2 = st.columns(2)
                is_exempt = c_sig1.checkbox("🟢 Klient:in ist Unterschrift-befreit", key="ex_neu")
                draw_sig = c_sig2.checkbox("📝 Unterschriftenfeld jetzt öffnen", key="draw_neu")
                
                canvas_result = None
                if draw_sig and not is_exempt:
                    st.info("✏️ Bitte hier unterschreiben:")
                    canvas_result = st_canvas(stroke_width=3, stroke_color="#000000", background_color="#f4f6f8", height=150, width=400, drawing_mode="freedraw", key="canvas_sig_neu")
                elif draw_sig and is_exempt:
                    st.warning("Klient:in ist befreit. Das Feld wird nicht benötigt.")
                    
                if st.button("Speichern"):
                    # Die restliche Speichern-Logik der Dokumentation bleibt gleich...
                    pass

            st.divider()
            st.subheader("🖨️ Abrechnung & Export")
            c_exp1, c_exp2, c_exp3 = st.columns([1.2, 1.2, 1.5])
            monate = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
            sel_m = c_exp1.selectbox("Monat auswählen", monate, index=datetime.now().month - 1)
            sel_y = c_exp2.number_input("Jahr", 2024, 2030, datetime.now().year)
            bescheid_datum_input = c_exp3.text_input("Bescheid vom (Datum)", placeholder="z.B. 12.05.2023")
            
            sel_m_idx = monate.index(sel_m) + 1
            client_doku = df_doku[df_doku["Klient"] == row["Name"]] if not df_doku.empty else pd.DataFrame()
            
            def ist_export_monat(date_val):
                try:
                    d = pd.to_datetime(date_val, dayfirst=True)
                    return d.month == sel_m_idx and d.year == sel_y
                except: return False
            
            df_export = client_doku if client_doku.empty else client_doku[client_doku["Datum"].apply(ist_export_monat)]
            
            def check_missing_signatures(df):
                check_arten = ["Fachleistung (Einzel)", "Fachleistung (Gruppe)", "Ersetzende Leistung (Einzel)", "Ersetzende Leistung (Gruppe)"]
                df_check = df[df["Leistungsart"].isin(check_arten)]
                for _, r in df_check.iterrows():
                    val = str(r.get("LB_Unterschrift")).strip().lower()
                    if val in ["", "nan", "none"]: return True 
                return False
            
            c_btn1, c_btn2 = st.columns(2)
            if c_btn1.button("📄 Leistungsnachweis (Einzeln)", use_container_width=True):
                if not df_export.empty:
                    if check_missing_signatures(df_export):
                        st.error("❌ Export blockiert: Es fehlen noch Unterschriften für FLS in diesem Monat! Bitte erst im Verlauf nachtragen (✏️).")
                    else:
                        pdf_q = erstelle_leistungsnachweis(row, sel_m, sel_y, df_export, bescheid_datum_input)
                        with open(pdf_q, "rb") as f: st.download_button("⬇️ Quittung Herunterladen", f, file_name=pdf_q)
                else: st.warning("Keine Daten im gewählten Zeitraum.")
            
            if c_btn2.button("📖 Doku-Protokoll (Einzeln)", use_container_width=True):
                if not df_export.empty:
                    pdf_p = erstelle_doku_protokoll(row["Name"], sel_m, sel_y, df_export)
                    with open(pdf_p, "rb") as f: st.download_button("⬇️ Protokoll Herunterladen", f, file_name=pdf_p)
                else: st.warning("Keine Daten im gewählten Zeitraum.")

            with st.expander("🗄️ Doku-Archivierung (Monat dauerhaft ablegen)"):
                st.info(f"Hiermit erzeugst du Quittung und Protokoll für **{sel_m} {sel_y}** und legst sie dauerhaft im sicheren Archivordner ab.")
                if st.button("📦 Diesen Monat jetzt Archivieren"):
                    if not df_export.empty:
                        if check_missing_signatures(df_export):
                            st.error("❌ Archivierung blockiert: Es fehlen noch Unterschriften für FLS in diesem Monat! Bitte erst im Verlauf nachtragen (✏️).")
                        else:
                            pdf_q = erstelle_leistungsnachweis(row, sel_m, sel_y, df_export, bescheid_datum_input)
                            pdf_p = erstelle_doku_protokoll(row["Name"], sel_m, sel_y, df_export)
                            n_q = os.path.join(ARCHIV_FOLDER, f"Archiv_Quittung_{row['Name'].replace(' ','_')}_{sel_m}_{sel_y}.pdf")
                            n_p = os.path.join(ARCHIV_FOLDER, f"Archiv_Protokoll_{row['Name'].replace(' ','_')}_{sel_m}_{sel_y}.pdf")
                            shutil.move(pdf_q, n_q); shutil.move(pdf_p, n_p)
                            st.success(f"Archivierung für {sel_m} {sel_y} erfolgreich durchgeführt!"); st.rerun()
                    else: st.warning("Keine Daten zum Archivieren in diesem Zeitraum vorhanden.")
                        
                st.write("**Bisherige Archive für diese:n Klient:in:**")
                arch_files = [f for f in os.listdir(ARCHIV_FOLDER) if str(row['Name']).replace(' ', '_') in f]
                if arch_files:
                    for af in sorted(arch_files):
                        with open(os.path.join(ARCHIV_FOLDER, af), "rb") as f:
                            st.download_button(f"⬇️ {af}", f, file_name=af, key=f"dl_arch_{af}")
                else: st.write("Noch keine Dokumente archiviert.")

        with col_doku_right:
            c_r_head, c_r_togg = st.columns([1.5, 1])
            c_r_head.subheader("🕓 Verlauf")
            c_r_togg.markdown("<div style='margin-top: 5px;'></div>", unsafe_allow_html=True)
            show_missing_sigs = c_r_togg.toggle("⚠️ Fehlende Unterschriften", key=f"togg_miss_{idx}")
            verlauf_live(row["Name"], show_missing_sigs)

    with tab4:
        st.header("🏥 Pflegeüberleitungsbericht (DAN 2030)")
        st.info("Klient:innendaten, Diagnosen, Hilfsmittel und gesetzliche Betreuung werden automatisch aus den Stammdaten für das PDF übernommen.")
        
        with st.form("ueberleitung_form"):
            c1, c2, c_grund = st.columns([1, 1, 2])
            ue_datum = c1.date_input("Datum der Überleitung", date.today())
            ue_ziel = c2.text_input("Zieleinrichtung (Klinik / Station)", value=row.get('UE_Ziel', ''))
            ue_grund = c_grund.text_input("Grund für Einweisung / Überleitung", value=row.get('UE_Grund', ''))
            
            st.markdown("### Aktuelle Vitalwerte")
            st.info("Tipp: Die aktuelle Blutdrucktabelle und Gewichtstabelle wird beim PDF-Export automatisch aus der Arztmappe angehängt (sofern als Bild hochgeladen).")
            
            st.markdown("### Funktionale Einschätzung & Status")
            c3, c4 = st.columns(2)
            ue_mob = c3.selectbox("Mobilität", ["Selbstständig", "Teilweise Hilfe", "Immobil/Bettlägerig", "Rollstuhlpflichtig"], index=["Selbstständig", "Teilweise Hilfe", "Immobil/Bettlägerig", "Rollstuhlpflichtig"].index(row.get('UE_Mobilitaet', 'Selbstständig')) if row.get('UE_Mobilitaet', '') in ["Selbstständig", "Teilweise Hilfe", "Immobil/Bettlägerig", "Rollstuhlpflichtig"] else 0)
            ue_kog = c4.selectbox("Kognition / Orientierung", ["Voll orientiert", "Leicht desorientiert", "Schwer desorientiert", "Dementielle Entwicklung"], index=["Voll orientiert", "Leicht desorientiert", "Schwer desorientiert", "Dementielle Entwicklung"].index(row.get('UE_Kognition', 'Voll orientiert')) if row.get('UE_Kognition', '') in ["Voll orientiert", "Leicht desorientiert", "Schwer desorientiert", "Dementielle Entwicklung"] else 0)
            ue_kom = c3.selectbox("Kommunikation", ["Vollständig möglich", "Eingeschränkt", "Nicht möglich", "Fremdsprachig"], index=["Vollständig möglich", "Eingeschränkt", "Nicht möglich", "Fremdsprachig"].index(row.get('UE_Kommunikation', 'Vollständig möglich')) if row.get('UE_Kommunikation', '') in ["Vollständig möglich", "Eingeschränkt", "Nicht möglich", "Fremdsprachig"] else 0)
            ue_sel = c4.selectbox("Selbstversorgung (Essen/Trinken)", ["Selbstständig", "Unterstützung nötig", "Vollständige Übernahme", "Sondenkost (PEG)"], index=["Selbstständig", "Unterstützung nötig", "Vollständige Übernahme", "Sondenkost (PEG)"].index(row.get('UE_Selbstversorgung', 'Selbstständig')) if row.get('UE_Selbstversorgung', '') in ["Selbstständig", "Unterstützung nötig", "Vollständige Übernahme", "Sondenkost (PEG)"] else 0)
            
            st.markdown("### Risiken & Hilfsmittel")
            st.info(f"**Vorhandene Hilfsmittel (aus Stammdaten):** {row.get('Hilfsmittel', '-')}")
            ue_risi = st.text_input("Risiken (Sturz, Dekubitus, Aspiration...)", value=row.get('UE_Risiken', ''))
            ue_wund = st.text_area("Wunden / Besonderheiten (Lokalisation, Verbandmittel)", value=row.get('UE_Wunden', ''))
            
            if st.form_submit_button("💾 Daten für Überleitung speichern"):
                for k, v in {
                    'UE_Datum': ue_datum.strftime("%d.%m.%Y"), 'UE_Ziel': ue_ziel, 'UE_Grund': ue_grund,
                    'UE_Mobilitaet': ue_mob, 'UE_Kognition': ue_kog,
                    'UE_Kommunikation': ue_kom, 'UE_Selbstversorgung': ue_sel,
                    'UE_Risiken': ue_risi, 'UE_Wunden': ue_wund
                }.items():
                    df_kl.at[idx, k] = v
                speichere_daten(df_kl, "klienten"); st.success("Überleitungsdaten gesichert."); st.rerun()
                
        st.divider()
        if st.button("📄 PFLEGEÜBERLEITUNGSBOGEN PDF GENERIEREN", type="primary", use_container_width=True):
            p_file = erstelle_ueberleitungs_pdf(row, df_arzt)
            with open(p_file, "rb") as f:
                st.download_button("💾 BOGEN HERUNTERLADEN", f, file_name=p_file, use_container_width=True)

    with tab5:
        st.header("🩺 Medizinische Unterlagen / Arztmappe")
        st.write(f"Hier kannst du Befunde, Blutdrucktabellen und Verläufe für **{row['Name']}** sicher ablegen.")
        
        with st.expander("➕ Neues Dokument in die Arztmappe hochladen", expanded=False):
            up_arzt = st.file_uploader("Datei auswählen", type=["pdf", "docx", "xlsx", "doc", "jpg", "png"], key="arzt_up")
            kat_arzt = st.selectbox("Kategorie", ARZT_KATEGORIEN)
            name_arzt = st.text_input("Eigener Dateiname (optional)")
            
            if st.button("In die Mappe heften") and up_arzt:
                d_name = name_arzt if name_arzt else up_arzt.name
                pfad_name = f"{row['Name'].replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{up_arzt.name}"
                full_path = os.path.join(ARZT_FOLDER, pfad_name)
                
                with open(full_path, "wb") as f: f.write(up_arzt.getbuffer())
                
                neuer_eintrag = pd.DataFrame([{
                    "Klient": row['Name'], "Dateiname": d_name, "Kategorie": kat_arzt,
                    "Pfad": pfad_name, "Datum": datetime.now().strftime("%d.%m.%Y")
                }])
                speichere_daten(pd.concat([df_arzt, neuer_eintrag], ignore_index=True), "arzt_dokumente"); st.success("Erfolgreich in der Mappe abgelegt!"); st.rerun()
                
        st.divider()
        st.subheader("📂 Akten-Inhalt")
        aktuelle_akten = df_arzt[df_arzt["Klient"] == row["Name"]] if not df_arzt.empty else pd.DataFrame()
        
        if aktuelle_akten.empty: st.info("Die Arztmappe für diese:n Klient:in ist noch leer.")
        else:
            filter_kat = st.selectbox("Nach Kategorie filtern:", ["Alle"] + ARZT_KATEGORIEN)
            if filter_kat != "Alle": aktuelle_akten = aktuelle_akten[aktuelle_akten["Kategorie"] == filter_kat]
                
            for i, r_arzt in aktuelle_akten.iterrows():
                with st.container():
                    c_file1, c_file2, c_file3, c_file4 = st.columns([3, 2, 1, 0.5])
                    ext = os.path.splitext(r_arzt['Dateiname'])[1].lower()
                    icon = "📕" if "pdf" in ext else "📊" if "xls" in ext else "🖼️" if ext in [".jpg", ".png"] else "📄"
                    
                    c_file1.markdown(f"**{icon} {r_arzt['Dateiname']}**")
                    c_file2.caption(f"{r_arzt['Kategorie']} | {r_arzt['Datum']}")
                    
                    doc_path = os.path.join(ARZT_FOLDER, r_arzt["Pfad"])
                    orig_idx = df_arzt[(df_arzt["Pfad"] == r_arzt["Pfad"]) & (df_arzt["Klient"] == row["Name"])].index[0]
                    
                    if os.path.exists(doc_path):
                        with open(doc_path, "rb") as f: c_file3.download_button("⬇️", f, file_name=r_arzt["Dateiname"], key=f"dl_arzt_{orig_idx}")
                            
                    if c_file4.button("🗑️", key=f"del_arzt_{orig_idx}"): st.session_state.delete_conf = ("arzt", orig_idx); st.rerun()
                        
                    if st.session_state.delete_conf == ("arzt", orig_idx):
                        if st.button("Dokument löschen?", key=f"conf_arzt_{orig_idx}"):
                            try: os.remove(doc_path)
                            except: pass
                            speichere_daten(df_arzt.drop(orig_idx), "arzt_dokumente"); st.session_state.delete_conf = None; st.rerun()
                            
    with tab6:
        st.header("📋 Protokolle & Belehrungen")
        st.write(f"Hier kannst du Dokumente für **{row['Name']}** direkt erstellen oder handgeschriebene Scans hochladen.")
        t6_c1, t6_c2 = st.tabs(["✍️ Neues Dokument erstellen", "⬆️ Handgeschriebene Datei hochladen"])
        
        with t6_c1:
            p_typ = st.radio("Art des Dokuments:", ["Protokoll", "Belehrung"], horizontal=True, key="p_typ_rad")
            p_titel = st.text_input("Titel / Thema (z.B. Sturzprotokoll, Brandschutzbelehrung)", key="p_tit")
            p_datum = st.date_input("Datum", date.today(), key="p_dat")
            p_inhalt = st.text_area("Inhalt / Text", height=200, key="p_txt")
            
            st.write("---")
            st.write("### ✍️ Unterschriften")
            canvases = {} 
            
            if p_typ == "Protokoll":
                st.write(f"**Klient:in ({row['Name']})**")
                if st.checkbox(f"Unterschriftenfeld für {row['Name']} öffnen", key="chk_prot_kl"):
                    c_can1, c_space1 = st.columns([1, 2])
                    with c_can1: canvases[row["Name"]] = st_canvas(stroke_width=3, stroke_color="#000", background_color="#f4f6f8", height=150, width=600, drawing_mode="freedraw", key="can_prot_kl")
                
                st.write("**Protokollant:in / Betreuer:in**")
                prot_name = st.text_input("Name der schreibenden Person", key="prot_name_in")
                if st.checkbox("Unterschriftenfeld öffnen", key="chk_prot_ma"):
                    name_key = prot_name if prot_name else "Protokollant:in"
                    c_can2, c_space2 = st.columns([1, 2])
                    with c_can2:
                        canvases[name_key] = st_canvas(stroke_width=3, stroke_color="#000", background_color="#f4f6f8", height=150, width=600, drawing_mode="freedraw", key="can_prot_ma")
            else:
                st.info("Bei einer Belehrung können alle belehrt Personen unterschreiben. Wähle die Personen aus dem Dropdown aus.")
                alle_namen = df_kl["Name"].tolist() + ma_namen
                teilnehmer = st.multiselect("Wer wurde belehrt? (Bitte Namen auswählen)", alle_namen, default=[row["Name"]], key="bel_teil")
                
                if teilnehmer:
                    st.write("**Unterschriften der Teilnehmer:**")
                    for i, t_name in enumerate(teilnehmer):
                        if st.checkbox(f"Feld für {t_name} öffnen", key=f"chk_bel_{i}"):
                            c_can3, c_space3 = st.columns([1, 2])
                            with c_can3:
                                canvases[t_name] = st_canvas(stroke_width=3, stroke_color="#000", background_color="#f4f6f8", height=150, width=600, drawing_mode="freedraw", key=f"can_bel_{i}")
                                
            if st.button(f"💾 {p_typ} speichern & PDF generieren", type="primary"):
                if not p_titel:
                    st.error("Bitte einen Titel eingeben.")
                else:
                    sig_dict = {}
                    for n_key, c_res in canvases.items():
                        if c_res is not None and c_res.image_data is not None and "objects" in c_res.json_data and len(c_res.json_data["objects"]) > 0:
                            img = Image.fromarray(c_res.image_data.astype('uint8'), 'RGBA')
                            bg = Image.new("RGB", img.size, (255, 255, 255))
                            bg.paste(img, mask=img.split()[3])
                            bg = bg.convert("L").point(lambda x: 0 if x < 200 else 255, '1').convert("RGB")
                            s_fname = f"sig_{n_key.replace(' ','_')}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}.jpg"
                            bg.save(os.path.join(UPLOAD_FOLDER, s_fname), "JPEG")
                            sig_dict[n_key] = s_fname
                        else:
                            sig_dict[n_key] = "" 
                            
                    gen_pdf_name = erstelle_protokoll_pdf(row["Name"], p_titel, p_typ, p_datum.strftime("%d.%m.%Y"), p_inhalt, sig_dict)
                    
                    neue_eintraege = []
                    if p_typ == "Belehrung":
                        alle_klienten_check = df_kl["Name"].tolist()
                        for t_name in teilnehmer:
                            if t_name in alle_klienten_check:
                                neue_eintraege.append({
                                    "Klient": t_name, "Dateiname": f"{p_typ} - {p_titel}", "Kategorie": p_typ, 
                                    "Pfad": gen_pdf_name, "Datum": datetime.now().strftime("%d.%m.%Y")
                                })
                        if row["Name"] not in teilnehmer:
                            neue_eintraege.append({
                                "Klient": row["Name"], "Dateiname": f"{p_typ} - {p_titel}", "Kategorie": p_typ, 
                                "Pfad": gen_pdf_name, "Datum": datetime.now().strftime("%d.%m.%Y")
                            })
                    else:
                        neue_eintraege.append({
                            "Klient": row["Name"], "Dateiname": f"{p_typ} - {p_titel}", "Kategorie": p_typ, 
                            "Pfad": gen_pdf_name, "Datum": datetime.now().strftime("%d.%m.%Y")
                        })
                        
                    speichere_daten(pd.concat([df_protokolle, pd.DataFrame(neue_eintraege)], ignore_index=True), "protokolle")
                    st.success(f"Erfolgreich generiert und in {len(neue_eintraege)} Akte(n) abgelegt!")
                    st.rerun()

        with t6_c2:
            up_prot = st.file_uploader("Handgeschriebenes Dokument hochladen", type=["pdf", "jpg", "png"], key="up_prot")
            up_p_typ = st.selectbox("Art", ["Protokoll", "Belehrung", "Sonstiges"], key="up_p_typ")
            up_p_name = st.text_input("Eigener Name für die Datei", key="up_p_name")
            
            up_teilnehmer = []
            if up_p_typ == "Belehrung":
                up_teilnehmer = st.multiselect("In welche Akten soll das Dokument abgelegt werden?", df_kl["Name"].tolist(), default=[row["Name"]], key="up_bel_teil")
            else:
                up_teilnehmer = [row["Name"]]
            
            if st.button("Hochladen & Ablegen") and up_prot:
                n_file = up_p_name if up_p_name else up_prot.name
                s_path = f"UP_{row['Name'].replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{up_prot.name}"
                with open(os.path.join(PROTOKOLL_FOLDER, s_path), "wb") as f:
                    f.write(up_prot.getbuffer())
                
                neue_up_eintraege = []
                for t_name in up_teilnehmer:
                    neue_up_eintraege.append({
                        "Klient": t_name, "Dateiname": n_file, "Kategorie": up_p_typ, 
                        "Pfad": s_path, "Datum": datetime.now().strftime("%d.%m.%Y")
                    })
                
                speichere_daten(pd.concat([df_protokolle, pd.DataFrame(neue_up_eintraege)], ignore_index=True), "protokolle")
                st.success(f"Erfolgreich in {len(neue_up_eintraege)} Akte(n) abgelegt!")
                st.rerun()
                
        st.divider()
        st.subheader("📂 Abgelegte Protokolle & Belehrungen")
        akt_protokolle = df_protokolle[df_protokolle["Klient"] == row["Name"]] if not df_protokolle.empty else pd.DataFrame()
        
        if akt_protokolle.empty:
            st.info("Noch keine Dokumente in diesem Bereich abgelegt.")
        else:
            for idx_p, r_p in akt_protokolle.iterrows():
                with st.container():
                    cp1, cp2, cp3, cp4 = st.columns([3, 2, 1, 0.5])
                    ext = os.path.splitext(r_p['Pfad'])[1].lower()
                    icon = "📕" if "pdf" in ext else "🖼️"
                    
                    cp1.markdown(f"**{icon} {r_p['Dateiname']}**")
                    cp2.caption(f"{r_p['Kategorie']} | {r_p['Datum']}")
                    
                    file_p = os.path.join(PROTOKOLL_FOLDER, str(r_p["Pfad"]))
                    if os.path.exists(file_p):
                        with open(file_p, "rb") as f:
                            cp3.download_button("⬇️", f, file_name=r_p["Dateiname"]+ext, key=f"dl_prot_{idx_p}")
                            
                    if cp4.button("🗑️", key=f"del_prot_{idx_p}"):
                        st.session_state.delete_conf = ("prot", idx_p)
                        st.rerun()
                        
                    if st.session_state.delete_conf == ("prot", idx_p):
                        if st.button("Wirklich löschen?", key=f"conf_prot_{idx_p}"):
                            try: os.remove(file_p)
                            except: pass
                            speichere_daten(df_protokolle.drop(idx_p), "protokolle")
                            st.session_state.delete_conf = None
                            st.rerun()

# --- VERWALTUNG & ABRECHNUNG (RECHNUNGSMODUS) ---
elif st.session_state.page == "Verwaltung":
    if st.button("⬅️ Zurück zur Startseite"): nav("Startseite"); st.rerun()
    st.title("📁 Verwaltung & Abrechnung")
    st.write("Zentraler Bereich für die Rechnungsstellung an die Kostenträger.")
    
    pin_verw = st.text_input("🔑 Leitungs-PIN:", type="password", key="pin_verw_login")
    if check_ist_leitung(pin_verw):
        st.success("✅ Admin-Zugang gewährt.")
        
        tab_verw1, tab_verw2 = st.tabs(["👤 Einzelrechnung", "📦 Sammelrechnung (Landkreis)"])
        
        monate = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
        
        # --- FEHLERBEHEBUNG: Sicherer Umgang mit leerem Stundensatz ---
        try:
            s_val = str(df_settings.iloc[0]["Standard_Stundensatz"]).strip()
            std_satz = float(s_val) if s_val != "" else 65.50
        except Exception:
            std_satz = 65.50
        
        with tab_verw1:
            st.markdown("### 💶 Einzel-Rechnung generieren")
            st.info("Erstellt die Rechnung für eine spezifische Akte / Person.")
            
            alle_klienten = df_kl["Name"].tolist() if not df_kl.empty else []
            
            c_r1, c_r2, c_r3 = st.columns(3)
            r_monat = c_r1.selectbox("Für Monat", monate, index=datetime.now().month - 1 if datetime.now().month > 1 else 11)
            r_jahr = c_r2.number_input("Jahr", 2024, 2030, datetime.now().year if datetime.now().month > 1 else datetime.now().year - 1)
            r_klient = c_r3.selectbox("Für Klient:in", alle_klienten)
            
            c_r4, c_r5 = st.columns(2)
            r_datum = c_r4.date_input("Rechnungsdatum", date.today())
            r_nummer = c_r5.text_input("Rechnungsnummer (z.B. RE-2026-001)", value=f"RE-{datetime.now().year}-{datetime.now().strftime('%m%d%H')}")
            
            if r_klient:
                with st.expander("⚙️ Prüfen & Berechnen", expanded=True):
                    sel_m_idx = monate.index(r_monat) + 1
                    
                    def ist_export_monat(date_val):
                        try:
                            d = pd.to_datetime(date_val, dayfirst=True)
                            return d.month == sel_m_idx and d.year == r_jahr
                        except: return False
                    
                    # --- KUGELSICHERE FILTERUNG ---
                    df_check = pd.DataFrame()
                    if not df_doku.empty and "Klient" in df_doku.columns:
                        client_doku = df_doku[df_doku["Klient"] == r_klient].copy()
                        if not client_doku.empty and "Datum" in client_doku.columns:
                            df_export = client_doku[client_doku["Datum"].apply(ist_export_monat)].copy()
                            if not df_export.empty and "Leistungsart" in df_export.columns:
                                check_arten = ["Fachleistung (Einzel)", "Fachleistung (Gruppe)", "Ersetzende Leistung (Einzel)", "Ersetzende Leistung (Gruppe)"]
                                df_check = df_export[df_export["Leistungsart"].isin(check_arten)].copy()
                    
                    fehlende_sigs = False
                    if not df_check.empty:
                        for _, r in df_check.iterrows():
                            val = str(r.get("LB_Unterschrift")).strip().lower()
                            if val in ["", "nan", "none"]:
                                fehlende_sigs = True
                    
                    summe_minuten = pd.to_numeric(df_check['Dauer_Minuten'], errors='coerce').fillna(0).sum() if not df_check.empty else 0
                    summe_stunden = round(summe_minuten / 60.0, 2)
                    
                    st.write(f"**Gefundene FLS für {r_monat} {r_jahr}:** {summe_stunden} Stunden")
                    
                    if fehlende_sigs:
                        st.error("🚨 **Achtung:** Es fehlen für diesen Monat noch Unterschriften des Klienten auf den Leistungsquittungen! Du solltest die Rechnung noch nicht stellen, bevor das Amt nicht alles unterschrieben bekommen hat.")
                    elif summe_stunden == 0:
                        st.warning("Für diesen Monat wurden keine abgerechneten Leistungen gefunden.")
                    else:
                        st.success("Alle gefundenen Leistungen sind sauber signiert und bereit für die Abrechnung.")
                    
                    c_st1, c_st2 = st.columns(2)
                    aktueller_satz = c_st1.number_input("Stundensatz in EUR (wird berechnet)", value=std_satz, step=1.0)
                    gesamtbetrag = summe_stunden * aktueller_satz
                    c_st2.metric("Berechneter Rechnungsbetrag", f"{gesamtbetrag:.2f} €")
                    
                    if st.button("📄 RECHNUNG ALS PDF GENERIEREN", type="primary", use_container_width=True):
                        if summe_stunden == 0:
                            st.error("Rechnung für 0 Stunden kann nicht erstellt werden.")
                        else:
                            # Landkreis des Klienten abrufen
                            klient_row = df_kl[df_kl["Name"] == r_klient].iloc[0]
                            kt_name = str(klient_row.get("Landkreis", "")).strip()
                            kt_adr = str(klient_row.get("Landkreis_Adresse", "")).strip()
                            
                            if not kt_name: kt_name = "Unbekannter Kostenträger"
                            if not kt_adr: kt_adr = "Bitte Adresse im Akten-Reiter ITP nachtragen!"
                            t_iban = df_settings.iloc[0]["Traeger_IBAN"]
                            t_bic = df_settings.iloc[0]["Traeger_BIC"]
                            t_bank = df_settings.iloc[0]["Traeger_Bank"]
                            t_name = df_settings.iloc[0]["Traeger_Name"]
                            t_ort = df_settings.iloc[0]["Traeger_Standort"]
                            
                            pdf_rech = erstelle_rechnung_pdf(
                                r_klient, r_monat, str(r_jahr), summe_stunden, r_nummer, 
                                r_datum.strftime("%d.%m.%Y"), kt_name, kt_adr, aktueller_satz, 
                                t_iban, t_bic, t_bank, t_name, t_ort
                            )
                            
                            with open(pdf_rech, "rb") as f:
                                st.download_button("⬇️ Rechnung erfolgreich erstellt! Hier herunterladen", f, file_name=pdf_rech, type="primary")

        with tab_verw2:
            st.markdown("### 📦 Sammelrechnung (Nach Landkreis)")
            st.info("Generiert mit einem Klick die Rechnungen für ALLE Klient:innen eines ausgewählten Landkreises und verpackt sie bequem in eine einzige ZIP-Datei.")
            
            # Alle hinterlegten Landkreise aus der Datenbank sammeln
            if not df_kl.empty and "Landkreis" in df_kl.columns:
                alle_lks = sorted([str(x).strip() for x in df_kl["Landkreis"].unique() if str(x).strip() != ""])
            else:
                alle_lks = []
                
            if not alle_lks:
                st.warning("⚠️ Es wurden noch keine Landkreise bei den Klient:innen im Akten-Reiter (ITP) hinterlegt.")
            else:
                sel_lk = st.selectbox("Landkreis / Kostenträger auswählen:", alle_lks)
                
                c_sr1, c_sr2 = st.columns(2)
                sr_monat = c_sr1.selectbox("Für Monat", monate, index=datetime.now().month - 1 if datetime.now().month > 1 else 11, key="s_monat")
                sr_jahr = c_sr2.number_input("Jahr", 2024, 2030, datetime.now().year if datetime.now().month > 1 else datetime.now().year - 1, key="s_jahr")
                
                c_sr3, c_sr4 = st.columns(2)
                sr_datum = c_sr3.date_input("Rechnungsdatum", date.today(), key="s_datum")
                sr_nr_basis = c_sr4.text_input("Rechnungsnummer (Basis)", value=f"RE-{datetime.now().year}-{datetime.now().strftime('%m%d')}-", help="Das System hängt automatisch eine fortlaufende Nummer an das Ende an.")
                
                sr_satz = st.number_input("Einheitlicher Stundensatz für alle Rechnungen (EUR):", value=std_satz, step=1.0, key="s_satz")
                
                st.markdown("<br>", unsafe_allow_html=True)
                if st.button("🔄 Alle Rechnungen für diesen Landkreis generieren", type="primary", use_container_width=True):
                    
                    klienten_in_lk = df_kl[df_kl["Landkreis"] == sel_lk]["Name"].tolist()
                    sel_m_idx = monate.index(sr_monat) + 1
                    
                    def check_m(date_val):
                        try:
                            d = pd.to_datetime(date_val, dayfirst=True)
                            return d.month == sel_m_idx and d.year == sr_jahr
                        except: return False

                    pdfs_to_zip = []
                    fehlgeschlagen = []
                    
                    t_iban = df_settings.iloc[0]["Traeger_IBAN"]
                    t_bic = df_settings.iloc[0]["Traeger_BIC"]
                    t_bank = df_settings.iloc[0]["Traeger_Bank"]
                    t_name = df_settings.iloc[0]["Traeger_Name"]
                    t_ort = df_settings.iloc[0]["Traeger_Standort"]
                    
                    counter = 1
                    for k_name in klienten_in_lk:
                        # --- NEU: Zieht sich die Adresse dynamisch aus der Akte! ---
                        klient_row = df_kl[df_kl["Name"] == k_name].iloc[0]
                        kt_adr = str(klient_row.get("Landkreis_Adresse", "")).strip()
                        if not kt_adr: kt_adr = "Keine Adresse hinterlegt"
                        # -----------------------------------------------------------

                        # --- KUGELSICHERE FILTERUNG ---
                        d_chk = pd.DataFrame()
                        if not df_doku.empty and "Klient" in df_doku.columns:
                            c_doku = df_doku[df_doku["Klient"] == k_name].copy()
                            if not c_doku.empty and "Datum" in c_doku.columns:
                                c_exp = c_doku[c_doku["Datum"].apply(check_m)].copy()
                                if not c_exp.empty and "Leistungsart" in c_exp.columns:
                                    chk_arten = ["Fachleistung (Einzel)", "Fachleistung (Gruppe)", "Ersetzende Leistung (Einzel)", "Ersetzende Leistung (Gruppe)"]
                                    d_chk = c_exp[c_exp["Leistungsart"].isin(chk_arten)].copy()
                        
                        f_sigs = False
                        if not d_chk.empty:
                            for _, r in d_chk.iterrows():
                                val = str(r.get("LB_Unterschrift")).strip().lower()
                                if val in ["", "nan", "none"]:
                                    f_sigs = True
                                    
                        s_min = pd.to_numeric(d_chk['Dauer_Minuten'], errors='coerce').fillna(0).sum() if not d_chk.empty else 0
                        s_std = round(s_min / 60.0, 2)
                        
                        if s_std > 0:
                            if f_sigs:
                                fehlgeschlagen.append(f"{k_name} (Unterschriften fehlen)")
                            else:
                                finale_nr = f"{sr_nr_basis}{str(counter).zfill(3)}"
                                p_file = erstelle_rechnung_pdf(
                                    k_name, sr_monat, str(sr_jahr), s_std, finale_nr, 
                                    sr_datum.strftime("%d.%m.%Y"), sel_lk, kt_adr, sr_satz, 
                                    t_iban, t_bic, t_bank, t_name, t_ort
                                )
                                pdfs_to_zip.append(p_file)
                                counter += 1
                                
                    if fehlgeschlagen:
                        st.error(f"⚠️ Für folgende Akten konnten keine Rechnungen erzeugt werden, da Leistungsquittungen noch nicht signiert sind: {', '.join(fehlgeschlagen)}")
                        
                    if pdfs_to_zip:
                        zip_buffer = io.BytesIO()
                        with zipfile.ZipFile(zip_buffer, "w") as zip_file:
                            for pdf in pdfs_to_zip:
                                zip_file.write(pdf, arcname=os.path.basename(pdf))
                        
                        st.success(f"✅ Erfolgreich {len(pdfs_to_zip)} Rechnungen generiert und verpackt!")
                        st.download_button(
                            label="📦 ZIP-Datei mit allen Rechnungen herunterladen",
                            data=zip_buffer.getvalue(),
                            file_name=f"Rechnungen_{sel_lk.replace(' ', '_')}_{sr_monat}_{sr_jahr}.zip",
                            mime="application/zip",
                            use_container_width=True
                        )
                    else:
                        st.warning("Es gab keine abrechenbaren (signierten) Leistungen für diesen Landkreis in diesem Monat.")

elif st.session_state.page == "System":
    st.title("⚙️ System-Einstellungen (White-Labeling)")
    st.write("In diesem Bereich kann die Software an den Käufer/Träger angepasst werden.")
    
    pin_sys = st.text_input("🔑 Leitungs-PIN / Master-PIN:", type="password", key="pin_sys_login")
    if check_ist_leitung(pin_sys):
        st.success("✅ Admin-Zugang gewährt.")
        
        tab_sys1, tab_sys2, tab_sys3 = st.tabs(["🏢 Träger & Logo (Branding)", "🏦 Abrechnungsdaten", "🔒 Lizenzierung"])
        
        with tab_sys1:
            st.subheader("Träger-Informationen")
            st.info("Dieser Name wird auf allen erstellten PDFs (wie Leistungsquittung, Protokollen) automatisch gedruckt.")
            t_name = st.text_input("Name des Trägers / Unternehmens", value=df_settings.iloc[0]["Traeger_Name"] if not df_settings.empty else "")
            t_standort = st.text_input("Hauptstandort (Optional)", value=df_settings.iloc[0]["Traeger_Standort"] if not df_settings.empty else "")
            
            st.write("---")
            st.subheader("Unternehmens-Logo für PDFs")
            st.write("Lade hier das Logo der Einrichtung hoch. Es wird oben rechts auf jedem Dokument platziert.")
            
            col_l1, col_l2 = st.columns([1, 2])
            with col_l1:
                if os.path.exists("custom_logo.png"):
                    st.image("custom_logo.png", width=150, caption="Aktuelles Kunden-Logo")
                elif os.path.exists("ednosoft_logo.png"):
                    st.image("ednosoft_logo.png", width=150, caption="Standard-Logo")
                else:
                    st.info("Aktuell ist kein Logo hinterlegt.")
                    
            with col_l2:
                up_logo = st.file_uploader("Neues Logo hochladen (PNG oder JPG empfohlen)", type=["png", "jpg", "jpeg"])
            
            if st.button("💾 Branding speichern", type="primary"):
                if up_logo:
                    with open("custom_logo.png", "wb") as f:
                        f.write(up_logo.getbuffer())
                
                df_settings.at[0, "Traeger_Name"] = t_name
                df_settings.at[0, "Traeger_Standort"] = t_standort
                speichere_daten(df_settings, "einstellungen")
                st.success("Gespeichert!")
                st.rerun()

        with tab_sys3:
            st.subheader("Software-Lizenz")
            aktuelle_lizenz = df_settings.iloc[0]["Lizenzschluessel"] if not df_settings.empty else ""
            
            status, exp_date = verify_license(aktuelle_lizenz)
            if status == "VALID":
                if exp_date == "UNLIMITED":
                    st.success(f"**Aktueller Status:** ✅ Aktiviert (Pilot-Lizenz)\n\nKey: `{aktuelle_lizenz}`")
                else:
                    tage_uebrig = (exp_date.date() - date.today()).days
                    datum_str = exp_date.strftime("%d.%m.%Y")
                    st.success(f"**Aktueller Status:** ✅ Aktiviert\n\n⏳ **Lizenz läuft noch {tage_uebrig} Tage** (bis {datum_str})\n\nKey: `{aktuelle_lizenz}`")
            
            elif status == "EXPIRED":
                datum_str = exp_date.strftime("%d.%m.%Y") if exp_date else "Unbekannt"
                st.error(f"**Aktueller Status:** ⏳ Abgelaufen seit dem {datum_str}!\n\nKey: `{aktuelle_lizenz}`")
            else:
                st.warning("**Aktueller Status:** ❌ Keine gültige Lizenz hinterlegt")
            
            st.write("---")
            st.write("Hier kann bei Ablauf oder Änderung ein neuer Lizenzschlüssel hinterlegt werden.")
            neue_lizenz = st.text_input("Neuen Lizenzschlüssel eingeben:")
            if st.button("🔑 Neue Lizenz aktivieren"):
                neu_status, neu_exp = verify_license(neue_lizenz)
                if neu_status == "VALID":
                    df_settings.at[0, "Lizenzschluessel"] = neue_lizenz.strip().upper()
                    speichere_daten(df_settings, "einstellungen")
                    st.success("Neue Lizenz erfolgreich aktiviert!")
                    st.rerun()
                else:
                    st.error("Der eingegebene Schlüssel ist ungültig oder abgelaufen.")
                    
        with tab_sys2:
            st.subheader("Bankdaten & Abrechnung")
            st.write("Diese Daten werden auf den PDF-Rechnungen an den Landkreis ausgewiesen.")
            
            b_iban = st.text_input("IBAN des Trägers", value=df_settings.iloc[0]["Traeger_IBAN"])
            b_bic = st.text_input("BIC", value=df_settings.iloc[0]["Traeger_BIC"])
            b_bank = st.text_input("Name der Bank", value=df_settings.iloc[0]["Traeger_Bank"])
            
            st.write("---")
            st.write("**Empfänger (Kostenträger)**")
            k_name = st.text_input("Name des Landkreises / Kostenträgers", value=df_settings.iloc[0]["Standard_Landkreis"])
            k_adr = st.text_area("Anschrift des Kostenträgers", value=df_settings.iloc[0]["Landkreis_Adresse"])
            
            st.write("---")
            st.write("**Konditionen**")
            s_satz = st.text_input("Standard-Stundensatz in EUR (z.B. 65.50)", value=df_settings.iloc[0]["Standard_Stundensatz"])
            
            if st.button("💾 Abrechnungsdaten speichern", type="primary"):
                df_settings.at[0, "Traeger_IBAN"] = b_iban
                df_settings.at[0, "Traeger_BIC"] = b_bic
                df_settings.at[0, "Traeger_Bank"] = b_bank
                df_settings.at[0, "Standard_Landkreis"] = k_name
                df_settings.at[0, "Landkreis_Adresse"] = k_adr
                df_settings.at[0, "Standard_Stundensatz"] = s_satz
                speichere_daten(df_settings, "einstellungen")
                st.success("Abrechnungsdaten gespeichert!")
                st.rerun()
            
    elif pin_sys:
        st.error("Falscher PIN oder keine Berechtigung.")

elif st.session_state.page == "Support":
    c_head_title, c_head_back = st.columns([8, 1])
    c_head_title.header("🛠️ Hilfe & Support")
    
    c_head_back.markdown("<div style='margin-top: 10px;'></div>", unsafe_allow_html=True)
    if c_head_back.button("⬅️ Zurück", use_container_width=True):
        st.session_state.page = "Startseite" 
        st.rerun()

    st.markdown("<br>", unsafe_allow_html=True)
    
    col_s1, col_space, col_s2 = st.columns([1.2, 0.1, 1.2])
    
    with col_s1:
        st.subheader("📞 Hilfe & Kontakt")
        
        with st.info(""):
            c_box_txt, c_box_logo = st.columns([2.5, 1])
            with c_box_txt:
                st.markdown("**Dein direkter Entwicklerkontakt:**")
                st.write("🧑‍💻 **Oliver Maruhn**")
                st.write("📞 0151 29727310")
                st.write("✉️ support@ednosoft.de")
            with c_box_logo:
                st.markdown("<div style='margin-top: 15px;'></div>", unsafe_allow_html=True)
                try:
                    st.image("image_2.png", use_container_width=True)
                except:
                    pass
        
        st.markdown("<div style='margin-bottom: 15px;'></div>", unsafe_allow_html=True)
        
        with st.expander("📚 Häufige Fragen (FAQ)", expanded=True):
            st.markdown("""
            **1. Wie bearbeite oder lösche ich einen Eintrag?**
            Klicke im Doku-Verlauf neben dem entsprechenden Eintrag auf das Stift-Symbol (Bearbeiten) oder das Mülleimer-Symbol (Löschen).
            
            **2. Wie funktioniert der Live-Chat?**
            Du kannst dem Assistenten rechts einfach Fragen zur Software stellen. Er hilft dir sofort weiter.
            
            **3. Wo finde ich die PDFs für das Amt?**
            In der Akte unter dem Tab "Dokumentation & FLS" gibt es ganz unten den Bereich "Abrechnung & Export" sowie "Doku-Archivierung".
            """)
            
        with st.expander("📜 Open Source Lizenzen (Rechtliche Hinweise)", expanded=False):
                st.markdown("""
                **EdNoSoft** ist eine geschlossene, kommerzielle Fachsoftware (Proprietär), die auf Basis diverser hervorragender Open-Source-Bibliotheken entwickelt wurde. Wir danken der weltweiten Entwickler-Community.
                
                **Verwendete Hauptkomponenten & Lizenzen:**
                * **Python** (Python Software Foundation License)
                * **Streamlit** (Apache License 2.0)
                * **Pandas & NumPy** (BSD 3-Clause License)
                * **pypdf** (BSD 3-Clause License) - *PDF Parsing Engine*
                * **Pillow** (HPND License)
                * **FPDF** (LGPL - Dynamically linked via pip)
                * **streamlit-drawable-canvas** (MIT License)
                
                *Alle Rechte an der Geschäftslogik, dem spezifischen EdNoSoft-Quellcode, dem UI-Design und der Datenbankarchitektur liegen bei Oliver Maruhn.*
                """)    
            
        with st.expander("🚀 Letzte Updates & Neue Funktionen", expanded=False):
            st.markdown("""
            **Die wichtigsten Neuerungen auf einen Blick:**
            
            * 🟢 **Live-Sync (Echtzeit-Updates):** Das Übergabebuch und der Doku-Verlauf in der Akte aktualisieren sich jetzt vollautomatisch!
            * ✨ **Neuer Premium-Look (Layout):** Die Software erstrahlt in einem komplett neuen, modernen Design!
            * 🎯 **Intelligente ITP-Zielliste:** Du kannst jetzt im ITP-Tab für jeden Klienten eine eigene Zielliste anlegen.
            * ⚠️ **To-Do-Schalter für Unterschriften:** Im Doku-Verlauf gibt es einen Kippschalter für fehlende Unterschriften.
            * 🔒 **Lizenzierung:** Die App wird nun von einem intelligenten Lizenzschlüssel-System geschützt.
            * ⚙️ **White-Labeling:** Kunden können in den System-Einstellungen jetzt ihr eigenes Logo und ihren Trägernamen für die PDFs hinterlegen.
            """)
            
    with col_s2:
        st.subheader("💬 Live Support Chat")
        st.write("Schreibe mir hier direkt eine Nachricht. Ich bekomme sie in Echtzeit auf mein Handy und antworte dir sofort!")
        
        chat_url = "https://tawk.to/chat/69a617a7b0555e1c3f0baf15/1jiocopsu"
        
        popup_html = f"""
        <script>
        function openChat() {{
            window.open('{chat_url}', 'SupportChat', 'width=400,height=650,resizable=yes,scrollbars=yes,status=yes');
        }}
        </script>
        <div style="text-align: center; margin-top: 30px;">
            <button onclick="openChat()" style="background-color: #004e92; color: white; border: none; padding: 15px 30px; border-radius: 8px; font-size: 16px; font-weight: bold; cursor: pointer; box-shadow: 0 4px 6px rgba(0,0,0,0.2); transition: 0.3s;">
                💬 Live-Chat jetzt starten
            </button>
        </div>
        """
        
        components.html(popup_html, height=150)