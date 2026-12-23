# Buscador de scouting — plan

**Spec:** `docs/superpowers/specs/2026-12-23-buscador-scouting-design.md`
**Stack:** Python 3.10+ (biblioteca estándar), SQLite, HTML/CSS/JS sin dependencias, `unittest`.
**Pruebas:** `python -m unittest`

## Tareas
- [x] 1. `scout/config.py`, `scout/base.py`: competiciones, métricas y esquema SQLite con los nombres de tabla del repo.
- [x] 2. `scout/statsbomb.py`: `extraer(eventos, alineaciones) -> list[dict]`, una fila por jugador. Sin penales de definición; minutos topeados a 90/120.
- [x] 3. `scout/carga.py`: `actualizar(con, avisar)`, incremental, tolera partidos que fallan.
- [x] 4. `scout/puntajes.py`: `Indice(con)`, campañas, tasas suavizadas y percentiles por puesto y ámbito.
- [x] 5. `scout/consulta.py`: `interpretar(texto, indice) -> dict` de filtros y métricas, con `noEntendido`.
- [x] 6. `scout/buscador.py`: `buscar`, `ficha`, `parecidos`, `comparar`.
- [x] 7. `scout/transfermarkt.py`: ligas sudamericanas, perfiles y cruce con StatsBomb.
- [x] 8. `scout/servidor.py`, `scout/web/`, `scout/__main__.py`.
- [x] 9. `sql/` corregido y probado en un servidor real; README.
- [x] 10. Carga real completa, control de cordura de los resultados y prueba en navegador.

## Casos a vigilar
Sin tildes o en mayúsculas; consulta vacía; jugador inexistente; edad pedida sin dato de edad (se excluye y se avisa); corte de red a mitad de la carga (se retoma).
