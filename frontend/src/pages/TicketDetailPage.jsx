import { Link, useParams } from "react-router-dom";

export default function TicketDetailPage() {
  const { id } = useParams();

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link to="/" className="text-sm font-medium text-indigo-600 hover:text-indigo-700">
            &larr; Back to Tickets
          </Link>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            Incident Workspace: <span className="font-mono text-lg text-slate-700">{id}</span>
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Phase 1 placeholder view for ticket metadata, standard JSON log viewer, and AI diagnosis panel.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="lg:col-span-7 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <h2 className="text-base font-semibold text-slate-900">Application Log Viewer</h2>
            <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
              Standard JSON Logs
            </span>
          </div>
          <div className="mt-4 rounded-lg border border-dashed border-slate-300 bg-slate-50 p-6 text-sm text-slate-600">
            Log filtering, JSON ingestion modal, and expandable stack traces will be wired here in Phase 2 &amp; 5.
          </div>
        </section>

        <section className="lg:col-span-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <h2 className="text-base font-semibold text-slate-900">AI Resolution Panel</h2>
            <span className="rounded-md bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700">
              Groq + pgvector RAG
            </span>
          </div>
          <div className="mt-4 rounded-lg border border-dashed border-slate-300 bg-slate-50 p-6 text-sm text-slate-600">
            Triage summary, root-cause confidence, cited logs &amp; runbooks, remediation checklist, and draft
            customer reply will appear here.
          </div>
        </section>
      </div>
    </div>
  );
}
