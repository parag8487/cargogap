export function WorkspaceSkeleton() {
  return (
    <main aria-busy="true" className="w-full p-4">
      <p role="status" className="sr-only">
        Loading the case
      </p>
      <div aria-hidden className="space-y-4">
        <div className="h-20 rounded-sm bg-sunken" />
        <div className="grid gap-4 lg:grid-cols-[1fr_25rem]">
          <div className="h-96 rounded-sm bg-sunken" />
          <div className="h-96 rounded-sm bg-sunken" />
        </div>
      </div>
    </main>
  );
}
