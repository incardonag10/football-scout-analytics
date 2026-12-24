"""Convierte los eventos de un partido de StatsBomb en estadísticas por jugador."""
from collections import defaultdict
from math import hypot

from .config import CONTADORES, PUESTO_POR_ID

NO_MEDIDOS = ("vallasInvictas", "amarillas", "rojas")

DEFINICION_POR_PENALES = 5
# Reloj (en minutos) en que empieza y termina cada período, sin descuento.
PERIODOS = {1: (0, 45), 2: (45, 90), 3: (90, 105), 4: (105, 120)}
ATAJADAS = {"Shot Saved", "Shot Saved Off Target", "Shot Saved to Post", "Shot Saved Off T",
            "Penalty Saved", "Penalty Saved to Post"}
GOLES_RECIBIDOS = {"Goal Conceded", "Penalty Conceded"}
SALIDAS = {"Punch", "Collected", "Smother", "Keeper Sweeper"}
CORTES_BUENOS = {"Won", "Success", "Success In Play", "Success Out"}


def _progresa(desde, hasta):
    """Acerca la pelota al arco rival al menos 10 yardas y un 25 % de la distancia."""
    antes = hypot(120 - desde[0], 40 - desde[1])
    ahora = hypot(120 - hasta[0], 40 - hasta[1])
    return antes - ahora >= 10 and ahora <= antes * 0.75


def _en_area(lugar):
    return lugar[0] >= 102 and 18 <= lugar[1] <= 62


def _reloj(texto):
    minutos, segundos = texto.split(":")[-2:]
    return int(minutos) + float(segundos) / 60


def _minutos(tramo, ultimo_periodo):
    """Minutos reglamentarios de un tramo; el descuento no suma."""
    p_desde = tramo["from_period"] or 1
    p_hasta = tramo["to_period"] or ultimo_periodo
    desde = _reloj(tramo["from"])
    hasta = _reloj(tramo["to"]) if tramo["to"] else PERIODOS[ultimo_periodo][1]
    total = 0
    for periodo, (inicio, fin) in PERIODOS.items():
        if p_desde <= periodo <= min(p_hasta, ultimo_periodo):
            a = max(inicio, desde) if periodo == p_desde else inicio
            b = min(fin, hasta) if periodo == p_hasta else fin
            total += max(0, b - a)
    return total


def leer_partido(p):
    return {"id": p["match_id"], "fecha": p["match_date"],
            "localId": p["home_team"]["home_team_id"], "localNombre": p["home_team"]["home_team_name"],
            "localGoles": p["home_score"], "visitanteId": p["away_team"]["away_team_id"],
            "visitanteNombre": p["away_team"]["away_team_name"], "visitanteGoles": p["away_score"]}


def extraer(eventos, alineaciones):
    """Una fila por jugador que participó del partido."""
    eventos = [e for e in eventos if e["period"] != DEFINICION_POR_PENALES]
    ultimo_periodo = max((e["period"] for e in eventos), default=2)
    cuenta = defaultdict(lambda: defaultdict(float))
    for e in eventos:
        if "player" in e:
            _contar(e, cuenta[e["player"]["id"]])

    filas = []
    for equipo in alineaciones:
        for j in equipo["lineup"]:
            por_puesto = defaultdict(float)
            for tramo in j["positions"]:
                puesto = PUESTO_POR_ID.get(tramo["position_id"])
                if puesto:
                    por_puesto[puesto] += _minutos(tramo, ultimo_periodo)
            if not por_puesto:
                continue
            c = cuenta[j["player_id"]]
            puesto = max(por_puesto, key=por_puesto.get)
            fila = {
                "idJugador": j["player_id"],
                "idEquipo": equipo["team_id"],
                "nombre": j.get("player_nickname") or j["player_name"],
                "nombreCompleto": j["player_name"],
                "nacionalidad": (j.get("country") or {}).get("name"),
                "puesto": puesto,
                "minutosJugados": max(1, min(PERIODOS[ultimo_periodo][1],
                                             round(sum(por_puesto.values())))),
                "titular": int(any(t.get("start_reason") == "Starting XI" for t in j["positions"])),
                "xg": round(c["xg"], 4),
                **{k: None if k in NO_MEDIDOS else int(c[k]) for k in CONTADORES},
            }
            fila["minutosDetalle"] = fila["minutosJugados"]
            if puesto != "arquero":
                fila["golesRecibidos"] = None
            filas.append(fila)
    return filas


