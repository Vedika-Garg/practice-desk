import { fetchJson, TemporaryError } from "./api";
import { useEffect, useState, useRef } from "react";
type Doc = {
  id: string;
  filename: string;
  status: string;
  stage: string;
  attempts: number;
  error: string | null;
  size: number;
};
type Proof = {
  page: number;
  document_id: string;
  anchor: string;
  method: string;
  bbox: number[] | null;
};
type Citation = {
  id: string;
  document_id: string;
  filename: string;
  passage: string;
  page: number;
  heading: string;
  evidence: Proof;
};
type Reply = {
  answer: string;
  citations: Citation[];
  cache: string;
  index_version: number;
  model: string;
  lexical_only: boolean;
};
type Data = {
  pages: {
    transcription: string;
    lines: { text: string; method: string; bbox: number[] | null }[];
  }[];
  warnings: {
    message: string;
    evidence: Proof;
    printed?: string;
    calculated?: string;
    difference?: string;
  }[];
  evidence: Record<string, Proof>;
  line_items: Record<string, string>[];
  register_rows: Record<string, unknown>[];
  reconciliation: unknown;
};
async function request<T>(url: string, body?: FormData | object): Promise<T> {
  const form = body instanceof FormData;
  return fetchJson<T>("/api" + url, {
    method: body ? "POST" : "GET",
    headers: form
      ? { "X-Desk": "1" }
      : { "X-Desk": "1", "Content-Type": "application/json" },
    body: form ? body : JSON.stringify(body),
  });
}

