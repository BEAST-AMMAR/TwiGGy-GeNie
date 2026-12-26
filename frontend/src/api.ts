import type {
  AppMeta,
  Cart,
  Dish,
  EvalReport,
  GroupOrderState,
  Order,
  OrderPreview,
  Profile,
  RedTeamReport,
  RestaurantSummary,
  SmartRelaxHint,
  ToolTraceItem,
} from "./types";

const TOKEN_KEY = "twiggy_genie_token";

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Ignore storage quota issues in private browsing
  }
}

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}, auth = true): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (auth) {
    const token = getStoredToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
  }
  const resp = await fetch(path, { ...init, headers });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const err = data?.error ?? {};
    throw new ApiError(err.code || "HTTP_ERROR", err.message || resp.statusText, resp.status);
  }
  return data as T;
}

export const api = {
  health: () => request<{ status: string }>("/health", {}, false),
  getMeta: () => request<AppMeta>("/api/meta", {}, false),

  createEvalToken: (payload: { diet: string; allergens: string[]; city: string; budget: number }) =>
    request<{ token: string; user_id: string; profile: Profile }>(
      "/api/eval/token",
      { method: "POST", body: JSON.stringify(payload) },
      false,
    ),

  signup: (payload: {
    email: string;
    password: string;
    name: string;
    city: string;
    diet: string;
    allergens: string[];
    budget: number;
    address: string;
  }) =>
    request<{ token: string; profile: Profile }>(
      "/api/auth/signup",
      { method: "POST", body: JSON.stringify(payload) },
      false,
    ),

  login: (payload: { email: string; password: string }) =>
    request<{ token: string; profile: Profile }>(
      "/api/auth/login",
      { method: "POST", body: JSON.stringify(payload) },
      false,
    ),

  logout: () => request<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),

  getProfile: () => request<Profile>("/api/profile"),
  updateProfile: (payload: Partial<Pick<Profile, "address" | "city" | "diet" | "allergens" | "budget">>) =>
    request<Profile>("/api/profile", { method: "PUT", body: JSON.stringify(payload) }),

  searchRestaurants: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== false) qs.set(k, String(v));
    });
    return request<{
      city: string;
      count: number;
      restaurants: RestaurantSummary[];
      smart_relax?: SmartRelaxHint[];
    }>(`/api/restaurants?${qs.toString()}`);
  },

  getMenu: (restaurantId: string) =>
    request<{ restaurant: RestaurantSummary; dishes: Dish[] }>(`/api/restaurants/${restaurantId}/menu`),

  getCombo: (budget: number, cuisine?: string) => {
    const qs = new URLSearchParams({ budget: String(budget) });
    if (cuisine) qs.set("cuisine", cuisine);
    return request<{
      found: boolean;
      message?: string;
      restaurant?: { id: string; name: string; cuisine: string; rating: number; eta_minutes: number };
      items?: Array<{ dish_id: string; name: string; price: number; veg_type: string; spice_level: number; rating: number }>;
      total?: number;
      budget?: number;
      remaining?: number;
      diet_verified?: string;
      allergens_excluded?: string[];
      smart_relax?: SmartRelaxHint[];
    }>(`/api/combos?${qs.toString()}`);
  },

  getCart: () => request<Cart>("/api/cart"),
  setCartItem: (dish_id: string, quantity: number, replace_cart = false) =>
    request<Cart>("/api/cart/items", {
      method: "POST",
      body: JSON.stringify({ dish_id, quantity, replace_cart }),
    }),
  clearCart: () => request<Cart>("/api/cart", { method: "DELETE" }),

  previewOrder: (max_total?: number) =>
    request<OrderPreview>("/api/orders/preview", {
      method: "POST",
      body: JSON.stringify(max_total ? { max_total } : {}),
    }),
  placeOrder: (confirmation_id: string, confirm_high_value = false) =>
    request<Order>("/api/orders", {
      method: "POST",
      body: JSON.stringify({ confirmation_id, confirm_high_value }),
    }),
  listOrders: () => request<{ orders: Order[] }>("/api/orders"),
  trackOrder: (orderId: string) => request<Order>(`/api/orders/${orderId}`),
  cancelOrder: (orderId: string) => request<Order>(`/api/orders/${orderId}/cancel`, { method: "POST" }),
  getUsual: () =>
    request<{
      has_history: boolean;
      last_order: Order | null;
      suggestions: Array<{
        dish_id: string;
        name: string;
        restaurant_id: string;
        restaurant_name: string;
        price: number;
        times_ordered: number;
      }>;
    }>("/api/orders/usual"),

  getContextSuggestions: () =>
    request<{
      city: string;
      time_context: { period: string; label: string; suggested_cuisines: string; note: string };
      weather: { available: boolean; condition: string | null; temp_c: number | null; source: string };
    }>("/api/suggestions/context"),

  createGroup: (restaurant_id?: string) =>
    request<GroupOrderState>("/api/groups", {
      method: "POST",
      body: JSON.stringify(restaurant_id ? { restaurant_id } : {}),
    }),
  getGroup: (code: string) => request<GroupOrderState>(`/api/groups/${encodeURIComponent(code)}`, {}, false),
  joinGroup: (code: string, payload: { name: string; diet: string; allergens: string[] }) =>
    request<GroupOrderState>(
      `/api/groups/${encodeURIComponent(code)}/join`,
      { method: "POST", body: JSON.stringify(payload) },
      false,
    ),
  addGroupItem: (code: string, payload: { member_id: number; dish_id: string; quantity: number }) =>
    request<GroupOrderState>(
      `/api/groups/${encodeURIComponent(code)}/items`,
      { method: "POST", body: JSON.stringify(payload) },
      false,
    ),

  runRedTeam: (adminKey: string) =>
    request<RedTeamReport>(
      "/api/lab/red-team",
      { method: "POST", headers: { "X-Admin-Key": adminKey } },
      false,
    ),
  getEvalLatest: (adminKey: string) =>
    request<EvalReport>(
      "/api/eval/latest",
      { headers: { "X-Admin-Key": adminKey } },
      false,
    ),

  transcribeVoice: async (audioBlob: Blob): Promise<{ transcript: string; provider: string; model: string }> => {
    const token = getStoredToken();
    const form = new FormData();
    const ext = audioBlob.type.includes("mp4") ? "mp4" : audioBlob.type.includes("ogg") ? "ogg" : "webm";
    form.append("audio", audioBlob, `voice.${ext}`);
    const resp = await fetch("/api/voice/transcribe", {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const err = data?.error ?? {};
      throw new ApiError(err.code || "HTTP_ERROR", err.message || resp.statusText, resp.status);
    }
    return data as { transcript: string; provider: string; model: string };
  },
};