def _contar(e, c):
    tipo = e["type"]["name"]
    lugar = e.get("location")
    detalle = e.get(tipo.lower().replace(" ", "_").replace("*", ""), {})
    resultado = detalle.get("outcome", {}).get("name")

    # StatsBomb marca el duelo aéreo ganado dentro de la acción con la que se ganó.
    if any(isinstance(v, dict) and v.get("aerial_won") for v in e.values()):
        _duelo(c, "aereos", True)
    if tipo == "Ball Receipt*":
        c["recepcionesArea"] += resultado is None and _en_area(lugar)
    elif tipo == "Pass":
        c["pasesIntentados"] += 1
        c["centros"] += bool(detalle.get("cross"))
        c["asistencias"] += bool(detalle.get("goal_assist"))
        c["pasesClave"] += bool(detalle.get("shot_assist") or detalle.get("goal_assist"))
        pie = detalle.get("body_part", {}).get("name")
        c["pasesDerecha"] += pie == "Right Foot"
        c["pasesIzquierda"] += pie == "Left Foot"
        if resultado is None:
            c["pasesCompletados"] += 1
            c["pasesProgresivos"] += _progresa(lugar, detalle["end_location"])
    elif tipo == "Carry":
        c["conduccionesProgresivas"] += _progresa(lugar, detalle["end_location"])
    elif tipo == "Shot":
        gol = resultado == "Goal"
        c["goles"] += gol
        if detalle["type"]["name"] != "Penalty":
            c["golesSinPenal"] += gol
            c["tiros"] += 1
            c["tirosAlArco"] += resultado in ("Goal", "Saved", "Saved to Post")
            c["xg"] += detalle.get("statsbomb_xg") or 0
    elif tipo == "Dribble":
        _duelo(c, "regates", resultado == "Complete")
    elif tipo == "Duel":
        clase = detalle.get("type", {}).get("name")
        if clase == "Aerial Lost":
            _duelo(c, "aereos", False)
        elif clase == "Tackle":
            _duelo(c, "entradas", resultado in CORTES_BUENOS)
    elif tipo == "Ball Recovery":
        c["recuperaciones"] += not e.get("ball_recovery", {}).get("recovery_failure")
    elif tipo == "Interception":
        c["intercepciones"] += resultado in CORTES_BUENOS
    elif tipo == "Clearance":
        c["despejes"] += 1
    elif tipo == "Block":
        c["bloqueos"] += 1
    elif tipo == "Pressure":
        c["presiones"] += 1
    elif tipo in ("Dispossessed", "Miscontrol"):
        c["perdidas"] += 1
    elif tipo == "Foul Committed":
        c["faltas"] += 1
    elif tipo == "Foul Won":
        c["faltasRecibidas"] += 1
    elif tipo == "Goal Keeper":
        clase = e.get("goalkeeper", {}).get("type", {}).get("name")
        c["atajadas"] += clase in ATAJADAS
        c["golesRecibidos"] += clase in GOLES_RECIBIDOS
        c["salidas"] += clase in SALIDAS


def _duelo(c, clase, ganado):
    """Suma el duelo a su clase y al total de duelos."""
    disputados, ganados = {
        "aereos": ("aereosDisputados", "aereosGanados"),
        "entradas": ("entradas", "entradasGanadas"),
        "regates": ("regatesIntentados", "regatesCompletados"),
    }[clase]
    for d, g in ((disputados, ganados), ("duelosDisputados", "duelosGanados")):
        c[d] += 1
        c[g] += ganado
