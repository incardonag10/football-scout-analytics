"""Qué datos se cargan y con qué criterios se evalúan."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_BASE = Path(os.environ.get("SCOUT_BASE", RAIZ / "datos" / "scout.db"))
STATSBOMB = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
TRANSFERMARKT = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/players.csv.gz"
ESPN = "https://site.api.espn.com/apis"
DIAS_ENTRE_ACTUALIZACIONES = 7

# Torneos de ESPN. Se usa sola la temporada más nueva con suficientes partidos.
# Para sumar otro alcanza con una línea: "alias" son las formas de nombrarlo al buscar.
LIGAS = {
    "arg.1": dict(id=1, nombre="Liga Profesional", pais="Argentina", ambito="argentina", alias="liga profesional"),
    "arg.2": dict(id=2, nombre="Primera Nacional", pais="Argentina", ambito="argentina2", segunda=True,
                  alias="primera nacional|nacional b|b nacional"),
    "bol.1": dict(id=3, nombre="Liga boliviana", pais="Bolivia", ambito="bolivia", alias=""),
    "bra.1": dict(id=4, nombre="Brasileirão", pais="Brasil", ambito="brasil", alias="brasileirao|serie a"),
    "bra.2": dict(id=5, nombre="Brasileirão Serie B", pais="Brasil", ambito="brasil2", segunda=True,
                  alias="brasileirao (?:serie )?b|serie b"),
    "chi.1": dict(id=6, nombre="Primera de Chile", pais="Chile", ambito="chile", alias=""),
    "col.1": dict(id=7, nombre="Liga colombiana", pais="Colombia", ambito="colombia", alias="liga betplay"),
    "ecu.1": dict(id=8, nombre="LigaPro de Ecuador", pais="Ecuador", ambito="ecuador", alias="liga ?pro"),
    "par.1": dict(id=9, nombre="Primera de Paraguay", pais="Paraguay", ambito="paraguay", alias=""),
    "per.1": dict(id=10, nombre="Liga 1 de Perú", pais="Perú", ambito="peru", alias="liga 1"),
    "ven.1": dict(id=11, nombre="Primera de Venezuela", pais="Venezuela", ambito="venezuela", alias="liga futve"),
    "conmebol.libertadores": dict(id=12, nombre="Libertadores", pais=None, ambito="libertadores", minimo=80,
                                  alias="(?:copa )?libertadores"),
    "conmebol.sudamericana": dict(id=13, nombre="Sudamericana", pais=None, ambito="sudamericana", minimo=80,
                                  alias="(?:copa|la) sudamericana"),
}
PARTIDOS_MINIMOS_TEMPORADA = 100

# (idCompeticion, idTemporada) de StatsBomb, con estadísticas completas.
COMPETICIONES = {
    (223, 282): dict(nombre="Copa América", pais=None, temporada="2024", ambito="selecciones"),
}

# Cada jugador se compara con los de su puesto dentro de su ámbito.
AMBITOS = {d["ambito"]: d["nombre"] + (f" ({d['pais']})" if d["ambito"] in ("argentina", "argentina2", "brasil") else "")
           for d in LIGAS.values()} | {"selecciones": "Copa América 2024"}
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

PUESTO_ESPN = {"G": "arquero"}
PUESTO_ESPN.update(dict.fromkeys(("CD", "CD-L", "CD-R", "SW"), "central"))
PUESTO_ESPN.update(dict.fromkeys(("LB", "RB", "LWB", "RWB"), "lateral"))
PUESTO_ESPN.update(dict.fromkeys(("DM", "DM-L", "DM-R", "CM", "CM-L", "CM-R"), "mediocentro"))
PUESTO_ESPN.update(dict.fromkeys(("AM",), "enganche"))
PUESTO_ESPN.update(dict.fromkeys(("LM", "RM", "AM-L", "AM-R", "LF", "RF"), "extremo"))
PUESTO_ESPN.update(dict.fromkeys(("F", "CF", "CF-L", "CF-R", "ST"), "delantero"))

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
    "tirosAlArco", "faltas", "minutosDetalle",
)

# Se miden solo en los partidos con detalle: se dividen por los minutos de esos partidos.
CON_DETALLE = {"tiros", "tirosAlArco", "faltas", "faltasRecibidas", "atajadas"}

# clave: (nombre visible, numerador, denominador o None si es cada 90', más es mejor)
METRICAS = {
    "goles": ("Goles sin penales", "golesSinPenal", None, True),
    "participacion": ("Goles y asistencias", "aportes", None, True),
    "xg": ("Peligro de sus tiros (xG)", "xg", None, True),
    "tiros": ("Tiros", "tiros", None, True),
    "tirosAlArco": ("Tiros al arco", "tirosAlArco", None, True),
    "punteria": ("Puntería (tiros que van al arco)", "tirosAlArco", "tiros", True),
    "conversion": ("Conversión (goles por tiro)", "golesSinPenal", "tiros", True),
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
    "duelos": ("Duelos ganados", "duelosGanados", "duelosDisputados", True),
    "aereos": ("Efectividad en duelos aéreos", "aereosGanados", "aereosDisputados", True),
    "volumenAereo": ("Duelos aéreos ganados", "aereosGanados", None, True),
    "despejes": ("Despejes", "despejes", None, True),
    "bloqueos": ("Bloqueos", "bloqueos", None, True),
    "presiones": ("Presiones", "presiones", None, True),
    "perdidas": ("Pelotas perdidas", "perdidas", None, False),
    "atajadas": ("Remates atajados", "atajadas", "remates", True),
    "golesRecibidos": ("Goles en contra con él en cancha", "golesRecibidos", None, False),
    "vallas": ("Vallas invictas", "vallasInvictas", "partidos", True),
    "salidas": ("Salidas del arco", "salidas", None, True),
    "faltas": ("Faltas cometidas", "faltas", None, False),
    "tarjetas": ("Tarjetas", "tarjetas", None, False),
    "continuidad": ("Minutos jugados de su equipo", "minutos", "minutosEquipo", True),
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

# Con lo que mide ESPN en las ligas. Para defensores y mediocampistas es orientativo.
PESOS_BASICOS = {
    "arquero": dict(golesRecibidos=3, atajadas=3, vallas=2, continuidad=1.5),
    "central": dict(golesRecibidos=3, continuidad=2, faltas=1, tarjetas=1, participacion=0.75),
    "lateral": dict(golesRecibidos=2, asistencias=2, continuidad=2, faltasRecibidas=0.75, faltas=0.5,
                    tarjetas=0.5, goles=0.5),
    "mediocentro": dict(participacion=2, asistencias=1, continuidad=2, golesRecibidos=1, faltasRecibidas=1,
                        tiros=0.75, tarjetas=0.5),
    "enganche": dict(asistencias=3, goles=2, tiros=1, faltasRecibidas=1, continuidad=1),
    "extremo": dict(goles=2.5, asistencias=2.5, tirosAlArco=1, faltasRecibidas=1, continuidad=1),
    "delantero": dict(goles=4, tirosAlArco=1.5, asistencias=1, continuidad=1),
}
PESOS = {a: PESOS_COMPLETOS if a == "selecciones" else PESOS_BASICOS for a in AMBITOS}
