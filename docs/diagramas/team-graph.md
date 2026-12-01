# Equipo de agentes Carni-mvp (grafo LangGraph)

Estado: generados el 2026-11-30 con Archify 3.0.1 (`finalize --quality showcase`). Los dos pasan validate, deliver, check y browser-check; el último corre en Brave sin ventana (`ARCHIFY_CHROME`). El diagrama de 5 carriles no cabía en 1240 × 800 y se partió ese día en dos diagramas de 3 y 2 carriles. Método: LangGraph solo como método para dibujar el equipo (decisión E4); no se añade dependencia.

## Diagrama 1: dirección y capas

- Archivos: `docs/diagramas/team-graph.candidate.json` (fuente), `docs/diagramas/team-graph.html` (salida).
- Muestra: Claudia (`carni-orchestrator`) reparte tareas a los cinco líderes de capa; el líder de Metadatos y SEO lleva el informe a la junta; la junta decide si hay alto riesgo y pasa al verificador o al commit.
- Carriles: Orquestación, Líderes de capa, Junta y salida. 3 carriles, 10 nodos, 5 aristas.
- Revisión visual que Archify sugiere (opcional, sin cruces): dos rutas con desvío, `claudia → l_front` (2 quiebres) y `decision → verif` (3 quiebres).

## Diagrama 2: capas y subagentes

- Archivos: `docs/diagramas/team-graph-subagentes.candidate.json` (fuente), `docs/diagramas/team-graph-subagentes.html` (salida).
- Muestra: cada líder de capa con sus subagentes por tecnología y las skills que cargan. Seguridad es líder sin hijo.
- Carriles: Líderes de capa, Subagentes por tecnología. 2 carriles, 9 nodos, 4 aristas.

## Patrones y lectura

Ningún patrón GoF aparece en el código del equipo: el equipo son archivos de configuración de agentes. Por eso los patrones son analogías, rotuladas como tales:

- Mediator (analogía): Claudia recibe los `Needs scout` y `Needs skill` de los subagentes y los ejecuta, en vez de dejar que se llamen entre ellos. Evidencia: `.claude/agents/carni-orchestrator.md:56-61`.
- Chain of Responsibility (analogía): cada resultado de subagente pasa por el filtro de revisión en orden (recibo, patrón con evidencia, diagrama, petición, código) antes de aceptarse. Evidencia: `.claude/agents/carni-orchestrator.md:63-71`.
- Facade (analogía, sin evidencia de código): los líderes filtran los reportes antes de la junta. No hay archivo de líder en `.claude/agents/`; el rol aparece solo en el diagrama.

Los patrones de `~/agentic-global/claude/fichas/refactoring-guru.md` (Observer, Facade, Decorator, etc.) describen el código del producto y no se aplican a este grafo.

Lectura de los dos diagramas: los líderes aparecen en ambos y son el enlace entre ellos. Las aristas de subagente a junta se omiten a propósito: el filtro ocurre en el líder.

## Pendiente de verificar

- Los líderes de capa no tienen archivo en `.claude/agents/`; figuran como roles del diagrama.
- `web-design-director`, `data-architect` y `dashboard-builder` viven en la capa global; su modelo y su esfuerzo se pasan en cada llamada (E1 y Engram #3516).
