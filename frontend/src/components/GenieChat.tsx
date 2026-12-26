import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ClockCountdown,
  Microphone,
  MicrophoneSlash,
  SpeakerHigh,
  SpeakerSlash,
  TerminalWindow,
  WarningCircle,
} from "@phosphor-icons/react";
import { ApiError, api, streamChat } from "../api";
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
  onerror: ((ev: { error?: string }) => void) | null;
  onend: (() => void) | null;
}

function pickBestVoice(): SpeechSynthesisVoice | null {
  if (!("speechSynthesis" in window)) return null;
  const voices = window.speechSynthesis.getVoices();
  if (!voices.length) return null;
  return (
    voices.find((v) => v.lang.toLowerCase() === "en-in") ||
    voices.find((v) => v.lang.toLowerCase().startsWith("en-")) ||
    voices.find((v) => v.default) ||
    voices[0]
  );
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
        " are enforced in code on every tool call. Type or tap the mic in English or Hinglish.",
      tool_trace: [],
    },
  ]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [voiceMode, setVoiceMode] = useState(false);
  const [listening, setListening] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [contextBanner, setContextBanner] = useState<{ label: string; cuisines: string; note: string; weather?: string } | null>(null);
  const [usuals, setUsuals] = useState<Array<{ dish_id: string; name: string; restaurant_name: string; price: number }>>([]);

  const endRef = useRef<HTMLDivElement | null>(null);
  const recogRef = useRef<SpeechRecognitionInstance | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<number | null>(null);
  const voiceModeRef = useRef(voiceMode);

  useEffect(() => {
    voiceModeRef.current = voiceMode;
  }, [voiceMode]);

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

    // Preload browser speechSynthesis voices (some browsers populate async).
    if ("speechSynthesis" in window) {
      window.speechSynthesis.getVoices();
    }
    return () => {
      stopRecordingResources();
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    };
  }, [profile.city]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const stopRecordingResources = () => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setRecordSeconds(0);
  };

  const speakText = (text: string) => {
    if (!("speechSynthesis" in window)) {
      setError("Read-aloud is not supported in this browser.");
      return;
    }
    window.speechSynthesis.cancel();
    const cleaned = text.replace(/[*_`#]/g, "").trim();
    if (!cleaned) return;
    const utt = new SpeechSynthesisUtterance(cleaned);
    const voice = pickBestVoice();
    if (voice) utt.voice = voice;
    utt.lang = voice?.lang || "en-IN";
    utt.rate = 1.02;
    utt.onstart = () => setSpeaking(true);
    utt.onend = () => setSpeaking(false);
    utt.onerror = () => setSpeaking(false);
    window.speechSynthesis.speak(utt);
  };

  const stopSpeaking = () => {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    setSpeaking(false);
  };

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
        onCart: (c) => onCartUpdate(c),
        onPreview: (p) => onPreviewUpdate(p),
        onOrder: (o) => {
          onPreviewUpdate(null);
          onOrderPlaced(o);
        },
        onDone: (meta) => {
          setMessages((prev) => prev.map((m) => (m.id === asstId ? { ...m, meta } : m)));
          if (voiceModeRef.current && fullReply) {
            speakText(fullReply);
          }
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

  const startBrowserSpeechFallback = () => {
    const w = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Ctor) {
      setError("Voice needs GEMINI_API_KEY in .env (for Brave/Firefox) or a browser with SpeechRecognition (Chrome/Edge).");
      return;
    }
    const recog = new Ctor();
    recog.lang = "en-IN";
    recog.interimResults = false;
    recog.maxAlternatives = 1;
    recog.onresult = (ev) => {
      const transcript = ev.results?.[0]?.[0]?.transcript?.trim();
      if (transcript) {
        if (voiceModeRef.current) void sendMessage(transcript);
        else setInput(transcript);
      }
    };
    recog.onerror = (ev) => {
      setListening(false);
      if (ev?.error === "network") {
        setError("Your browser (e.g. Brave) blocked built-in cloud speech. Add GEMINI_API_KEY to .env to use direct Gemini voice transcription.");
      } else if (ev?.error === "not-allowed") {
        setError("Microphone permission was denied. Allow mic access in your browser address bar and try again.");
      } else {
        setError(`Voice input failed (${ev?.error || "unknown"}). Try typing or check mic permissions.`);
      }
    };
    recog.onend = () => setListening(false);
    recogRef.current = recog;
    setListening(true);
    recog.start();
  };

  const toggleVoice = async () => {
    setError(null);
    stopSpeaking();

    // Stop active recording / recognition
    if (listening) {
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
        mediaRecorderRef.current.stop();
        return;
      }
      if (recogRef.current) {
        recogRef.current.stop();
        setListening(false);
        return;
      }
    }

    // Prefer MediaRecorder -> Gemini backend (/api/voice/transcribe): works in Brave, Firefox, Chrome, Safari!
    if (navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined") {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        streamRef.current = stream;
        const mimeCandidates = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
        const chosenMime = mimeCandidates.find((m) => MediaRecorder.isTypeSupported(m));
        const recorder = chosenMime ? new MediaRecorder(stream, { mimeType: chosenMime }) : new MediaRecorder(stream);

        chunksRef.current = [];
        recorder.ondataavailable = (ev) => {
          if (ev.data.size > 0) chunksRef.current.push(ev.data);
        };
        recorder.onstop = async () => {
          setListening(false);
          const mime = recorder.mimeType || chosenMime || "audio/webm";
          const blob = new Blob(chunksRef.current, { type: mime });
          stopRecordingResources();

          if (blob.size < 400) {
            setError("Recording was too short. Tap the mic, speak your order, then tap again to stop.");
            return;
          }

          setTranscribing(true);
          try {
            const res = await api.transcribeVoice(blob);
            const text = (res.transcript || "").trim();
            if (!text) {
              setError("No speech detected in that clip. Try speaking closer to the mic.");
            } else if (voiceModeRef.current) {
              await sendMessage(text);
            } else {
              setInput(text);
            }
          } catch (err) {
            if (err instanceof ApiError && err.code === "VOICE_PROVIDER_NOT_CONFIGURED") {
              setError("GEMINI_API_KEY is not set in .env yet — trying browser speech fallback. (Brave blocks built-in speech until GEMINI_API_KEY is added.)");
              startBrowserSpeechFallback();
            } else {
              setError(err instanceof Error ? err.message : "Voice transcription failed.");
            }
          } finally {
            setTranscribing(false);
          }
        };

        mediaRecorderRef.current = recorder;
        recorder.start();
        setListening(true);
        setRecordSeconds(0);
        timerRef.current = window.setInterval(() => setRecordSeconds((s) => s + 1), 1000);
        return;
      } catch (err) {
        stopRecordingResources();
        if (err instanceof DOMException && err.name === "NotAllowedError") {
          setError("Microphone permission denied. Allow mic access in your browser site settings.");
          return;
        }
        // Fall through to browser speech API
      }
    }

    startBrowserSpeechFallback();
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
        <div className="row">
          <button
            type="button"
            className={`btn btn-sm ${voiceMode ? "btn-leaf" : ""}`}
            onClick={() => {
              if (voiceMode) stopSpeaking();
              setVoiceMode((v) => !v);
            }}
            title="When enabled, voice input auto-sends and Genie speaks replies aloud"
          >
            {voiceMode ? <SpeakerHigh size={13} weight="bold" /> : <SpeakerSlash size={13} weight="bold" />}
            Voice Mode: {voiceMode ? "ON" : "OFF"}
          </button>
          {speaking && (
            <button type="button" className="btn btn-sm btn-danger" onClick={stopSpeaking}>
              Stop Audio
            </button>
          )}
        </div>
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

      {listening && (
        <div className="warn-banner" style={{ margin: "0 16px 8px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span>Recording voice clip ({recordSeconds}s)... speak your order clearly, then tap the mic to finish.</span>
          <button type="button" className="btn btn-sm btn-danger" onClick={() => void toggleVoice()}>
            Stop &amp; Transcribe
          </button>
        </div>
      )}

      {transcribing && (
        <div className="pill pill-info" style={{ margin: "0 16px 8px", alignSelf: "flex-start" }}>
          Transcribing your voice clip...
        </div>
      )}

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
          disabled={transcribing || streaming}
          onClick={() => void toggleVoice()}
          aria-label={listening ? "Stop voice recording" : "Start voice recording"}
          style={listening ? { borderColor: "var(--chilli)", color: "var(--chilli)", background: "var(--chilli-bg)" } : undefined}
        >
          {listening ? <MicrophoneSlash size={16} weight="bold" /> : <Microphone size={16} weight="bold" />}
        </button>
        <input
          className="input"
          placeholder={listening ? "Listening..." : transcribing ? "Transcribing..." : "Ask Genie in English or Hinglish..."}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={streaming || transcribing}
        />
        <button type="submit" className="btn btn-primary" disabled={streaming || transcribing || !input.trim()}>
          {streaming ? "..." : <ArrowRight size={16} weight="bold" />}
        </button>
      </form>
    </div>
  );
}
