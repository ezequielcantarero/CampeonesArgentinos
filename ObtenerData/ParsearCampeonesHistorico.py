import requests
import re
import json
import sys
from bs4 import BeautifulSoup

# Forzar UTF-8 en stdout (necesario en Windows)
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

URL = "https://www.rsssf.org/tablesa/argchamp.html"

PREFIJOS_A_QUITAR = [
    r"^Club Atlético\s+",
    r"^Club Atletico\s+",
    r"^Asociación Atlética\s+",
    r"^Asociacion Atletica\s+",
    r"^Club\s+",
]

def normalizar_nombre(team: str) -> str:
    """Normaliza el nombre del equipo quitando prefijos formales."""
    if not team:
        return team
    team = team.strip()
    for prefijo in PREFIJOS_A_QUITAR:
        team = re.sub(prefijo, "", team, flags=re.IGNORECASE).strip()
    # Capitalizar correctamente si está en mayúsculas
    if team.isupper():
        team = team.title()
    return team


def limpiar_nombre(nombre: str) -> str:
    """Limpia caracteres extraños producto del encoding latin-1 → utf-8."""
    reemplazos = {
        "\x92": "'",   # comilla curva
        "\x93": '"',
        "\x94": '"',
        "\xe9": "é",
        "\xf3": "ó",
        "\xfa": "ú",
        "\xe1": "á",
        "\xed": "í",
        "\xf1": "ñ",
        "\xfc": "ü",
        "\xc9": "É",
        "\xd3": "Ó",
        "\xda": "Ú",
        "\xc1": "Á",
        "\xcd": "Í",
        "\xd1": "Ñ",
    }
    for viejo, nuevo in reemplazos.items():
        nombre = nombre.replace(viejo, nuevo)
    return nombre.strip()


