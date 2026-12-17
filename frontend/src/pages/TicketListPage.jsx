import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { createTicket, listTickets } from "../api/tickets";

const EMPTY_FORM = {
  title: "",
  description: "",
  priority: "medium",
  service: "",
  customer_email: "",
};

function badgeClass(kind, value) {
  if (kind === "priority" && (value === "high" || value === "critical")) {
    return "bg-rose-50 text-rose-700";
  }
  if (kind === "status" && value === "open") {
    return "bg-amber-50 text-amber-700";
  }
  return "bg-slate-100 text-slate-700";
}

export default function TicketListPage() {
  const [tickets, setTickets] = useState([]);
  const [filters, setFilters] = useState({ q: "", status: "", priority: "", service: "" });
  const [state, setState] = useState("loading");
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");

  useEffect(() => {
    let active = true;
    setState("loading");
    const params = {};
    if (filters.q.trim()) params.q = filters.q.trim();
    if (filters.status) params.status = filters.status;
    if (filters.priority) params.priority = filters.priority;
    if (filters.service.trim()) params.service = filters.service.trim();

    listTickets(params)
      .then((rows) => {
        if (!active) return;
        setTickets(rows);
        setState("ready");
        setError("");
      })
      .catch(() => {
        if (!active) return;
        setState("error");
        setError("Could not load tickets. Check that the API is running.");
      });

    return () => {
      active = false;
    };
  }, [filters]);

  async function handleCreate(event) {
    event.preventDefault();
    setSaving(true);
    setFormError("");
    const payload = {
      title: form.title.trim(),
      description: form.description.trim(),
      priority: form.priority,
    };
    if (form.service.trim()) payload.service = form.service.trim();
    if (form.customer_email.trim()) payload.customer_email = form.customer_email.trim();

    try {
      await createTicket(payload);
      setForm(EMPTY_FORM);
      setShowForm(false);
      setFilters({ ...filters });
    } catch {
      setFormError("Could not create the ticket.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Support Tickets</h1>
          <p className="mt-1 text-sm text-slate-600">
            Triage incoming incidents and inspect the JSON application logs attached to each ticket.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowForm((open) => !open)}
          className="inline-flex items-center justify-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          + New Ticket
        </button>
      </div>

      {showForm && (
        <form onSubmit={handleCreate} className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <input
            required
            value={form.title}
            onChange={(event) => setForm({ ...form, title: event.target.value })}
            placeholder="Title"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <textarea
            required
            value={form.description}
            onChange={(event) => setForm({ ...form, description: event.target.value })}
            placeholder="What happened?"
            rows={3}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <select
              value={form.priority}
              onChange={(event) => setForm({ ...form, priority: event.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
            <input
              value={form.service}
              onChange={(event) => setForm({ ...form, service: event.target.value })}
              placeholder="Service"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              value={form.customer_email}
              onChange={(event) => setForm({ ...form, customer_email: event.target.value })}
              placeholder="Customer email"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          {formError && <p className="text-sm text-rose-700">{formError}</p>}
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
          >
            {saving ? "Saving..." : "Create ticket"}
          </button>
        </form>
      )}

      <div className="grid grid-cols-1 gap-4 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-4">
        <input
          value={filters.q}
          onChange={(event) => setFilters({ ...filters, q: event.target.value })}
          placeholder="Search tickets..."
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          value={filters.status}
          onChange={(event) => setFilters({ ...filters, status: event.target.value })}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Status: All</option>
          <option value="open">Open</option>
          <option value="investigating">Investigating</option>
          <option value="resolved">Resolved</option>
          <option value="closed">Closed</option>
        </select>
        <select
          value={filters.priority}
          onChange={(event) => setFilters({ ...filters, priority: event.target.value })}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Priority: All</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
          <option value="critical">Critical</option>
        </select>
        <input
          value={filters.service}
          onChange={(event) => setFilters({ ...filters, service: event.target.value })}
          placeholder="Service: All"
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
      </div>

      {state === "loading" && <p className="text-sm text-slate-600">Loading tickets...</p>}
      {state === "error" && <p className="text-sm text-rose-700">{error}</p>}
      {state === "ready" && tickets.length === 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">No tickets yet</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-slate-600">
            Create a ticket, or run the seed script to load the sample Redis, JWT, and database-pool incidents.
          </p>
        </div>
      )}
      {state === "ready" && tickets.length > 0 && (
        <ul className="space-y-3">
          {tickets.map((ticket) => (
            <li key={ticket.id}>
              <Link
                to={`/tickets/${ticket.id}`}
                className="block rounded-xl border border-slate-200 bg-white p-4 shadow-sm hover:border-indigo-200"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base font-semibold text-slate-900">{ticket.title}</h2>
                  <span className={`rounded-md px-2 py-0.5 text-xs font-medium ${badgeClass("status", ticket.status)}`}>
                    {ticket.status}
                  </span>
                  <span className={`rounded-md px-2 py-0.5 text-xs font-medium ${badgeClass("priority", ticket.priority)}`}>
                    {ticket.priority}
                  </span>
                  {ticket.service && (
                    <span className="rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700">
                      {ticket.service}
                    </span>
                  )}
                </div>
                <p className="mt-2 line-clamp-2 text-sm text-slate-600">{ticket.description}</p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
