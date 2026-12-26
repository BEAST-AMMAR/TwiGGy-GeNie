import { useState } from "react";
import { CaretDown, CaretUp, Info, MapPin } from "@phosphor-icons/react";
import type { AppMeta, CityEntry, Profile, StateEntry } from "../types";

export function resolveHubCity(states: StateEntry[], stateName: string, cityName: string): string {
  const st = states.find((s) => s.state === stateName);
  const city = st?.cities.find((c) => c.name === cityName);
  if (city?.active && !city.hub_city) return city.name;
  if (city?.hub_city) return city.hub_city;
  // Default fallback to Bengaluru if unmatched
  return "Bengaluru";
}

export function findStateAndCityForHub(
  states: StateEntry[],
  hubCity: string,
): { stateName: string; cityEntry: CityEntry | undefined } {
  for (const s of states) {
    const match = s.cities.find((c) => c.name === hubCity);
    if (match) return { stateName: s.state, cityEntry: match };
  }
  const first = states[0];
  return { stateName: first?.state ?? "Karnataka", cityEntry: first?.cities[0] };
}

interface LocationPickerProps {
  meta: AppMeta;
  stateName: string;
  cityName: string;
  areaName: string;
  streetAddress: string;
  onChange: (next: {
    stateName: string;
    cityName: string;
    areaName: string;
    streetAddress: string;
    hubCity: string;
    formattedAddress: string;
  }) => void;
  showStreet?: boolean;
}

