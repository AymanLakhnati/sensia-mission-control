export function ComingSoon({ title }: { title: string }) {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold md:text-3xl">{title}</h1>
      <p className="glass p-6 text-sm text-muted-foreground">This view is not built yet.</p>
    </div>
  );
}
