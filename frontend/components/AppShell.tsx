"use client";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import Sidebar from "@/components/Sidebar";
import { AuthProvider } from "@/lib/auth";

const PUBLIC = ["/login", "/accept-invite"];

/** Login / invitation pages are full-screen; every other page gets the sidebar and the logged-in user. */
export default function AppShell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const isPublic = PUBLIC.some((p) => path.startsWith(p));
  if (isPublic) return <AuthProvider enabled={false}>{children}</AuthProvider>;
  return (
    <AuthProvider enabled>
      <div className="lg:flex">
        <Sidebar />
        <main className="min-w-0 flex-1 px-4 py-6 sm:px-8 lg:py-8">
          <div className="mx-auto max-w-7xl">{children}</div>
        </main>
      </div>
    </AuthProvider>
  );
}
