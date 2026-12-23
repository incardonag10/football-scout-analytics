"""Ligas y copas sudamericanas desde el servicio público de ESPN.

No es un servicio documentado para terceros: puede cambiar sin aviso. Por eso todo lo que
depende de su formato está en este archivo.
"""
import json
from collections import Counter, defaultdict
from datetime import date

from .config import CONTADORES, ESPN, PUESTO_ESPN

# Los identificadores de cada fuente se superponen: los de ESPN se corren.
DESPLAZAMIENTO = 1_000_000_000
MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()
# Nombre en ESPN -> columna. Solo valen si el partido trae detalle.
DETALLE = {"totalShots": "tiros", "shotsOnTarget": "tirosAlArco", "foulsCommitted": "faltas",
           "foulsSuffered": "faltasRecibidas", "saves": "atajadas"}


def url_partidos(liga, anio):
    return f"{ESPN}/site/v2/sports/soccer/{liga}/scoreboard?dates={anio}&limit=1000"


def url_partido(liga, id_partido):
    return f"{ESPN}/site/v2/sports/soccer/{liga}/summary?event={id_partido}"


def url_equipos(liga):
    return f"{ESPN}/site/v2/sports/soccer/{liga}/teams"


def url_plantel(liga, equipo):
    return f"{ESPN}/site/v2/sports/soccer/{liga}/teams/{equipo}/roster"


def leer_partidos(texto):
    """Partidos terminados, con lo necesario para guardarlos."""
    partidos = []
    for e in json.loads(texto)["events"]:
        lados = {c["homeAway"]: c for c in e["competitions"][0]["competitors"]}
        if e["status"]["type"]["completed"] and all(c.get("score", "").isdigit() for c in lados.values()):
            partidos.append({
                "id": DESPLAZAMIENTO + int(e["id"]), "fecha": e["date"][:10],
                **{f"{k}{campo}": valor for lado, k in (("home", "local"), ("away", "visitante"))
                   for campo, valor in (("Id", DESPLAZAMIENTO + int(lados[lado]["team"]["id"])),
                                        ("Nombre", lados[lado]["team"]["displayName"]),
                                        ("Goles", int(lados[lado]["score"])))}})
    return partidos


def periodo(fechas):
    """'ene–dic 2026' o 'jul 2025–may 2026'."""
    (a1, m1), (a2, m2) = ((int(f[:4]), int(f[5:7])) for f in (min(fechas), max(fechas)))
    return f"{MESES[m1 - 1]}{'' if a1 == a2 else f' {a1}'}–{MESES[m2 - 1]} {a2}"


