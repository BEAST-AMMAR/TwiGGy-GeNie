import { useEffect, useState } from "react";
import {
  ChartBar,
  ChatCircleText,
  Compass,
  Moon,
  ShieldWarning,
  ShoppingBag,
  Sun,
  UserCircle,
  UsersThree,
} from "@phosphor-icons/react";
import { api, getStoredToken, setStoredToken, subscribeOrderEvents } from "./api";
import { AuthScreen } from "./components/AuthScreen";
import {
  BrowseView,
  EvalDashboardView,
  GroupOrderView,
  ProfileView,
  RedTeamLabView,
} from "./components/ExtrasViews";
import { GenieChat } from "./components/GenieChat";
import { OrderTracker, SafetyReceipt } from "./components/SafetyReceipt";
import type { Cart, Order, OrderPreview, Profile } from "./types";

type Tab = "genie" | "browse" | "group" | "redteam" | "evals" | "profile";

export default function App() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [booting, setBooting] = useState(true);
  const [tab, setTab] = useState<Tab>("genie");
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [cart, setCart] = useState<Cart | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [activeOrder, setActiveOrder] = useState<Order | null>(null);
  const [highValueStep, setHighValueStep] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [showMobileCart, setShowMobileCart] = useState(false);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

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
        if (o.orders.length > 0) setActiveOrder(o.orders[0]);
      })
      .catch(() => {
        setStoredToken(null);
      })
      .finally(() => setBooting(false));
  }, []);

  // G3: Live SSE order tracking subscription
  useEffect(() => {
    if (!activeOrder || activeOrder.status === "DELIVERED" || activeOrder.status === "CANCELLED") {
      return;
    }
    const ctrl = new AbortController();
    void subscribeOrderEvents(activeOrder.order_id, (updated) => setActiveOrder(updated), ctrl.signal);
    return () => ctrl.abort();
  }, [activeOrder?.order_id, activeOrder?.status]);

  const refreshCart = async () => {
    setCart(await api.getCart());
  };

  const handleAddDish = async (dishId: string, replace = false) => {
    setNotice(null);
    setPreview(null);
    setHighValueStep(false);
    try {
      const updated = await api.setCartItem(dishId, 1, replace);
      setCart(updated);
      setTab("genie");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not add dish.");
    }
  };

  const handlePreview = async () => {
    setBusy(true);
    setNotice(null);
    setHighValueStep(false);
    try {
      const prev = await api.previewOrder();
      setPreview(prev);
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
      setActiveOrder(order);
      setPreview(null);
      setHighValueStep(false);
      await refreshCart();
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
      setActiveOrder(await api.cancelOrder(orderId));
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
      // Ignore logout failure on expired token
    }
    setStoredToken(null);
    setProfile(null);
    setCart(null);
    setPreview(null);
    setActiveOrder(null);
  };

  if (booting) {
    return (
      <div className="auth-wrap">
        <div className="card muted">Starting Twiggy Genie... (if the server was sleeping, it wakes in a few seconds)</div>
      </div>
    );
  }

  if (!profile) {
    return (
      <AuthScreen
        onAuthenticated={(p) => {
          setProfile(p);
          void refreshCart();
        }}
      />
    );
  }

  const cartPanel = (
    <div className="side-stack">
      {notice && <div className="error-banner">{notice}</div>}

      {preview ? (
        <SafetyReceipt
          preview={preview}
          busy={busy}
          highValueStep={highValueStep}
          onConfirm={handlePlaceOrder}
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
              Empty cart. Ask Genie for something or browse open kitchens.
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
              {cart.over_profile_budget && (
                <div className="warn-banner" style={{ padding: "6px 10px", fontSize: 12 }}>
                  Above your Rs {cart.profile_budget} default budget.
                </div>
              )}
              <div className="receipt-total">
                <span>TOTAL</span>
                <span>Rs {cart.total}</span>
              </div>
              <button className="btn btn-leaf" disabled={busy} onClick={handlePreview}>
                {busy ? "Verifying..." : "Review Safety Receipt"}
              </button>
            </div>
          )}
        </div>
      )}

      {activeOrder && (
        <OrderTracker order={activeOrder} onCancel={handleCancelOrder} cancelling={busy} />
      )}
    </div>
  );

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand" onClick={() => setTab("genie")}>
            <span className="brand-title">Twiggy Genie</span>
            <span className="brand-tag">MCP Verified</span>
          </div>

          <nav className="nav-tabs" aria-label="Primary navigation">
            <button className={`nav-btn ${tab === "genie" ? "active" : ""}`} onClick={() => setTab("genie")}>
              <ChatCircleText size={16} weight="bold" /> Genie
            </button>
            <button className={`nav-btn ${tab === "browse" ? "active" : ""}`} onClick={() => setTab("browse")}>
              <Compass size={16} weight="bold" /> Menus &amp; Combos
            </button>
            <button className={`nav-btn ${tab === "group" ? "active" : ""}`} onClick={() => setTab("group")}>
              <UsersThree size={16} weight="bold" /> Group
            </button>
            <button className={`nav-btn ${tab === "redteam" ? "active" : ""}`} onClick={() => setTab("redteam")}>
              <ShieldWarning size={16} weight="bold" /> Red Team Lab
            </button>
            <button className={`nav-btn ${tab === "evals" ? "active" : ""}`} onClick={() => setTab("evals")}>
              <ChartBar size={16} weight="bold" /> Evals
            </button>
            <button className={`nav-btn ${tab === "profile" ? "active" : ""}`} onClick={() => setTab("profile")}>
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
              onCartUpdate={(c) => setCart(c)}
              onPreviewUpdate={(p) => {
                setPreview(p);
                setHighValueStep(false);
              }}
              onOrderPlaced={(o) => setActiveOrder(o)}
              onQuickAddDish={(id) => void handleAddDish(id)}
            />
            <div style={{ display: showMobileCart ? "block" : undefined }}>{cartPanel}</div>
          </div>
        )}
        {tab === "browse" && <BrowseView onAddDish={handleAddDish} />}
        {tab === "group" && <GroupOrderView />}
        {tab === "redteam" && <RedTeamLabView />}
        {tab === "evals" && <EvalDashboardView />}
        {tab === "profile" && (
          <ProfileView profile={profile} onUpdated={setProfile} onLogout={handleLogout} />
        )}
      </main>

      {cart && cart.item_count > 0 && (
        <button
          className="mobile-cart-bar"
          onClick={() => {
            setTab("genie");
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
