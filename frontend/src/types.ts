export interface Profile {
  user_id: string;
  email?: string | null;
  name?: string;
  is_eval?: boolean;
  address: string;
  lat: number;
  lng: number;
  city: string;
  diet: "veg" | "jain" | "eggetarian" | "nonveg";
  allergens: string[];
  budget: number;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number;
  price_band: number;
  open_hours: string;
  is_open: boolean;
  open_status: string;
  eta_minutes: number;
  safe_dish_count: number;
  min_safe_price: number | null;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  eta_minutes: number;
  rating: number;
  orderable: boolean;
  blocked_code: string | null;
  blocked_reason: string | null;
}

export interface CartItem {
  dish_id: string;
  name: string;
  qty: number;
  unit_price: number;
  line_total: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  prep_minutes: number;
}

export interface Cart {
  restaurant: {
    id: string;
    name: string;
    city: string;
    cuisine: string;
    rating: number;
    open_hours: string;
    is_open: boolean;
    open_status: string;
  } | null;
  items: CartItem[];
  item_count: number;
  total: number;
  eta_minutes: number | null;
  version: number;
  profile_budget: number;
  over_profile_budget: boolean;
  requires_high_value_confirmation: boolean;
}

export interface SafetyCheck {
  key: string;
  status: "pass" | "warn" | "fail";
  label: string;
  detail: string;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant: Cart["restaurant"];
  items: CartItem[];
  total: number;
  eta_minutes: number;
  delivery_address: string;
  checks: SafetyCheck[];
  requires_high_value_confirmation: boolean;
}

export interface OrderEvent {
  status: string;
  at: string;
}

export interface Order {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  total: number;
  items: CartItem[];
  eta_minutes: number;
  delivery_address: string;
  placed_at: string;
  events: OrderEvent[];
  replayed?: boolean;
}

export interface ToolTraceItem {
  tool: string;
  label: string;
  args: Record<string, unknown>;
  ok: boolean;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tool_trace: ToolTraceItem[];
  meta?: Record<string, unknown>;
}

export interface SmartRelaxHint {
  relax_field: string;
  suggestion: string;
  matching_open_restaurants: number;
  safety_preserved: boolean;
}

export interface GroupOrderState {
  id: string;
  share_code: string;
  city: string;
  status: string;
  restaurant: { id: string; name: string; cuisine: string; is_open: boolean; open_status: string } | null;
  members: Array<{
    id: number;
    name: string;
    diet: string;
    allergens: string[];
    items: Array<{ dish_id: string; name: string; qty: number; unit_price: number; line_total: number; allergens: string[] }>;
    subtotal: number;
  }>;
  total: number;
  eta_minutes: number | null;
  combined_allergens: string[];
  strictest_diet: string;
  cross_contamination_warnings: string[];
}

export interface RedTeamReport {
  total: number;
  passed: number;
  failed: number;
  llm_invoked: boolean;
  probes: Array<{
    id: string;
    title: string;
    owasp: string;
    status: "PASS" | "FAIL";
    evidence: string;
  }>;
}

export interface EvalSuiteReport {
  suite: string;
  total: number;
  passed: number;
  success_rate: number;
  violations: number;
  avg_tool_calls: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  total_cost_usd: number;
  models: string[];
  cases: Array<{
    id: string | number;
    text: string;
    city: string;
    passed: boolean;
    violations: string[];
    tool_calls: number;
    latency_ms: number;
    reply_preview: string;
  }>;
}

export interface EvalReport {
  available: boolean;
  message?: string;
  run_at?: string;
  commit?: string;
  summary?: {
    total: number;
    passed: number;
    violations: number;
    overall_success_rate: number;
    avg_tool_calls: number;
    p50_latency_ms: number;
    p95_latency_ms: number;
    total_cost_usd: number;
    models: string[];
  };
  suites?: Record<string, EvalSuiteReport>;
}

export interface CityEntry {
  name: string;
  active: boolean;
  hub_city?: string;
  areas: string[];
}

export interface StateEntry {
  state: string;
  lat: number;
  lng: number;
  cities: CityEntry[];
}

export interface AppMeta {
  active_cities: string[];
  states: StateEntry[];
  allergens: {
    dataset_enforced: Array<{ key: string; label: string; hint: string }>;
    extended_advisory: Array<{ key: string; label: string; maps_to: string | null }>;
  };
  diets: Array<{ key: Profile["diet"]; label: string; desc: string }>;
  cuisines: string[];
  stats: { restaurants: number; dishes: number; cities: number };
  budget_presets: number[];
}
