"""Base SQLite. Respeta los nombres de tablas y columnas de la carpeta sql/."""
import sqlite3
from pathlib import Path

from .config import CONTADORES, RUTA_BASE

# Subirla cuando cambien las tablas: la base se rehace, porque todo se puede volver a descargar.
VERSION_ESQUEMA = 2

ESQUEMA = f"""
create table if not exists equipos (
    idEquipo integer primary key,
    nombre text not null
);
create table if not exists jugadores (
    idJugador integer primary key,
    nombre text not null,
    nombreCompleto text not null,
    nacionalidad text,
    nacimientoFuente text,
    estaturaFuente real,
    fechaNacimiento text,
    estatura real,
    piernaHabil text,
    valorMercado integer,
    finContrato text,
    idTransfermarkt integer
);
create table if not exists competiciones (
    idCompeticion integer primary key,
    nombre text not null,
    pais text
);
create table if not exists temporadas (
    idTemporada integer primary key,
    idCompeticion integer not null references competiciones(idCompeticion),
    temporada text not null,
    ambito text not null,
    unique (idCompeticion, temporada)
);
create table if not exists partidos (
    idPartido integer primary key,
    idTemporada integer not null references temporadas(idTemporada),
    fecha text not null,
    idEquipoLocal integer not null references equipos(idEquipo),
    idEquipoVisitante integer not null references equipos(idEquipo),
    golesLocal integer,
    golesVisitante integer,
    version text not null,
    conEstadisticas integer not null
);
create table if not exists estadisticas_jugador_partido (
    idPartido integer not null references partidos(idPartido),
    idJugador integer not null references jugadores(idJugador),
    idEquipo integer not null references equipos(idEquipo),
    puesto text not null,
    titular integer not null,
    minutosJugados integer not null check (minutosJugados > 0),
    xg real,
    {", ".join(c + " integer" for c in CONTADORES)},
    check (pasesIntentados >= pasesCompletados),
    check (duelosDisputados >= duelosGanados),
    primary key (idPartido, idJugador)
);
create index if not exists estadisticas_por_jugador on estadisticas_jugador_partido (idJugador);
create table if not exists ajustes (clave text primary key, valor text not null);
"""


def abrir(ruta=RUTA_BASE):
    if str(ruta) != ":memory:":
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta, timeout=30)
    con.row_factory = sqlite3.Row
    if con.execute("pragma user_version").fetchone()[0] != VERSION_ESQUEMA:
        for (tabla,) in con.execute("select name from sqlite_master where type = 'table'").fetchall():
            con.execute(f"drop table {tabla}")
        con.execute(f"pragma user_version = {VERSION_ESQUEMA}")
    con.executescript(ESQUEMA)
    return con


def leer_ajuste(con, clave):
    fila = con.execute("select valor from ajustes where clave = ?", (clave,)).fetchone()
    return fila["valor"] if fila else None


def guardar_ajuste(con, clave, valor):
    con.execute("insert or replace into ajustes values (?, ?)", (clave, valor))
