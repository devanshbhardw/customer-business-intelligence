"use client";
/** Shared layout + input for the public pages (login, accept invitation). */
export function AuthCard({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-surface px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center justify-center gap-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand text-sm font-bold text-white">CB</div>
          <div className="text-sm font-semibold leading-tight text-ink">Customer & Business<br /><span className="font-normal text-ink-2">Intelligence Platform</span></div>
        </div>
        <div className="rounded-xl border border-line bg-panel p-6 shadow-sm">
          <h1 className="text-xl font-semibold text-ink">{title}</h1>
          {subtitle && <p className="mb-5 mt-1 text-sm text-ink-2">{subtitle}</p>}
          {children}
        </div>
      </div>
    </div>
  );
}

export function Input({ label, value, onChange, type = "text", ...rest }: {
  label: string; value: string; onChange: (v: string) => void; type?: string; autoComplete?: string; autoFocus?: boolean; disabled?: boolean;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-ink">{label}</span>
      <input type={type} value={value} onChange={(e) => onChange(e.target.value)} maxLength={200} {...rest}
             className="w-full rounded-md border border-line bg-panel px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand/40 disabled:bg-surface disabled:text-ink-2" />
    </label>
  );
}
