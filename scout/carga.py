"""Descarga incremental: solo baja partidos nuevos o corregidos en la fuente."""
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPException

from . import espn, statsbomb, transfermarkt
from .base import guardar_ajuste, leer_ajuste
from .config import (COMPETICIONES, CONTADORES, DIAS_ENTRE_ACTUALIZACIONES, LIGAS,
                     PARTIDOS_MINIMOS_TEMPORADA, STATSBOMB, TRANSFERMARKT)

COLUMNAS = ("idPartido", "idJugador", "idEquipo", "puesto", "titular", "minutosJugados", "xg", *CONTADORES)
# Cambiarla cuando cambie cómo se extraen los datos: obliga a recalcular los partidos ya cargados.
VERSION_EXTRACCION = "3"
# ESPN a veces completa una formación días después: durante este plazo se vuelve a intentar.
DIAS_DE_ESPERA = 14
FALLAS = (OSError, ValueError, KeyError, TypeError, IndexError)


def descargar(url, intentos=4):
    for intento in range(intentos):
        try:
            pedido = urllib.request.Request(url, headers={"User-Agent": "buscador-scouting"})
            with urllib.request.urlopen(pedido, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise
            error = e
        except (OSError, HTTPException) as e:
            error = e
        if intento < intentos - 1:
            time.sleep(2 ** intento)
    raise OSError(f"No se pudo descargar {url}: {error}")


def _guardar_partido(con, id_temporada, p, filas):
    """Reemplaza el partido completo en una sola transacción. Sin filas queda anotado, sin estadísticas."""
    with con:
        for lado in ("local", "visitante"):
            con.execute("insert or replace into equipos values (?, ?)", (p[f"{lado}Id"], p[f"{lado}Nombre"]))
        con.execute("delete from estadisticas_jugador_partido where idPartido = ?", (p["id"],))
        con.execute("insert or replace into partidos values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (p["id"], id_temporada, p["fecha"], p["localId"], p["visitanteId"], p["localGoles"],
                     p["visitanteGoles"], p["version"], int(bool(filas))))
        for f in filas:
            con.execute(
                """insert into jugadores (idJugador, nombre, nombreCompleto, nacionalidad)
                   values (:idJugador, :nombre, :nombreCompleto, :nacionalidad)
                   on conflict (idJugador) do update set nombre = excluded.nombre,
                     nombreCompleto = excluded.nombreCompleto,
                     nacionalidad = coalesce(excluded.nacionalidad, nacionalidad)""", f)
        con.executemany(
            f"insert into estadisticas_jugador_partido ({', '.join(COLUMNAS)}) "
            f"values ({', '.join(':' + c for c in COLUMNAS)})", [{**f, "idPartido": p["id"]} for f in filas])


def _temporada(con, id_temporada, datos, temporada, partidos):
    """Registra la temporada y quita los partidos que ya no le corresponden."""
    with con:
        con.execute("insert or replace into competiciones values (?, ?, ?)",
                    (id_temporada, datos["nombre"], datos["pais"]))
        con.execute("insert or replace into temporadas values (?, ?, ?, ?)",
                    (id_temporada, id_temporada, temporada, datos["ambito"]))
        vigentes = {p["id"] for p in partidos}
        for (viejo,) in con.execute("select idPartido from partidos where idTemporada = ?", (id_temporada,)).fetchall():
            if viejo not in vigentes:
                con.execute("delete from estadisticas_jugador_partido where idPartido = ?", (viejo,))
                con.execute("delete from partidos where idPartido = ?", (viejo,))


def _listar_liga(con, liga, datos):
    for anio in espn.anios():
        partidos = espn.leer_partidos(descargar(espn.url_partidos(liga, anio)))
        if len(partidos) >= datos.get("minimo", PARTIDOS_MINIMOS_TEMPORADA):
            break
    if not partidos:
        raise ValueError("no hay partidos terminados")
    for p in partidos:
        p["version"] = f"{VERSION_EXTRACCION}|{p['localGoles']}-{p['visitanteGoles']}"
    id_temporada = espn.DESPLAZAMIENTO + datos["id"]
    _temporada(con, id_temporada, datos, espn.periodo([p["fecha"] for p in partidos]), partidos)
    return [(id_temporada, p, lambda p=p: espn.extraer(
        json.loads(descargar(espn.url_partido(liga, p["id"] - espn.DESPLAZAMIENTO))), p)) for p in partidos]


