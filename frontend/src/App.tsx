import { useCallback, useEffect, useState } from "react";
import {
  ChatCircleText,
  Compass,
  Moon,
  ShoppingBag,
  Sun,
  UserCircle,
  UsersThree,
} from "@phosphor-icons/react";
import { ApiError, api, getStoredToken, setStoredToken, streamChat, subscribeOrderEvents } from "./api";
import { AuthScreen } from "./components/AuthScreen";
import {
  AdminPanelView,
  BrowseView,
  GroupOrderView,
  ProfileView,
} from "./components/ExtrasViews";
import { GenieChat } from "./components/GenieChat";
import { OrderTracker, SafetyReceipt } from "./components/SafetyReceipt";
import type { Cart, ChatMessage, Order, OrderPreview, Profile, ToolTraceItem } from "./types";

type Tab = "genie" | "browse" | "group" | "profile" | "admin";

function readSession<T>(key: string, fallback: T): T {
  try {
    const raw = sessionStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

function writeSession(key: string, value: unknown): void {
  try {
    if (value === null || value === undefined) sessionStorage.removeItem(key);
    else sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // ignore storage quota errors
  }
}

function makeWelcomeMessage(profile: Profile): ChatMessage {
  return {
    id: "welcome",
    role: "assistant",
    content:
      `Ready to order in ${profile.city}. Your ${profile.diet} diet` +
      (profile.allergens.length ? ` and allergen blocks (${profile.allergens.join(", ")})` : "") +
      " are enforced in code on every tool call. Type or tap the mic in English or Hinglish.",
    tool_trace: [],
  };
}

export default function App() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [booting, setBooting] = useState(true);
  const [tab, setTab] = useState<Tab>(() => (window.location.pathname === "/admin" ? "admin" : "genie"));
  const [theme, setTheme] = useState<"light" | "dark">("light");

  // Server-backed cart & full orders list (supports multiple concurrent orders!)
  const [cart, setCart] = useState<Cart | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);

  // Top-level persisted chat & preview state (survives tab switches AND refreshes!)
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [highValueStep, setHighValueStep] = useState(false);

  // Replace-cart prompt when adding from a different restaurant
  const [pendingReplace, setPendingReplace] = useState<{ dishId: string; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [showMobileCart, setShowMobileCart] = useState(false);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  // Keep URL synced for /admin without full-page reloads
  useEffect(() => {
    const onPop = () => setTab(window.location.pathname === "/admin" ? "admin" : "genie");
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = (next: Tab) => {
    setTab(next);
    const targetPath = next === "admin" ? "/admin" : "/";
    if (window.location.pathname !== targetPath) {
      window.history.pushState({}, "", targetPath);
    }
  };

  // Persist user-scoped chat, sessionId, and pending preview in sessionStorage
  useEffect(() => {
    if (!profile) return;
    writeSession(`tg_chat:${profile.user_id}`, messages);
  }, [messages, profile]);

  useEffect(() => {
    if (!profile) return;
    writeSession(`tg_session:${profile.user_id}`, sessionId);
  }, [sessionId, profile]);

  useEffect(() => {
    if (!profile) return;
    writeSession(`tg_preview:${profile.user_id}`, preview);
  }, [preview, profile]);

  const hydrateUserSession = useCallback((p: Profile) => {
    const uid = p.user_id;
    const savedMsgs = readSession<ChatMessage[] | null>(`tg_chat:${uid}`, null);
    setMessages(savedMsgs && savedMsgs.length ? savedMsgs : [makeWelcomeMessage(p)]);
    setSessionId(readSession<string | null>(`tg_session:${uid}`, null));
    const savedPreview = readSession<OrderPreview | null>(`tg_preview:${uid}`, null);
    if (savedPreview && new Date(savedPreview.expires_at).getTime() > Date.now()) {
      setPreview(savedPreview);
    } else {
      setPreview(null);
      writeSession(`tg_preview:${uid}`, null);
    }
  }, []);

  const clearAllSessionState = useCallback(() => {
    try {
      sessionStorage.clear();
    } catch {
      // ignore
    }
    setStoredToken(null);
    setProfile(null);
    setCart(null);
    setOrders([]);
    setMessages([]);
    setSessionId(null);
    setPreview(null);
    setHighValueStep(false);
    setPendingReplace(null);
    setChatError(null);
    setNotice(null);
  }, []);

  const refreshServerState = useCallback(async () => {
    const [c, o] = await Promise.all([api.getCart(), api.listOrders()]);
    setCart(c);
    setOrders(o.orders);
  }, []);

  // Boot: restore session from stored token
  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setBooting(false);
      return;
    }
    Promise.all([api.getProfile(), api.getCart(), api.listOrders()])
      .then(([p, c, o]) => {
        setProfile(p);
        setCart(c);
        setOrders(o.orders);
        hydrateUserSession(p);
      })
      .catch(() => {
        clearAllSessionState();
      })
      .finally(() => setBooting(false));
  }, [clearAllSessionState, hydrateUserSession]);

  // Re-fetch authoritative cart & orders from server whenever returning to Genie tab
  useEffect(() => {
    if (!profile || tab !== "genie") return;
    void refreshServerState().catch((err) => {
      if (err instanceof ApiError && err.status === 401) clearAllSessionState();
    });
  }, [tab, profile, refreshServerState, clearAllSessionState]);

  // G3: Live SSE tracking for EVERY active (non-final) order simultaneously!
  const activeOrderIds = orders
    .filter((o) => o.status !== "DELIVERED" && o.status !== "CANCELLED")
    .map((o) => `${o.order_id}:${o.status}`)
    .join(",");

  useEffect(() => {
    if (!profile) return;
    const active = orders.filter((o) => o.status !== "DELIVERED" && o.status !== "CANCELLED").slice(0, 4);
    if (!active.length) return;
    const ctrls = active.map((o) => {
      const ctrl = new AbortController();
      void subscribeOrderEvents(
        o.order_id,
        (updated) => {
          setOrders((prev) => prev.map((x) => (x.order_id === updated.order_id ? updated : x)));
        },
        ctrl.signal,
      );
      return ctrl;
    });
    return () => ctrls.forEach((c) => c.abort());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile?.user_id, activeOrderIds]);

  const handleSendMessage = async (text: string, onDoneText?: (fullReply: string) => void) => {
    if (!text.trim() || streaming) return;
    setChatError(null);
    const userMsg: ChatMessage = { id: `u_${Date.now()}`, role: "user", content: text, tool_trace: [] };
    const asstId = `a_${Date.now() + 1}`;
    const asstMsg: ChatMessage = { id: asstId, role: "assistant", content: "", tool_trace: [] };

    setMessages((prev) => [...prev, userMsg, asstMsg]);
    setStreaming(true);
    let fullReply = "";

    try {
      await streamChat(text, sessionId, {
        onSession: (sid) => setSessionId(sid),
        onTrace: (item: ToolTraceItem) => {
          setMessages((prev) =>
            prev.map((m) => (m.id === asstId ? { ...m, tool_trace: [...m.tool_trace, item] } : m)),
          );
        },
        onDelta: (chunk) => {
          fullReply += chunk;
          setMessages((prev) =>
            prev.map((m) => (m.id === asstId ? { ...m, content: m.content + chunk } : m)),
          );
        },
        onCart: (c) => setCart(c),
        onPreview: (p) => {
          setPreview(p);
          setHighValueStep(false);
        },
        onOrder: (o) => {
          setPreview(null);
          setHighValueStep(false);
          setOrders((prev) => [o, ...prev.filter((x) => x.order_id !== o.order_id)]);
        },
        onDone: (meta) => {
          setMessages((prev) => prev.map((m) => (m.id === asstId ? { ...m, meta } : m)));
          onDoneText?.(fullReply);
        },
        onError: (err) => {
          if (err.code === "UNAUTHORIZED") clearAllSessionState();
          else setChatError(`${err.code}: ${err.message}`);
        },
      });
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Could not reach Genie. Cart controls still work.");
    } finally {
      setStreaming(false);
    }
  };

  const handleAddDish = async (dishId: string, replace = false) => {
    setNotice(null);
    setPendingReplace(null);
    setPreview(null);
    setHighValueStep(false);
    try {
      const updated = await api.setCartItem(dishId, 1, replace);
      setCart(updated);
      navigate("genie");
    } catch (err) {
      if (err instanceof ApiError && err.code === "DIFFERENT_RESTAURANT") {
        setPendingReplace({ dishId, message: err.message });
        navigate("genie");
      } else if (err instanceof ApiError && err.status === 401) {
        clearAllSessionState();
      } else {
        setNotice(err instanceof Error ? err.message : "Could not add dish.");
      }
    }
  };

  const handlePreview = async () => {
    setBusy(true);
    setNotice(null);
    setHighValueStep(false);
    try {
      setPreview(await api.previewOrder());
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Preview failed.");
    } finally {
      setBusy(false);
    }
  };

  const handlePlaceOrder = async () => {
    if (!preview) return;
    setBusy(true);
    setNotice(null);
    try {
      const order = await api.placeOrder(
        preview.confirmation_id,
        preview.requires_high_value_confirmation ? highValueStep : false,
      );
      setOrders((prev) => [order, ...prev.filter((x) => x.order_id !== order.order_id)]);
      setPreview(null);
      setHighValueStep(false);
      await refreshServerState();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Order placement failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleCancelOrder = async (orderId: string) => {
    setBusy(true);
    setNotice(null);
    try {
      const updated = await api.cancelOrder(orderId);
      setOrders((prev) => prev.map((x) => (x.order_id === orderId ? updated : x)));
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Cancel failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    clearAllSessionState();
    navigate("genie");
  };

  // Allow direct /admin access even without a customer account (server enforces X-Admin-Key!)
  if (tab === "admin") {
    return (
      <div className="app-shell">
        <header className="topbar">
          <div className="topbar-inner">
            <div className="brand" onClick={() => navigate("genie")}>
              <span className="brand-title">Twiggy Genie</span>
              <span className="brand-tag">Admin</span>
            </div>
            <button
              className="btn btn-sm"
              style={{ padding: "4px 8px" }}
              onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
              aria-label="Toggle theme"
            >
              {theme === "light" ? <Moon size={14} weight="bold" /> : <Sun size={14} weight="bold" />}
            </button>
          </div>
        </header>
        <main className="main-container">
          <AdminPanelView onBack={() => navigate("genie")} />
        </main>
      </div>
    );
  }

  if (booting) {
    return (
      <div className="auth-wrap" style={{ display: "grid", placeItems: "center" }}>
        <div className="card muted">Starting Twiggy Genie...</div>
      </div>
    );
  }

  if (!profile) {
    return (
      <AuthScreen
        onAuthenticated={(p) => {
          setProfile(p);
          hydrateUserSession(p);
          void refreshServerState();
        }}
      />
    );
  }

  const cartPanel = (
    <div className="side-stack">
      {notice && <div className="error-banner">{notice}</div>}

      {pendingReplace && (
        <div className="warn-banner stack" style={{ gap: 8 }}>
          <div>{pendingReplace.message}</div>
          <div className="row">
            <button className="btn btn-sm btn-primary" onClick={() => void handleAddDish(pendingReplace.dishId, true)}>
              Yes, Replace Cart
            </button>
            <button className="btn btn-sm" onClick={() => setPendingReplace(null)}>
              Keep Current Cart
            </button>
          </div>
        </div>
      )}

      {preview ? (
        <SafetyReceipt
          preview={preview}
          busy={busy}
          highValueStep={highValueStep}
          onConfirm={() => void handlePlaceOrder()}
          onRequestHighValue={() => setHighValueStep(true)}
          onDiscard={() => {
            setPreview(null);
            setHighValueStep(false);
          }}
        />
      ) : (
        <div className="card" style={{ padding: 16 }}>
          <div className="row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
            <div className="row">
              <ShoppingBag size={18} weight="bold" />
              <strong>Your Cart</strong>
            </div>
            {cart && cart.items.length > 0 && (
              <button
                className="btn btn-sm"
                onClick={async () => {
                  setCart(await api.clearCart());
                  setPreview(null);
                }}
              >
                Clear
              </button>
            )}
          </div>

          {!cart || cart.items.length === 0 ? (
            <div className="muted">
              Empty cart. You can place another order anytime — even while a previous order is on the way.
            </div>
          ) : (
            <div className="stack" style={{ gap: 8 }}>
              <div className="muted mono" style={{ fontSize: 11 }}>
                {cart.restaurant?.name} · ETA ~{cart.eta_minutes}m
              </div>
              {cart.items.map((item) => (
                <div
                  key={item.dish_id}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    fontSize: 13,
                    padding: "4px 0",
                    borderBottom: "1px dotted var(--border)",
                  }}
                >
                  <div>
                    <div>{item.name}</div>
                    <div className="mono muted" style={{ fontSize: 11 }}>
                      Rs {item.unit_price} each
                    </div>
                  </div>
                  <div className="row" style={{ gap: 4 }}>
                    <button
                      className="btn btn-sm"
                      style={{ padding: "2px 8px" }}
                      onClick={async () => {
                        setCart(await api.setCartItem(item.dish_id, item.qty - 1));
                        setPreview(null);
                      }}
                    >
                      -
                    </button>
                    <span className="mono" style={{ minWidth: 18, textAlign: "center" }}>{item.qty}</span>
                    <button
                      className="btn btn-sm"
                      style={{ padding: "2px 8px" }}
                      onClick={async () => {
                        setCart(await api.setCartItem(item.dish_id, item.qty + 1));
                        setPreview(null);
                      }}
                    >
                      +
                    </button>
                  </div>
                </div>
              ))}
              {cart.over_profile_budget && cart.profile_budget < 50000 && (
                <div className="warn-banner" style={{ padding: "6px 10px", fontSize: 12 }}>
                  Above your Rs {cart.profile_budget} default budget.
                </div>
              )}
              <div className="receipt-total">
                <span>TOTAL</span>
                <span>Rs {cart.total}</span>
              </div>
              <button className="btn btn-leaf" disabled={busy} onClick={() => void handlePreview()}>
                {busy ? "Verifying..." : "Review Safety Receipt"}
              </button>
            </div>
          )}
        </div>
      )}

      {orders.length > 0 && (
        <div className="stack" style={{ gap: 10 }}>
          <div className="mono muted" style={{ fontSize: 11, paddingLeft: 2 }}>
            YOUR ORDERS ({orders.length})
          </div>
          {orders.slice(0, 5).map((ord) => (
            <OrderTracker
              key={ord.order_id}
              order={ord}
              onCancel={(id) => void handleCancelOrder(id)}
              cancelling={busy}
            />
          ))}
        </div>
      )}
    </div>
  );

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand" onClick={() => navigate("genie")}>
            <span className="brand-title">Twiggy Genie</span>
            <span className="brand-tag">MCP Verified</span>
          </div>

          <nav className="nav-tabs" aria-label="Primary navigation">
            <button className={`nav-btn ${tab === "genie" ? "active" : ""}`} onClick={() => navigate("genie")}>
              <ChatCircleText size={16} weight="bold" /> Genie
            </button>
            <button className={`nav-btn ${tab === "browse" ? "active" : ""}`} onClick={() => navigate("browse")}>
              <Compass size={16} weight="bold" /> Menus &amp; Combos
            </button>
            <button className={`nav-btn ${tab === "group" ? "active" : ""}`} onClick={() => navigate("group")}>
              <UsersThree size={16} weight="bold" /> Group
            </button>
            <button className={`nav-btn ${tab === "profile" ? "active" : ""}`} onClick={() => navigate("profile")}>
              <UserCircle size={16} weight="bold" /> Profile &amp; MCP
            </button>
          </nav>

          <div className="profile-strip">
            <span className="pill pill-neutral">{profile.city}</span>
            <span className="pill pill-leaf">{profile.diet}</span>
            {profile.allergens.map((a) => (
              <span key={a} className="pill pill-chilli">no {a}</span>
            ))}
            <button
              className="btn btn-sm"
              style={{ padding: "4px 8px" }}
              onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
              aria-label="Toggle theme"
            >
              {theme === "light" ? <Moon size={14} weight="bold" /> : <Sun size={14} weight="bold" />}
            </button>
          </div>
        </div>
      </header>

      <main className="main-container">
        {tab === "genie" && (
          <div className="genie-grid">
            <GenieChat
              profile={profile}
              messages={messages}
              streaming={streaming}
              chatError={chatError}
              onSendMessage={handleSendMessage}
              onClearError={() => setChatError(null)}
              onSetError={(msg) => setChatError(msg)}
              onQuickAddDish={(id) => void handleAddDish(id)}
            />
            <div style={{ display: showMobileCart ? "block" : undefined }}>{cartPanel}</div>
          </div>
        )}
        {tab === "browse" && <BrowseView onAddDish={handleAddDish} />}
        {tab === "group" && <GroupOrderView />}
        {tab === "profile" && (
          <ProfileView profile={profile} onUpdated={setProfile} onLogout={() => void handleLogout()} />
        )}
      </main>

      <footer
        style={{
          borderTop: "1px solid var(--border)",
          padding: "12px 20px",
          fontSize: 12,
          color: "var(--ink-muted)",
          display: "flex",
          justifyContent: "space-between",
          maxWidth: 1280,
          width: "100%",
          margin: "0 auto",
        }}
      >
        <span>Twiggy Genie · Safety rules enforced in code</span>
        <button
          type="button"
          onClick={() => navigate("admin")}
          style={{ background: "none", border: 0, cursor: "pointer", color: "var(--ink-muted)", fontSize: 12 }}
        >
          Admin
        </button>
      </footer>

      {cart && cart.item_count > 0 && (
        <button
          className="mobile-cart-bar"
          onClick={() => {
            navigate("genie");
            setShowMobileCart((s) => !s);
            window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
          }}
        >
          <span>{cart.item_count} item(s) · Rs {cart.total}</span>
          <span>View Safety Receipt</span>
        </button>
      )}
    </div>
  );
}
