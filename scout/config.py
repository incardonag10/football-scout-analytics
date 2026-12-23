"""Qué datos se cargan y con qué criterios se evalúan."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_BASE = Path(os.environ.get("SCOUT_BASE", RAIZ / "datos" / "scout.db"))
STATSBOMB = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
TRANSFERMARKT = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data"
DIAS_ENTRE_ACTUALIZACIONES = 7

# Ligas de Transfermarkt. Se usa sola la temporada más nueva con suficientes partidos.
# Para sumar otra alcanza con agregar una línea y su ámbito.
LIGAS = {
    "ARG1": dict(id=1, nombre="Liga Profesional", pais="Argentina", ambito="argentina"),
    "BRA1": dict(id=2, nombre="Brasileirão", pais="Brasil", ambito="brasil"),
    "COL1": dict(id=3, nombre="Liga colombiana", pais="Colombia", ambito="colombia"),
}
PARTIDOS_MINIMOS_TEMPORADA = 100

# (idCompeticion, idTemporada) de StatsBomb, con estadísticas completas.
COMPETICIONES = {
    (223, 282): dict(nombre="Copa América", pais=None, temporada="2024", ambito="selecciones"),
}

# Cada jugador se compara con los de su puesto dentro de su ámbito.
AMBITOS = {"argentina": "Liga Profesional (Argentina)", "brasil": "Brasileirão (Brasil)",
           "colombia": "Liga colombiana", "selecciones": "Copa América 2024"}
# Para ser evaluado hay que jugar esta parte de los minutos posibles, y nunca menos de tres partidos.
PARTE_MINIMA = 0.3
MINUTOS_MINIMOS = 270

# Puesto según el id de posición de StatsBomb.
PUESTO_POR_ID = {1: "arquero"}
PUESTO_POR_ID.update(dict.fromkeys((3, 4, 5), "central"))
PUESTO_POR_ID.update(dict.fromkeys((2, 6, 7, 8), "lateral"))
PUESTO_POR_ID.update(dict.fromkeys((9, 10, 11, 13, 14, 15), "mediocentro"))
PUESTO_POR_ID.update(dict.fromkeys((18, 19, 20, 25), "enganche"))
PUESTO_POR_ID.update(dict.fromkeys((12, 16, 17, 21), "extremo"))
PUESTO_POR_ID.update(dict.fromkeys((22, 23, 24), "delantero"))

PUESTO_TRANSFERMARKT = {
    "Goalkeeper": "arquero", "Centre-Back": "central", "Left-Back": "lateral", "Right-Back": "lateral",
    "Defensive Midfield": "mediocentro", "Central Midfield": "mediocentro",
    "Attacking Midfield": "enganche", "Second Striker": "enganche",
    "Left Winger": "extremo", "Right Winger": "extremo", "Left Midfield": "extremo",
    "Right Midfield": "extremo", "Centre-Forward": "delantero",
}

PUESTOS = {
    "arquero": "Arquero", "central": "Defensor central", "lateral": "Lateral",
    "mediocentro": "Mediocentro", "enganche": "Enganche", "extremo": "Extremo",
    "delantero": "Centrodelantero",
}

# Columnas que se cuentan en cada partido. Quedan vacías si la fuente no las mide.
CONTADORES = (
    "goles", "golesSinPenal", "asistencias", "tiros", "pasesClave",
    "pasesIntentados", "pasesCompletados", "pasesProgresivos", "centros",
    "regatesIntentados", "regatesCompletados", "conduccionesProgresivas",
    "recepcionesArea", "recuperaciones", "intercepciones", "entradas",
    "entradasGanadas", "aereosDisputados", "aereosGanados",
    "duelosDisputados", "duelosGanados", "despejes", "bloqueos", "presiones",
    "perdidas", "faltasRecibidas", "atajadas", "golesRecibidos", "salidas",
    "pasesDerecha", "pasesIzquierda", "vallasInvictas", "amarillas", "rojas",
)

# clave: (nombre visible, numerador, denominador o None si es cada 90', más es mejor)
METRICAS = {
    "goles": ("Goles sin penales", "golesSinPenal", None, True),
    "participacion": ("Goles y asistencias", "aportes", None, True),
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
    "golesRecibidos": ("Goles en contra con él en cancha", "golesRecibidos", None, False),
    "vallas": ("Vallas invictas %", "vallasInvictas", "partidos", True),
    "salidas": ("Salidas del arco", "salidas", None, True),
    "tarjetas": ("Tarjetas", "tarjetas", None, False),
    "continuidad": ("Minutos jugados de su equipo %", "minutos", "minutosEquipo", True),
    "valor": ("Valor de mercado", "valorMercado", None, True),
}

# Qué importa en cada puesto cuando la búsqueda no pide nada puntual.
# Con estadísticas completas (StatsBomb):
PESOS_COMPLETOS = {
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

# Con goles, asistencias, minutos y tarjetas (Transfermarkt). El valor de mercado suple en parte
# lo que la fuente no mide: resume la opinión de mucha gente, no un rendimiento.
PESOS_BASICOS = {
    "arquero": dict(golesRecibidos=3, vallas=1.5, continuidad=2, valor=2.5),
    "central": dict(golesRecibidos=2.5, continuidad=2, valor=2.5, participacion=0.5, tarjetas=1),
    "lateral": dict(golesRecibidos=1.5, asistencias=2, goles=0.5, continuidad=2, valor=2.5, tarjetas=0.75),
    "mediocentro": dict(golesRecibidos=1, participacion=2, continuidad=2, valor=3, tarjetas=0.75),
    "enganche": dict(asistencias=3, goles=2, continuidad=1, valor=3),
    "extremo": dict(goles=2.5, asistencias=2.5, continuidad=1, valor=2.5),
    "delantero": dict(goles=4, asistencias=1, continuidad=1, valor=2.5),
}
PESOS = {a: PESOS_COMPLETOS if a == "selecciones" else PESOS_BASICOS for a in AMBITOS}
