"use client";
import {
  BarChart3, Boxes, Brain, FolderTree, Gift, LayoutDashboard, LineChart, LogOut, Menu, MessageSquareText, Package,
  Receipt, ShieldCheck, Sparkles, UserSearch, Users, UserX, Contact, X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/lib/auth";

type NavItem = { href: string; label: string; icon: typeof Gift; perm?: string };
const NAV: { group: string; items: NavItem[] }[] = [
  { group: "Business", items: [
    { href: "/", label: "Overview", icon: LayoutDashboard },
    { href: "/sales", label: "Sales", icon: BarChart3 },
    { href: "/products", label: "Product performance", icon: Boxes },
  ]},
  { group: "Data", items: [
    { href: "/data/customers", label: "Customers", icon: Contact },
    { href: "/data/products", label: "Products", icon: Package },
    { href: "/data/categories", label: "Categories", icon: FolderTree },
    { href: "/data/orders", label: "Orders", icon: Receipt },
  ]},
  { group: "Customers", items: [
    { href: "/customers", label: "Segments & CLV", icon: Users },
    { href: "/customer-360", label: "Customer 360", icon: UserSearch },
    { href: "/churn", label: "Churn risk", icon: UserX },
  ]},
  { group: "Predictions & AI", items: [
    { href: "/ask", label: "Ask AI", icon: Sparkles, perm: "use_ask_ai" },
    { href: "/forecasts", label: "Forecasts", icon: LineChart },
    { href: "/reviews", label: "Review insights", icon: MessageSquareText },
    { href: "/recommendations", label: "Recommendations", icon: Gift },
    { href: "/models", label: "Model health", icon: Brain },
  ]},
  { group: "Admin", items: [
    { href: "/admin/team", label: "Team & access", icon: ShieldCheck, perm: "manage_team" },
  ]},
];

export default function Sidebar() {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const { user, can, logout } = useAuth();
  const groups = NAV.map((g) => ({ ...g, items: g.items.filter((i) => !i.perm || can(i.perm)) })).filter((g) => g.items.length);
  const nav = (
    <nav className="space-y-6">
      {groups.map((g) => (
        <div key={g.group}>
          <div className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-ink-3">{g.group}</div>
          <ul className="space-y-0.5">
            {g.items.map(({ href, label, icon: Icon }) => {
              const active = href === "/" ? path === "/" : path === href || path.startsWith(href + "/");
              return (
                <li key={href}>
                  <Link href={href} onClick={() => setOpen(false)}
                        className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition ${active ? "bg-brand text-white" : "text-ink-2 hover:bg-line/50 hover:text-ink"}`}>
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="flex-1">{label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
  const userBox = user && (
    <div className="flex items-center gap-2 rounded-lg border border-line px-3 py-2">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-soft text-xs font-semibold text-brand-dark">
        {user.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase()}
      </div>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-medium text-ink">{user.full_name}</div>
        <div className="text-xs text-ink-2">{user.role_label}</div>
      </div>
      <button onClick={logout} title="Log out" aria-label="Log out" className="rounded-md p-1.5 text-ink-3 hover:bg-surface hover:text-ink">
        <LogOut className="h-4 w-4" />
      </button>
    </div>
  );
  const brand = (
    <div className="mb-8 flex items-center gap-2 px-3">
      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand text-sm font-bold text-white">CB</div>
      <div>
        <div className="text-sm font-semibold leading-tight text-ink">Customer & Business</div>
        <div className="text-xs leading-tight text-ink-2">Intelligence Platform</div>
      </div>
    </div>
  );
  return (
    <>
      {/* mobile top bar */}
      <div className="sticky top-0 z-30 flex items-center justify-between border-b border-line bg-panel px-4 py-3 lg:hidden print:hidden">
        <span className="text-sm font-semibold">Customer & Business Intelligence</span>
        <button onClick={() => setOpen(!open)} aria-label="Menu">{open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}</button>
      </div>
      {open && <div className="space-y-6 border-b border-line bg-panel p-4 lg:hidden print:hidden">{userBox}{nav}</div>}
      {/* desktop sidebar */}
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col overflow-y-auto border-r border-line bg-panel px-3 py-6 lg:flex print:hidden">
        {brand}
        <div className="flex-1">{nav}</div>
        <div className="mt-8 space-y-3">
          {userBox}
          <div className="px-3 text-[11px] leading-relaxed text-ink-3">
            Data: Olist (Brazil) Jan 2017 – Aug 2018 · BRL.<br />Profit, returns, web sessions, stock & customer contact details are synthetic.
          </div>
        </div>
      </aside>
    </>
  );
}