def extraer(datos, partido):
    """Una fila por jugador que participó, o [] si el partido no trae formación o eventos completos."""
    lados = {partido["localId"]: (partido["visitanteId"], partido["localGoles"]),
             partido["visitanteId"]: (partido["localId"], partido["visitanteGoles"])}
    jugadores, tramo = {}, {}
    for equipo in datos.get("rosters", []):
        id_equipo = DESPLAZAMIENTO + int(equipo["team"]["id"])
        for j in equipo.get("roster", []):
            quien = j.get("athlete", {}).get("id")
            if quien and id_equipo in lados and (j.get("starter") or j.get("subbedIn")):
                jugadores[quien] = {"equipo": id_equipo, "nombre": j["athlete"]["displayName"], "titular": bool(j.get("starter")),
                                    "puesto": PUESTO_ESPN.get(j.get("position", {}).get("abbreviation")),
                                    "stats": {s["name"]: int(float(s.get("value") or 0)) for s in j.get("stats", [])}}
                if j.get("starter"):
                    tramo[quien] = [0, 90]
    if len(tramo) != 22:
        return []

    cuenta, goles, reemplazado = defaultdict(Counter), [], {}
    for e in sorted(datos.get("keyEvents", []), key=lambda e: e.get("clock", {}).get("value") or 0):
        if e.get("shootout"):
            continue
        minuto = min(90, round((e.get("clock", {}).get("value") or 0) / 60))
        tipo = e["type"]["text"]
        nombres = [a.get("athlete", {}).get("id") for a in e.get("participants", [])] + [None, None]
        if tipo == "Substitution":
            entra, sale = nombres[:2]
            if entra in jugadores:
                tramo[entra] = [minuto, 90]
                reemplazado[entra] = sale
            if sale in tramo:
                tramo[sale][1] = min(minuto, tramo[sale][1])
        elif tipo == "Yellow Card":
            cuenta[nombres[0]]["amarillas"] += 1
        elif tipo == "Red Card":
            cuenta[nombres[0]]["rojas"] += 1
            if nombres[0] in tramo:
                tramo[nombres[0]][1] = min(minuto, tramo[nombres[0]][1])
        elif e.get("scoringPlay") and e.get("team"):
            goles.append((minuto, DESPLAZAMIENTO + int(e["team"]["id"])))
            if "Own" not in tipo:
                penal = "Penalty" in tipo
                cuenta[nombres[0]]["goles"] += 1
                cuenta[nombres[0]]["penales"] += penal
                cuenta[None if penal else nombres[1]]["asistencias"] += 1

    # Si faltan goles o cambios, los minutos y los goles en contra saldrían mal: se descarta.
    convertidos = Counter(equipo for _, equipo in goles)
    if any(convertidos[equipo] != marcados for equipo, (_, marcados) in lados.items()) \
            or any(q not in tramo for q in jugadores):
        return []

    con_stats = any(j["stats"] for j in jugadores.values())
    con_detalle = sum(j["stats"].get("totalShots", 0) for j in jugadores.values()) > 0
    filas = []
    for quien, j in jugadores.items():
        entro, salio = tramo[quien]
        c, minutos = cuenta[quien], max(1, salio - entro)
        rival = lados[j["equipo"]][0]
        recibidos = sum(entro < m <= salio or m == entro == 0 for m, equipo in goles if equipo == rival)
        puesto = j["puesto"]
        if not puesto and reemplazado.get(quien) in jugadores:
            puesto = _puesto_heredado(quien, jugadores, reemplazado)
        fila = dict.fromkeys((*CONTADORES, "xg"))
        fila.update(
            idJugador=DESPLAZAMIENTO + int(quien), idEquipo=j["equipo"], nombre=j["nombre"],
            nombreCompleto=j["nombre"], nacionalidad=None, puesto=puesto or "mediocentro", titular=int(j["titular"]),
            minutosJugados=minutos, minutosDetalle=minutos if con_detalle else 0,
            goles=c["goles"], golesSinPenal=c["goles"] - c["penales"],
            asistencias=j["stats"].get("goalAssists", 0) if con_stats else c["asistencias"],
            amarillas=c["amarillas"], rojas=c["rojas"], golesRecibidos=recibidos,
            vallasInvictas=int(recibidos == 0 and minutos >= 60))
        if con_detalle:
            fila.update({columna: j["stats"].get(nombre, 0) for nombre, columna in DETALLE.items()})
            fila["tiros"] = max(0, fila["tiros"] - c["penales"])
            fila["tirosAlArco"] = max(0, fila["tirosAlArco"] - c["penales"])
        filas.append(fila)
    return filas


def _puesto_heredado(quien, jugadores, reemplazado):
    """El suplente ocupa el lugar de quien salió, que a su vez pudo haber entrado por otro."""
    for _ in range(5):
        quien = reemplazado.get(quien)
        if quien not in jugadores:
            return None
        if jugadores[quien]["puesto"]:
            return jugadores[quien]["puesto"]
    return None


def leer_equipos(texto):
    return [t["team"]["id"] for t in json.loads(texto)["sports"][0]["leagues"][0]["teams"]]


def leer_plantel(texto):
    """Nacimiento, altura y nacionalidad de cada jugador del plantel."""
    perfiles = []
    for a in json.loads(texto).get("athletes", []):
        altura = float(a.get("height") or 0) * 0.0254
        perfiles.append((a.get("citizenship"), (a.get("dateOfBirth") or "")[:10] or None,
                         round(altura, 2) if 1.5 <= altura <= 2.2 else None, DESPLAZAMIENTO + int(a["id"])))
    return perfiles


def anios(hoy=None):
    """El año en curso y el anterior, por si el nuevo recién empieza."""
    anio = (hoy or date.today()).year
    return anio, anio - 1
