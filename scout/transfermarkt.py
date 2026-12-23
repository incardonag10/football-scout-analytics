"""Ligas sudamericanas y perfiles, desde el conjunto público de Transfermarkt.

La fuente trae formaciones y eventos (goles, asistencias, cambios y tarjetas). De ahí
salen los minutos y todo lo que pasó con cada jugador en cancha. No trae pases ni duelos.
"""
import csv
import gzip
import tempfile
from collections import Counter, defaultdict
from contextlib import contextmanager

from .config import CONTADORES, LIGAS, PARTIDOS_MINIMOS_TEMPORADA, PUESTO_TRANSFERMARKT, TRANSFERMARKT
from .paises import igual_pais
from .texto import clave

# Los identificadores de cada fuente se superponen: los de Transfermarkt se corren.
DESPLAZAMIENTO = 1_000_000_000
ARCHIVOS = ("games", "clubs", "players", "game_events", "game_lineups")
PIERNAS = {"left": "izquierda", "right": "derecha", "both": "ambas"}
MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def version(encabezados):
    """Identifica la publicación actual para no volver a bajar lo mismo."""
    partes = []
    for nombre in ARCHIVOS:
        e = encabezados(f"{TRANSFERMARKT}/{nombre}.csv.gz")
        partes.append(e.get("ETag") or e.get("Last-Modified") or "")
    return "|".join(partes)


@contextmanager
def _archivo(nombre, descargar_en):
    with tempfile.TemporaryFile() as f:
        descargar_en(f"{TRANSFERMARKT}/{nombre}.csv.gz", f)
        f.seek(0)
        with gzip.open(f, "rt", encoding="utf-8", newline="") as texto:
            yield csv.DictReader(texto)


def leer(descargar_en, avisar=lambda texto: None):
    """Baja los archivos y se queda con lo que corresponde a la última temporada de cada liga."""
    avisar("Leyendo partidos sudamericanos")
    with _archivo("games", descargar_en) as filas:
        partidos = ultimas_temporadas(filas)
    if not partidos:
        raise ValueError("Transfermarkt no trajo partidos de las ligas configuradas")
    with _archivo("clubs", descargar_en) as filas:
        clubes = {f["club_id"]: f["name"] for f in filas}
    avisar("Leyendo perfiles de jugadores")
    with _archivo("players", descargar_en) as filas:
        perfiles = [f for f in filas if f.get("date_of_birth")]
    eventos, formaciones = defaultdict(list), defaultdict(list)
    for nombre, destino in (("game_events", eventos), ("game_lineups", formaciones)):
        avisar("Leyendo goles y cambios" if destino is eventos else "Leyendo formaciones (lo más pesado)")
        with _archivo(nombre, descargar_en) as filas:
            for f in filas:
                if f["game_id"] in partidos:
                    destino[f["game_id"]].append(f)
    return partidos, clubes, perfiles, eventos, formaciones


def ultimas_temporadas(filas):
    """La temporada más nueva de cada liga que ya tenga suficientes partidos para comparar."""
    grupos = defaultdict(list)
    for f in filas:
        if f["competition_id"] in LIGAS and f["home_club_goals"] and f["away_club_goals"]:
            grupos[f["competition_id"], f["season"]].append(f)
    elegidas = {}
    for (liga, _), partidos in sorted(grupos.items(), key=lambda g: max(f["date"] for f in g[1])):
        if len(partidos) >= PARTIDOS_MINIMOS_TEMPORADA:
            elegidas[liga] = partidos
    return {f["game_id"]: f for partidos in elegidas.values() for f in partidos}


def periodo(fechas):
    """'ene–may 2026' o 'jul 2025–may 2026'."""
    (a1, m1), (a2, m2) = ((int(f[:4]), int(f[5:7])) for f in (min(fechas), max(fechas)))
    return f"{MESES[m1 - 1]}{'' if a1 == a2 else f' {a1}'}–{MESES[m2 - 1]} {a2}"


