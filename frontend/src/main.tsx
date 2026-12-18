import { fetchJson } from "./api";
import { useEffect, useState, FormEvent } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import Desk from "./Desk";

type Client = { id: string; name: string };
type Firm = Client & { role: string };
type Profile = { demo_failure: boolean; email: string; firms: Firm[] };
type Member = { id: string; email: string; role: string; clients: string[] };

async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  return fetchJson<T>("/api" + path, {
    method,
    headers: { "Content-Type": "application/json", "X-Desk": "1" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}
function submit(
  action: (data: Record<string, string>) => Promise<void>,
  report: (msg: string) => void,
) {
  return async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    if (form.inert) return;
    form.inert = true;
    report("");
    try {
      await action(
        Object.fromEntries(new FormData(form)) as Record<string, string>,
      );
      form.reset();
    } catch (err) {
      report((err as Error).message);
    } finally {
      form.inert = false;
    }
  };
}
function App() {
  const [profile, setProfile] = useState<Profile | null>();
  const [firmId, choose] = useState("");
  const [error, report] = useState("");
  const [register, toggle] = useState(false);
  async function refresh(prefer = "") {
    const p = await api<Profile>("/me");
    choose(prefer || p.firms[0]?.id || "");
    setProfile(p);
  }
  useEffect(() => {
    refresh().catch(() => setProfile(null));
  }, []);
  const firm = profile?.firms.find((f) => f.id === firmId);
  if (profile === undefined)
    return <p className="p-8">Opening Practice Desk…</p>;
  return (
    <>
      <header className="bg-slate-900 text-white">
        <div className="max-w-6xl m-auto px-6 py-4 flex flex-wrap items-center gap-4">
          <b className="mr-auto text-xl tracking-tight">
            <span className="text-teal-300">▥</span> Practice Desk
          </b>
          {profile && (
            <>
              <span className="text-sm">{profile.email}</span>
              <button
                onClick={() =>
                  api("/logout", "POST")
                    .then(() => {
                      setProfile(null);
                      report("");
                    })
                    .catch((e) => report(e.message))
                }
              >
                Sign out
              </button>
            </>
          )}
        </div>
      </header>
      <main
        className={
          "mx-auto p-6 space-y-5 " + (profile ? "max-w-6xl" : "max-w-md mt-16")
        }
      >
        {error && (
          <p role="alert" className="bg-red-50 text-red-800 p-3">
            {error}
          </p>
        )}
        {!profile ? (
          <section>
            <h1 className="mb-6">
              {register ? "Create an account" : "Welcome back"}
            </h1>
            <form
              onSubmit={submit(async (data) => {
                await api(register ? "/signup" : "/login", "POST", data);
                await refresh();
              }, report)}
            >
              <label>
                Email
                <input type="email" name="email" required />
              </label>
              <label>
                Password
                <input
                  type="password"
                  name="password"
                  minLength={10}
                  required
                  placeholder="At least 10 characters"
                />
              </label>
              <button>{register ? "Create account" : "Sign in"}</button>
            </form>
            <button
              className="bg-transparent hover:bg-slate-50 text-teal-800 w-full mt-3"
              onClick={() => {
                toggle(!register);
                report("");
              }}
            >
              {register ? "Already registered? Sign in" : "Create an account"}
            </button>
          </section>
        ) : (
          <>
            <h1>Practices</h1>
            {firm && (
              <label>
                Active practice · {firm.role}
                <select
                  value={firm.id}
                  onChange={(e) => {
                    choose(e.target.value);
                    report("");
                  }}
                >
                  {profile.firms.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {firm && <Practice key={firm.id} firm={firm} allowSimulation={profile.demo_failure} />}
            <details open={!firm}>
              <summary className="cursor-pointer font-medium text-teal-800 mb-4">
                Create or join a practice
              </summary>
              <div className="grid md:grid-cols-2 gap-4">
                <section>
                  <h2>Start a practice</h2>
                  <form
                    onSubmit={submit(async (data) => {
                      const f = await api<Firm>("/firms", "POST", data);
                      await refresh(f.id);
                    }, report)}
                  >
                    <input
                      name="name"
                      aria-label="Practice name"
                      placeholder="Practice name"
                      required
                    />
                    <button>Create practice</button>
                  </form>
                </section>
                <section>
                  <h2>Join by invitation</h2>
                  <form
                    onSubmit={submit(async (data) => {
                      const m = await api<{ firm_id: string }>(
                        "/accept",
                        "POST",
                        data,
                      );
                      await refresh(m.firm_id);
                    }, report)}
                  >
                    <input
                      name="token"
                      aria-label="Invitation code"
                      placeholder="Private invitation code"
                      required
                    />
                    <button>Join practice</button>
                  </form>
                </section>
              </div>
            </details>
          </>
        )}
      </main>
    </>
  );
}

function Practice({ firm, allowSimulation }: { firm: Firm; allowSimulation: boolean }) {
  const path = "/firms/" + firm.id;
  const manager = ["owner", "admin"].includes(firm.role);
  const [clients, setClients] = useState<Client[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [id, select] = useState("");
  const [error, report] = useState("");
  const [code, setCode] = useState("");
  const [role, changeRole] = useState("accountant");
  async function load(prefer = "") {
    const [list, people] = await Promise.all([
      api<Client[]>(path + "/clients"),
      manager ? api<Member[]>(path + "/members") : Promise.resolve([]),
    ]);
    report("");
    setClients(list);
    select(prefer || list[0]?.id || "");
    setMembers(people);
  }
  useEffect(() => {
    load().catch((e) => report(e.message));
  }, []);
  const current = clients.find((c) => c.id === id);
  return (
    <div className="space-y-5">
      {error && (
        <p role="alert" className="text-red-800">
          {error}
        </p>
      )}
      <section>
        <h2>Client workspaces</h2>
        <div className="grid md:grid-cols-2 gap-4 items-end">
          <label>
            Active client
            <select
              value={id}
              onChange={(e) => {
                select(e.target.value);
                setCode("");
              }}
              disabled={!clients.length}
            >
              {!clients.length && <option>No accessible clients</option>}
              {clients.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          {manager && (
            <form
              className="flex"
              onSubmit={submit(async (data) => {
                const c = await api<Client>(path + "/clients", "POST", data);
                await load(c.id);
              }, report)}
            >
              <input
                aria-label="New client"
                name="name"
                placeholder="New client name"
                required
              />
              <button className="shrink-0">Add client</button>
            </form>
          )}
        </div>
      </section>
      {current && (
        <Desk
          allowSimulation={allowSimulation}
          key={current.id}
          root={path + "/clients/" + current.id}
          name={current.name}
          role={firm.role}
        />
      )}
      {manager && (
        <div className="grid md:grid-cols-5 gap-4">
          <section className="md:col-span-3">
            <h2>Members</h2>
            {members.map((m) => {
              const assigned = m.clients.includes(id);
              const all = ["admin", "owner"].includes(m.role);
              return (
                <div
                  key={m.id}
                  className="flex flex-wrap gap-2 items-center border-t border-slate-100 py-3"
                >
                  <div className="mr-auto break-all">
                    {m.email}
                    <div className="text-sm text-slate-500">
                      {m.role} ·{" "}
                      {all ? "All clients" : m.clients.length + " assigned"}
                    </div>
                  </div>
                  {!all && current && (
                    <button
                      disabled={
                        m.role === "client_user" &&
                        !assigned &&
                        m.clients.length > 0
                      }
                      onClick={async () => {
                        try {
                          await api(
                            path + "/clients/" + id + "/members/" + m.id,
                            assigned ? "DELETE" : "PUT",
                          );
                          await load(id);
                        } catch (e) {
                          report((e as Error).message);
                        }
                      }}
                    >
                      {assigned ? "Revoke" : "Assign"} · {current.name}
                    </button>
                  )}
                </div>
              );
            })}
            <button
              className="mt-2 text-sm"
              onClick={() => load(id).catch((e) => report(e.message))}
            >
              Refresh members
            </button>
          </section>
          <section className="md:col-span-2">
            <h2>Invite a member</h2>
            <form
              onSubmit={submit(async (data) => {
                setCode("");
                const result = await api<{ token: string }>(
                  path + "/invitations",
                  "POST",
                  {
                    ...data,
                    role,
                    client_id: role === "admin" ? null : id || null,
                  },
                );
                setCode(result.token);
              }, report)}
            >
              <input
                type="email"
                name="email"
                placeholder="Member email"
                aria-label="Member email"
                required
              />
              <select
                aria-label="Role"
                value={role}
                onChange={(e) => changeRole(e.target.value)}
              >
                <option value="accountant">Accountant</option>
                <option value="client_user">Client user</option>
                {firm.role === "owner" && (
                  <option value="admin">Administrator</option>
                )}
              </select>
              <p className="text-sm">
                {role === "admin"
                  ? "All clients"
                  : current?.name || "No assignment"}
              </p>
              <button disabled={role === "client_user" && !id}>
                Generate invitation
              </button>
            </form>
            {code && (
              <p className="mt-4 text-sm">
                Share privately with the invitee. Valid for 24 hours.
                <code className="block break-all p-3 bg-teal-50">{code}</code>
              </p>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
