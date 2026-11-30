import { BarChart3, Boxes, Compass, Handshake, LayoutDashboard, Layers, Mail, Mic, PackagePlus, Sparkles } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { api } from "../api";
import { useUser } from "../user";
import { useAsync } from "./ui";

const NAV = [
  { to: "/", label: "Back to assistant", icon: Mic, end: true },
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/discover", label: "Discover", icon: Compass },
  { to: "/create", label: "Create Listing", icon: PackagePlus },
  { to: "/inventory", label: "Invisible Inventory", icon: Boxes },
  { to: "/negotiation", label: "AI Negotiation", icon: Handshake },
  { to: "/demand", label: "Future Demand Radar", icon: BarChart3 },
  { to: "/fusion", label: "Resource Fusion", icon: Layers },
  { to: "/resources", label: "My Resources", icon: Sparkles },
  { to: "/enquiries", label: "Enquiries", icon: Mail },
];

export default function Layout() {
  const { users, user, switchUser, error } = useUser();
  const status = useAsync(() => api.get<{ enabled: boolean; note: string | null }>("/ai/status"), []);

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col bg-navy-950 p-4 text-slate-300 md:flex">
        <div className="mb-8 flex items-center gap-2 px-2 pt-2 text-white">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-400 to-brand-600">
            <Mic className="h-5 w-5" />
          </span>
          <div className="leading-tight">
            <div className="text-sm font-semibold tracking-wide">VOICE EXCHANGE</div>
            <div className="text-[11px] text-slate-400">Speak. Show. Exchange.</div>
          </div>
        </div>
        <nav className="flex-1 space-y-1">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition ${isActive ? "bg-navy-700 text-white" : "hover:bg-navy-800 hover:text-white"}`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="rounded-xl bg-navy-800 p-3 text-xs">
          <div className="mb-1 font-medium text-white">Demo user</div>
          <select
            value={user?.id ?? ""}
            onChange={(e) => switchUser(Number(e.target.value))}
            className="w-full rounded-lg border border-navy-700 bg-navy-900 px-2 py-1.5 text-slate-200"
            aria-label="Switch demo user"
          >
            {users.map((u) => (
              <option key={u.id} value={u.id}>
                {u.name} ({u.user_type})
              </option>
            ))}
          </select>
          <div className="mt-2 text-slate-400">Switch users to act as provider, buyer or seller.</div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 md:px-8">
          <div className="md:hidden">
            <select
              value={user?.id ?? ""}
              onChange={(e) => switchUser(Number(e.target.value))}
              className="rounded-lg border border-slate-300 px-2 py-1 text-sm"
              aria-label="Switch demo user"
            >
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name}
                </option>
              ))}
            </select>
          </div>
          <div className="hidden text-sm text-slate-500 md:block">
            {user ? (
              <>
                Signed in as <span className="font-medium text-slate-800">{user.name}</span> · {user.location}
              </>
            ) : (
              "Loading…"
            )}
          </div>
          <div
            className={`rounded-full px-3 py-1 text-xs font-medium ${status.data?.enabled ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}
            title={status.data?.note ?? ""}
          >
            {status.data ? (status.data.enabled ? "AI: Gemini connected" : "AI: rules-only mode") : "AI: checking"}
          </div>
        </header>

        <nav className="flex gap-1 overflow-x-auto border-b border-slate-200 bg-white px-2 py-2 md:hidden">
          {NAV.map(({ to, label, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) => `whitespace-nowrap rounded-full px-3 py-1 text-xs ${isActive ? "bg-brand-500 text-white" : "bg-slate-100 text-slate-700"}`}
            >
              {label}
            </NavLink>
          ))}
        </nav>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 md:p-8">
          {error ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
              {error} Check that the backend is running: <code>docker compose ps</code> for Docker, or <code>uvicorn app.main:app --port 8000</code> in <code>backend/</code> for local development.
            </div>
          ) : (
            <Outlet />
          )}
        </main>
      </div>
    </div>
  );
}
