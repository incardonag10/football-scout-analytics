"""Descarga incremental: solo baja partidos nuevos o corregidos en la fuente."""
import json
import shutil
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from http.client import HTTPException

from . import transfermarkt
from .base import guardar_ajuste, leer_ajuste
from .config import COMPETICIONES, CONTADORES, DIAS_ENTRE_ACTUALIZACIONES, STATSBOMB
from .statsbomb import extraer

COLUMNAS = ("idPartido", "idJugador", "idEquipo", "puesto", "minutosJugados", "xg", *CONTADORES)
# Cambiarla cuando cambie cómo se extraen los datos: obliga a recalcular los partidos ya cargados.
VERSION_EXTRACCION = "2"


def _pedir(url, leer, metodo="GET", intentos=4):
    """Abre la dirección y devuelve leer(respuesta), con reintentos si falla la red."""
    for intento in range(intentos):
        try:
            pedido = urllib.request.Request(url, headers={"User-Agent": "buscador-scouting"}, method=metodo)
            with urllib.request.urlopen(pedido, timeout=60) as r:
                return leer(r)
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise
            error = e
        except (OSError, HTTPException) as e:
            error = e
        if intento < intentos - 1:
            time.sleep(2 ** intento)
    raise OSError(f"No se pudo descargar {url}: {error}")


def descargar(url):
    return _pedir(url, lambda r: r.read())


def descargar_en(url, archivo):
    """Para archivos grandes: escribe a disco sin cargarlos en memoria."""
    def copiar(r):
        archivo.seek(0)
        archivo.truncate()
        shutil.copyfileobj(r, archivo, 1 << 20)
        if r.length:
            raise OSError("la descarga se cortó")
    _pedir(url, copiar)


def encabezados(url):
    return _pedir(url, lambda r: r.headers, "HEAD")


def _json(ruta):
    return json.loads(descargar(f"{STATSBOMB}/{ruta}"))


def _version(partido):
    return f"{VERSION_EXTRACCION}|{partido.get('last_updated')}"


def _bajar_partido(partido):
    clave = partido["match_id"]
    return extraer(_json(f"events/{clave}.json"), _json(f"lineups/{clave}.json"))


def _registrar_competicion(con, clave, datos):
    id_competicion, id_temporada_sb = clave
    con.execute("insert or replace into competiciones values (?, ?, ?)",
                (id_competicion, datos["nombre"], datos["pais"]))
    id_temporada = id_competicion * 1000 + id_temporada_sb
    con.execute("insert or replace into temporadas values (?, ?, ?, ?)",
                (id_temporada, id_competicion, datos["temporada"], datos["ambito"]))
    return id_temporada


def guardar_partido(con, id_temporada, partido, filas):
    """Reemplaza el partido completo en una sola transacción."""
    id_partido = partido["match_id"]
    with con:
        for lado in ("home", "away"):
            equipo = partido[f"{lado}_team"]
            con.execute("insert or ignore into equipos values (?, ?, ?)",
                        (equipo[f"{lado}_team_id"], equipo[f"{lado}_team_name"],
                         equipo["country"]["name"]))
        con.execute("delete from estadisticas_jugador_partido where idPartido = ?", (id_partido,))
        con.execute("delete from partidos where idPartido = ?", (id_partido,))
        con.execute("insert into partidos values (?, ?, ?, ?, ?, ?, ?, ?)",
                    (id_partido, id_temporada, partido["match_date"],
                     partido["home_team"]["home_team_id"], partido["away_team"]["away_team_id"],
                     partido["home_score"], partido["away_score"], _version(partido)))
        for f in filas:
            con.execute(
                """insert into jugadores (idJugador, nombre, nombreCompleto, nacionalidad)
                   values (:idJugador, :nombre, :nombreCompleto, :nacionalidad)
                   on conflict (idJugador) do update set nombre = excluded.nombre,
                     nombreCompleto = excluded.nombreCompleto, nacionalidad = excluded.nacionalidad""", f)
        con.executemany(
            f"insert into estadisticas_jugador_partido ({', '.join(COLUMNAS)}) "
            f"values ({', '.join(':' + c for c in COLUMNAS)})",
            [{**f, "idPartido": id_partido} for f in filas])


def actualizar(con, avisar=lambda texto, hechos, total: None, competiciones=COMPETICIONES, hilos=8):
    """Deja la base al día. Devuelve cuántos partidos cargó y qué falló."""
    cargados = {f["idPartido"]: f["version"] for f in con.execute("select idPartido, version from partidos")}
    pendientes, errores = [], []
    avisar("Buscando partidos nuevos", 0, 0)
    for clave, datos in competiciones.items():
        try:
            partidos = _json(f"matches/{clave[0]}/{clave[1]}.json")
        except (OSError, ValueError) as e:
            errores.append(f"{datos['nombre']}: {e}")
            continue
        with con:
            id_temporada = _registrar_competicion(con, clave, datos)
        pendientes += [(id_temporada, p) for p in partidos
                       if p.get("match_status") == "available"
                       and cargados.get(p["match_id"]) != _version(p)]

    nuevos = 0
    with ThreadPoolExecutor(hilos) as grupo:
        tareas = {grupo.submit(_bajar_partido, p): (t, p) for t, p in pendientes}
        for i, tarea in enumerate(as_completed(tareas), 1):
            id_temporada, partido = tareas.pop(tarea)
            try:
                guardar_partido(con, id_temporada, partido, tarea.result())
                nuevos += 1
            except (OSError, ValueError, KeyError) as e:
                errores.append(f"Partido {partido['match_id']}: {e!r}")
            avisar("Cargando Copa América", i, len(pendientes))

    try:
        publicada = f"{VERSION_EXTRACCION}|{transfermarkt.version(encabezados)}"
        if publicada != leer_ajuste(con, "transfermarkt") or nuevos:
            datos = transfermarkt.leer(descargar_en, lambda texto: avisar(texto, 0, 0))
            avisar("Guardando ligas sudamericanas", 0, 0)
            nuevos += transfermarkt.guardar(con, *datos)
            with con:
                guardar_ajuste(con, "transfermarkt", publicada)
    except (OSError, EOFError, ValueError, KeyError) as e:
        errores.append(f"Ligas sudamericanas: {e!r}")

    # Si algo falló no se marca como al día: se reintenta en el próximo arranque.
    if not errores:
        with con:
            guardar_ajuste(con, "actualizado", datetime.now(timezone.utc).isoformat())
    return {"partidos": nuevos, "errores": errores}


def esta_vencida(con):
    fecha = leer_ajuste(con, "actualizado")
    return fecha is None or datetime.now(timezone.utc) - datetime.fromisoformat(fecha) \
        > timedelta(days=DIAS_ENTRE_ACTUALIZACIONES)