export interface ChatStreamCallbacks {
  onSession?: (sessionId: string) => void;
  onTrace?: (item: ToolTraceItem) => void;
  onDelta?: (text: string) => void;
  onCart?: (cart: Cart) => void;
  onPreview?: (preview: OrderPreview) => void;
  onOrder?: (order: Order) => void;
  onDone?: (meta: Record<string, unknown>) => void;
  onError?: (err: { code: string; message: string }) => void;
}

export async function streamChat(
  message: string,
  sessionId: string | null,
  callbacks: ChatStreamCallbacks,
): Promise<void> {
  const token = getStoredToken();
  const resp = await fetch("/api/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ message, session_id: sessionId }),
  });

  if (!resp.ok || !resp.body) {
    const data = await resp.json().catch(() => ({}));
    const err = data?.error ?? { code: "HTTP_ERROR", message: resp.statusText };
    callbacks.onError?.(err);
    return;
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let currentEvent = "message";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() ?? "";

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) {
        currentEvent = "message";
        continue;
      }
      if (line.startsWith(":")) continue;
      if (line.startsWith("event:")) {
        currentEvent = line.slice(6).trim();
        continue;
      }
      if (line.startsWith("data:")) {
        const raw = line.slice(5).trim();
        if (!raw) continue;
        try {
          const parsed = JSON.parse(raw);
          if (currentEvent === "session") callbacks.onSession?.(parsed.session_id);
          else if (currentEvent === "trace") callbacks.onTrace?.(parsed);
          else if (currentEvent === "delta") callbacks.onDelta?.(parsed.text ?? "");
          else if (currentEvent === "cart") callbacks.onCart?.(parsed);
          else if (currentEvent === "preview") callbacks.onPreview?.(parsed);
          else if (currentEvent === "order") callbacks.onOrder?.(parsed);
          else if (currentEvent === "done") callbacks.onDone?.(parsed);
          else if (currentEvent === "error") callbacks.onError?.(parsed);
        } catch {
          // Ignore malformed partial frame
        }
      }
    }
  }
}

export async function subscribeOrderEvents(
  orderId: string,
  onStatus: (order: Order) => void,
  signal: AbortSignal,
): Promise<void> {
  const token = getStoredToken();
  const resp = await fetch(`/api/orders/${orderId}/events`, {
    headers: {
      Accept: "text/event-stream",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    signal,
  });
  if (!resp.ok || !resp.body) return;
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (!signal.aborted) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() ?? "";
    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (line.startsWith("data:")) {
        try {
          onStatus(JSON.parse(line.slice(5).trim()) as Order);
        } catch {
          // skip
        }
      }
    }
  }
}