def extraer(partido, formacion, eventos, puesto_habitual):
    """Una fila por jugador que participó."""
    rivales = {partido["home_club_id"]: partido["away_club_id"],
               partido["away_club_id"]: partido["home_club_id"]}
    en_cancha, datos = {}, {}
    for f in formacion:
        if f["club_id"] in rivales:
            datos[f["player_id"]] = f
            if f["type"] == "starting_lineup":
                en_cancha[f["player_id"]] = [0, 90]
    cuenta = defaultdict(Counter)
    goles = []
    orden = {"Substitutions": 0, "Cards": 1, "Goals": 2}
    for e in sorted(eventos, key=lambda e: (int(e["minute"]), orden.get(e["type"], 3))):
        minuto, quien, detalle = int(e["minute"]), e["player_id"], e["description"].lower()
        if e["type"] == "Substitutions":
            if quien in en_cancha:
                en_cancha[quien][1] = min(minuto, en_cancha[quien][1])
            if e["player_in_id"] in datos:
                en_cancha[e["player_in_id"]] = [minuto, 90]
        elif e["type"] == "Cards":
            echado = "red card" in detalle or "second yellow" in detalle
            cuenta[quien]["rojas" if echado else "amarillas"] += 1
            if echado and quien in en_cancha:
                en_cancha[quien][1] = min(minuto, en_cancha[quien][1])
        elif e["type"] == "Goals" and e["club_id"] in rivales:
            goles.append((minuto, rivales[e["club_id"]]))
            if "own-goal" not in detalle:
                cuenta[quien]["goles"] += 1
                cuenta[quien]["golesSinPenal"] += "penalty" not in detalle
                cuenta[e["player_assist_id"]]["asistencias"] += 1

    filas = []
    for quien, (entro, salio) in en_cancha.items():
        f, c = datos[quien], cuenta[quien]
        puesto = PUESTO_TRANSFERMARKT.get(f["position"]) or puesto_habitual.get(quien)
        if not puesto:
            continue
        recibidos = sum(entro < m <= salio or m == entro == 0 for m, sufrio in goles if sufrio == f["club_id"])
        fila = dict.fromkeys((*CONTADORES, "xg"))
        fila.update({k: c[k] for k in ("goles", "golesSinPenal", "asistencias", "amarillas", "rojas")},
                    golesRecibidos=recibidos, vallasInvictas=int(recibidos == 0 and salio - entro >= 60),
                    idJugador=DESPLAZAMIENTO + int(quien), idEquipo=DESPLAZAMIENTO + int(f["club_id"]),
                    nombre=f["player_name"], puesto=puesto, minutosJugados=max(1, salio - entro))
        filas.append(fila)
    return filas


