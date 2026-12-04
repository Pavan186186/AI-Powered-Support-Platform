import { Link } from "react-router-dom";

export default function TicketListPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Support Tickets</h1>
          <p className="mt-1 text-sm text-slate-600">
            Triage incoming incidents, correlate JSON application logs, and run AI root-cause investigations.
          </p>
        </div>
        <button
          type="button"
          disabled
          className="inline-flex items-center justify-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white opacity-60 cursor-not-allowed"
          title="Ticket creation will be enabled in Phase 2"
        >
          + New Ticket
        </button>
      </div>

      <div className="grid grid-cols-1 gap-4 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-4">
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-xs text-slate-500">
          Search tickets... (Phase 2)
        </div>
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-xs text-slate-500">
          Status: All
        </div>
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-xs text-slate-500">
          Priority: All
        </div>
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-xs text-slate-500">
          Service: All
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-10 text-center shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Ticket List Ready (Phase 1 Shell)</h2>
        <p className="mx-auto mt-2 max-w-md text-sm text-slate-600">
          Backend ticket endpoints and database seeding will be connected in Phase 2. You can preview the
          incident detail workspace route now.
        </p>
        <div className="mt-6">
          <Link
            to="/tickets/demo-incident-001"
            className="inline-flex items-center rounded-lg border border-indigo-200 bg-indigo-50 px-4 py-2 text-sm font-medium text-indigo-700 hover:bg-indigo-100 transition-colors"
          >
            Preview Ticket Detail Workspace &rarr;
          </Link>
        </div>
      </div>
    </div>
  );
}
