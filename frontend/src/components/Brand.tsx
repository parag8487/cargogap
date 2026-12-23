export function Brand() {
  return (
    <p className="flex items-center gap-2 text-lg font-semibold">
      <Mark />
      CargoGap
    </p>
  );
}

/** Two clocks on one scale, the lower one starting later. */
function Mark() {
  return (
    <svg aria-hidden viewBox="0 0 20 14" className="h-3.5 w-5">
      <rect width="20" height="5" className="fill-white" />
      <rect x="8" y="9" width="12" height="5" className="fill-accent-mid" />
    </svg>
  );
}
