import requests
import re
import sys
from bs4 import BeautifulSoup

# Forzar UTF-8 en stdout (necesario en Windows)
sys.stdout.reconfigure(encoding='utf-8', errors='replace')


# --- Configuración ---
YEARS = list(range(1931, 2024))

def build_url(year):
    """
    El sitio RSSSF usa el año en formato de 2 dígitos.
    Excepción: años 00-30 deben ser interpretados como 2000-2030.
    Para años 1900, el sitio usa 00-99 como sufijo, así que:
    - 1931 → arg31.html
    - 2000 → arg00.html
    """
    suffix = str(year)[-2:]
    return f"https://www.rsssf.org/tablesa/arg{suffix}.html"

# Prefijos a eliminar para normalizar nombres de equipos
PREFIJOS_A_QUITAR = [
    r"^Club Atlético\s+",
    r"^Club Atletico\s+",
    r"^Asociación Atlética\s+",
    r"^Asociacion Atletica\s+",
    r"^Club\s+",
]

def normalizar_nombre(team):
    """Normaliza el nombre del equipo quitando prefijos formales."""
    for prefijo in PREFIJOS_A_QUITAR:
        team = re.sub(prefijo, "", team, flags=re.IGNORECASE).strip()
    # Capitalizar correctamente si está en mayúsculas
    if team.isupper():
        team = team.title()
    return team

def extraer_de_linea_tabla(linea):
    """
    Extrae el nombre del equipo de una línea de tabla como:
    ' 1.Independiente   26  14  9  3  53: 25  37'
    ' 1. Boca Juniors   34  22  6  6  85  49  50 Champion'
    """
    # Quitar el '1.' del inicio
    sin_prefijo = re.sub(r"^\s*1\.\s*", "", linea).strip()
    
    # El nombre termina cuando aparecen 2+ espacios seguidos de números o paréntesis
    match = re.match(r"^([A-Za-záéíóúÁÉÍÓÚüÜñÑ'\s\.\-]+?)(?:\s{2,}|\s+\d|\s+\()", sin_prefijo)
    if match:
        return match.group(1).strip()
    
    # Fallback: tomar hasta el primer dígito
    match2 = re.match(r"^([^\d(]+)", sin_prefijo)
    if match2:
        return match2.group(1).strip()
    
    return None

def es_falso_positivo(team):
    """Detecta nombres que claramente NO son equipos de fútbol."""
    palabras_basura = [
        "copa", "goal average", "honor", "campeonato", "round",
        "table", "tablas", "llave", "semifinal", "final", "grupo"
    ]
    lower = team.lower()
    for palabra in palabras_basura:
        if palabra in lower:
            return True
    # Si empieza con número (ej "1er clasificado"), falso positivo
    if re.match(r"^\d", team):
        return True
    return False

def get_champion(year):
    url = build_url(year)
    try:
        response = requests.get(url, timeout=10)
        # RSSSF usa latin-1 (ISO-8859-1)
        response.encoding = "latin-1"

        if response.status_code != 200:
            return {"year": year, "champion": None, "url": url, "nota": "404"}

        soup = BeautifulSoup(response.text, "html.parser")
        pre_tags = soup.find_all("pre")
        full_text = "\n".join(pre.get_text() for pre in pre_tags)
        lines = full_text.split("\n")

        # --- ESTRATEGIA 1: Línea de tabla que empieza con "1." ---
        for line in lines:
            stripped = line.strip()
            if re.match(r"^1\.\s*[A-Za-záéíóúÁÉÍÓÚüÜñÑ]", stripped):
                team = extraer_de_linea_tabla(stripped)
                if team and len(team) > 2 and not es_falso_positivo(team):
                    return {"year": year, "champion": normalizar_nombre(team), "url": url, "nota": "tabla"}

        # --- ESTRATEGIA 2: "Champion: Nombre del equipo" ---
        for line in lines:
            match = re.search(r"[Cc]hampion[s]?\s*[:\-]\s*([A-Za-záéíóúÁÉÍÓÚüÜñÑ'\s\.\-]+)", line)
            if match:
                team = match.group(1).strip()
                # Limpiar texto extra al final
                team = re.split(r"\s{3,}|\.$|\s+\(", team)[0].strip()
                if len(team) > 2 and not es_falso_positivo(team):
                    return {"year": year, "champion": normalizar_nombre(team), "url": url, "nota": "champion-tag"}

        # --- ESTRATEGIA 3: "X is the champion" en texto libre ---
        match = re.search(
            r"([A-Za-záéíóúÁÉÍÓÚüÜñÑ'\s\.\-]{4,40})\s+(?:is|are)\s+the\s+champion",
            full_text, re.IGNORECASE
        )
        if match:
            team = match.group(1).strip().split("\n")[-1].strip()
            if len(team) > 2 and not es_falso_positivo(team):
                return {"year": year, "champion": normalizar_nombre(team), "url": url, "nota": "texto-libre"}

    except requests.exceptions.RequestException as e:
        return {"year": year, "champion": f"Error: {e}", "url": url, "nota": "error"}

    return {"year": year, "champion": None, "url": url, "nota": "no-encontrado"}


# --- Main ---
resultados = []

print(f"{'Año':<6} {'Campeón':<40} {'Método'}")
print("-" * 65)

for year in YEARS:
    resultado = get_champion(year)
    resultados.append(resultado)
    campeon = resultado["champion"] or "---"
    nota = resultado.get("nota", "")
    print(f"{resultado['year']:<6} {campeon:<40} [{nota}]")

# --- Resumen ---
encontrados = [r for r in resultados if r["champion"]]
sin_datos = [r for r in resultados if not r["champion"]]

print(f"\n✅ Encontrados: {len(encontrados)}/{len(YEARS)}")
if sin_datos:
    print(f"❌ Sin datos ({len(sin_datos)} años):")
    for r in sin_datos:
        print(f"   {r['year']} → {r['url']}")