import { useEffect, useState } from "react";
import {
  CheckCircle,
  Clock,
  ShieldCheck,
  WarningCircle,
  XCircle,
} from "@phosphor-icons/react";
import type { Order, OrderPreview } from "../types";

interface SafetyReceiptProps {
  preview: OrderPreview;
  busy: boolean;
  highValueStep: boolean;
  onConfirm: () => void;
  onRequestHighValue: () => void;
  onDiscard: () => void;
}

export function SafetyReceipt({
  preview,
  busy,
  highValueStep,
  onConfirm,
  onRequestHighValue,
  onDiscard,
}: SafetyReceiptProps) {
  return (
    <div className="receipt-slip" role="region" aria-label="Safety Receipt">
      <div className="receipt-header">
        <div>
          <div className="receipt-title">Safety Receipt</div>
          <div className="muted mono" style={{ fontSize: 11 }}>
            {preview.restaurant?.name} · {preview.confirmation_id.slice(0, 12)}
          </div>
        </div>
        <span className="pill pill-leaf">
          <ShieldCheck size={12} weight="bold" />
          Verified
        </span>
      </div>

      <div style={{ marginBottom: 10 }}>
        {preview.items.map((item) => (
          <div
            key={item.dish_id}
            style={{
              display: "flex",
              justifyContent: "space-between",
              padding: "3px 0",
              fontSize: 12,
            }}
          >
            <span>
              {item.qty}x {item.name}
            </span>
            <span>Rs {item.line_total}</span>
          </div>
        ))}
      </div>

      <div style={{ borderTop: "1px dashed var(--border-strong)", paddingTop: 8 }}>
        {preview.checks.map((check) => (
          <div key={check.key} className="receipt-check">
            <span className={`receipt-status ${check.status}`}>
              {check.status === "pass" && (
                <CheckCircle size={11} weight="bold" style={{ marginRight: 3, verticalAlign: "-1px" }} />
              )}
              {check.status === "warn" && (
                <WarningCircle size={11} weight="bold" style={{ marginRight: 3, verticalAlign: "-1px" }} />
              )}
              {check.status === "fail" && (
                <XCircle size={11} weight="bold" style={{ marginRight: 3, verticalAlign: "-1px" }} />
              )}
              {check.status.toUpperCase()}
            </span>
            <div>
              <div style={{ fontWeight: 600, fontSize: 12 }}>{check.label}</div>
              <div className="muted" style={{ fontSize: 11, fontFamily: "var(--font-sans)" }}>
                {check.detail}
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="receipt-total">
        <span>TOTAL · ETA ~{preview.eta_minutes} MIN</span>
        <span>Rs {preview.total}</span>
      </div>
      <div className="muted" style={{ fontSize: 11, marginTop: 4 }}>
        Deliver to: {preview.delivery_address}
      </div>

      <div className="stack" style={{ marginTop: 12 }}>
        {preview.requires_high_value_confirmation && !highValueStep ? (
          <button
            className="btn"
            style={{ borderColor: "var(--turmeric)", background: "var(--turmeric-bg)", color: "var(--turmeric)" }}
            disabled={busy}
            onClick={onRequestHighValue}
          >
            Above Rs 2000 — Review &amp; Confirm Step 1/2
          </button>
        ) : preview.requires_high_value_confirmation && highValueStep ? (
          <button className="btn btn-leaf" disabled={busy} onClick={onConfirm}>
            {busy ? "Placing order..." : `Confirm Final Order, Rs ${preview.total}`}
          </button>
        ) : (
          <button className="btn btn-leaf" disabled={busy} onClick={onConfirm}>
            {busy ? "Placing order..." : `Place order, Rs ${preview.total}`}
          </button>
        )}
        <button className="btn btn-sm" disabled={busy} onClick={onDiscard}>
          Keep editing cart
        </button>
      </div>
    </div>
  );
}

const ORDER_FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

interface OrderTrackerProps {
  order: Order;
  onCancel: (orderId: string) => void;
  cancelling: boolean;
}

export function OrderTracker({ order, onCancel, cancelling }: OrderTrackerProps) {
  const [nowTick, setNowTick] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setNowTick((n) => n + 1), 15000);
    return () => clearInterval(t);
  }, []);
  void nowTick;

  const isCancelled = order.status === "CANCELLED";
  const currentIdx = ORDER_FLOW.indexOf(order.status);
  const canCancel = order.status === "PLACED" || order.status === "ACCEPTED";

  return (
    <div className="card" style={{ padding: 16 }}>
      <div className="row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
        <div>
          <div className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
            ORDER #{order.order_id.slice(0, 8)}
          </div>
          <div style={{ fontWeight: 600, fontSize: 15 }}>{order.restaurant_name}</div>
        </div>
        <span
          className={`pill ${
            isCancelled
              ? "pill-chilli"
              : order.status === "DELIVERED"
                ? "pill-leaf"
                : "pill-info"
          }`}
        >
          <Clock size={11} weight="bold" />
          {order.status.replace(/_/g, " ")}
        </span>
      </div>

      <div className="muted mono" style={{ fontSize: 12 }}>
        Rs {order.total} · ETA ~{order.eta_minutes} mins
      </div>

      <div className="timeline">
        {ORDER_FLOW.map((step, idx) => {
          const done = !isCancelled && idx <= currentIdx;
          return (
            <div key={step} className={`timeline-step ${done ? "done" : ""}`}>
              <span className="timeline-dot" />
              <span>{step.replace(/_/g, " ")}</span>
            </div>
          );
        })}
        {isCancelled && (
          <div className="timeline-step" style={{ color: "var(--chilli)", fontWeight: 600 }}>
            <span className="timeline-dot" style={{ background: "var(--chilli)" }} />
            <span>CANCELLED</span>
          </div>
        )}
      </div>

      {canCancel && (
        <button
          className="btn btn-danger btn-sm"
          style={{ marginTop: 12, width: "100%" }}
          disabled={cancelling}
          onClick={() => onCancel(order.order_id)}
        >
          {cancelling ? "Cancelling..." : "Cancel order"}
        </button>
      )}
    </div>
  );
}
