/** La flecha en diagonal de las tarjetas: «esto lleva a algo». Es adorno; el nombre lo da su enlace. */
export function Flecha({ className }: { className?: string }): JSX.Element {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
    >
      <path d="M6 14 14 6M7.5 6H14v6.5" />
    </svg>
  );
}
