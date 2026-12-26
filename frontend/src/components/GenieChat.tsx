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
import { ApiError, api } from "../api";
import type { ChatMessage, Profile } from "../types";

interface GenieChatProps {
  profile: Profile;
  messages: ChatMessage[];
  streaming: boolean;
  chatError: string | null;
  onSendMessage: (text: string, onDoneText?: (fullReply: string) => void) => Promise<void>;
  onClearError: () => void;
  onSetError: (msg: string | null) => void;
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
  messages,
  streaming,
  chatError,
  onSendMessage,
  onClearError,
  onSetError,
  onQuickAddDish,
}: GenieChatProps) {
  const [input, setInput] = useState("");
  const [voiceMode, setVoiceMode] = useState(false);
  const [listening, setListening] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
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
      onSetError("Read-aloud is not supported in this browser.");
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
    onClearError();
    setInput("");
    await onSendMessage(text, (fullReply) => {
      if (voiceModeRef.current && fullReply) {
        speakText(fullReply);
      }
    });
  };

  const startBrowserSpeechFallback = () => {
    const w = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Ctor) {
      onSetError("Voice needs GEMINI_API_KEY/GROQ_API_KEY on the server (for Brave/Firefox) or Chrome/Edge SpeechRecognition.");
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
        onSetError("Your browser blocked built-in cloud speech. Server-side Gemini/Whisper voice requires valid API keys.");
      } else if (ev?.error === "not-allowed") {
        onSetError("Microphone permission was denied. Allow mic access in your browser address bar.");
      } else {
        onSetError(`Voice input failed (${ev?.error || "unknown"}). Try typing or check mic permissions.`);
      }
    };
    recog.onend = () => setListening(false);
    recogRef.current = recog;
    setListening(true);
    recog.start();
  };

  const toggleVoice = async () => {
    onClearError();
    stopSpeaking();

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
            onSetError("Recording was too short. Tap the mic, speak your order, then tap again to stop.");
            return;
          }

          setTranscribing(true);
          try {
            const res = await api.transcribeVoice(blob);
            const text = (res.transcript || "").trim();
            if (!text) {
              onSetError("No speech detected in that clip. Try speaking closer to the mic.");
            } else if (voiceModeRef.current) {
              await sendMessage(text);
            } else {
              setInput(text);
            }
          } catch (err) {
            if (err instanceof ApiError && err.code === "VOICE_PROVIDER_NOT_CONFIGURED") {
              onSetError("Server voice transcription is not configured — trying browser speech fallback.");
              startBrowserSpeechFallback();
            } else {
              onSetError(err instanceof Error ? err.message : "Voice transcription failed.");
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
          onSetError("Microphone permission denied. Allow mic access in your browser site settings.");
          return;
        }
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
                {m.meta?.fallback_used ? (
                  <span className="pill pill-turmeric" style={{ fontSize: 10 }}>
                    FALLBACK · local-rules ({String(m.meta.latency_ms ?? "")}ms)
                  </span>
                ) : m.meta?.model ? (
                  <span className="mono muted" style={{ fontSize: 10 }}>
                    {String(m.meta.model)} · {String(m.meta.latency_ms ?? "")}ms
                  </span>
                ) : m.meta?.mode ? (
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

      {chatError && (
        <div className="error-banner" style={{ margin: "0 16px 8px" }}>
          <WarningCircle size={14} weight="bold" style={{ marginRight: 6, verticalAlign: "-2px" }} />
          {chatError}
        </div>
      )}

      <div className="quick-prompts">
        {QUICK_PROMPTS.map((q) => (
          <button
            key={q}
            type="button"
            className="quick-chip"
            disabled={streaming}
            onClick={() => void sendMessage(q)}
          >
            {q}
          </button>
        ))}
      </div>

      <form
        className="chat-composer"
        onSubmit={(e) => {
          e.preventDefault();
          void sendMessage(input);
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