function Viewer({
  root,
  doc,
  initial,
  staff,
  close,
}: {
  root: string;
  doc: Doc;
  initial?: Proof;
  staff: boolean;
  close: () => void;
}) {
  const path = root + "/documents/" + doc.id;
  const [data, set] = useState<Data>();
  const [error, report] = useState("");
  const [page, go] = useState(initial?.page || 1);
  const [proof, highlight] = useState(initial);
  const [tab, choose] = useState("Transcript");
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
    if (staff)
      request<Data>(path + "/extraction")
        .then(set)
        .catch((e) => report(e.message));
  }, []);
  function show(p: Proof) {
    highlight(p);
    go(p.page);
  }
  const box = proof?.bbox;
  const active = data?.pages[page - 1];
  const { pages, evidence, line_items, warnings, register_rows, ...fields } =
    data || {};
  return (
    <dialog
      ref={dialog}
      onClose={close}
      className="m-auto w-[96vw] max-w-[1500px] rounded-xl backdrop:bg-slate-950/60"
    >
      <div className="p-4 border-b border-slate-200 flex gap-4 items-center">
        <b className="mr-auto break-all">{doc.filename}</b>
        {staff && (
          <a
            className="text-teal-800 underline"
            href={"/api" + path + "/extraction?download=true"}
          >
            Export JSON
          </a>
        )}
        <button onClick={() => dialog.current?.close()}>Close</button>
      </div>
      <div className="grid lg:grid-cols-2">
        <div className="bg-slate-100 p-4 overflow-auto max-h-[75vh]">
          <div className="flex justify-between items-center mb-3">
            <button
              disabled={!data || page <= 1}
              onClick={() => {
                go(page - 1);
                highlight(undefined);
              }}
            >
              Previous
            </button>
            <span>
              Page {page} {data && "of " + data.pages.length}
            </span>
            <button
              disabled={!data || page >= data.pages.length}
              onClick={() => {
                go(page + 1);
                highlight(undefined);
              }}
            >
              Next
            </button>
          </div>
          <div className="relative">
            <img
              className="w-full"
              src={"/api" + path + "/pages/" + page}
              alt={"Original page " + page}
            />
            {box && (
              <div
                data-testid="highlight"
                className="absolute border-2 border-orange-600 bg-amber-300/30 pointer-events-none"
                style={{
                  left: box[0] * 100 + "%",
                  top: box[1] * 100 + "%",
                  width: (box[2] - box[0]) * 100 + "%",
                  height: (box[3] - box[1]) * 100 + "%",
                }}
              />
            )}
          </div>
        </div>
        <div className="p-5 min-w-0 max-h-[75vh] overflow-auto">
          {proof && (
            <blockquote className="bg-amber-50 p-4 mb-4 whitespace-pre-wrap">
              <strong>
                Page {proof.page} · {proof.method} {box ? "" : "· text anchor"}
              </strong>
              <br />
              {proof.anchor}
            </blockquote>
          )}
          {error && <p role="alert">{error}</p>}
          {data && active && (
            <>
              <div className="flex gap-2 flex-wrap mb-4">
                {["Transcript", "Fields", "Rows", "Review"].map((t) => (
                  <button
                    key={t}
                    className={"text-sm " + (tab === t ? "" : "bg-slate-500")}
                    onClick={() => choose(t)}
                  >
                    {t}
                    {t === "Review" ? " (" + data.warnings.length + ")" : ""}
                  </button>
                ))}
              </div>
              {tab === "Transcript" &&
                active.lines.map((l, i) => (
                  <button
                    key={i}
                    className="text-left w-full text-sm bg-white text-slate-800 hover:bg-teal-50 px-1 py-1.5 rounded-none border-b border-slate-100"
                    onClick={() =>
                      show({ ...l, anchor: l.text, page, document_id: doc.id })
                    }
                  >
                    {l.method === "handwritten" && (
                      <b className="text-teal-700">Handwritten · </b>
                    )}
                    {l.text}
                  </button>
                ))}
              {tab === "Fields" && (
                <>
                  <div className="flex gap-2 flex-wrap">
                    {Object.entries(data.evidence)
                      .filter(
                        ([k]) =>
                          !k.match(/^(line_items|register_rows|warnings)/),
                      )
                      .map(([k, p]) => (
                        <button
                          className="text-xs"
                          key={k}
                          onClick={() => show(p)}
                        >
                          {k}
                        </button>
                      ))}
                  </div>
                  <pre className="mt-4 whitespace-pre-wrap text-sm">
                    {JSON.stringify(fields, null, 2)}
                  </pre>
                </>
              )}
              {tab === "Rows" && (
                <div className="overflow-auto">
                  {data.line_items.length > 0 && (
                    <table className="text-sm text-left">
                      <thead>
                        <tr>
                          {["Item", "Qty", "Unit", "Price", "Amount"].map(
                            (s) => (
                              <th className="p-2" key={s}>
                                {s}
                              </th>
                            ),
                          )}
                        </tr>
                      </thead>
                      <tbody>
                        {data.line_items.map((r, i) => (
                          <tr key={i} className="border-b border-slate-200">
                            <td>
                              <button
                                className="bg-transparent text-teal-800 hover:bg-teal-50 text-left px-1"
                                onClick={() =>
                                  show(data.evidence["line_items." + i])
                                }
                              >
                                {r.description}
                              </button>
                            </td>
                            {["quantity", "unit", "unit_price", "amount"].map(
                              (k) => (
                                <td className="p-2" key={k}>
                                  {r[k] ?? "—"}
                                </td>
                              ),
                            )}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                  {data.register_rows.map((r, i) => (
                    <button
                      className="block w-full text-left rounded-none bg-white text-slate-800 hover:bg-teal-50 border-b border-slate-100"
                      key={i}
                      onClick={() => show(data.evidence["register_rows." + i])}
                    >
                      {String(
                        r.text || data.evidence["register_rows." + i].anchor,
                      )}
                    </button>
                  ))}
                  {!data.register_rows.length && !data.line_items.length && (
                    <p>No structured rows.</p>
                  )}
                </div>
              )}
              {tab === "Review" &&
                (data.warnings.length ? (
                  data.warnings.map((w, i) => (
                    <button
                      className="block text-left bg-amber-50 hover:bg-amber-100 text-amber-950 w-full mb-2"
                      key={i}
                      onClick={() => show(w.evidence)}
                    >
                      Page {w.evidence.page} · {w.message}
                      {w.printed && (
                        <div>
                          Printed {w.printed} · Calculated {w.calculated} ·
                          Difference {w.difference}
                        </div>
                      )}
                    </button>
                  ))
                ) : (
                  <p>No warnings.</p>
                ))}
            </>
          )}
        </div>
      </div>
    </dialog>
  );
}

export default function Desk({
  allowSimulation,
  root,
  name,
  role,
}: {
  allowSimulation: boolean;
  root: string;
  name: string;
  role: string;
}) {
  const [offline, connectionLost] = useState(false);
  const [docs, set] = useState<Doc[]>([]);
  const [error, report] = useState("");
  const [notice, notify] = useState("");
  const [view, open] = useState<{ doc: Doc; initial?: Proof }>();
  const [filter, select] = useState("");
  const [turns, update] = useState<{ question: string; response: Reply }[]>([]);
  const [busy, wait] = useState(false);
  const [uploading, pending] = useState(false);
  const [inject, toggle] = useState(false);
  const [conversation] = useState(() => crypto.randomUUID());
  const staff = role !== "client_user";
  const ready = docs.filter((d) => d.status === "Ready");
  const path = root + "/documents";
  async function reload() {
    const list = await request<Doc[]>(path);
    set(list);
  }
  useEffect(() => {
    let active = true;
    let timer: number;
    async function poll() {
      try {
        const list = await request<Doc[]>(path);
        if (active) {
          set(list);
          connectionLost(false);
        }
      } catch (e) {
        if (active) {
          if (e instanceof TemporaryError) {
            connectionLost(true);
            return;
          }
          connectionLost(false);
          set([]);
          open(undefined);
          update([]);
          report((e as Error).message);
        }
      } finally {
        if (active) timer = window.setTimeout(poll, 2500);
      }
    }
    poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, []);
  async function upload(files: File[]) {
    if (!files.length) return;
    pending(true);
    report("");
    notify("");
    const messages: string[] = [];
    try {
      for (let i = 0; i < files.length; i += 10) {
        const body = new FormData();
        for (const f of files.slice(i, i + 10)) {
          if (f.size > 20 * 1024 * 1024)
            messages.push(f.name + " exceeds 20 MiB");
          else body.append("files", f);
        }
        if (!body.has("files")) continue;
        const results = await request<
          { duplicate?: boolean; error?: string; filename: string }[]
        >(path + "?inject=" + inject, body);
        for (const r of results)
          messages.push(
            r.filename +
              " · " +
              (r.error || (r.duplicate ? "Already uploaded" : "Queued")),
          );
        await reload();
      }
    } catch (e) {
      report((e as Error).message);
    } finally {
      notify(messages.join(" / "));
      pending(false);
      toggle(false);
    }
  }
  return (
    <div className="space-y-4">
      {offline && <p role="status">Reconnecting to Practice Desk. Document status may be out of date.</p>}
      {error && (
        <p role="alert" className="text-red-800 bg-red-50 p-3">
          {error}
        </p>
      )}
      <div className="grid lg:grid-cols-2 gap-4">
        <section className="min-w-0">
          <div className="flex justify-between gap-2 items-baseline">
            <h2>Documents</h2>
            <span className="text-sm text-slate-500">
              {ready.length} ready · {docs.length} total
            </span>
          </div>
          <label
            className="p-4 rounded-lg bg-teal-50 border border-dashed border-teal-500 cursor-pointer"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              if (!uploading) upload(Array.from(e.dataTransfer.files));
            }}
          >
            <span className="font-semibold text-teal-900">
              {uploading ? "Uploading…" : "Choose or drop files for " + name}
            </span>
            <span className="text-xs text-slate-600">
              PDF, PNG or JPEG · 20 MiB per file · Synthetic data only
            </span>
            <input
              className="sr-only"
              type="file"
              multiple
              disabled={uploading}
              accept="application/pdf,image/png,image/jpeg"
              onChange={(e) => {
                upload(Array.from(e.target.files || []));
                e.target.value = "";
              }}
            />
          </label>
          {allowSimulation && ["owner", "admin"].includes(role) && (
            <label className="flex items-center text-xs mt-3 text-slate-600">
              <input
                className="w-auto"
                type="checkbox"
                checked={inject}
                onChange={(e) => toggle(e.target.checked)}
              />
              Simulate one temporary failure (demo mode)
            </label>
          )}
          {notice && (
            <p role="status" className="text-teal-900 text-sm mt-3 break-words">
              {notice}
            </p>
          )}
          <div className="max-h-[520px] overflow-auto mt-4">
            {docs.map((d) => (
              <div key={d.id} className="py-3 border-t border-slate-200">
                <div className="flex gap-2 items-center">
                  <div className="min-w-0 mr-auto">
                    <p className="font-medium truncate" title={d.filename}>
                      {d.filename}
                    </p>
                    <p className="text-xs text-slate-500">
                      {Math.ceil(d.size / 1024)} KB · {d.id.slice(0, 8)}
                    </p>
                  </div>
                  <span
                    className={
                      "text-xs font-medium rounded-full px-2.5 py-1 " +
                      (d.status === "Failed"
                        ? "bg-red-50 text-red-800"
                        : d.status === "Ready"
                          ? "bg-teal-50 text-teal-800"
                          : "bg-amber-50 text-amber-900")
                    }
                  >
                    {d.status}
                  </span>
                  {staff && d.status === "Ready" && (
                    <button
                      className="text-xs"
                      onClick={() => open({ doc: d })}
                    >
                      Inspect
                    </button>
                  )}
                  {staff && d.status === "Failed" && (
                    <button
                      onClick={() =>
                        request(path + "/" + d.id + "/retry", {})
                          .then(reload)
                          .catch((e) => report(e.message))
                      }
                    >
                      Retry
                    </button>
                  )}
                </div>
                {d.status !== "Ready" && (
                  <p className="text-xs mt-1 text-slate-600">
                    {d.stage} · attempt {d.attempts} of 3{" "}
                    {d.error && " · " + d.error}
                  </p>
                )}
              </div>
            ))}
          </div>
        </section>
        <section className="min-w-0">
          <h2>Ask {name}</h2>
          <select
            aria-label="Search scope"
            value={filter}
            disabled={busy}
            onChange={(e) => select(e.target.value)}
          >
            <option value="">All ready documents</option>
            {ready.map((d) => (
              <option key={d.id} value={d.id}>
                {d.filename} · {d.id.slice(0, 8)}
              </option>
            ))}
          </select>
          <form
            className="flex mt-3"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const question = String(
                new FormData(form).get("question"),
              ).trim();
              if (!question || busy) return;
              report("");
              wait(true);
              try {
                const response = await request<Reply>(root + "/chat", {
                  question,
                  conversation,
                  document_id: filter || null,
                });
                update((old) => [{ question, response }, ...old]);
                form.reset();
              } catch (e) {
                report((e as Error).message);
              } finally {
                wait(false);
              }
            }}
          >
            <input
              name="question"
              required
              minLength={2}
              maxLength={600}
              placeholder="Ask about these documents"
              aria-label="Question"
            />
            <button disabled={!ready.length || busy}>
              {busy ? "Searching…" : "Ask"}
            </button>
          </form>
          {!turns.length && (
            <p className="text-sm text-slate-500 mt-5">
              {ready.length
                ? "Answers link to the source page. Check flagged readings against the original."
                : "Chat opens when the first document is ready."}
            </p>
          )}
          <div aria-live="polite" className="max-h-[600px] overflow-auto">
            {turns.map(({ question, response: r }, i) => (
              <article key={i} className="mt-5 space-y-3 text-sm break-words">
                <p className="text-slate-500">{question}</p>
                <p className="whitespace-pre-wrap font-medium">{r.answer}</p>
                <p className="text-xs text-slate-500">
                  Cache {r.cache} · Index v{r.index_version} ·{" "}
                  {r.lexical_only ? "Lexical fallback" : r.model}
                </p>
                {r.citations.map((c) => (
                  <button
                    key={c.id}
                    className="block w-full text-left bg-slate-50 hover:bg-slate-100 border border-slate-200 text-slate-700 text-sm font-normal"
                    onClick={() => {
                      const doc = ready.find((d) => d.id === c.document_id);
                      if (doc) open({ doc, initial: c.evidence });
                    }}
                  >
                    <strong className="block text-teal-800">
                      {c.filename} · Page {c.page} ↗
                    </strong>
                    <span className="text-xs block my-1 text-slate-500">
                      {c.heading}
                    </span>
                    {c.passage}
                  </button>
                ))}
              </article>
            ))}
          </div>
        </section>
      </div>
      {view && (
        <Viewer
          {...view}
          staff={staff}
          root={root}
          close={() => open(undefined)}
        />
      )}
    </div>
  );
}
