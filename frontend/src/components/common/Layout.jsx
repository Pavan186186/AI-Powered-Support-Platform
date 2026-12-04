import { useEffect, useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { checkHealth } from "../../api/client";

export default function Layout() {
  const [healthState, setHealthState] = useState("loading");

  useEffect(() => {
    let active = true;
    checkHealth()
      .then(() => {
        if (active) setHealthState("connected");
      })
      .catch(() => {
        if (active) setHealthState("offline");
      });

    return () => {
      active = false;
    };
  }, []);

  const healthBadgeClass =
    healthState === "connected"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
      : healthState === "offline"
        ? "bg-amber-50 text-amber-700 border-amber-200"
        : "bg-slate-100 text-slate-600 border-slate-200";

  const healthDotClass =
    healthState === "connected"
      ? "bg-emerald-500"
      : healthState === "offline"
        ? "bg-amber-500"
        : "bg-slate-400";

  const healthLabel =
    healthState === "connected"
      ? "API Connected"
      : healthState === "offline"
        ? "API Offline"
        : "Checking API...";

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-6">
            <Link to="/" className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-sm font-bold text-white">
                AI
              </span>
              <span className="text-base font-semibold tracking-tight text-slate-900">
                Incident Investigation Platform
              </span>
            </Link>

            <nav className="flex items-center gap-2">
              <NavLink
                to="/"
                end
                className={({ isActive }) =>
                  `rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-indigo-50 text-indigo-700"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`
                }
              >
                Tickets
              </NavLink>
            </nav>
          </div>

          <div
            className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${healthBadgeClass}`}
          >
            <span className={`h-2 w-2 rounded-full ${healthDotClass}`} />
            <span>{healthLabel}</span>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
        <Outlet />
      </main>
    </div>
  );
}