def _listar_statsbomb(con, clave, datos):
    crudos = json.loads(descargar(f"{STATSBOMB}/matches/{clave[0]}/{clave[1]}.json"))
    partidos = [statsbomb.leer_partido(p) | {"version": f"{VERSION_EXTRACCION}|{p.get('last_updated')}"}
                for p in crudos if p.get("match_status") == "available"]
    id_temporada = clave[0] * 1000 + clave[1]
    _temporada(con, id_temporada, datos, datos["temporada"], partidos)
    return [(id_temporada, p, lambda p=p: statsbomb.extraer(
        json.loads(descargar(f"{STATSBOMB}/events/{p['id']}.json")),
        json.loads(descargar(f"{STATSBOMB}/lineups/{p['id']}.json")))) for p in partidos]


def _esta_al_dia(guardado, partido):
    if not guardado or guardado["version"] != partido["version"]:
        return False
    reciente = date.fromisoformat(partido["fecha"]) >= date.today() - timedelta(days=DIAS_DE_ESPERA)
    return bool(guardado["conEstadisticas"]) or not reciente


def actualizar(con, avisar=lambda texto, hechos, total: None, ligas=LIGAS, competiciones=COMPETICIONES, hilos=8):
    """Deja la base al día. Devuelve cuántos partidos cargó y qué falló."""
    guardados = {f["idPartido"]: f for f in con.execute("select idPartido, version, conEstadisticas from partidos")}
    pendientes, errores = [], []
    avisar("Buscando partidos nuevos", 0, 0)
    fuentes = [(_listar_liga, k, d) for k, d in ligas.items()] + \
              [(_listar_statsbomb, k, d) for k, d in competiciones.items()]
    for listar, clave, datos in fuentes:
        try:
            pendientes += [t for t in listar(con, clave, datos) if not _esta_al_dia(guardados.get(t[1]["id"]), t[1])]
        except FALLAS as e:
            errores.append(f"{datos['nombre']}: {e!r}")

    nuevos = 0
    with ThreadPoolExecutor(hilos) as grupo:
        tareas = {grupo.submit(bajar): (t, p) for t, p, bajar in pendientes}
        for i, tarea in enumerate(as_completed(tareas), 1):
            id_temporada, partido = tareas.pop(tarea)
            try:
                filas = tarea.result()
                _guardar_partido(con, id_temporada, partido, filas)
                nuevos += bool(filas)
            except FALLAS as e:
                errores.append(f"Partido {partido['id']}: {e!r}")
            avisar("Cargando partidos", i, len(pendientes))

        if nuevos or leer_ajuste(con, "perfiles") != VERSION_EXTRACCION:
            fallas = _perfiles(con, ligas, grupo, avisar)
            errores += fallas
            if not fallas:
                with con:
                    guardar_ajuste(con, "perfiles", VERSION_EXTRACCION)

    # Si algo falló no se marca como al día: se reintenta en el próximo arranque.
    if not errores:
        with con:
            guardar_ajuste(con, "actualizado", datetime.now(timezone.utc).isoformat())
    return {"partidos": nuevos, "errores": errores}


def _perfiles(con, ligas, grupo, avisar):
    errores = []

    def plantel(par):
        return espn.leer_plantel(descargar(espn.url_plantel(*par)))

    for i, (liga, datos) in enumerate(ligas.items(), 1):
        avisar("Leyendo planteles", i, len(ligas))
        try:
            equipos = [(liga, e) for e in espn.leer_equipos(descargar(espn.url_equipos(liga)))]
            with con:
                for perfiles in grupo.map(plantel, equipos):
                    con.executemany("""update jugadores set nacionalidad = coalesce(?, nacionalidad),
                                       nacimientoFuente = coalesce(?, nacimientoFuente),
                                       estaturaFuente = coalesce(?, estaturaFuente) where idJugador = ?""", perfiles)
        except FALLAS as e:
            errores.append(f"Planteles de {datos['nombre']}: {e!r}")
    avisar("Sumando pierna, valor y contrato", 0, 0)
    try:
        transfermarkt.cruzar(con, transfermarkt.leer(descargar(TRANSFERMARKT)))
    except (*FALLAS, EOFError) as e:
        errores.append(f"Perfiles de Transfermarkt: {e!r}")
    return errores


def esta_vencida(con):
    fecha = leer_ajuste(con, "actualizado")
    return fecha is None or datetime.now(timezone.utc) - datetime.fromisoformat(fecha) \
        > timedelta(days=DIAS_ENTRE_ACTUALIZACIONES)
