"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "@/lib/auth";
import { useStats } from "@/lib/hooks";
import { Loading } from "./ui";

const NAV = [
  { href: "/", label: "Inbox" },
  { href: "/review", label: "Review tasks" },
  { href: "/process", label: "Process (BPMN)" },
  { href: "/templates", label: "Templates" },
  { href: "/evals", label: "Eval bench" },
];

function OpenTasksBadge() {
  const { data } = useStats();
  if (!data?.open_tasks) return null;
  return (
    <span className="ml-1.5 rounded-full bg-amber-100 px-1.5 text-xs font-semibold text-amber-800">
      {data.open_tasks}
    </span>
  );
}

export default function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  if (loading || !user) return <Loading />;

  const isActive = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-4">
          <Link href="/" className="flex items-center gap-2 font-semibold text-slate-900">
            <span className="grid h-7 w-7 place-items-center rounded-md bg-teal-700 text-xs font-bold text-white">
              IDP
            </span>
            Invoice IDP Studio
          </Link>
          <nav className="flex items-center gap-1 text-sm">
            {NAV.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  isActive(item.href) ? "bg-teal-50 text-teal-800" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {item.label}
                {item.href === "/review" && <OpenTasksBadge />}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            <span className="text-right leading-tight" data-testid="current-user">
              <span className="block font-medium text-slate-800">{user.full_name}</span>
              <span className="block text-xs text-slate-500">
                {user.role === "builder" ? "Automation builder" : "AP reviewer"}
              </span>
            </span>
            <button
              onClick={() => {
                logout();
                router.replace("/login");
              }}
              className="rounded-md px-2 py-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            >
              Log out
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-8">{children}</main>
    </div>
  );
}
