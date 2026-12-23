# Buscador de scouting — diseño

**Objetivo:** encontrar futbolistas según lo que pide un scout, ordenarlos por qué tan bien encajan y explicar por qué, con el menor trabajo manual posible. Aprobado por Giovanni el 2026-12-23.

## Qué incluye
- Página web local: búsqueda en español ("mediocampista zurdo con muchas recuperaciones") y filtros.
- Puntaje 0–100 por percentil dentro del puesto, cada 90 minutos, con mínimo de minutos y explicación.
- Ficha, "buscar parecidos" y comparación entre dos.
- Un solo comando (`python -m scout`) que descarga, carga, calcula y abre la web; revisa solo si hay datos nuevos cada 7 días.
- Scripts de MySQL corregidos para que corran de corrido.

## Qué no incluye
IA paga, cuentas de usuario, publicación en internet, jugadores inventados mezclados con los reales.

## Datos
- **StatsBomb Open Data:** La Liga, Premier, Serie A y Ligue 1 2015/16; Mundial 2022, Euro 2024, Copa América 2024. No trae edad ni altura; la pierna hábil se deduce de los pases.
- **Transfermarkt (conjunto público):** nacimiento y altura, solo si nombre y nacionalidad dan un único candidato. Si no, "sin dato".
- Los datos descargados no se suben al repo. La página cita a StatsBomb.

## Enfoques considerados
1. **StatsBomb + SQLite + Python (elegido):** métricas ricas, sin servidor de base de datos. Contra: ligas de 2015/16.
2. Transfermarkt: jugadores actuales, pero sin pases ni duelos.
3. Mantener MySQL para la app: obliga a instalar y configurar un servidor.

## Decisiones de construcción
- Solo biblioteca estándar de Python (3.10+): no hay nada que instalar.
- Se compara por "campaña" = jugador + ámbito (ligas 2015/16, o selecciones 2022–24), para no mezclar contextos. Mínimos: 900 y 270 minutos.
- Las tasas se acercan al promedio del puesto cuando hay pocos minutos, para que una muestra chica no domine.
- Las palabras que el buscador no entiende se muestran; nunca se ignoran en silencio.
