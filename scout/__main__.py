"""python -m scout [web | actualizar | buscar "texto"]"""
import argparse
import sys
import threading
import webbrowser

from . import buscador
from .base import abrir
from .carga import actualizar
from .puntajes import Indice
from .servidor import Aplicacion, crear


def _progreso(texto, hechos, total):
    print(f"\r{texto}{f' {hechos}/{total}' if total else ''}".ljust(50), end="", flush=True)


def main():
    p = argparse.ArgumentParser(prog="python -m scout", description="Buscador de scouting de futbolistas")
    p.add_argument("--puerto", type=int, default=8000)
    p.add_argument("--sin-navegador", action="store_true", help="no abrir el navegador")
    orden = p.add_subparsers(dest="orden")
    orden.add_parser("web", help="abrir el buscador (por defecto)")
    orden.add_parser("actualizar", help="traer partidos nuevos ahora")
    b = orden.add_parser("buscar", help="buscar desde la terminal")
    b.add_argument("texto", nargs="+")
    a = p.parse_args()

    if a.orden == "actualizar":
        r = actualizar(abrir(), _progreso)
        print(f"\nPartidos cargados: {r['partidos']}. Jugadores con edad: {r['perfiles']}.")
        for e in r["errores"]:
            print("  Falló:", e)
        return 1 if r["errores"] else 0

    if a.orden == "buscar":
        indice = Indice(abrir())
        if not indice.campanas:
            print("Todavía no hay datos. Corré primero: python -m scout actualizar")
            return 1
        r = buscador.buscar(indice, " ".join(a.texto), limite=15)
        print("Entendí:", ", ".join(r["interpretacion"]) or "sin filtros")
        if r["noEntendido"]:
            print("No entendí:", ", ".join(r["noEntendido"]))
        for x in r["resultados"]:
            print(f"{x['puntaje']:>3}  {x['nombre']} · {x['equipos'][0]} · {x['puestoNombre']} · {x['ambitoNombre']}")
        return 0

    try:
        app = Aplicacion()
        servidor = crear(app, a.puerto)
    except OSError as e:
        print(f"No pude usar el puerto {a.puerto} ({e}). Probá con --puerto 8001.")
        return 1
    threading.Thread(target=app.mantener_al_dia, daemon=True).start()
    url = f"http://localhost:{a.puerto}"
    print(f"Buscador en {url}  (Ctrl+C para salir)")
    if not a.sin_navegador:
        webbrowser.open(url)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