def parsear_pagina(html: str) -> list[dict]:
    """
    Parsea el HTML de argchamp.html y extrae todos los registros de la
    tabla de campeones (amateur y profesional).

    Cada fila tiene el formato:
        Season  Body  Tournament  Champion  Second place  [notas opcionales]

    Retorna una lista de dicts con claves:
        temporada, cuerpo, torneo, campeon, subcampeon, notas
    """
    soup = BeautifulSoup(html, "html.parser")
    pre_tags = soup.find_all("pre")
    texto_completo = "\n".join(pre.get_text() for pre in pre_tags)

    # ---------------------------------------------------------------------------
    # El texto dentro de <pre> tiene bloques con este aspecto (separados por \n):
    #
    #   1891  Championship  Saint Andrew's Athletic Club  Caledonians Football Club
    #   ...
    #   1931  Liga  Campeonato  Club Atlético Boca Juniors  Club Atlético San Lorenzo...
    #
    # Pero hay filas de notas (texto libre) intercaladas.
    # Usamos una estrategia: cada línea que COMIENZA con un año (4 dígitos, o
    # rango tipo "1985/86", "1991/92") seguido de contenido relevante.
    # ---------------------------------------------------------------------------

    resultados = []

    lines = texto_completo.split("\n")

    # Patrón para detectar líneas de datos:
    # - Año o rango de años al inicio  (ej: 1931, 1985/86, 1991/92, 2012/13)
    patron_anio = re.compile(
        r"^(\d{4}(?:/\d{2,4})?)"   # grupo 1: temporada
        r"\s+"
        r"(.+)$"                    # grupo 2: resto de la línea
    )

    # Palabras clave que indican que la línea es una nota (no datos)
    NOTAS_KEYWORDS = [
        "The professional", "The governing", "Apertura and Clausura",
        "Campeonato Metropolitano and", "As Talleres", "Later, champions",
        "Despite not being",  "Boca Juniors and Independiente",
        "Since ", "Furthermore,", "Number of", "Alumni (former",
        "The Championship Cup",
    ]

    def es_nota(linea: str) -> bool:
        for kw in NOTAS_KEYWORDS:
            if kw in linea:
                return True
        return False

    i = 0
    while i < len(lines):
        linea = lines[i].strip()
        m = patron_anio.match(linea)
        if m and not es_nota(linea):
            temporada = m.group(1)
            resto = m.group(2).strip()

            # El resto tiene la forma:
            #   [Cuerpo]  Torneo  Campeón  Subcampeón  [Notas]
            #
            # Los cuerpos posibles son: Liga, Asociación, Amateurs, Federación
            # (no siempre presentes)
            # Los torneos son: Campeonato, Championship, Campeonato Nacional,
            #   Campeonato Metropolitano, Copa de Honor, Copa de Oro,
            #   Torneo Apertura, Torneo Clausura, Torneo Inicial, Torneo Final,
            #   Campeonato Estímulo, etc.

            # Separamos los campos por 2+ espacios
            partes = re.split(r"\s{2,}", resto)
            partes = [limpiar_nombre(p) for p in partes if p.strip()]

            # Descartamos si tenemos menos de 3 partes útiles
            if len(partes) < 3:
                i += 1
                continue

            # Detectar si el primer token es un "cuerpo" (Liga, Asociación, etc.)
            CUERPOS = {"Liga", "Asociación", "Asociacion", "Amateurs", "Federación", "Federacion"}
            TORNEOS = {
                "Campeonato", "Championship", "Campeonato Nacional",
                "Campeonato Metropolitano", "Copa de Honor", "Copa de Oro",
                "Torneo Apertura", "Torneo Clausura", "Torneo Inicial",
                "Torneo Final", "Campeonato Estímulo", "Campeonato Estimulo",
                "Toneo Final", "Liga", "Anual LPF",
            }

            cuerpo = ""
            torneo = ""
            campeon = ""
            subcampeon = ""
            notas_extra = ""

            idx = 0
            # ¿El primer campo es un cuerpo?
            if partes[idx] in CUERPOS:
                cuerpo = partes[idx]
                idx += 1

            # El siguiente campo debería ser el torneo
            if idx < len(partes):
                torneo = partes[idx]
                idx += 1

            # Campeón
            if idx < len(partes):
                campeon = normalizar_nombre(partes[idx])
                idx += 1

            # Subcampeón
            if idx < len(partes):
                subcampeon = normalizar_nombre(partes[idx])
                idx += 1

            # El resto son notas
            if idx < len(partes):
                notas_extra = " ".join(partes[idx:])

            # Recopilar notas de líneas siguientes (que no empiezan con año)
            notas_lineas = []
            j = i + 1
            while j < len(lines):
                siguiente = lines[j].strip()
                if patron_anio.match(siguiente) or siguiente == "":
                    break
                if not es_nota(siguiente) and patron_anio.match(siguiente):
                    break
                notas_lineas.append(limpiar_nombre(siguiente))
                j += 1

            nota_completa = " ".join(filter(None, [notas_extra] + notas_lineas)).strip()

            # Saltar si el campeón está vacío o es basura
            if not campeon or len(campeon) < 2:
                i += 1
                continue

            resultados.append({
                "temporada": temporada,
                "cuerpo": cuerpo,
                "torneo": torneo,
                "campeon": campeon,
                "subcampeon": subcampeon,
                "notas": nota_completa,
            })

        i += 1

    return resultados


# ── Main ────────────────────────────────────────────────────────────────────────

print("⬇  Descargando https://www.rsssf.org/tablesa/argchamp.html …")
resp = requests.get(URL, timeout=15)
resp.encoding = "latin-1"

if resp.status_code != 200:
    print(f"❌ Error HTTP {resp.status_code}")
    sys.exit(1)

registros = parsear_pagina(resp.text)

# Separar en amateur y profesional (profesional: desde 1931, liga profesional)
# El sitio separa claramente las dos secciones en el texto pre.
# Usamos como heurística: temporadas >= 1931 con cuerpo "Liga" o sin cuerpo
# pero con torneo "Campeonato" van a profesional.  Para simplificar,
# guardamos todo junto y marcamos la era.

OUTPUT_PATH = r"c:\Users\ezequ\OneDrive\Escritorio\Campeones Argentinos\CampeonesArgentinos\ObtenerData\campeones_historico.json"

datos = {
    "fuente": URL,
    "total_registros": len(registros),
    "registros": registros,
}

with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
    json.dump(datos, f, ensure_ascii=False, indent=2)

print(f"\n✅ Guardado en: {OUTPUT_PATH}")
print(f"   Total de registros: {len(registros)}\n")

# Vista previa
print(f"{'Temporada':<12} {'Torneo':<28} {'Campeón':<35} {'Subcampeón'}")
print("-" * 110)
for r in registros:
    cuerpo_torneo = f"{r['cuerpo']+' ' if r['cuerpo'] else ''}{r['torneo']}"
    print(f"{r['temporada']:<12} {cuerpo_torneo:<28} {r['campeon']:<35} {r['subcampeon']}")
