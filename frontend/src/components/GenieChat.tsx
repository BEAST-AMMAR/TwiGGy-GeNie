import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ClockCountdown,
  Microphone,
  MicrophoneSlash,
  SpeakerHigh,
  TerminalWindow,
  WarningCircle,
} from "@phosphor-icons/react";
import { api, streamChat } from "../api";
import type { Cart, ChatMessage, Order, OrderPreview, Profile, ToolTraceItem } from "../types";

interface GenieChatProps {
  profile: Profile;
  onCartUpdate: (cart: Cart) => void;
  onPreviewUpdate: (preview: OrderPreview | null) => void;
  onOrderPlaced: (order: Order) => void;
  onQuickAddDish: (dishId: string) => void;
}

const QUICK_PROMPTS = [
  "Order something spicy under 300 in 30 minutes",
  "Kuch halka veg lunch batao",
  "Something nice",
  "Chinese food, I am allergic to soy",
  "Order from Spice House 7",
  "Make it two",
];

interface SpeechRecognitionInstance {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
}

export function GenieChat({
  profile,
  onCartUpdate,
  onPreviewUpdate,
  onOrderPlaced,
  onQuickAddDish,
}: GenieChatProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        `Ready to order in ${profile.city}. Your ${profile.diet} diet` +
        (profile.allergens.length ? ` and allergen blocks (${profile.allergens.join(", ")})` : "") +
        " are enforced in code on every tool call. You can type in English or Hinglish.",
      tool_trace: [],
    },
  ]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [contextBanner, setContextBanner] = useState<{ label: string; cuisines: string; note: string; weather?: string } | null>(null);
  const [usuals, setUsuals] = useState<Array<{ dish_id: string; name: string; restaurant_name: string; price: number }>>([]);
  const endRef = useRef<HTMLDivElement | null>(null);
  const recogRef = useRef<SpeechRecognitionInstance | null>(null);

  useEffect(() => {
    api.getContextSuggestions()
      .then((res) => {
        setContextBanner({
          label: res.time_context.label,
          cuisines: res.time_context.suggested_cuisines,
          note: res.time_context.note,
          weather: res.weather.available && res.weather.temp_c !== null ? `${res.weather.condition}, ${res.weather.temp_c} C` : undefined,
        });
      })
      .catch(() => {});
    api.getUsual()
      .then((res) => {
        if (res.has_history) setUsuals(res.suggestions.slice(0, 3));
      })
      .catch(() => {});
  }, [profile.city]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const sendMessage = async (rawText: string) => {
    const text = rawText.trim();
    if (!text || streaming) return;
    setError(null);
    setInput("");

    const userMsg: ChatMessage = {
      id: `u_${Date.now()}`,
      role: "user",
      content: text,
      tool_trace: [],
    };
    const asstId = `a_${Date.now() + 1}`;
    const asstMsg: ChatMessage = {
      id: asstId,
      role: "assistant",
      content: "",
      tool_trace: [],
    };

    setMessages((prev) => [...prev, userMsg, asstMsg]);
    setStreaming(true);

    try {
      await streamChat(text, sessionId, {
        onSession: (sid) => setSessionId(sid),
        onTrace: (item: ToolTraceItem) => {
          setMessages((prev) =>
            prev.map((m) => (m.id === asstId ? { ...m, tool_trace: [...m.tool_trace, item] } : m)),
          );
        },
        onDelta: (chunk) => {
          setMessages((prev) =>
            prev.map((m) => (m.id === asstId ? { ...m, content: m.content + chunk } : m)),
          );
        },
        onCart: (c) => onCartUpdate(c),
        onPreview: (p) => onPreviewUpdate(p),
        onOrder: (o) => {
          onPreviewUpdate(null);
          onOrderPlaced(o);
        },
        onDone: (meta) => {
          setMessages((prev) => prev.map((m) => (m.id === asstId ? { ...m, meta } : m)));
        },
        onError: (err) => {
          setError(`${err.code}: ${err.message}`);
        },
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach Genie. Cart controls still work.");
    } finally {
      setStreaming(false);
    }
  };

  const toggleVoice = () => {
    const w = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Ctor) {
      setError("Voice input is not supported in this browser. Try Chrome or Edge.");
      return;
    }
    if (listening && recogRef.current) {
      recogRef.current.stop();
      setListening(false);
      return;
    }
    const recog = new Ctor();
    recog.lang = "en-IN";
    recog.interimResults = false;
    recog.maxAlternatives = 1;
    recog.onresult = (ev) => {
      const transcript = ev.results?.[0]?.[0]?.transcript;
      if (transcript) setInput(transcript);
    };
    recog.onerror = () => setListening(false);
    recog.onend = () => setListening(false);
    recogRef.current = recog;
    setListening(true);
    recog.start();
  };

  const speakText = (text: string) => {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utt = new SpeechSynthesisUtterance(text);
    utt.lang = "en-IN";
    window.speechSynthesis.speak(utt);
  };

  return (
    <div className="card chat-panel">
      <div className="chat-context-bar">
        <div className="row">
          <ClockCountdown size={15} weight="bold" color="var(--leaf)" />
          <strong>{contextBanner?.label ?? "Genie"}</strong>
          {contextBanner?.weather && <span className="pill pill-info">{contextBanner.weather}</span>}
          <span className="muted">{contextBanner?.note ?? "Tell Genie what you want to eat."}</span>
        </div>
        {contextBanner?.cuisines && (
          <span className="mono muted" style={{ fontSize: 11 }}>
            Try: {contextBanner.cuisines}
          </span>
        )}
      </div>

      {usuals.length > 0 && (
        <div
          style={{
            padding: "8px 16px",
            borderBottom: "1px solid var(--border)",
            display: "flex",
            alignItems: "center",
            gap: 8,
            flexWrap: "wrap",
          }}
        >
          <span className="mono muted" style={{ fontSize: 11 }}>YOUR USUAL?</span>
          {usuals.map((u) => (
            <button
              key={u.dish_id}
              type="button"
              className="quick-chip"
              onClick={() => onQuickAddDish(u.dish_id)}
            >
              {u.name} · Rs {u.price}
            </button>
          ))}
        </div>
      )}

      <div className="chat-messages">
        {messages.map((m) => (
          <div key={m.id} className={`msg-row ${m.role}`}>
            {m.tool_trace.length > 0 && (
              <div className="trace-list">
                {m.tool_trace.map((t, idx) => (
                  <details key={`${m.id}_t_${idx}`} className="trace-chip">
                    <summary>
                      <TerminalWindow size={12} weight="bold" />
                      <span style={{ color: t.ok ? "var(--leaf-ink)" : "var(--chilli)" }}>
                        {t.ok ? "OK" : "ERR"}
                      </span>
                      <span>{t.label}</span>
                    </summary>
                    <pre>{JSON.stringify({ tool: t.tool, args: t.args }, null, 2)}</pre>
                  </details>
                ))}
              </div>
            )}
            <div className="msg-bubble">
              {m.content || (streaming && m.role === "assistant" ? "Checking safe kitchens..." : "")}
            </div>
            {m.role === "assistant" && m.content && (
              <div className="row" style={{ gap: 10 }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  style={{ padding: "2px 8px", fontSize: 11, borderColor: "transparent" }}
                  onClick={() => speakText(m.content)}
                  title="Read reply aloud"
                >
                  <SpeakerHigh size={13} weight="bold" />
                  Listen
                </button>
                {m.meta?.mode ? (
                  <span className="mono muted" style={{ fontSize: 10 }}>
                    {String(m.meta.mode)} · {String(m.meta.latency_ms ?? "")}ms
                  </span>
                ) : null}
              </div>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>

      {error && (
        <div className="error-banner" style={{ margin: "0 16px 8px" }}>
          <WarningCircle size={14} weight="bold" style={{ marginRight: 6, verticalAlign: "-2px" }} />
          {error}
        </div>
      )}

      <div className="quick-prompts">
        {QUICK_PROMPTS.map((q) => (
          <button
            key={q}
            type="button"
            className="quick-chip"
            disabled={streaming}
            onClick={() => sendMessage(q)}
          >
            {q}
          </button>
        ))}
      </div>

      <form
        className="chat-composer"
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(input);
        }}
      >
        <button
          type="button"
          className="btn btn-sm"
          onClick={toggleVoice}
          aria-label={listening ? "Stop voice input" : "Start voice input"}
          style={listening ? { borderColor: "var(--chilli)", color: "var(--chilli)" } : undefined}
        >
          {listening ? <MicrophoneSlash size={16} weight="bold" /> : <Microphone size={16} weight="bold" />}
        </button>
        <input
          className="input"
          placeholder="Ask Genie in English or Hinglish..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={streaming}
        />
        <button type="submit" className="btn btn-primary" disabled={streaming || !input.trim()}>
          {streaming ? "..." : <ArrowRight size={16} weight="bold" />}
        </button>
      </form>
    </div>
  );
}
