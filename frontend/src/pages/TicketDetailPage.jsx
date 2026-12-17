import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  addTicketLogs,
  getLatestInvestigation,
  getTicket,
  listTicketLogs,
  runInvestigation,
} from "../api/tickets";

const LEVEL_CLASS = {
  DEBUG: "bg-slate-100 text-slate-700",
  INFO: "bg-sky-50 text-sky-700",
  WARN: "bg-amber-50 text-amber-700",
  ERROR: "bg-rose-50 text-rose-700",
  FATAL: "bg-rose-100 text-rose-800",
};

export default function TicketDetailPage() {
  const { id } = useParams();
  const [ticket, setTicket] = useState(null);
  const [logs, setLogs] = useState([]);
  const [ticketState, setTicketState] = useState("loading");
  const [logState, setLogState] = useState("loading");
  const [level, setLevel] = useState("");
  const [service, setService] = useState("");
  const [openTrace, setOpenTrace] = useState(null);
  const [rawLogs, setRawLogs] = useState("");
  const [ingestError, setIngestError] = useState("");
  const [ingesting, setIngesting] = useState(false);
  const [reloadLogs, setReloadLogs] = useState(0);
  const [investigation, setInvestigation] = useState(null);
  const [investigationState, setInvestigationState] = useState("loading");
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState("");

  useEffect(() => {
    let active = true;
    setTicketState("loading");
    getTicket(id)
      .then((row) => {
        if (!active) return;
        setTicket(row);
        setTicketState("ready");
      })
      .catch((error) => {
        if (!active) return;
        setTicketState(error?.response?.status === 404 ? "missing" : "error");
      });
    return () => {
      active = false;
    };
  }, [id]);

  useEffect(() => {
    let active = true;
    setLogState("loading");
    const params = {};
    if (level) params.level = level;
    if (service.trim()) params.service = service.trim();
    listTicketLogs(id, params)
      .then((rows) => {
        if (!active) return;
        setLogs(rows);
        setLogState("ready");
      })
      .catch(() => {
        if (!active) return;
        setLogState("error");
      });
    return () => {
      active = false;
    };
  }, [id, level, service, reloadLogs]);

  useEffect(() => {
    let active = true;
    setInvestigationState("loading");
    getLatestInvestigation(id)
      .then((row) => {
        if (!active) return;
        setInvestigation(row);
        setInvestigationState("ready");
      })
      .catch((error) => {
        if (!active) return;
        if (error?.response?.status === 404) {
          setInvestigation(null);
          setInvestigationState("empty");
          return;
        }
        setInvestigationState("error");
      });
    return () => {
      active = false;
    };
  }, [id]);

  async function handleRunInvestigation() {
    setRunning(true);
    setRunError("");
    try {
      const row = await runInvestigation(id);
      setInvestigation(row);
      setInvestigationState("ready");
    } catch (error) {
      const detail = error?.response?.data?.detail;
      setRunError(typeof detail === "string" ? detail : "Investigation failed to start");
    } finally {
      setRunning(false);
    }
  }

  async function handleIngest(event) {
    event.preventDefault();
    setIngestError("");
    let parsed;
    try {
      parsed = JSON.parse(rawLogs);
    } catch {
      setIngestError("Paste a JSON array of logs.");
      return;
    }
    if (!Array.isArray(parsed) || parsed.length === 0) {
      setIngestError("The JSON value must be a non-empty array.");
      return;
    }
    setIngesting(true);
    try {
      await addTicketLogs(id, parsed);
      setRawLogs("");
      setReloadLogs((count) => count + 1);
    } catch {
      setIngestError("The API rejected those logs. Check the six required fields.");
    } finally {
      setIngesting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <Link to="/" className="text-sm font-medium text-indigo-600 hover:text-indigo-700">
          &larr; Back to Tickets
        </Link>
        {ticketState === "loading" && <p className="mt-4 text-sm text-slate-600">Loading ticket...</p>}
        {ticketState === "missing" && <p className="mt-4 text-sm text-rose-700">Ticket not found.</p>}
        {ticketState === "error" && <p className="mt-4 text-sm text-rose-700">Could not load this ticket.</p>}
        {ticketState === "ready" && ticket && (
          <>
            <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">{ticket.title}</h1>
            <p className="mt-1 text-sm text-slate-600">{ticket.description}</p>
            <div className="mt-3 flex flex-wrap gap-2 text-xs font-medium">
              <span className="rounded-md bg-slate-100 px-2 py-1 text-slate-700">{ticket.status}</span>
              <span className="rounded-md bg-slate-100 px-2 py-1 text-slate-700">{ticket.priority}</span>
              {ticket.service && (
                <span className="rounded-md bg-indigo-50 px-2 py-1 text-indigo-700">{ticket.service}</span>
              )}
            </div>
          </>
        )}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="lg:col-span-7 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-col gap-3 border-b border-slate-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
            <h2 className="text-base font-semibold text-slate-900">Application Log Viewer</h2>
            <div className="flex gap-2">
              <select
                value={level}
                onChange={(event) => setLevel(event.target.value)}
                className="rounded-md border border-slate-300 px-2 py-1 text-xs"
              >
                <option value="">All levels</option>
                <option value="DEBUG">DEBUG</option>
                <option value="INFO">INFO</option>
                <option value="WARN">WARN</option>
                <option value="ERROR">ERROR</option>
                <option value="FATAL">FATAL</option>
              </select>
              <input
                value={service}
                onChange={(event) => setService(event.target.value)}
                placeholder="Service"
                className="rounded-md border border-slate-300 px-2 py-1 text-xs"
              />
            </div>
          </div>

          {logState === "loading" && <p className="mt-4 text-sm text-slate-600">Loading logs...</p>}
          {logState === "error" && <p className="mt-4 text-sm text-rose-700">Could not load logs.</p>}
          {logState === "ready" && logs.length === 0 && (
            <p className="mt-4 text-sm text-slate-600">No logs match this ticket and filter.</p>
          )}
          {logState === "ready" && logs.length > 0 && (
            <ul className="mt-4 space-y-3">
              {logs.map((log) => (
                <li key={log.id} className="rounded-lg border border-slate-200 p-3">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className={`rounded px-2 py-0.5 font-medium ${LEVEL_CLASS[log.level] || "bg-slate-100"}`}>
                      {log.level}
                    </span>
                    <span className="font-medium text-slate-700">{log.service}</span>
                    {log.error_code && <span className="text-slate-500">{log.error_code}</span>}
                    <span className="text-slate-400">{new Date(log.timestamp).toLocaleString()}</span>
                  </div>
                  <p className="mt-2 text-sm text-slate-800">{log.message}</p>
                  {log.stack_trace && (
                    <button
                      type="button"
                      onClick={() => setOpenTrace(openTrace === log.id ? null : log.id)}
                      className="mt-2 text-xs font-medium text-indigo-600"
                    >
                      {openTrace === log.id ? "Hide stack trace" : "Show stack trace"}
                    </button>
                  )}
                  {openTrace === log.id && (
                    <pre className="mt-2 overflow-x-auto rounded bg-slate-900 p-3 text-xs text-slate-100">
                      {log.stack_trace}
                    </pre>
                  )}
                </li>
              ))}
            </ul>
          )}

          <form onSubmit={handleIngest} className="mt-6 space-y-2 border-t border-slate-100 pt-4">
            <label className="block text-sm font-medium text-slate-900" htmlFor="log-json">
              Paste JSON logs
            </label>
            <textarea
              id="log-json"
              value={rawLogs}
              onChange={(event) => setRawLogs(event.target.value)}
              rows={5}
              placeholder='[{"timestamp":"2026-12-04T14:31:14.920Z","level":"ERROR","service":"session-service","error_code":"ERR_REDIS_TIMEOUT","message":"Timeout reading from socket","stack_trace":null}]'
              className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs"
            />
            {ingestError && <p className="text-sm text-rose-700">{ingestError}</p>}
            <button
              type="submit"
              disabled={ingesting}
              className="rounded-lg bg-slate-900 px-3 py-2 text-sm font-semibold text-white disabled:opacity-60"
            >
              {ingesting ? "Saving..." : "Attach logs"}
            </button>
          </form>
        </section>

        <section className="lg:col-span-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <h2 className="text-base font-semibold text-slate-900">AI Resolution Panel</h2>
            <span className="rounded-md bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700">
              Groq + pgvector RAG
            </span>
          </div>
          <button
            type="button"
            onClick={handleRunInvestigation}
            disabled={running}
            className="mt-4 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-semibold text-white disabled:opacity-60"
          >
            {running ? "Investigating..." : investigation ? "Run again" : "Run investigation"}
          </button>
          {runError && <p className="mt-3 text-sm text-rose-700">{runError}</p>}
          {investigationState === "loading" && <p className="mt-4 text-sm text-slate-500">Loading diagnosis...</p>}
          {investigationState === "error" && (
            <p className="mt-4 text-sm text-rose-700">Could not load the investigation.</p>
          )}
          {investigationState === "empty" && !running && (
            <p className="mt-4 text-sm text-slate-500">No diagnosis yet. Run an investigation to fill this panel.</p>
          )}
          {investigation && investigation.status === "failed" && (
            <p className="mt-4 text-sm text-rose-700">{investigation.error_message || "Investigation failed."}</p>
          )}
          {investigation && investigation.status === "completed" && (
            <div className="mt-4 space-y-4 text-sm text-slate-700">
              <p>
                <span className="font-medium text-slate-900">Hypothesis. </span>
                {investigation.triage_result?.hypothesis}
              </p>
              <p>
                <span className="font-medium text-slate-900">Root cause. </span>
                {investigation.root_cause}
              </p>
              <p>{investigation.summary}</p>
              <p className="text-xs text-slate-500">
                Confidence {Math.round((investigation.confidence || 0) * 100)}% · {investigation.matched_log_ids.length}{" "}
                logs · {investigation.matched_kb_ids.length} runbooks
              </p>
              {investigation.remediation_steps?.length > 0 && (
                <ol className="list-decimal space-y-1 pl-5">
                  {investigation.remediation_steps.map((step) => (
                    <li key={step.order}>{step.action}</li>
                  ))}
                </ol>
              )}
              <blockquote className="rounded-lg bg-slate-50 p-3 text-slate-800">
                {investigation.customer_response}
              </blockquote>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