export function IndianLocationPicker({
  meta,
  stateName,
  cityName,
  areaName,
  streetAddress,
  onChange,
  showStreet = true,
}: LocationPickerProps) {
  const stateObj = meta.states.find((s) => s.state === stateName) ?? meta.states[0];
  const cities = stateObj?.cities ?? [];
  const cityObj = cities.find((c) => c.name === cityName) ?? cities[0];
  const areas = cityObj?.areas ?? [];

  const emit = (st: string, ct: string, ar: string, street: string) => {
    const hub = resolveHubCity(meta.states, st, ct);
    const parts = [street.trim(), ar.trim(), ct.trim(), st.trim()].filter(Boolean);
    onChange({
      stateName: st,
      cityName: ct,
      areaName: ar,
      streetAddress: street,
      hubCity: hub,
      formattedAddress: parts.join(", "),
    });
  };

  const isDirectHub = Boolean(cityObj?.active && !cityObj?.hub_city);
  const mappedHub = cityObj ? resolveHubCity(meta.states, stateObj.state, cityObj.name) : "Bengaluru";

  return (
    <div className="stack" style={{ gap: 10 }}>
      <div className="grid-2" style={{ gap: 10 }}>
        <label className="stack" style={{ gap: 4 }}>
          <span className="mono muted" style={{ fontSize: 11 }}>STATE / UT</span>
          <select
            className="select"
            value={stateObj?.state ?? ""}
            onChange={(e) => {
              const nextState = meta.states.find((s) => s.state === e.target.value);
              const nextCity = nextState?.cities[0]?.name ?? "";
              const nextArea = nextState?.cities[0]?.areas[0] ?? "";
              emit(e.target.value, nextCity, nextArea, streetAddress);
            }}
          >
            {meta.states.map((s) => (
              <option key={s.state} value={s.state}>{s.state}</option>
            ))}
          </select>
        </label>

        <label className="stack" style={{ gap: 4 }}>
          <span className="mono muted" style={{ fontSize: 11 }}>CITY / DISTRICT</span>
          <select
            className="select"
            value={cityObj?.name ?? ""}
            onChange={(e) => {
              const nextCity = cities.find((c) => c.name === e.target.value);
              emit(stateObj.state, e.target.value, nextCity?.areas[0] ?? "", streetAddress);
            }}
          >
            {cities.map((c) => (
              <option key={c.name} value={c.name}>
                {c.name}{c.active ? " (Live kitchens)" : ""}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className={showStreet ? "grid-2" : "stack"} style={{ gap: 10 }}>
        <label className="stack" style={{ gap: 4 }}>
          <span className="mono muted" style={{ fontSize: 11 }}>LOCALITY / AREA</span>
          <select
            className="select"
            value={areaName}
            onChange={(e) => emit(stateObj.state, cityObj.name, e.target.value, streetAddress)}
          >
            {areas.map((a) => (
              <option key={a} value={a}>{a}</option>
            ))}
            <option value="Other locality">Other locality</option>
          </select>
        </label>

        {showStreet && (
          <label className="stack" style={{ gap: 4 }}>
            <span className="mono muted" style={{ fontSize: 11 }}>FLAT / STREET / LANDMARK</span>
            <input
              className="input"
              placeholder="e.g. Flat 4B, 12th Main Road"
              value={streetAddress}
              onChange={(e) => emit(stateObj.state, cityObj.name, areaName, e.target.value)}
            />
          </label>
        )}
      </div>

      {!isDirectHub && cityObj && (
        <div
          className="muted"
          style={{
            fontSize: 12,
            display: "flex",
            gap: 6,
            alignItems: "flex-start",
            background: "var(--info-bg)",
            color: "var(--info-ink)",
            padding: "8px 10px",
            borderRadius: "var(--radius-sm)",
          }}
        >
          <MapPin size={14} weight="bold" style={{ flexShrink: 0, marginTop: 2 }} />
          <span>
            Your full address ({cityObj.name}, {stateObj.state}) is saved. Partner kitchens in the dataset are currently live in 6 metro cities, so menu search routes to <strong>{mappedHub}</strong>.
          </span>
        </div>
      )}
    </div>
  );
}

interface AllergenPickerProps {
  meta: AppMeta;
  selected: string[];
  advisoryNotes: string[];
  onChange: (canonical: string[], advisory: string[]) => void;
}

export function AllergenPicker({
  meta,
  selected,
  advisoryNotes,
  onChange,
}: AllergenPickerProps) {
  const [showMore, setShowMore] = useState(false);

  const toggleCanonical = (key: string) => {
    const next = selected.includes(key)
      ? selected.filter((x) => x !== key)
      : [...selected, key];
    onChange(next, advisoryNotes);
  };

  const toggleExtended = (item: { key: string; maps_to: string | null }) => {
    if (item.maps_to) {
      const mapped = item.maps_to.split(",");
      const allActive = mapped.every((m) => selected.includes(m));
      const next = allActive
        ? selected.filter((x) => !mapped.includes(x))
        : Array.from(new Set([...selected, ...mapped]));
      onChange(next, advisoryNotes);
    } else {
      const nextAdv = advisoryNotes.includes(item.key)
        ? advisoryNotes.filter((x) => x !== item.key)
        : [...advisoryNotes, item.key];
      onChange(selected, nextAdv);
    }
  };

  return (
    <div className="stack" style={{ gap: 8 }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <span className="mono muted" style={{ fontSize: 11 }}>
          ALLERGENS (STRICTLY BLOCKED IN CODE)
        </span>
        <span className="mono muted" style={{ fontSize: 10 }}>
          {selected.length} active{advisoryNotes.length ? ` · ${advisoryNotes.length} note` : ""}
        </span>
      </div>

      <div className="row" style={{ gap: 6 }}>
        {meta.allergens.dataset_enforced.map((a) => {
          const active = selected.includes(a.key);
          return (
            <button
              type="button"
              key={a.key}
              title={a.hint}
              className={`btn btn-sm ${active ? "btn-danger" : ""}`}
              onClick={() => toggleCanonical(a.key)}
            >
              {a.label}
            </button>
          );
        })}
      </div>

      <button
        type="button"
        className="btn btn-sm"
        style={{ alignSelf: "flex-start", borderColor: "transparent", padding: "2px 6px", fontSize: 12, color: "var(--ink-muted)" }}
        onClick={() => setShowMore((s) => !s)}
      >
        {showMore ? <CaretUp size={13} weight="bold" /> : <CaretDown size={13} weight="bold" />}
        {showMore ? "Hide more common allergens" : "More common allergens (sesame, mustard, fish, lactose, nuts...)"}
      </button>

      {showMore && (
        <div
          style={{
            background: "var(--surface-subtle)",
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-sm)",
            padding: 10,
            display: "flex",
            flexDirection: "column",
            gap: 8,
          }}
        >
          <div className="muted" style={{ fontSize: 11, display: "flex", gap: 6, alignItems: "flex-start" }}>
            <Info size={13} weight="bold" style={{ flexShrink: 0, marginTop: 2 }} />
            <span>
              Items linked to the 7 catalog allergens (like Lactose, Wheat, Cashew, Prawn) enforce hard code blocks. Others (like Sesame or Mustard) are saved as kitchen notes since the catalog dataset only tags 7 allergen groups.
            </span>
          </div>
          <div className="row" style={{ gap: 6 }}>
            {meta.allergens.extended_advisory.map((item) => {
              const isMappedActive = item.maps_to
                ? item.maps_to.split(",").every((m) => selected.includes(m))
                : advisoryNotes.includes(item.key);
              return (
                <button
                  type="button"
                  key={item.key}
                  className={`btn btn-sm ${isMappedActive ? (item.maps_to ? "btn-danger" : "btn-primary") : ""}`}
                  style={{ fontSize: 11 }}
                  onClick={() => toggleExtended(item)}
                >
                  {item.label}
                  {!item.maps_to && <span className="muted" style={{ fontSize: 10 }}> (note)</span>}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

interface BudgetPickerProps {
  presets: number[];
  value: string;
  onChange: (val: string) => void;
}

export function BudgetPicker({ presets, value, onChange }: BudgetPickerProps) {
  return (
    <div className="stack" style={{ gap: 6 }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <span className="mono muted" style={{ fontSize: 11 }}>
          MEAL BUDGET (OPTIONAL)
        </span>
        {value && (
          <button
            type="button"
            className="btn btn-sm"
            style={{ borderColor: "transparent", padding: "0 4px", fontSize: 11, color: "var(--ink-muted)" }}
            onClick={() => onChange("")}
          >
            Clear
          </button>
        )}
      </div>
      <div className="row" style={{ gap: 6 }}>
        <button
          type="button"
          className={`btn btn-sm ${value === "" ? "btn-primary" : ""}`}
          style={{ fontSize: 11 }}
          onClick={() => onChange("")}
        >
          No limit
        </button>
        {presets.map((p) => (
          <button
            type="button"
            key={p}
            className={`btn btn-sm ${value === String(p) ? "btn-primary" : ""}`}
            style={{ fontSize: 11 }}
            onClick={() => onChange(String(p))}
          >
            Rs {p}
          </button>
        ))}
      </div>
      <input
        type="number"
        className="input"
        min={50}
        max={50000}
        placeholder="Or enter a custom amount in Rs (leave blank for no soft cap)"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}

interface DietPickerProps {
  meta: AppMeta;
  value: Profile["diet"];
  onChange: (diet: Profile["diet"]) => void;
}

export function DietPicker({ meta, value, onChange }: DietPickerProps) {
  return (
    <div className="stack" style={{ gap: 6 }}>
      <span className="mono muted" style={{ fontSize: 11 }}>DIET PREFERENCE</span>
      <div className="diet-grid">
        {meta.diets.map((d) => (
          <button
            type="button"
            key={d.key}
            className={`diet-card ${value === d.key ? "active" : ""}`}
            onClick={() => onChange(d.key)}
          >
            <strong style={{ fontSize: 13 }}>{d.label}</strong>
            <span className="muted" style={{ fontSize: 11 }}>{d.desc}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
