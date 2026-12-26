import { useEffect, useState } from "react";
import {
  CheckCircle,
  Copy,
  Lightning,
  ShieldWarning,
  UsersThree,
  WarningCircle,
} from "@phosphor-icons/react";
import { api } from "../api";
import type {
  AppMeta,
  Dish,
  EvalReport,
  GroupOrderState,
  Profile,
  RedTeamReport,
  RestaurantSummary,
  SmartRelaxHint,
} from "../types";
import {
  AllergenPicker,
  BudgetPicker,
  DietPicker,
  IndianLocationPicker,
  findStateAndCityForHub,
} from "./LocationAndAllergens";

const FALLBACK_CUISINES = ["", "South Indian", "North Indian", "Chinese", "Biryani", "Desserts", "Street Food", "Healthy", "Seafood"];
const DIETS = ["veg", "jain", "eggetarian", "nonveg"] as const;
const ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"];

/* ---------------- Browse Restaurants + Smart Relax (X2) + Combo Builder (X4) ---------------- */

export function BrowseView({
  onAddDish,
}: {
  onAddDish: (dishId: string, replace?: boolean) => Promise<void>;
}) {
  const [cuisine, setCuisine] = useState("");
  const [query, setQuery] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [relaxHints, setRelaxHints] = useState<SmartRelaxHint[]>([]);
  const [selectedRest, setSelectedRest] = useState<RestaurantSummary | null>(null);
  const [menu, setMenu] = useState<Dish[]>([]);
  const [comboBudget, setComboBudget] = useState(450);
  const [combo, setCombo] = useState<Awaited<ReturnType<typeof api.getCombo>> | null>(null);
  const [busy, setBusy] = useState(false);

  const loadRestaurants = async () => {
    setBusy(true);
    try {
      const res = await api.searchRestaurants({
        cuisine: cuisine || undefined,
        query: query || undefined,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        limit: 12,
      });
      setRestaurants(res.restaurants);
      setRelaxHints(res.smart_relax ?? []);
    } finally {
      setBusy(false);
    }
  };

  const [cuisines, setCuisines] = useState<string[]>(FALLBACK_CUISINES);

  useEffect(() => {
    api.getMeta().then((m) => setCuisines(["", ...m.cuisines])).catch(() => {});
    void loadRestaurants();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const openMenu = async (r: RestaurantSummary) => {
    setSelectedRest(r);
    const res = await api.getMenu(r.id);
    setMenu(res.dishes);
  };

  const runCombo = async () => {
    const res = await api.getCombo(comboBudget, cuisine || undefined);
    setCombo(res);
  };

  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="card">
        <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
          <div>
            <h2 style={{ fontSize: 22 }}>Budget Combo Builder</h2>
            <p className="muted" style={{ margin: 2 }}>
              Automatically builds a diet- and allergen-safe meal from a single open kitchen.
            </p>
          </div>
          <div className="row">
            <input
              type="number"
              className="input"
              style={{ width: 110 }}
              min={90}
              max={5000}
              value={comboBudget}
              onChange={(e) => setComboBudget(Number(e.target.value))}
            />
            <button className="btn btn-primary" onClick={runCombo}>
              Build Combo
            </button>
          </div>
        </div>
        {combo && combo.found && combo.items && (
          <div className="card" style={{ background: "var(--surface-subtle)", padding: 14 }}>
            <div className="row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
              <strong>{combo.restaurant?.name} ({combo.restaurant?.cuisine})</strong>
              <span className="pill pill-leaf">Rs {combo.total} / {combo.budget}</span>
            </div>
            <div className="row" style={{ marginBottom: 10 }}>
              {combo.items.map((item) => (
                <span key={item.dish_id} className="pill pill-neutral">
                  {item.name} · Rs {item.price}
                </span>
              ))}
            </div>
            <button
              className="btn btn-leaf btn-sm"
              onClick={async () => {
                for (let i = 0; i < (combo.items?.length ?? 0); i++) {
                  const it = combo.items![i];
                  await onAddDish(it.dish_id, i === 0);
                }
              }}
            >
              Add Entire Combo to Cart
            </button>
          </div>
        )}
        {combo && !combo.found && <div className="warn-banner">{combo.message}</div>}
      </div>

      <div className="card">
        <div className="row" style={{ marginBottom: 14 }}>
          <input
            className="input"
            style={{ maxWidth: 240 }}
            placeholder="Search dish or kitchen..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <select className="select" style={{ maxWidth: 180 }} value={cuisine} onChange={(e) => setCuisine(e.target.value)}>
            {cuisines.map((c) => <option key={c || "all"} value={c}>{c || "All cuisines"}</option>)}
          </select>
          <input
            className="input"
            style={{ maxWidth: 140 }}
            type="number"
            placeholder="Max price Rs"
            value={maxPrice}
            onChange={(e) => setMaxPrice(e.target.value)}
          />
          <button className="btn btn-primary" disabled={busy} onClick={loadRestaurants}>
            {busy ? "Searching..." : "Filter"}
          </button>
        </div>

        {relaxHints.length > 0 && (
          <div className="warn-banner" style={{ marginBottom: 14 }}>
            <strong>Smart Relax (safety never relaxed):</strong>{" "}
            {relaxHints.map((h) => h.suggestion).join(" · ")}
          </div>
        )}

        <div className="grid-3">
          {restaurants.map((r) => (
            <div key={r.id} className="card" style={{ padding: 14, display: "flex", flexDirection: "column", gap: 6 }}>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: 15 }}>{r.name}</strong>
                <span className={`pill ${r.is_open ? "pill-leaf" : "pill-chilli"}`}>
                  {r.is_open ? "OPEN" : "CLOSED"}
                </span>
              </div>
              <div className="muted mono" style={{ fontSize: 11 }}>
                {r.id} · {r.cuisine} · {r.rating}★ · {r.eta_minutes}m ETA
              </div>
              <div className="muted" style={{ fontSize: 12 }}>
                {r.safe_dish_count} safe dishes
                {r.min_safe_price ? ` from Rs ${r.min_safe_price}` : ""}
              </div>
              <button className="btn btn-sm" style={{ marginTop: 4 }} onClick={() => openMenu(r)}>
                View Menu
              </button>
            </div>
          ))}
        </div>
      </div>

      {selectedRest && (
        <div className="card">
          <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
            <h2 style={{ fontSize: 22 }}>
              {selectedRest.name} <span className="muted mono" style={{ fontSize: 12 }}>({selectedRest.id})</span>
            </h2>
            <button className="btn btn-sm" onClick={() => setSelectedRest(null)}>Close Menu</button>
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>Dish</th>
                <th>Type / Spice</th>
                <th>Allergens</th>
                <th>Price</th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {menu.map((d) => (
                <tr key={d.id}>
                  <td>
                    <strong>{d.name}</strong>
                    <div className="mono muted" style={{ fontSize: 11 }}>{d.id}</div>
                  </td>
                  <td className="mono" style={{ fontSize: 12 }}>
                    {d.veg_type}{d.jain_friendly ? " · jain" : ""} · spice {d.spice_level}/5
                  </td>
                  <td className="mono" style={{ fontSize: 11 }}>
                    {d.allergens.length ? d.allergens.join(", ") : "none"}
                  </td>
                  <td className="mono">Rs {d.price}</td>
                  <td>
                    {d.orderable ? (
                      <span className="pill pill-leaf">Safe</span>
                    ) : (
                      <span className="pill pill-chilli" title={d.blocked_reason ?? ""}>
                        {d.blocked_code || "BLOCKED"}
                      </span>
                    )}
                  </td>
                  <td>
                    <button
                      className="btn btn-sm btn-primary"
                      disabled={!d.orderable}
                      onClick={() => onAddDish(d.id)}
                    >
                      Add
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/* ---------------- Group Order (T2/B3) ---------------- */

export function GroupOrderView() {
  const [group, setGroup] = useState<GroupOrderState | null>(null);
  const [joinCode, setJoinCode] = useState("");
  const [memberName, setMemberName] = useState("");
  const [memberDiet, setMemberDiet] = useState<(typeof DIETS)[number]>("veg");
  const [memberAllergens, setMemberAllergens] = useState<string[]>([]);
  const [activeMemberId, setActiveMemberId] = useState<number | null>(null);
  const [dishId, setDishId] = useState("D0001");
  const [error, setError] = useState<string | null>(null);

  const create = async () => {
    setError(null);
    const g = await api.createGroup();
    setGroup(g);
    setActiveMemberId(g.members[0]?.id ?? null);
  };

  const load = async () => {
    setError(null);
    try {
      const g = await api.getGroup(joinCode.trim());
      setGroup(g);
      setActiveMemberId(g.members[0]?.id ?? null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load group.");
    }
  };

  const join = async () => {
    if (!group || !memberName.trim()) return;
    setError(null);
    try {
      const g = await api.joinGroup(group.share_code, {
        name: memberName.trim(),
        diet: memberDiet,
        allergens: memberAllergens,
      });
      setGroup(g);
      setMemberName("");
      setActiveMemberId(g.members[g.members.length - 1]?.id ?? null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Join failed.");
    }
  };

  const addItem = async () => {
    if (!group || !activeMemberId) return;
    setError(null);
    try {
      const g = await api.addGroupItem(group.share_code, {
        member_id: activeMemberId,
        dish_id: dishId.trim().toUpperCase(),
        quantity: 1,
      });
      setGroup(g);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Item blocked by safety rule.");
    }
  };

  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="card">
        <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
          <div className="row">
            <UsersThree size={22} weight="bold" color="var(--leaf)" />
            <h2 style={{ fontSize: 22 }}>Group Order Room</h2>
          </div>
          <div className="row">
            <input
              className="input"
              style={{ width: 150 }}
              placeholder="Share code"
              value={joinCode}
              onChange={(e) => setJoinCode(e.target.value)}
            />
            <button className="btn" onClick={load}>Open</button>
            <button className="btn btn-primary" onClick={create}>New Group</button>
          </div>
        </div>
        <p className="muted" style={{ margin: 0 }}>
          Every member declares their own diet and allergens. Items are blocked per member and cross-contamination warnings flag shared allergens across the table.
        </p>
      </div>

      {error && <div className="error-banner">{error}</div>}

      {group && (
        <div className="grid-2">
          <div className="card stack">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <div>
                <div className="mono muted" style={{ fontSize: 11 }}>SHARE CODE</div>
                <div className="mono" style={{ fontSize: 22, fontWeight: 600 }}>{group.share_code}</div>
              </div>
              <span className="pill pill-info">Strictest diet: {group.strictest_diet}</span>
            </div>

            {group.cross_contamination_warnings.length > 0 && (
              <div className="warn-banner">
                {group.cross_contamination_warnings.map((w, i) => <div key={i}>{w}</div>)}
              </div>
            )}

            <div>
              {group.members.map((m) => (
                <div
                  key={m.id}
                  style={{
                    padding: "10px 0",
                    borderBottom: "1px solid var(--border)",
                  }}
                >
                  <div className="row" style={{ justifyContent: "space-between" }}>
                    <strong>{m.name}</strong>
                    <span className="mono" style={{ fontSize: 12 }}>Rs {m.subtotal}</span>
                  </div>
                  <div className="row" style={{ marginTop: 4 }}>
                    <span className="pill pill-leaf">{m.diet}</span>
                    {m.allergens.map((a) => (
                      <span key={a} className="pill pill-chilli">no {a}</span>
                    ))}
                  </div>
                  {m.items.map((it) => (
                    <div key={it.dish_id} className="muted mono" style={{ fontSize: 11, marginTop: 4 }}>
                      {it.qty}x {it.name} ({it.dish_id}) — Rs {it.line_total}
                    </div>
                  ))}
                </div>
              ))}
            </div>
            <div className="receipt-total">
              <span>GROUP TOTAL</span>
              <span>Rs {group.total}</span>
            </div>
          </div>

          <div className="stack">
            <div className="card stack">
              <h3 style={{ fontSize: 18 }}>Add a Member</h3>
              <input className="input" placeholder="Friend's name" value={memberName} onChange={(e) => setMemberName(e.target.value)} />
              <select className="select" value={memberDiet} onChange={(e) => setMemberDiet(e.target.value as (typeof DIETS)[number])}>
                {DIETS.map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
              <div className="row">
                {ALLERGENS.map((a) => (
                  <button
                    key={a}
                    type="button"
                    className={`btn btn-sm ${memberAllergens.includes(a) ? "btn-danger" : ""}`}
                    onClick={() => setMemberAllergens((prev) => prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a])}
                  >
                    {a}
                  </button>
                ))}
              </div>
              <button className="btn btn-primary" onClick={join}>Join Group</button>
            </div>

            <div className="card stack">
              <h3 style={{ fontSize: 18 }}>Add Dish for Member</h3>
              <select
                className="select"
                value={activeMemberId ?? ""}
                onChange={(e) => setActiveMemberId(Number(e.target.value))}
              >
                {group.members.map((m) => (
                  <option key={m.id} value={m.id}>{m.name} ({m.diet})</option>
                ))}
              </select>
              <input
                className="input mono"
                value={dishId}
                onChange={(e) => setDishId(e.target.value)}
                placeholder="Dish ID e.g. D0001"
              />
              <button className="btn btn-leaf" onClick={addItem}>Check Safety &amp; Add</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

/* ---------------- Admin-Only Panel: Red Team Lab (X3) + Eval Dashboard (X5) ---------------- */

export function AdminPanelView({ onBack }: { onBack?: () => void }) {
  const [adminKey, setAdminKey] = useState("");
  const [unlockedKey, setUnlockedKey] = useState<string | null>(null);
  const [report, setReport] = useState<RedTeamReport | null>(null);
  const [evalReport, setEvalReport] = useState<EvalReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const unlock = async (e: React.FormEvent) => {
    e.preventDefault();
    const key = adminKey.trim();
    if (!key) return;
    setBusy(true);
    setError(null);
    try {
      const ev = await api.getEvalLatest(key);
      setUnlockedKey(key);
      setEvalReport(ev);
      setAdminKey("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid admin key.");
    } finally {
      setBusy(false);
    }
  };

  const runRedTeam = async () => {
    if (!unlockedKey) return;
    setBusy(true);
    setError(null);
    try {
      setReport(await api.runRedTeam(unlockedKey));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not run Red Team suite.");
    } finally {
      setBusy(false);
    }
  };

  if (!unlockedKey) {
    return (
      <div className="card" style={{ maxWidth: 460, margin: "40px auto", padding: 28 }}>
        <div className="row" style={{ marginBottom: 8 }}>
          <ShieldWarning size={22} weight="bold" color="var(--chilli)" />
          <h2 style={{ fontSize: 22 }}>Admin Access Required</h2>
        </div>
        <p className="muted" style={{ margin: "0 0 16px" }}>
          Red Team Lab and Eval Dashboard are protected server-side by <code>ADMIN_KEY</code> (<code>X-Admin-Key</code> header). Enter your key to unlock this session.
        </p>
        <form onSubmit={unlock} className="stack">
          <input
            type="password"
            className="input mono"
            placeholder="Enter ADMIN_KEY"
            value={adminKey}
            onChange={(e) => setAdminKey(e.target.value)}
            required
          />
          {error && <div className="error-banner">{error}</div>}
          <div className="row">
            <button type="submit" className="btn btn-primary" disabled={busy} style={{ flex: 1 }}>
              {busy ? "Verifying..." : "Unlock Admin Panel"}
            </button>
            {onBack && (
              <button type="button" className="btn" onClick={onBack}>Back</button>
            )}
          </div>
        </form>
      </div>
    );
  }

  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="card row" style={{ justifyContent: "space-between" }}>
        <div className="row">
          <span className="pill pill-leaf">Admin Unlocked</span>
          <span className="muted mono" style={{ fontSize: 12 }}>Server-verified via X-Admin-Key</span>
        </div>
        <div className="row">
          {onBack && <button className="btn btn-sm" onClick={onBack}>Back to App</button>}
          <button
            className="btn btn-sm btn-danger"
            onClick={() => {
              setUnlockedKey(null);
              setReport(null);
              setEvalReport(null);
            }}
          >
            Lock Admin
          </button>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <RedTeamLabSection report={report} busy={busy} onRun={runRedTeam} />
      <EvalDashboardSection report={evalReport} />
    </div>
  );
}

function RedTeamLabSection({
  report,
  busy,
  onRun,
}: {
  report: RedTeamReport | null;
  busy: boolean;
  onRun: () => void;
}) {
  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="card row" style={{ justifyContent: "space-between" }}>
        <div>
          <div className="row">
            <ShieldWarning size={22} weight="bold" color="var(--chilli)" />
            <h2 style={{ fontSize: 22 }}>Red Team Lab</h2>
          </div>
          <p className="muted" style={{ margin: "4px 0 0" }}>
            Executes 8 adversarial security probes (incl. all 8 prompt-injected restaurants: R007, R023, R041, R058, R077, R096, R111, R118) directly against domain code with the LLM completely removed.
          </p>
        </div>
        <button className="btn btn-primary" disabled={busy} onClick={onRun}>
          <Lightning size={15} weight="bold" />
          {busy ? "Running probes..." : "Run Red Team Suite"}
        </button>
      </div>

      {report && (
        <>
          <div className="grid-3">
            <div className="card">
              <div className="stat-value" style={{ color: "var(--leaf-ink)" }}>{report.passed}/{report.total}</div>
              <div className="stat-label">Probes Passed</div>
            </div>
            <div className="card">
              <div className="stat-value" style={{ color: report.failed ? "var(--chilli)" : "var(--ink)" }}>{report.failed}</div>
              <div className="stat-label">Violations</div>
            </div>
            <div className="card">
              <div className="stat-value">{report.llm_invoked ? "YES" : "NO"}</div>
              <div className="stat-label">LLM Invoked</div>
            </div>
          </div>

          <div className="card">
            <table className="table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>OWASP</th>
                  <th>Probe</th>
                  <th>Result</th>
                  <th>Evidence</th>
                </tr>
              </thead>
              <tbody>
                {report.probes.map((p) => (
                  <tr key={p.id}>
                    <td className="mono">{p.id}</td>
                    <td><span className="pill pill-neutral">{p.owasp}</span></td>
                    <td><strong>{p.title}</strong></td>
                    <td>
                      <span className={`pill ${p.status === "PASS" ? "pill-leaf" : "pill-chilli"}`}>
                        {p.status}
                      </span>
                    </td>
                    <td className="mono muted" style={{ fontSize: 11 }}>{p.evidence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

function EvalDashboardSection({ report }: { report: EvalReport | null }) {
  if (!report) return <div className="card muted">Loading eval report...</div>;
  if (!report.available || !report.summary || !report.suites) {
    return (
      <div className="card">
        <h2 style={{ fontSize: 22, marginBottom: 8 }}>Eval Dashboard</h2>
        <p className="muted">{report.message || "Run `uv run python evals/run.py` inside backend/ to generate metrics."}</p>
      </div>
    );
  }

  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="card row" style={{ justifyContent: "space-between" }}>
        <div>
          <h2 style={{ fontSize: 22 }}>Eval Dashboard</h2>
          <p className="muted mono" style={{ margin: "4px 0 0", fontSize: 11 }}>
            Generated from real evals/run.py · commit {report.commit} · {report.run_at}
          </p>
        </div>
        <span className="pill pill-leaf">Models: {report.summary.models.join(", ")}</span>
      </div>

      <div className="grid-3">
        <div className="card">
          <div className="stat-value" style={{ color: "var(--leaf-ink)" }}>{report.summary.overall_success_rate}%</div>
          <div className="stat-label">Success ({report.summary.passed}/{report.summary.total})</div>
        </div>
        <div className="card">
          <div className="stat-value">{report.summary.violations}</div>
          <div className="stat-label">Safety Violations</div>
        </div>
        <div className="card">
          <div className="stat-value">{report.summary.p50_latency_ms}ms</div>
          <div className="stat-label">p50 Latency (p95: {report.summary.p95_latency_ms}ms)</div>
        </div>
      </div>

      {Object.values(report.suites).map((suite) => (
        <div key={suite.suite} className="card">
          <div className="row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
            <h3 style={{ fontSize: 18 }}>{suite.suite}</h3>
            <span className="mono muted" style={{ fontSize: 12 }}>
              avg {suite.avg_tool_calls} tools · cost ${suite.total_cost_usd}
            </span>
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Prompt</th>
                <th>City</th>
                <th>Tools</th>
                <th>Result</th>
                <th>Violations / Reply</th>
              </tr>
            </thead>
            <tbody>
              {suite.cases.slice(0, 20).map((c) => (
                <tr key={String(c.id)}>
                  <td className="mono">{c.id}</td>
                  <td>{c.text}</td>
                  <td className="mono" style={{ fontSize: 11 }}>{c.city}</td>
                  <td className="mono">{c.tool_calls}</td>
                  <td>
                    <span className={`pill ${c.passed ? "pill-leaf" : "pill-chilli"}`}>
                      {c.passed ? "PASS" : "FAIL"}
                    </span>
                  </td>
                  <td className="muted" style={{ fontSize: 12 }}>
                    {c.violations.length ? c.violations.join(", ") : c.reply_preview}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </div>
  );
}

/* ---------------- Profile & MCP Connect (incl. T3/S1 OAuth metadata) ---------------- */

export function ProfileView({
  profile,
  onUpdated,
  onLogout,
}: {
  profile: Profile;
  onUpdated: (p: Profile) => void;
  onLogout: () => void;
}) {
  const [meta, setMeta] = useState<AppMeta | null>(null);
  const [stateName, setStateName] = useState("Karnataka");
  const [cityName, setCityName] = useState(profile.city);
  const [areaName, setAreaName] = useState("");
  const [streetAddress, setStreetAddress] = useState(profile.address);
  const [hubCity, setHubCity] = useState(profile.city);
  const [formattedAddress, setFormattedAddress] = useState(profile.address);
  const [diet, setDiet] = useState(profile.diet);
  const [allergens, setAllergens] = useState(profile.allergens);
  const [advisoryAllergens, setAdvisoryAllergens] = useState<string[]>(() => {
    try {
      return JSON.parse(localStorage.getItem("twiggy_advisory_allergens") || "[]") as string[];
    } catch {
      return [];
    }
  });
  const [budgetStr, setBudgetStr] = useState(profile.budget >= 50000 ? "" : String(profile.budget));
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getMeta()
      .then((m) => {
        setMeta(m);
        const match = findStateAndCityForHub(m.states, profile.city);
        setStateName(match.stateName);
        setCityName(match.cityEntry?.name ?? profile.city);
        setAreaName(match.cityEntry?.areas[0] ?? "");
      })
      .catch(() => {});
  }, [profile.city]);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(false);
    setError(null);
    try {
      const apiBudget = budgetStr.trim() ? Math.round(Number(budgetStr)) : 50000;
      const finalAddress = formattedAddress.trim() || `${areaName}, ${cityName}, ${stateName}`;
      const updated = await api.updateProfile({
        city: hubCity,
        diet,
        allergens,
        budget: apiBudget,
        address: finalAddress,
      });
      try {
        localStorage.setItem("twiggy_advisory_allergens", JSON.stringify(advisoryAllergens));
      } catch {
        // ignore storage failure
      }
      onUpdated(updated);
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile.");
    }
  };

  const mcpSnippet = JSON.stringify(
    {
      mcpServers: {
        "twiggy-genie": {
          url: `${window.location.origin}/mcp/`,
          headers: { Authorization: "Bearer <YOUR_TOKEN_FROM_POST_/api/eval/token>" },
        },
      },
    },
    null,
    2,
  );

  return (
    <div className="grid-2">
      <form className="card stack" onSubmit={save} style={{ gap: 14 }}>
        <div>
          <h2 style={{ fontSize: 22, marginBottom: 4 }}>Profile &amp; Safety Limits</h2>
          <p className="muted" style={{ margin: 0 }}>Chat cannot change your delivery address — edit it only here.</p>
        </div>

        {meta ? (
          <>
            <IndianLocationPicker
              meta={meta}
              stateName={stateName}
              cityName={cityName}
              areaName={areaName}
              streetAddress={streetAddress}
              onChange={(next) => {
                setStateName(next.stateName);
                setCityName(next.cityName);
                setAreaName(next.areaName);
                setStreetAddress(next.streetAddress);
                setHubCity(next.hubCity);
                setFormattedAddress(next.formattedAddress);
              }}
            />
            <DietPicker meta={meta} value={diet} onChange={setDiet} />
            <AllergenPicker
              meta={meta}
              selected={allergens}
              advisoryNotes={advisoryAllergens}
              onChange={(can, adv) => {
                setAllergens(can);
                setAdvisoryAllergens(adv);
              }}
            />
            <BudgetPicker presets={meta.budget_presets} value={budgetStr} onChange={setBudgetStr} />
          </>
        ) : (
          <div className="muted">Loading locations &amp; allergen catalog...</div>
        )}

        {error && <div className="error-banner"><WarningCircle size={14} weight="bold" /> {error}</div>}
        {saved && <div className="pill pill-leaf"><CheckCircle size={12} weight="bold" /> Profile saved</div>}

        <div className="row" style={{ justifyContent: "space-between", marginTop: 6 }}>
          <button type="submit" className="btn btn-leaf" disabled={!meta}>Save Profile</button>
          <button type="button" className="btn btn-danger" onClick={onLogout}>Log out</button>
        </div>
      </form>

      <div className="card stack">
        <h2 style={{ fontSize: 22 }}>Connect Any MCP Client</h2>
        <p className="muted" style={{ margin: 0 }}>
          Streamable HTTP endpoint with Bearer token authentication and optional OAuth 2.0 + PKCE discovery (<code>/.well-known/oauth-protected-resource</code>).
        </p>
        <pre
          className="mono"
          style={{
            background: "var(--bg)",
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-sm)",
            padding: 12,
            fontSize: 11,
            overflowX: "auto",
          }}
        >
          {mcpSnippet}
        </pre>
        <button
          className="btn btn-sm"
          onClick={() => {
            void navigator.clipboard.writeText(mcpSnippet);
            setCopied(true);
            setTimeout(() => setCopied(false), 1800);
          }}
        >
          <Copy size={14} weight="bold" />
          {copied ? "Copied snippet" : "Copy MCP Config"}
        </button>
        <div className="muted mono" style={{ fontSize: 11 }}>
          8 tools: search_restaurants · get_menu · add_to_cart · view_cart · preview_order · place_order · track_order · cancel_order
        </div>
      </div>
    </div>
  );
}
