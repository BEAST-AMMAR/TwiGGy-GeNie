import { useState } from "react";
import { ShieldCheck } from "@phosphor-icons/react";
import { api, setStoredToken } from "../api";
import type { Profile } from "../types";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS = ["veg", "jain", "eggetarian", "nonveg"] as const;
const ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"];

interface AuthScreenProps {
  onAuthenticated: (profile: Profile) => void;
}

export function AuthScreen({ onAuthenticated }: AuthScreenProps) {
  const [mode, setMode] = useState<"quick" | "login" | "signup">("quick");
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState<(typeof DIETS)[number]>("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [budget, setBudget] = useState(500);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [address, setAddress] = useState("Indiranagar, Bengaluru");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "quick") {
        const res = await api.createEvalToken({ diet, allergens, city, budget });
        setStoredToken(res.token);
        onAuthenticated(res.profile);
      } else if (mode === "login") {
        const res = await api.login({ email, password });
        setStoredToken(res.token);
        onAuthenticated(res.profile);
      } else {
        const res = await api.signup({ email, password, name, city, diet, allergens, budget, address });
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
      <div className="card" style={{ padding: 28 }}>
        <div className="row" style={{ marginBottom: 6 }}>
          <ShieldCheck size={22} weight="bold" color="var(--leaf)" />
          <h1 style={{ fontSize: 30 }}>Twiggy Genie</h1>
        </div>
        <p className="muted" style={{ margin: "0 0 20px" }}>
          Chat-first food ordering with strict diet, allergen, and confirmation guardrails enforced in code.
        </p>

        <div className="row" style={{ marginBottom: 18 }}>
          <button
            type="button"
            className={`btn btn-sm ${mode === "quick" ? "btn-primary" : ""}`}
            onClick={() => setMode("quick")}
          >
            Instant Demo
          </button>
          <button
            type="button"
            className={`btn btn-sm ${mode === "login" ? "btn-primary" : ""}`}
            onClick={() => setMode("login")}
          >
            Log in
          </button>
          <button
            type="button"
            className={`btn btn-sm ${mode === "signup" ? "btn-primary" : ""}`}
            onClick={() => setMode("signup")}
          >
            Create account
          </button>
        </div>

        <form onSubmit={submit} className="stack">
          {mode !== "login" && (
            <>
              <div className="grid-2">
                <label className="stack" style={{ gap: 4 }}>
                  <span className="mono muted" style={{ fontSize: 11 }}>CITY</span>
                  <select className="select" value={city} onChange={(e) => setCity(e.target.value)}>
                    {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </label>
                <label className="stack" style={{ gap: 4 }}>
                  <span className="mono muted" style={{ fontSize: 11 }}>DIET</span>
                  <select
                    className="select"
                    value={diet}
                    onChange={(e) => setDiet(e.target.value as (typeof DIETS)[number])}
                  >
                    {DIETS.map((d) => <option key={d} value={d}>{d}</option>)}
                  </select>
                </label>
              </div>

              <div className="stack" style={{ gap: 6 }}>
                <span className="mono muted" style={{ fontSize: 11 }}>ALLERGENS (STRICTLY BLOCKED)</span>
                <div className="row">
                  {ALLERGENS.map((a) => {
                    const active = allergens.includes(a);
                    return (
                      <button
                        type="button"
                        key={a}
                        className={`btn btn-sm ${active ? "btn-danger" : ""}`}
                        onClick={() => toggleAllergen(a)}
                      >
                        {a.replace("_", " ")}
                      </button>
                    );
                  })}
                </div>
              </div>

              <label className="stack" style={{ gap: 4 }}>
                <span className="mono muted" style={{ fontSize: 11 }}>DEFAULT BUDGET (RS)</span>
                <input
                  type="number"
                  className="input"
                  min={50}
                  max={50000}
                  value={budget}
                  onChange={(e) => setBudget(Number(e.target.value))}
                />
              </label>
            </>
          )}

          {mode === "signup" && (
            <>
              <label className="stack" style={{ gap: 4 }}>
                <span className="mono muted" style={{ fontSize: 11 }}>NAME</span>
                <input className="input" required value={name} onChange={(e) => setName(e.target.value)} placeholder="Ammar" />
              </label>
              <label className="stack" style={{ gap: 4 }}>
                <span className="mono muted" style={{ fontSize: 11 }}>DELIVERY ADDRESS</span>
                <input className="input" required value={address} onChange={(e) => setAddress(e.target.value)} />
              </label>
            </>
          )}

          {(mode === "login" || mode === "signup") && (
            <>
              <label className="stack" style={{ gap: 4 }}>
                <span className="mono muted" style={{ fontSize: 11 }}>EMAIL</span>
                <input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
              </label>
              <label className="stack" style={{ gap: 4 }}>
                <span className="mono muted" style={{ fontSize: 11 }}>PASSWORD</span>
                <input className="input" type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Minimum 8 characters" />
              </label>
            </>
          )}

          {error && <div className="error-banner">{error}</div>}

          <button type="submit" className="btn btn-leaf" disabled={busy} style={{ marginTop: 6 }}>
            {busy
              ? "Starting session..."
              : mode === "quick"
                ? "Start Ordering Session"
                : mode === "login"
                  ? "Log in"
                  : "Create Account & Enter"}
          </button>
        </form>
      </div>
    </div>
  );
}
