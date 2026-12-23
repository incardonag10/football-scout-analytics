"""Página web local y actualización automática en segundo plano."""
import json
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from math import isfinite
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import buscador
from .base import abrir, leer_ajuste
from .carga import actualizar, esta_vencida
from .config import AMBITOS, METRICAS, PUESTOS, RUTA_BASE
from .puntajes import Indice

WEB = Path(__file__).parent / "web"
ARCHIVOS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
            "/estilo.css": ("estilo.css", "text/css")}
UNA_HORA = 3600
LISTAS = {"puestos", "ambitos", "nacionalidades", "metricas"}


class Aplicacion:
    def __init__(self, ruta=RUTA_BASE):
        self.ruta = ruta
        self.carga = {"activa": False, "texto": "", "hechos": 0, "total": 0, "errores": []}
        self._releer()

    def _releer(self):
        con = abrir(self.ruta)
        try:
            # Se arma completo antes de reemplazar: las búsquedas en curso siguen con el anterior.
            self.indice = Indice(con)
            self.actualizado = leer_ajuste(con, "actualizado")
            self.ultimo_partido = con.execute("select max(fecha) from partidos").fetchone()[0]
        finally:
            con.close()

    def mantener_al_dia(self):
        while True:
            con = abrir(self.ruta)
            try:
                if esta_vencida(con):
                    self.carga.update(activa=True, errores=[])
                    resultado = actualizar(con, self._avisar)
                    self.carga["errores"] = resultado["errores"][:5]
                    self._releer()
            except Exception as e:  # el hilo tiene que sobrevivir para reintentar
                traceback.print_exc()
                self.carga["errores"] = [str(e)]
            finally:
                self.carga["activa"] = False
                con.close()
            time.sleep(UNA_HORA)

    def _avisar(self, texto, hechos, total):
        self.carga.update(texto=texto, hechos=hechos, total=total)

    def responder(self, ruta, p):
        """Devuelve los datos para una ruta de la API, o None si no existe."""
        i = self.indice
        if ruta == "/api/estado":
            return {**self.carga, "actualizado": self.actualizado, "ultimoPartido": self.ultimo_partido, "campanas": len(i.campanas)}
        if ruta == "/api/opciones":
            return {"puestos": PUESTOS, "ambitos": {k: v for k, v in AMBITOS.items() if i.cobertura.get(k, (0,))[0]},
                    "rangos": buscador.opciones_de_rangos(i),
                    "nacionalidades": i.nacionalidades,
                    "metricas": {k: v[0] for k, v in METRICAS.items()}}
        if ruta == "/api/buscar":
            filtros = {k: v.split(",") if k in LISTAS else v
                       for k, v in p.items() if k in buscador.FILTROS and v}
            filtros["metricas"] = [m for m in filtros.get("metricas", []) if m in METRICAS]
            return buscador.buscar(i, p.get("q", "")[:300], filtros, _rangos(p))
        if ruta == "/api/sugerencias":
            return buscador.sugerencias(i, p.get("q", "")[:100])
        if ruta == "/api/ficha":
            return buscador.ficha(i, p.get("id"))
        if ruta == "/api/comparar":
            return buscador.comparar(i, p.get("a"), p.get("b"))
        return None


def _rangos(p):
    """min.<dato>=n y max.<dato>=n -> {dato: (mínimo, máximo)}"""
    rangos = {}
    for k, v in p.items():
        borde, _, dato = k.partition(".")
        if borde in ("min", "max") and v and buscador.es_rango(dato):
            minimo, maximo = rangos.get(dato, (None, None))
            n = float(v)
            if not isfinite(n):
                raise ValueError(k)
            rangos[dato] = (n, maximo) if borde == "min" else (minimo, n)
    return rangos


def _manejador(app):
    class Manejador(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlparse(self.path)
            if url.path in ARCHIVOS:
                nombre, tipo = ARCHIVOS[url.path]
                return self._enviar(200, tipo, (WEB / nombre).read_bytes())
            try:
                datos = app.responder(url.path, {k: v[0] for k, v in parse_qs(url.query).items()})
            except ValueError:
                return self._json(400, {"error": "Hay un filtro con un valor inválido."})
            if datos is None:
                return self._json(404, {"error": "No encontrado."})
            self._json(200, datos)

        def _json(self, codigo, datos):
            self._enviar(codigo, "application/json", json.dumps(datos, ensure_ascii=False).encode())

        def _enviar(self, codigo, tipo, cuerpo):
            self.send_response(codigo)
            self.send_header("Content-Type", f"{tipo}; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *_):
            pass
    return Manejador


def crear(app, puerto):
    return ThreadingHTTPServer(("127.0.0.1", puerto), _manejador(app))
