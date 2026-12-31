import { lazy, Suspense } from 'react';

// Only whoever works in the store opens it, so only they download the kanban.
const TableroDeTrabajo = lazy(() => import('./TableroDeTrabajo'));

/** The door of the work board inside «Mi cuenta». */
export function Trabajo(): JSX.Element {
  return (
    <Suspense
      fallback={
        <p className="mi-cuenta__cargando" role="status">
          Cargando…
        </p>
      }
    >
      <TableroDeTrabajo />
    </Suspense>
  );
}
