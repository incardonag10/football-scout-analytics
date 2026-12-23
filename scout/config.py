"""Qué datos se cargan y con qué criterios se evalúan."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_BASE = Path(os.environ.get("SCOUT_BASE", RAIZ / "datos" / "scout.db"))
STATSBOMB = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
TRANSFERMARKT = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/players.csv.gz"
DIAS_ENTRE_ACTUALIZACIONES = 7

# (idCompeticion, idTemporada) de StatsBomb -> datos propios.
# Para sumar otra competición alcanza con agregar una línea.
COMPETICIONES = {
    (11, 27): dict(nombre="La Liga", pais="España", temporada="2015/16", ambito="ligas"),
    (2, 27): dict(nombre="Premier League", pais="Inglaterra", temporada="2015/16", ambito="ligas"),
    (12, 27): dict(nombre="Serie A", pais="Italia", temporada="2015/16", ambito="ligas"),
    (7, 27): dict(nombre="Ligue 1", pais="Francia", temporada="2015/16", ambito="ligas"),
    (43, 106): dict(nombre="Mundial", pais=None, temporada="2022", ambito="selecciones"),
    (55, 282): dict(nombre="Eurocopa", pais=None, temporada="2024", ambito="selecciones"),
    (223, 282): dict(nombre="Copa América", pais=None, temporada="2024", ambito="selecciones"),
}

AMBITOS = {
    "ligas": dict(nombre="Ligas 2015/16", minutos=900),
    "selecciones": dict(nombre="Selecciones 2022–24", minutos=270),
}

# Puesto según el id de posición de StatsBomb.
PUESTO_POR_ID = {1: "arquero"}
PUESTO_POR_ID.update(dict.fromkeys((3, 4, 5), "central"))
PUESTO_POR_ID.update(dict.fromkeys((2, 6, 7, 8), "lateral"))
PUESTO_POR_ID.update(dict.fromkeys((9, 10, 11, 13, 14, 15), "mediocentro"))
PUESTO_POR_ID.update(dict.fromkeys((18, 19, 20, 25), "enganche"))
PUESTO_POR_ID.update(dict.fromkeys((12, 16, 17, 21), "extremo"))
PUESTO_POR_ID.update(dict.fromkeys((22, 23, 24), "delantero"))

PUESTOS = {
    "arquero": "Arquero", "central": "Defensor central", "lateral": "Lateral",
    "mediocentro": "Mediocentro", "enganche": "Enganche", "extremo": "Extremo",
    "delantero": "Centrodelantero",
}

# Columnas que se cuentan en cada partido.
CONTADORES = (
    "goles", "golesSinPenal", "asistencias", "tiros", "pasesClave",
    "pasesIntentados", "pasesCompletados", "pasesProgresivos", "centros",
    "regatesIntentados", "regatesCompletados", "conduccionesProgresivas",
    "recepcionesArea", "recuperaciones", "intercepciones", "entradas",
    "entradasGanadas", "aereosDisputados", "aereosGanados",
    "duelosDisputados", "duelosGanados", "despejes", "bloqueos", "presiones",
    "perdidas", "faltasRecibidas", "atajadas", "golesRecibidos", "salidas",
    "pasesDerecha", "pasesIzquierda",
)

# clave: (nombre visible, numerador, denominador o None si es cada 90', más es mejor)
METRICAS = {
    "goles": ("Goles sin penales", "golesSinPenal", None, True),
    "xg": ("Peligro de sus tiros (xG)", "xg", None, True),
    "tiros": ("Tiros", "tiros", None, True),
    "recepcionesArea": ("Recepciones en el área", "recepcionesArea", None, True),
    "asistencias": ("Asistencias", "asistencias", None, True),
    "pasesClave": ("Pases clave", "pasesClave", None, True),
    "centros": ("Centros", "centros", None, True),
    "precisionPase": ("Precisión de pase", "pasesCompletados", "pasesIntentados", True),
    "volumenPase": ("Pases completados", "pasesCompletados", None, True),
    "pasesProgresivos": ("Pases progresivos", "pasesProgresivos", None, True),
    "conducciones": ("Conducciones progresivas", "conduccionesProgresivas", None, True),
    "regates": ("Regates completados", "regatesCompletados", None, True),
    "faltasRecibidas": ("Faltas recibidas", "faltasRecibidas", None, True),
    "recuperaciones": ("Recuperaciones", "recuperaciones", None, True),
    "intercepciones": ("Intercepciones", "intercepciones", None, True),
    "entradas": ("Entradas ganadas", "entradasGanadas", None, True),
    "duelos": ("Duelos ganados %", "duelosGanados", "duelosDisputados", True),
    "aereos": ("Duelos aéreos ganados %", "aereosGanados", "aereosDisputados", True),
    "volumenAereo": ("Duelos aéreos ganados", "aereosGanados", None, True),
    "despejes": ("Despejes", "despejes", None, True),
    "bloqueos": ("Bloqueos", "bloqueos", None, True),
    "presiones": ("Presiones", "presiones", None, True),
    "perdidas": ("Pelotas perdidas", "perdidas", None, False),
    "atajadas": ("Atajadas %", "atajadas", "remates", True),
    "golesRecibidos": ("Goles recibidos", "golesRecibidos", None, False),
    "salidas": ("Salidas del arco", "salidas", None, True),
}

# Qué importa en cada puesto cuando la búsqueda no pide nada puntual.
PESOS = {
    "arquero": dict(atajadas=4, golesRecibidos=2, salidas=1.5, precisionPase=1),
    "central": dict(aereos=2.5, duelos=2, intercepciones=2, recuperaciones=1.5, bloqueos=1,
                    despejes=1, precisionPase=1.5, pasesProgresivos=1.5),
    "lateral": dict(duelos=1.5, entradas=1.5, intercepciones=1.5, recuperaciones=1.5,
                    pasesProgresivos=1.5, conducciones=1.5, pasesClave=1.5, centros=1),
    "mediocentro": dict(recuperaciones=2, intercepciones=1.5, entradas=1, duelos=1,
                        precisionPase=1.5, pasesProgresivos=2.5, pasesClave=1.5, presiones=1,
                        perdidas=0.5),
    "enganche": dict(pasesClave=2.5, asistencias=1.5, xg=1.5, goles=1.5, pasesProgresivos=1.5,
                     conducciones=1.5, regates=1.5),
    "extremo": dict(regates=2, conducciones=1.5, pasesClave=2, asistencias=1.5, xg=2, goles=1.5,
                    recepcionesArea=1),
    "delantero": dict(goles=2.5, xg=3, recepcionesArea=1.5, tiros=1, asistencias=1, pasesClave=1,
                      volumenAereo=0.75, presiones=0.75),
}