def guardar(con, partidos, clubes, perfiles, eventos, formaciones):
    """Reemplaza las ligas y los perfiles en una sola transacción."""
    por_id = {f["player_id"]: f for f in perfiles}
    habitual = {i: PUESTO_TRANSFERMARKT.get(f["sub_position"]) for i, f in por_id.items()}
    fechas = defaultdict(list)
    for p in partidos.values():
        fechas[p["competition_id"]].append(p["date"])
    columnas = ("idPartido", "idJugador", "idEquipo", "puesto", "minutosJugados", "xg", *CONTADORES)
    insertar = (f"insert into estadisticas_jugador_partido ({', '.join(columnas)}) "
                f"values ({', '.join(':' + c for c in columnas)})")
    cargados = 0
    with con:
        for tabla in ("estadisticas_jugador_partido", "partidos"):
            con.execute(f"delete from {tabla} where idPartido >= ?", (DESPLAZAMIENTO,))
        con.execute("delete from temporadas where idTemporada >= ?", (DESPLAZAMIENTO,))
        con.execute("delete from jugadores where idJugador >= ?", (DESPLAZAMIENTO,))
        for liga, dias in fechas.items():
            d = LIGAS[liga]
            id_liga = DESPLAZAMIENTO + d["id"]
            con.execute("insert or replace into competiciones values (?, ?, ?)", (id_liga, d["nombre"], d["pais"]))
            con.execute("insert into temporadas values (?, ?, ?, ?)", (id_liga, id_liga, periodo(dias), d["ambito"]))
        for id_partido, p in partidos.items():
            filas = extraer(p, formaciones[id_partido], eventos[id_partido], habitual)
            if not filas:
                continue
            for lado in ("home", "away"):
                club = p[f"{lado}_club_id"]
                con.execute("insert or replace into equipos values (?, ?, ?)",
                            (DESPLAZAMIENTO + int(club), clubes.get(club) or p[f"{lado}_club_name"],
                             LIGAS[p["competition_id"]]["pais"]))
            clave_partido = DESPLAZAMIENTO + int(id_partido)
            con.execute("insert into partidos values (?, ?, ?, ?, ?, ?, ?, ?)",
                        (clave_partido, DESPLAZAMIENTO + LIGAS[p["competition_id"]]["id"], p["date"],
                         DESPLAZAMIENTO + int(p["home_club_id"]), DESPLAZAMIENTO + int(p["away_club_id"]),
                         int(p["home_club_goals"]), int(p["away_club_goals"]), "transfermarkt"))
            for f in filas:
                con.execute("insert or ignore into jugadores (idJugador, nombre, nombreCompleto) values (?, ?, ?)",
                            (f["idJugador"], f["nombre"], f["nombre"]))
                con.execute(insertar, {**f, "idPartido": clave_partido})
            cargados += 1
        for (id_jugador,) in con.execute("select idJugador from jugadores where idJugador >= ?",
                                         (DESPLAZAMIENTO,)).fetchall():
            perfil = por_id.get(str(id_jugador - DESPLAZAMIENTO))
            if perfil:
                _guardar_perfil(con, id_jugador, perfil)
                con.execute("update jugadores set nombre = ?, nombreCompleto = ?, nacionalidad = ? where idJugador = ?",
                            (perfil["name"], perfil["name"], perfil["country_of_citizenship"], id_jugador))
        _cruzar(con, perfiles)
    return cargados


def _guardar_perfil(con, id_jugador, f):
    altura = float(f["height_in_cm"] or 0) / 100
    con.execute("""update jugadores set fechaNacimiento = ?, estatura = ?, piernaHabil = ?, valorMercado = ?,
                   finContrato = ?, idTransfermarkt = ? where idJugador = ?""",
                (f["date_of_birth"][:10], altura if 1.5 <= altura <= 2.2 else None, PIERNAS.get(f["foot"]),
                 int(float(f["market_value_in_eur"])) if f["market_value_in_eur"] else None,
                 f["contract_expiration_date"][:10] or None, int(f["player_id"]), id_jugador))


def _cruzar(con, perfiles):
    """Suma el perfil a los jugadores de StatsBomb.

    Las fuentes no comparten identificadores. Solo se acepta el cruce si nombre, nacionalidad,
    edad posible y puesto señalan a una única persona: mejor "sin dato" que un dato ajeno.
    """
    por_nombre = defaultdict(list)
    for f in perfiles:
        por_nombre[clave(f["name"]), igual_pais(f["country_of_citizenship"])].append(f)
    jugadores = con.execute(
        """select j.idJugador, j.nombre, j.nombreCompleto, j.nacionalidad, min(p.fecha) desde,
                  max(p.fecha) hasta, max(e.puesto = 'arquero') arquero
           from jugadores j join estadisticas_jugador_partido e using (idJugador)
           join partidos p using (idPartido) where j.idJugador < ? group by j.idJugador""",
        (DESPLAZAMIENTO,)).fetchall()
    propuestas = defaultdict(list)
    for j in jugadores:
        candidatos = {}
        for nombre in {clave(j["nombre"]), clave(j["nombreCompleto"])}:
            for f in por_nombre.get((nombre, igual_pais(j["nacionalidad"])), ()):
                nacio = int(f["date_of_birth"][:4])
                if int(j["hasta"][:4]) - 45 <= nacio <= int(j["desde"][:4]) - 15 \
                        and (f["position"] == "Goalkeeper") == bool(j["arquero"]):
                    candidatos[f["player_id"]] = f
        if len(candidatos) == 1:
            (id_tm, f), = candidatos.items()
            propuestas[id_tm].append((j["idJugador"], f))
    for p in propuestas.values():
        if len(p) == 1:
            _guardar_perfil(con, *p[0])
