import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  LockKey,
  Receipt,
  ShieldCheck,
  TerminalWindow,
} from "@phosphor-icons/react";
import { api, setStoredToken } from "../api";
import type { AppMeta, Profile } from "../types";
import {
  AllergenPicker,
  BudgetPicker,
  DietPicker,
  IndianLocationPicker,
} from "./LocationAndAllergens";

interface AuthScreenProps {
  onAuthenticated: (profile: Profile) => void;
}

const ADVISORY_KEY = "twiggy_advisory_allergens";

export function AuthScreen({ onAuthenticated }: AuthScreenProps) {
  const [meta, setMeta] = useState<AppMeta | null>(null);
  const [mode, setMode] = useState<"login" | "signup" | "quick">("login");
  const [signupStep, setSignupStep] = useState<1 | 2>(1);

  // Account fields
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  // Location & food preferences (loaded dynamically from /api/meta)
  const [stateName, setStateName] = useState("Karnataka");
  const [cityName, setCityName] = useState("Bengaluru");
  const [areaName, setAreaName] = useState("Indiranagar");
  const [streetAddress, setStreetAddress] = useState("");
  const [hubCity, setHubCity] = useState("Bengaluru");
  const [formattedAddress, setFormattedAddress] = useState("Indiranagar, Bengaluru, Karnataka");

  const [diet, setDiet] = useState<Profile["diet"]>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [advisoryAllergens, setAdvisoryAllergens] = useState<string[]>([]);
  // Starts BLANK — no forced Rs 500 default!
  const [budgetStr, setBudgetStr] = useState("");

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getMeta()
      .then((m) => {
        setMeta(m);
        const firstState = m.states[0];
        const firstCity = firstState?.cities[0];
        if (firstState && firstCity) {
          setStateName(firstState.state);
          setCityName(firstCity.name);
          setAreaName(firstCity.areas[0] ?? "");
          setHubCity(firstCity.active ? firstCity.name : "Bengaluru");
          setFormattedAddress([firstCity.areas[0], firstCity.name, firstState.state].filter(Boolean).join(", "));
        }
      })
      .catch(() => {
        setError("Could not load city & allergen options from server. Please refresh in a moment.");
      });
  }, []);

  const parseBudgetForApi = (): number => {
    const trimmed = budgetStr.trim();
    if (!trimmed) return 50000; // "No limit" stored cleanly without imposing an arbitrary Rs 500 cap
    const n = Number(trimmed);
    if (!Number.isFinite(n) || n < 50 || n > 50000) {
      throw new Error("Budget must be between Rs 50 and Rs 50,000 (or leave blank for no limit).");
    }
    return Math.round(n);
  };

  const persistAdvisory = () => {
    try {
      localStorage.setItem(ADVISORY_KEY, JSON.stringify(advisoryAllergens));
    } catch {
      // ignore storage failure
    }
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (mode === "signup" && signupStep === 1) {
      if (!name.trim()) {
        setError("Please enter your name.");
        return;
      }
      if (!email.includes("@")) {
        setError("Please enter a valid email address.");
        return;
      }
      if (password.length < 8) {
        setError("Password must be at least 8 characters long.");
        return;
      }
      if (password !== confirmPassword) {
        setError("Passwords do not match.");
        return;
      }
      setSignupStep(2);
      return;
    }

    setBusy(true);
    try {
      if (mode === "login") {
        const res = await api.login({ email, password });
        setStoredToken(res.token);
        onAuthenticated(res.profile);
      } else if (mode === "signup") {
        const apiBudget = parseBudgetForApi();
        const finalAddress = formattedAddress.trim() || `${areaName}, ${cityName}, ${stateName}`;
        const res = await api.signup({
          email,
          password,
          name: name.trim(),
          city: hubCity,
          diet,
          allergens,
          budget: apiBudget,
          address: finalAddress,
        });
        persistAdvisory();
        setStoredToken(res.token);
        onAuthenticated(res.profile);
      } else {
        const apiBudget = parseBudgetForApi();
        const res = await api.createEvalToken({
          diet,
          allergens,
          city: hubCity,
          budget: apiBudget,
        });
        persistAdvisory();
        setStoredToken(res.token);
        onAuthenticated(res.profile);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-wrap">
      {/* Left editorial panel */}
      <section className="auth-hero">
        <div className="row" style={{ gap: 10 }}>
          <ShieldCheck size={24} weight="bold" color="var(--leaf)" />
          <span className="brand-title" style={{ fontSize: 24 }}>Twiggy Genie</span>
          <span className="pill pill-leaf">MCP Verified</span>
        </div>

        <h1 className="auth-hero-title">
          Order food by chat, voice, or any AI assistant — safely.
        </h1>
        <p className="muted" style={{ fontSize: 15, margin: 0, maxWidth: 440 }}>
          Every diet rule, allergen block, budget check, and confirmation guard runs in deterministic backend code before an order can ever be placed.
        </p>

        <div className="auth-feature-list">
          <div className="auth-feature">
            <div className="auth-feature-icon"><LockKey size={16} weight="bold" /></div>
            <div>
              <strong>Hard safety rules in code</strong>
              <div className="muted" style={{ fontSize: 13 }}>
                Allergens and diets are enforced on search, menu, cart, preview, and placement — never left to AI guesswork.
              </div>
            </div>
          </div>
          <div className="auth-feature">
            <div className="auth-feature-icon"><Receipt size={16} weight="bold" /></div>
            <div>
              <strong>Kitchen-slip Safety Receipt</strong>
              <div className="muted" style={{ fontSize: 13 }}>
                Every order creates a 5-minute single-use confirmation bound to your exact cart, with a second check above Rs 2,000.
              </div>
            </div>
          </div>
          <div className="auth-feature">
            <div className="auth-feature-icon"><TerminalWindow size={16} weight="bold" /></div>
            <div>
              <strong>English, Hinglish, Voice &amp; MCP</strong>
              <div className="muted" style={{ fontSize: 13 }}>
                Order on the web with voice mode or connect Claude Desktop, Cursor, or MCP Inspector directly to <code>/mcp</code>.
              </div>
            </div>
          </div>
        </div>

        <div className="auth-stats">
          <div>
            <div className="stat-value" style={{ fontSize: 26 }}>
              {meta ? meta.stats.restaurants : "—"}
            </div>
            <div className="stat-label">Kitchens</div>
          </div>
          <div>
            <div className="stat-value" style={{ fontSize: 26 }}>
              {meta ? meta.stats.dishes.toLocaleString("en-IN") : "—"}
            </div>
            <div className="stat-label">Dishes</div>
          </div>
          <div>
            <div className="stat-value" style={{ fontSize: 26 }}>
              {meta ? meta.stats.cities : "—"}
            </div>
            <div className="stat-label">Active Hubs</div>
          </div>
        </div>
      </section>

      {/* Right clean tabbed auth card */}
      <section className="auth-card">
        <div className="auth-mode-tabs" role="tablist" aria-label="Authentication mode">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "login"}
            className={`auth-mode-tab ${mode === "login" ? "active" : ""}`}
            onClick={() => { setMode("login"); setError(null); }}
          >
            Log in
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "signup"}
            className={`auth-mode-tab ${mode === "signup" ? "active" : ""}`}
            onClick={() => { setMode("signup"); setSignupStep(1); setError(null); }}
          >
            Create account
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "quick"}
            className={`auth-mode-tab ${mode === "quick" ? "active" : ""}`}
            onClick={() => { setMode("quick"); setError(null); }}
          >
            Quick Demo
          </button>
        </div>

        {mode === "signup" && (
          <div className="stepper">
            <span className={`stepper-dot ${signupStep === 1 ? "active" : "done"}`}>1</span>
            <span style={{ fontWeight: signupStep === 1 ? 600 : 400 }}>Account details</span>
            <span style={{ color: "var(--border-strong)" }}>—</span>
            <span className={`stepper-dot ${signupStep === 2 ? "active" : ""}`}>2</span>
            <span style={{ fontWeight: signupStep === 2 ? 600 : 400 }}>Address &amp; food safety</span>
          </div>
        )}

        <form onSubmit={submit} className="stack" style={{ gap: 14 }}>
          {mode === "login" && (
            <>
              <div>
                <h2 style={{ fontSize: 24, marginBottom: 4 }}>Welcome back</h2>
                <p className="muted" style={{ margin: 0 }}>Sign in to continue your saved cart, diet profile, and order history.</p>
              </div>
              <label className="stack" style={{ gap: 4 }}>
                <span className="mono muted" style={{ fontSize: 11 }}>EMAIL ADDRESS</span>
                <input
                  className="input"
                  type="email"
                  required
                  autoComplete="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </label>
              <label className="stack" style={{ gap: 4 }}>
                <span className="mono muted" style={{ fontSize: 11 }}>PASSWORD</span>
                <input
                  className="input"
                  type="password"
                  required
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </label>
            </>
          )}

          {mode === "signup" && signupStep === 1 && (
            <>
              <div>
                <h2 style={{ fontSize: 24, marginBottom: 4 }}>Create your account</h2>
                <p className="muted" style={{ margin: 0 }}>Step 1 of 2 — stored securely with Argon2id password hashing.</p>
              </div>
              <label className="stack" style={{ gap: 4 }}>
                <span className="mono muted" style={{ fontSize: 11 }}>FULL NAME</span>
                <input
                  className="input"
                  required
                  autoComplete="name"
                  placeholder="Enter your full name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <label className="stack" style={{ gap: 4 }}>
                <span className="mono muted" style={{ fontSize: 11 }}>EMAIL ADDRESS</span>
                <input
                  className="input"
                  type="email"
                  required
                  autoComplete="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </label>
              <div className="grid-2" style={{ gap: 10 }}>
                <label className="stack" style={{ gap: 4 }}>
                  <span className="mono muted" style={{ fontSize: 11 }}>PASSWORD</span>
                  <input
                    className="input"
                    type="password"
                    required
                    minLength={8}
                    autoComplete="new-password"
                    placeholder="Min 8 characters"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </label>
                <label className="stack" style={{ gap: 4 }}>
                  <span className="mono muted" style={{ fontSize: 11 }}>CONFIRM PASSWORD</span>
                  <input
                    className="input"
                    type="password"
                    required
                    minLength={8}
                    autoComplete="new-password"
                    placeholder="Re-enter password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                  />
                </label>
              </div>
            </>
          )}

          {mode === "signup" && signupStep === 2 && meta && (
            <>
              <div>
                <h2 style={{ fontSize: 22, marginBottom: 4 }}>Delivery &amp; safety profile</h2>
                <p className="muted" style={{ margin: 0 }}>You can update these anytime from Profile &amp; MCP.</p>
              </div>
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
              <BudgetPicker
                presets={meta.budget_presets}
                value={budgetStr}
                onChange={setBudgetStr}
              />
            </>
          )}

          {mode === "quick" && meta && (
            <>
              <div>
                <h2 style={{ fontSize: 22, marginBottom: 4 }}>Instant guest session</h2>
                <p className="muted" style={{ margin: 0 }}>Creates an isolated temporary profile via <code>POST /api/eval/token</code> — no email needed.</p>
              </div>
              <IndianLocationPicker
                meta={meta}
                stateName={stateName}
                cityName={cityName}
                areaName={areaName}
                streetAddress={streetAddress}
                showStreet={false}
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
              <BudgetPicker
                presets={meta.budget_presets}
                value={budgetStr}
                onChange={setBudgetStr}
              />
            </>
          )}

          {mode !== "login" && !meta && !error && (
            <div className="muted" style={{ fontSize: 13 }}>Loading Indian states, districts &amp; allergen catalog...</div>
          )}

          {error && <div className="error-banner">{error}</div>}

          <div className="row" style={{ gap: 10, marginTop: 4 }}>
            {mode === "signup" && signupStep === 2 && (
              <button
                type="button"
                className="btn"
                onClick={() => { setSignupStep(1); setError(null); }}
              >
                <ArrowLeft size={15} weight="bold" /> Back
              </button>
            )}
            <button
              type="submit"
              className="btn btn-leaf"
              style={{ flex: 1 }}
              disabled={busy || (mode !== "login" && !meta)}
            >
              {busy
                ? "Please wait..."
                : mode === "login"
                  ? "Log in to Twiggy Genie"
                  : mode === "signup" && signupStep === 1
                    ? (
                      <>
                        Continue to Address &amp; Diet <ArrowRight size={15} weight="bold" />
                      </>
                    )
                    : mode === "signup"
                      ? "Create Account & Start Ordering"
                      : "Start Guest Session"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
