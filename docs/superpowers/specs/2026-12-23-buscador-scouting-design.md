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
Giovanni cambió el foco el 2026-12-23: fútbol sudamericano y temporada actual. Las ligas europeas quedaron afuera.

- **Transfermarkt (conjunto público, gratis):** Liga Profesional ene–may 2026, Brasileirão ene–jun 2026, Liga colombiana jul–nov 2025. Formaciones, goles, asistencias, cambios y tarjetas; pierna, nacimiento, altura, contrato y valor de mercado. No trae pases, duelos ni recuperaciones. La fuente está en pausa desde julio de 2026; si vuelve, el programa toma sola la temporada nueva.
- **StatsBomb Open Data:** Copa América 2024, con estadísticas completas.
- Los datos descargados no se suben al repo. La página cita las dos fuentes.

## Enfoques considerados
1. **Transfermarkt + SQLite + Python (elegido):** temporada 2026 sin pagar. Contra: pocas métricas para defensores y mediocampistas.
2. API-Football: plan pago para la temporada actual, con pases y duelos. Queda como ampliación posible.
3. StatsBomb solo: métricas ricas, pero sin ligas sudamericanas.
4. Copiar datos de FBref o Sofascore: frágil y dependiente de sus condiciones de uso.

## Decisiones de construcción
- Solo biblioteca estándar de Python (3.10+): no hay nada que instalar.
- Se compara por "campaña" = jugador + torneo, dentro del mismo puesto. Mínimo: 30 % de los minutos posibles y nunca menos de 270.
- Las tasas se acercan al promedio del puesto cuando hay pocos minutos, para que una muestra chica no domine.
- Dos campañas se comparan por estilo solo si sus fuentes miden lo mismo.
- Las dos fuentes se cruzan solo con un candidato único por nombre, nacionalidad, edad posible y puesto.
- Lo que no se entiende, o lo que una liga no mide, se avisa; nunca se ignora en silencio.

## Ampliación del 2026-12-23
Pedido: mínimo y máximo para cada dato, más ligas y segundas divisiones.

- **ESPN reemplaza a Transfermarkt para los partidos:** cubre 13 torneos de 2026 completos y suma tiros, faltas y atajadas. Transfermarkt queda solo para pierna, valor y contrato.
- Un partido sin 22 titulares, o cuyos goles no coinciden con el marcador, se descarta. Si es reciente se reintenta durante 14 días.
- Los ceros de una liga que no mide tiros se guardan como "sin dato".
- Los rangos valen para cualquier dato. Un jugador sin el dato queda afuera y se avisa cuántos fueron.
- Uruguay y las demás segundas divisiones quedaron afuera porque la fuente no tiene las formaciones.
