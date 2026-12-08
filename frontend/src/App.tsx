
import { useCallback, useEffect, useRef, useState } from "react";
import "./dashboard.css";
import { Speaker } from "./voice/speaker";
import { FOLLOW_UP_MS, parseWake } from "./voice/wake";
import Hologram from "./components/Hologram";
import { Gauge, Icon, Ring, Spark } from "./components/ui";
import Wave from "./components/Wave";
import { voice } from "./voice/energy";
import { API_BASE_URL, JSON_HEADERS, apiFetch, type User } from "./api";
import { SecurityPanel, TasksNotes } from "./components/PersonalPanels";

type Mode = "local" | "online" | "hybrid";

type AssistantState =
  | "STANDBY"
  | "LISTENING"
  | "THINKING"
  | "SPEAKING"
  | "ERROR";

type Message = {
  role: "user" | "assistant";
  content: string;
  sources?: { url: string; title: string }[];
  suggestions?: string;
  provider?: string;
  sentOnline?: boolean;
  fallbackReason?: string;
  confirm?: boolean;
};

type Fact = { id: number; content: string };

type SystemStatus = {
  claude: { configured: boolean; model: string };
  ollama: { available: boolean; model: string };
};

type Metrics = {
  cpu: number | null;
  ram: { used: number; total: number } | null;
  disk: { used: number; total: number } | null;
};

type Activity = { id: number; text: string; time: string; tone: string };

const VIEWS = [
  ["home", "Home", "home"],
  ["chat", "AI Chat", "chat"],
  ["voice", "Voice Assistant", "mic"],
  ["automation", "Automation", "bolt"],
  ["monitor", "System Monitor", "monitor"],
  ["memory", "Memory & History", "data"],
  ["apps", "Applications", "apps"],
  ["calendar", "Calendar & Reminders", "calendar"],
  ["tasks", "Tasks & Notes", "notes"],
  ["settings", "Settings", "gear"],
] as const;

type View = (typeof VIEWS)[number][0];

type Reminder = { id: number; title: string; due: string };
type Weather = { temperature: number; label: string; day: boolean };

// Weather location
const CITY = { name: "Colombo", latitude: 6.93, longitude: 79.85 };

const AUTOMATIONS = [
  "Volume up", "Volume down", "Mute", "Play music", "Pause music", "Next song", "Previous song",
  "Open settings", "Open wifi settings", "Open bluetooth settings", "Open sound settings",
  "Open display settings", "What time is it", "What is the date", "Lock my computer",
];

const APPLICATIONS = [
  "Open VS Code", "Open notepad", "Open calculator", "Open paint", "Open file explorer",
  "Open task manager", "Open snipping tool", "Open downloads", "Open documents", "Open pictures",
  "Open YouTube", "Open Google", "Open GitHub", "Open Gmail", "Open ChatGPT", "Open WhatsApp",
];

const weatherLabel = (code: number) =>
  code === 0 ? "Clear" : code <= 2 ? "Partly cloudy" : code === 3 ? "Cloudy" : code <= 48 ? "Fog"
    : code <= 67 || (code >= 80 && code <= 82) ? "Rain" : code >= 95 ? "Thunderstorm" : "Showers";

const dueText = (due: string) =>
  new Date(due).toLocaleString([], { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

const gb = (bytes: number) => bytes / 1024 ** 3;
const percentOf = (part?: { used: number; total: number } | null) =>
  part ? Math.round((part.used / part.total) * 100) : null;


type Conversation = {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
};

type SpeechRecognitionAlternative = {
  transcript: string;
};

type SpeechRecognitionResult = {
  0: SpeechRecognitionAlternative;
  isFinal: boolean;
};

type SpeechRecognitionEvent = {
  results: ArrayLike<SpeechRecognitionResult>;
  resultIndex: number;
};

type SpeechRecognitionInstance = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

type SpeechWindow = Window & {
  SpeechRecognition?: new () => SpeechRecognitionInstance;
  webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
};

const API_URL = `${API_BASE_URL}/api/chat/`;
const HISTORY_URL = `${API_BASE_URL}/api/chat/conversations`;
const STORAGE_KEY = "aegis_conversation_id";

// Voice tuning
const SILENCE_MS = 800; // pause after you stop talking before the message is sent
const FINAL_SILENCE_MS = 500; // shorter pause once the browser marks the text final
const TEXT_WAIT_MS = 1500; // longest the on-screen text waits for the voice
const BARGE_IN_LEVEL = 0.12; // raise if A.E.G.I.S. interrupts itself through speakers
const BARGE_IN_FRAMES = 18; // about 300 ms of sustained speech
const WAKE_WINDOW_MS = 30000; // after "Hey Jarvis", how long the next sentence is accepted as a request

const PROVIDER_LABELS: Record<string, string> = {
  claude: "Claude · online",
  claude_search: "Claude + web search · online",
  ollama: "Local Qwen · on this PC",
  ollama_fallback: "Local Qwen · Claude unavailable",
  automation: "Direct command · on this PC",
  automation_error: "Direct command · on this PC",
};

function App({ user, onSignOut }: { user: User; onSignOut: () => void }) {
  // ------------------------------------------
  // APPLICATION STATE
  // ------------------------------------------

  const [mode, setMode] = useState<Mode>("hybrid");

  const [message, setMessage] = useState("");

  const [conversationId, setConversationId] = useState<string | null>(() => {
    try {
      return localStorage.getItem(STORAGE_KEY);
    } catch {
      return null;
    }
  });

  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      content:
        "Hello, Commander. I'm A.E.G.I.S. Your personal AI assistant is ready. How can I help you today?",
    },
  ]);

  const [conversations, setConversations] = useState<Conversation[]>([]);

  const [assistantState, setAssistantState] =
    useState<AssistantState>("STANDBY");

  const [loading, setLoading] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");

  const [listening, setListening] = useState(false);
  const [handsFree, setHandsFree] = useState(false);

  const [interimTranscript, setInterimTranscript] = useState("");

  const [provider, setProvider] = useState("ollama");
  const [clock, setClock] = useState(new Date());

  // ------------------------------------------
  // REFERENCES
  // ------------------------------------------

  const messagesEndRef = useRef<HTMLDivElement>(null);

  const recognitionRef =
    useRef<SpeechRecognitionInstance | null>(null);

  const audioContextRef = useRef<AudioContext | null>(null);
  const audioStreamRef = useRef<MediaStream | null>(null);

  const animationFrameRef = useRef<number | null>(null);
  const restartTimerRef = useRef<number | null>(null);

  const handsFreeRef = useRef(false);
  const loadingRef = useRef(false);
  const manualStopRef = useRef(false);

  // Voice, streaming and interruption state.
  const assistantSpeakingRef = useRef(false);
  const audioMeterGenerationRef = useRef(0);
  const speakerRef = useRef<Speaker | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const requestIdRef = useRef(0);
  const revealRef = useRef<() => void>(() => {});
  const silenceTimerRef = useRef<number | null>(null);

  // Microphone callbacks outlive a render, so they call the newest functions.
  const sendMessageRef = useRef<(text: string) => void>(() => {});
  const startListeningRef = useRef<() => void>(() => {});

  // Wake word, web search, memory and live status.
  const [wakeMode, setWakeMode] = useState(false);
  const [webSearch, setWebSearch] = useState(true);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [newFact, setNewFact] = useState("");
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const backendUp = status !== null;
  const wakeRef = useRef(false);
  const awakeUntilRef = useRef(0);
  // Offline wake word ("Hey Jarvis") running in the backend.
  const [wakeBackend, setWakeBackend] = useState(false);
  const wakeBackendRef = useRef(false);
  const wakeSeqRef = useRef(0);
  const followUpRef = useRef(false);
  const onWakeRef = useRef<() => void>(() => {});
  const fallbackWakeRef = useRef<(reason: string) => void>(() => {});

  const updateFacts = useCallback(async (path = "", options?: RequestInit) => {
    try {
      const response = await apiFetch(`${API_BASE_URL}/api/memory${path}`, options);
      const data = await response.json();
      if (!response.ok) {
        window.alert(data.detail ?? "Memory could not be updated.");
        return;
      }
      setFacts(Array.isArray(data.facts) ? data.facts : []);
    } catch (error) {
      console.warn("Memory unavailable:", error);
    }
  }, []);

  useEffect(() => {
    const check = async () => {
      try {
        const response = await apiFetch(`${API_BASE_URL}/api/system/status`);
        const data = await response.json();
        setStatus(data.ollama && data.claude ? data : null);
      } catch {
        setStatus(null);
      }
    };
    void check();
    void updateFacts();
    const timer = window.setInterval(() => void check(), 30000);
    return () => window.clearInterval(timer);
  }, [updateFacts]);

  // Dashboard views, live readings and activity log.
  const [view, setView] = useState<View>("home");
  const [muted, setMuted] = useState(false);
  const [online, setOnline] = useState(() => navigator.onLine);
  const [battery, setBattery] = useState<{ level: number; charging: boolean } | null>(null);
  const [weather, setWeather] = useState<Weather | null>(null);
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [newTitle, setNewTitle] = useState("");
  const [newDue, setNewDue] = useState("");
  const [responseSpeed, setResponseSpeed] = useState<number | null>(null);
  const [dataVersion, setDataVersion] = useState(0); // bumps after each chat turn so Tasks and Notes refresh
  const [notice, setNotice] = useState("");
  const announcedRef = useRef(new Set<number>());
  const commandRef = useRef<HTMLInputElement>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [history, setHistory] = useState({ cpu: [] as number[], ram: [] as number[], disk: [] as number[] });
  const [activity, setActivity] = useState<Activity[]>([]);

  const addActivity = useCallback((text: string, tone = "blue") => {
    const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    setActivity((previous) => [{ id: Date.now() + Math.random(), text, time, tone }, ...previous].slice(0, 30));
  }, []);

  useEffect(() => {
    const read = async () => {
      try {
        const response = await apiFetch(`${API_BASE_URL}/api/system/metrics`);
        if (!response.ok) throw new Error("unavailable");
        const data: Metrics = await response.json();
        setMetrics(data);
        setHistory((h) => ({
          cpu: [...h.cpu, data.cpu ?? 0].slice(-30),
          ram: [...h.ram, percentOf(data.ram) ?? 0].slice(-30),
          disk: [...h.disk, percentOf(data.disk) ?? 0].slice(-30),
        }));
      } catch {
        setMetrics(null);
      }
    };
    void read();
    const timer = window.setInterval(() => void read(), 3000);
    return () => window.clearInterval(timer);
  }, []);

  const localUp = status?.ollama.available ?? false;
  useEffect(() => {
    addActivity(backendUp ? "Backend connected" : "Waiting for backend", backendUp ? "green" : "purple");
  }, [backendUp, addActivity]);
  useEffect(() => {
    if (localUp) addActivity("Local model available", "blue");
  }, [localUp, addActivity]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ block: "nearest" });
  }, [view]);

  const updateReminders = useCallback(async (path = "", options?: RequestInit) => {
    try {
      const response = await apiFetch(`${API_BASE_URL}/api/events${path}`, options);
      const data = await response.json();
      if (Array.isArray(data.events)) setReminders(data.events);
      else if (!response.ok) window.alert("The reminder could not be saved.");
    } catch (error) {
      console.warn("Reminders unavailable:", error);
    }
  }, []);

  useEffect(() => {
    if (backendUp) void updateReminders();
  }, [backendUp, updateReminders]);

  // Announce reminders when they become due (while this page is open).
  useEffect(() => {
    const check = () => {
      for (const item of reminders) {
        const late = Date.now() - new Date(item.due).getTime();
        if (late < 0 || late > 3600000 || announcedRef.current.has(item.id)) continue;
        // Wait while busy. In hands-free or wake word mode, pause the microphone first.
        if (window.speechSynthesis?.speaking || loadingRef.current) return;
        if (recognitionRef.current && !handsFreeRef.current) return;
        announcedRef.current.add(item.id);
        setNotice(`Reminder: ${item.title}`);
        addActivity(`Reminder: ${item.title}`, "purple");
        const active = recognitionRef.current;
        recognitionRef.current = null;
        active?.stop();
        if (silenceTimerRef.current !== null) window.clearTimeout(silenceTimerRef.current);
        setListening(false);
        const speaker = getSpeaker();
        speaker.stop();
        speaker.push(`Reminder. ${item.title}.`);
        speaker.end(); // hands-free listening resumes when this finishes
        return;
      }
    };
    const timer = window.setInterval(check, 5000);
    return () => window.clearInterval(timer);
  }, [reminders, addActivity]);

  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    type Battery = EventTarget & { level: number; charging: boolean };
    const source = navigator as Navigator & { getBattery?: () => Promise<Battery> };
    void source.getBattery?.().then((b) => {
      const read = () => setBattery({ level: Math.round(b.level * 100), charging: b.charging });
      b.addEventListener("levelchange", read);
      b.addEventListener("chargingchange", read);
      read();
    });
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);

  useEffect(() => {
    const read = async () => {
      try {
        const response = await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${CITY.latitude}&longitude=${CITY.longitude}&current=temperature_2m,weather_code,is_day`);
        const { current } = await response.json();
        setWeather({ temperature: Math.round(current.temperature_2m), label: weatherLabel(current.weather_code), day: current.is_day === 1 });
      } catch {
        setWeather(null);
      }
    };
    void read();
    const timer = window.setInterval(() => void read(), 15 * 60000);
    return () => window.clearInterval(timer);
  }, []);

  const toggleMute = () => {
    const next = !muted;
    setMuted(next);
    const speaker = getSpeaker();
    if (next) cancelResponse();
    speaker.muted = next;
  };

  // ------------------------------------------
  // CLOCK
  // ------------------------------------------

  useEffect(() => {
    const timer = window.setInterval(() => {
      setClock(new Date());
    }, 1000);

    return () => window.clearInterval(timer);
  }, []);

  // ------------------------------------------
  // SCROLL TO LATEST MESSAGE
  // ------------------------------------------

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "end",
    });
  }, [messages, loading]);

  // ------------------------------------------
  // CONVERSATION HISTORY
  // ------------------------------------------

  const loadConversations = useCallback(async () => {
    try {
      setHistoryLoading(true);
      setHistoryError("");

      const response = await apiFetch(`${HISTORY_URL}?limit=50`);

      if (!response.ok) {
        throw new Error("Unable to load conversation history.");
      }

      const data = await response.json();

      setConversations(
        Array.isArray(data.conversations)
          ? data.conversations
          : []
      );
    } catch (error) {
      console.error("History error:", error);
      setHistoryError("Could not load conversations.");
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  // ------------------------------------------
  // STOP THE CURRENT ANSWER
  // ------------------------------------------

  const cancelResponse = useCallback(() => {
    requestIdRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    speakerRef.current?.stop();
    assistantSpeakingRef.current = false;
    revealRef.current();
    revealRef.current = () => {};
    // Drop the empty bubble if the answer was stopped before any text arrived.
    setMessages((previous) => {
      const last = previous[previous.length - 1];
      return last?.role === "assistant" && !last.content ? previous.slice(0, -1) : previous;
    });
    loadingRef.current = false;
    setLoading(false);
    setAssistantState("STANDBY");
  }, []);

  // ------------------------------------------
  // OPEN SAVED CONVERSATION
  // ------------------------------------------

  const openConversation = useCallback(async (id: string) => {
    cancelResponse();
    try {
      setHistoryError("");

      const response = await apiFetch(
        `${HISTORY_URL}/${encodeURIComponent(id)}/messages`
      );

      if (!response.ok) {
        throw new Error("Unable to open conversation.");
      }

      const data = await response.json();

      const restoredMessages: Message[] = (
        Array.isArray(data.messages) ? data.messages : []
      )
        .filter(
          (item: { role: string; content: string }) =>
            ["user", "assistant"].includes(item.role) &&
            typeof item.content === "string"
        )
        .map(
          (item: { role: "user" | "assistant"; content: string }) => ({
            role: item.role,
            content: item.content,
          })
        );

      setMessages(
        restoredMessages.length
          ? restoredMessages
          : [{
              role: "assistant",
              content: "This conversation is empty.",
            }]
      );

      setConversationId(id);

      try {
        localStorage.setItem(STORAGE_KEY, id);
      } catch (error) {
        console.warn("Unable to save conversation ID:", error);
      }

      setMessage("");
      setAssistantState("STANDBY");
    } catch (error) {
      console.error("Conversation retrieval error:", error);
      setHistoryError("Could not open this conversation.");
    }
  }, [cancelResponse]);

  // ------------------------------------------
  // NEW CONVERSATION
  // ------------------------------------------

  const startNewConversation = () => {
    cancelResponse();
    setConversationId(null);

    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch (error) {
      console.warn("Could not clear conversation ID:", error);
    }

    setMessages([
      {
        role: "assistant",
        content:
          "A new conversation is ready, Commander. What would you like to talk about?",
      },
    ]);

    setMessage("");
    setAssistantState("STANDBY");
  };

  // ------------------------------------------
  // DELETE CONVERSATION
  // ------------------------------------------

  const deleteConversation = async (id: string) => {
    const confirmed = window.confirm(
      "Are you sure you want to delete this conversation?"
    );

    if (!confirmed) return;

    try {
      const response = await apiFetch(
        `${HISTORY_URL}/${encodeURIComponent(id)}`,
        { method: "DELETE" }
      );

      if (!response.ok) {
        throw new Error("Unable to delete conversation.");
      }

      if (conversationId === id) {
        startNewConversation();
      }

      await loadConversations();
    } catch (error) {
      console.error("Delete error:", error);
      setHistoryError("Could not delete this conversation.");
    }
  };

  // ------------------------------------------
  // FORMAT DATE
  // ------------------------------------------

  const formatDate = (value: string) => {
    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
      return "";
    }

    return date.toLocaleString([], {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  // ------------------------------------------
  // RESTORE ACTIVE CONVERSATION
  // ------------------------------------------

  useEffect(() => {
    void loadConversations();

    try {
      const savedId = localStorage.getItem(STORAGE_KEY);

      if (savedId) {
        void openConversation(savedId);
      }
    } catch (error) {
      console.warn("Unable to restore conversation:", error);
    }
  }, [loadConversations, openConversation]);

  // ------------------------------------------
  // CLEANUP
  // ------------------------------------------

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
      abortRef.current?.abort();
      speakerRef.current?.stop();

      if (restartTimerRef.current !== null) {
        window.clearTimeout(restartTimerRef.current);
      }

      if (animationFrameRef.current !== null) {
        window.cancelAnimationFrame(animationFrameRef.current);
      }

      audioStreamRef.current?.getTracks().forEach((track) => {
        track.stop();
      });

      if (
        audioContextRef.current &&
        audioContextRef.current.state !== "closed"
      ) {
        void audioContextRef.current.close();
      }
    };
  }, []);

  // ------------------------------------------
  // AUDIO VISUALIZER
  // ------------------------------------------

  const stopAudioMeter = () => {
    // Invalidate any getUserMedia request that has not completed yet.
    audioMeterGenerationRef.current += 1;

    if (animationFrameRef.current !== null) {
      window.cancelAnimationFrame(animationFrameRef.current);
      animationFrameRef.current = null;
    }

    audioStreamRef.current?.getTracks().forEach((track) => {
      track.stop();
    });

    audioStreamRef.current = null;

    if (
      audioContextRef.current &&
      audioContextRef.current.state !== "closed"
    ) {
      void audioContextRef.current.close();
    }

    audioContextRef.current = null;
    voice.mic = 0;
  };

  const startAudioMeter = async () => {
    try {
      if (!navigator.mediaDevices?.getUserMedia) return;
      if (audioStreamRef.current) return;

      const requestGeneration = ++audioMeterGenerationRef.current;
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });

      // The user may have stopped the microphone while permission was pending.
      if (requestGeneration !== audioMeterGenerationRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }

      audioStreamRef.current = stream;

      const audioContext = new AudioContext();
      audioContextRef.current = audioContext;

      const analyser = audioContext.createAnalyser();
      analyser.fftSize = 256;

      const microphone =
        audioContext.createMediaStreamSource(stream);

      microphone.connect(analyser);

      await audioContext.resume();

      const data = new Uint8Array(analyser.fftSize);
      let speechFrames = 0;

      const updateMeter = () => {
        analyser.getByteTimeDomainData(data);

        let sum = 0;

        for (let i = 0; i < data.length; i++) {
          const sample = (data[i] - 128) / 128;
          sum += sample * sample;
        }

        const rms = Math.sqrt(sum / data.length);
        voice.mic = Math.min(1, rms * 5);

        // While A.E.G.I.S. is speaking, listen for sustained user speech.
        // Browser echo cancellation helps reduce false triggers from the speakers.
        if (assistantSpeakingRef.current && handsFreeRef.current) {
          speechFrames = rms > BARGE_IN_LEVEL ? speechFrames + 1 : 0;

          if (speechFrames >= BARGE_IN_FRAMES) {
            cancelResponse();
            stopAudioMeter();
            scheduleHandsFreeRestart(150);
            return;
          }
        }

        animationFrameRef.current =
          window.requestAnimationFrame(updateMeter);
      };

      updateMeter();
    } catch (error) {
      console.warn("Audio visualizer unavailable:", error);
    }
  };

  // ------------------------------------------
  // HANDS-FREE RESTART
  // ------------------------------------------

  const clearRestartTimer = () => {
    if (restartTimerRef.current !== null) {
      window.clearTimeout(restartTimerRef.current);
      restartTimerRef.current = null;
    }
  };

  const scheduleHandsFreeRestart = (delay = 700) => {
    clearRestartTimer();

    restartTimerRef.current = window.setTimeout(() => {
      restartTimerRef.current = null;

      if (
        handsFreeRef.current &&
        !manualStopRef.current &&
        !loadingRef.current &&
        !recognitionRef.current
      ) {
        startListeningRef.current();
      }
    }, delay);
  };

  // ------------------------------------------
  // SPEECH OUTPUT
  // ------------------------------------------

  const getSpeaker = () => {
    speakerRef.current ??= new Speaker({
      onStart: () => {
        revealRef.current(); // show text at the moment the voice begins
        assistantSpeakingRef.current = true;
        setAssistantState("SPEAKING");
        if (handsFreeRef.current) void startAudioMeter();
      },
      onWord: () => {
        voice.wordAt = performance.now();
      },
      onIdle: () => {
        revealRef.current();
        assistantSpeakingRef.current = false;
        stopAudioMeter();
        setAssistantState("STANDBY");
        if (wakeRef.current) awakeUntilRef.current = Date.now() + FOLLOW_UP_MS;
        if (handsFreeRef.current) scheduleHandsFreeRestart(300);
        else if (wakeBackendRef.current && followUpRef.current) {
          // After a spoken request, listen once more without needing "Hey Jarvis".
          followUpRef.current = false;
          window.setTimeout(() => {
            if (wakeBackendRef.current && !recognitionRef.current && !loadingRef.current && Date.now() < awakeUntilRef.current) {
              startListeningRef.current();
            }
          }, 300);
        }
      },
    });
    return speakerRef.current;
  };

  // ------------------------------------------
  // SEND MESSAGE TO FASTAPI + SQLITE
  // ------------------------------------------

  const sendMessage = async (voiceMessage?: string) => {
    const text = (voiceMessage ?? message).trim();
    if (!text || loadingRef.current) return;

    // A typed or button request must not let the open microphone hear the reply.
    if (recognitionRef.current) {
      const active = recognitionRef.current;
      recognitionRef.current = null;
      active.stop();
      if (silenceTimerRef.current !== null) window.clearTimeout(silenceTimerRef.current);
      setListening(false);
      stopAudioMeter();
    }
    cancelResponse();
    clearRestartTimer();
    const requestId = requestIdRef.current;
    const isStale = () => requestId !== requestIdRef.current;
    const controller = new AbortController();
    abortRef.current = controller;
    const speaker = getSpeaker();
    const askedAt = performance.now();
    setNotice("");

    loadingRef.current = true;
    setLoading(true);
    setAssistantState("THINKING");
    addActivity(`Request: ${text.slice(0, 40)}`, "purple");
    setInterimTranscript("");
    setMessages((previous) => [
      ...previous,
      { role: "user", content: text },
      { role: "assistant", content: "" },
    ]);
    setMessage("");

    let streamedReply = "";
    let streamError = "";
    let textVisible = false;
    let revealTimer: number | undefined;

    const updateAssistantMessage = (content: string) => {
      setMessages((previous) => {
        const updated = [...previous];
        const lastIndex = updated.length - 1;
        if (lastIndex >= 0 && updated[lastIndex].role === "assistant") {
          updated[lastIndex] = { ...updated[lastIndex], content };
        }
        return updated;
      });
    };

    // Text is held briefly so it appears together with the voice.
    const reveal = () => {
      window.clearTimeout(revealTimer);
      textVisible = true;
      if (streamedReply) updateAssistantMessage(streamedReply);
    };
    revealRef.current = reveal;

    try {
      let response = await apiFetch(`${API_URL}stream`, {
        signal: controller.signal,
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, mode, web: webSearch, conversation_id: conversationId }),
      });

      // Start a fresh conversation if the previously saved ID no longer exists.
      if (response.status === 404 && conversationId) {
        setConversationId(null);
        try { localStorage.removeItem(STORAGE_KEY); } catch (error) {
          console.warn("Unable to clear saved ID:", error);
        }
        response = await apiFetch(`${API_URL}stream`, {
          signal: controller.signal,
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: text, mode, web: webSearch, conversation_id: null }),
        });
      }

      if (!response.ok) throw new Error(`Backend error: ${response.status}`);
      if (!response.body) throw new Error("The backend did not provide a streaming response.");

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      const processEvent = (rawEvent: string) => {
        const dataLine = rawEvent.split("\n").find((line) => line.startsWith("data:"));
        if (!dataLine || isStale()) return;
        const payload = JSON.parse(dataLine.slice(5).trim());

        if (payload.type === "conversation" && typeof payload.conversation_id === "string") {
          setConversationId(payload.conversation_id);
          try { localStorage.setItem(STORAGE_KEY, payload.conversation_id); } catch (error) {
            console.warn("Unable to save conversation ID:", error);
          }
        } else if (payload.type === "meta") {
          setProvider(payload.provider ?? "unknown");
          setMessages((previous) =>
            previous.map((item, index) =>
              index === previous.length - 1 && item.role === "assistant"
                ? {
                    ...item,
                    provider: payload.provider,
                    sentOnline: payload.sent_online === true,
                    fallbackReason: payload.fallback_reason,
                    confirm: payload.status === "confirmation_requested",
                  }
                : item
            )
          );
        } else if (payload.type === "token" && typeof payload.text === "string") {
          if (!streamedReply) {
            setResponseSpeed((performance.now() - askedAt) / 1000);
            revealTimer = window.setTimeout(reveal, speaker.muted ? 0 : TEXT_WAIT_MS);
          }
          streamedReply += payload.text;
          if (textVisible) updateAssistantMessage(streamedReply);
          speaker.push(payload.text);
        } else if (payload.type === "sources") {
          setMessages((previous) =>
            previous.map((item, index) =>
              index === previous.length - 1
                ? { ...item, sources: payload.sources, suggestions: payload.suggestions }
                : item
            )
          );
        } else if (payload.type === "error") {
          streamError = payload.message || "The AI stream encountered an error.";
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() ?? "";
        for (const event of events) {
          if (event.trim()) processEvent(event);
        }
      }
      buffer += decoder.decode();
      if (buffer.trim()) processEvent(buffer);

      if (isStale()) return;
      if (streamError && !streamedReply) throw new Error(streamError);
      if (streamError) {
        reveal();
        updateAssistantMessage(`${streamedReply}\n\n[Streaming interrupted: ${streamError}]`);
      }
      if (!streamedReply && !streamError) {
        streamedReply = "I received an empty response from my AI engine.";
        updateAssistantMessage(streamedReply);
      }

      void loadConversations();
      void updateFacts();
      void updateReminders();
      setDataVersion((value) => value + 1);
      speaker.end();
    } catch (error) {
      if (isStale()) return; // stopped on purpose
      reveal();
      console.error("A.E.G.I.S. streaming connection error:", error);
      addActivity("Connection problem", "purple");
      const messageText = error instanceof Error ? error.message : "Unknown streaming error.";
      updateAssistantMessage(
        streamedReply
          ? `${streamedReply}\n\n[Connection interrupted: ${messageText}]`
          : "I cannot connect to my backend. Please check whether the A.E.G.I.S. server is running."
      );
      if (streamedReply) speaker.end();
      else setAssistantState("ERROR");
    } finally {
      if (!isStale()) {
        loadingRef.current = false;
        setLoading(false);
      }
    }
  };

  // ------------------------------------------
  // SPEECH RECOGNITION
  // ------------------------------------------

  const startListening = () => {
    if (recognitionRef.current) return;

    const speechWindow = window as SpeechWindow;

    const SpeechRecognitionClass =
      speechWindow.SpeechRecognition ??
      speechWindow.webkitSpeechRecognition;

    if (!SpeechRecognitionClass) {
      window.alert(
        "Speech recognition is not supported. Please use Google Chrome."
      );
      return;
    }

    cancelResponse(); // talking over an answer stops it

    const recognition = new SpeechRecognitionClass();
    let submitted = false;
    let heard = "";

    const clearSilenceTimer = () => {
      if (silenceTimerRef.current !== null) {
        window.clearTimeout(silenceTimerRef.current);
        silenceTimerRef.current = null;
      }
    };

    const submit = () => {
      clearSilenceTimer();
      if (submitted || !heard || recognitionRef.current !== recognition) return;
      submitted = true;
      recognitionRef.current = null;
      recognition.stop();
      setListening(false);
      stopAudioMeter();

      if (!wakeRef.current) {
        sendMessageRef.current(heard);
        return;
      }
      const result = parseWake(heard, Date.now() < awakeUntilRef.current);
      if (result.kind === "send") {
        awakeUntilRef.current = 0;
        followUpRef.current = true;
        sendMessageRef.current(result.text);
        return;
      }
      if (result.kind === "awake") awakeUntilRef.current = Date.now() + FOLLOW_UP_MS;
      setInterimTranscript(result.kind === "awake" ? "Yes, Commander?" : "");
      if (wakeBackendRef.current && !handsFreeRef.current) {
        // Ambient talk is ignored; only a bare name keeps the microphone open.
        if (result.kind === "awake") {
          window.setTimeout(() => {
            if (!recognitionRef.current && !loadingRef.current) startListeningRef.current();
          }, 200);
        }
        return;
      }
      scheduleHandsFreeRestart(200);
    };

    recognitionRef.current = recognition;

    recognition.lang = "en-US";
    recognition.continuous = true;
    recognition.interimResults = true;

    manualStopRef.current = false;

    setListening(true);
    setAssistantState("LISTENING");
    setInterimTranscript("");

    void startAudioMeter();

    recognition.onresult = (event) => {
      if (submitted || recognitionRef.current !== recognition) return;
      let finalText = "";
      let interim = "";

      for (let i = 0; i < event.results.length; i++) {
        const result = event.results[i];
        if (result.isFinal) finalText += result[0].transcript + " ";
        else interim += result[0].transcript;
      }

      heard = `${finalText} ${interim}`.replace(/\s+/g, " ").trim();
      setInterimTranscript(heard);

      // Do not wait for the browser's slow end-of-speech detection.
      clearSilenceTimer();
      silenceTimerRef.current = window.setTimeout(
        submit,
        interim.trim() ? SILENCE_MS : FINAL_SILENCE_MS
      );
    };

    recognition.onerror = (event) => {
      console.error("Speech recognition error:", event.error);

      if (
        event.error !== "no-speech" &&
        event.error !== "aborted"
      ) {
        setAssistantState("ERROR");
      }

      // Retrying cannot fix a blocked or missing microphone.
      if (["not-allowed", "service-not-allowed", "audio-capture"].includes(event.error)) {
        manualStopRef.current = true;
        handsFreeRef.current = false;
        setHandsFree(false);
        disableWake();
      }
    };

    recognition.onend = () => {
      // Ignore sessions that were already submitted or manually stopped.
      if (submitted || recognitionRef.current !== recognition) return;
      if (heard && !manualStopRef.current) {
        submit();
        return;
      }
      clearSilenceTimer();
      recognitionRef.current = null;

      setListening(false);
      stopAudioMeter();

      setAssistantState((current) =>
        current === "LISTENING" ? "STANDBY" : current
      );

      if (
        handsFreeRef.current &&
        !manualStopRef.current &&
        !loadingRef.current
      ) {
        scheduleHandsFreeRestart(800);
      }
    };

    try {
      recognition.start();
    } catch (error) {
      console.error("Microphone error:", error);

      recognitionRef.current = null;
      setListening(false);
      stopAudioMeter();
      setAssistantState("ERROR");
    }
  };

  // ------------------------------------------
  // STOP LISTENING
  // ------------------------------------------

  const stopListening = () => {
    manualStopRef.current = true;

    // Manual microphone stop also turns off hands-free mode.
    handsFreeRef.current = false;
    assistantSpeakingRef.current = false;
    setHandsFree(false);
    if (!wakeBackendRef.current) {
      wakeRef.current = false;
      setWakeMode(false);
    }

    cancelResponse();
    if (silenceTimerRef.current !== null) window.clearTimeout(silenceTimerRef.current);
    clearRestartTimer();

    recognitionRef.current?.stop();
    recognitionRef.current = null;

    setListening(false);
    setInterimTranscript("");

    stopAudioMeter();
    setAssistantState("STANDBY");
  };

  // ------------------------------------------
  // HANDS-FREE CONTROL
  // ------------------------------------------

  const toggleHandsFree = () => {
    const nextState = !handsFreeRef.current;

    handsFreeRef.current = nextState;
    setHandsFree(nextState);

    if (nextState) {
      manualStopRef.current = false;

      if (!recognitionRef.current && !loadingRef.current) {
        void startListening();
      }
    } else {
      if (!wakeBackendRef.current) {
        wakeRef.current = false;
        setWakeMode(false);
      }
      manualStopRef.current = true;
      assistantSpeakingRef.current = false;
      cancelResponse();
      if (silenceTimerRef.current !== null) window.clearTimeout(silenceTimerRef.current);
      clearRestartTimer();

      if (recognitionRef.current) {
        recognitionRef.current.stop();
        recognitionRef.current = null;
      }

      setListening(false);
      stopAudioMeter();
      setAssistantState("STANDBY");
    }
  };

  useEffect(() => {
    sendMessageRef.current = (text) => void sendMessage(text);
    startListeningRef.current = startListening;
    onWakeRef.current = () => {
      if (!wakeRef.current) return;
      awakeUntilRef.current = Date.now() + WAKE_WINDOW_MS;
      if (recognitionRef.current) return; // already listening
      playChime();
      clearRestartTimer();
      manualStopRef.current = false;
      startListening(); // also stops any answer that is being spoken
      setInterimTranscript("Yes, Commander?");
      addActivity("Wake word heard", "green");
    };
    fallbackWakeRef.current = (reason) => {
      wakeBackendRef.current = false;
      setWakeBackend(false);
      setNotice(`${reason} Listening for the name in speech instead.`);
      if (!handsFreeRef.current) toggleHandsFree();
      wakeRef.current = true;
      setWakeMode(true);
    };
  });

  // Wait for "Hey Jarvis" from the backend (a long request that returns when it is heard).
  useEffect(() => {
    if (!wakeBackend) return;
    let stopped = false;
    const controller = new AbortController();
    void (async () => {
      let since = wakeSeqRef.current;
      while (!stopped) {
        try {
          const response = await apiFetch(`/api/wake/wait?since=${since}&timeout=20`, { signal: controller.signal });
          if (!response.ok) throw new Error(String(response.status));
          const data = await response.json();
          since = data.seq ?? since;
          wakeSeqRef.current = since;
          if (data.woke) onWakeRef.current();
          else if (data.running === false) {
            if (!stopped) fallbackWakeRef.current("The offline wake word stopped.");
            return;
          }
        } catch {
          if (stopped) return;
          await new Promise((resolve) => window.setTimeout(resolve, 1500));
        }
      }
    })();
    return () => {
      stopped = true;
      controller.abort();
    };
  }, [wakeBackend]);

  // If the backend was already listening (page reloaded), pick that up.
  useEffect(() => {
    void (async () => {
      try {
        const response = await apiFetch("/api/wake/status");
        if (!response.ok) return;
        const info = await response.json();
        if (info.running && info.listening && !wakeRef.current) {
          wakeRef.current = true;
          setWakeMode(true);
          wakeBackendRef.current = true;
          wakeSeqRef.current = info.seq ?? 0;
          setWakeBackend(true);
        }
      } catch {
        /* the backend may not be up yet */
      }
    })();
  }, []);

  // Press Escape to silence A.E.G.I.S.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      cancelResponse();
      if (handsFreeRef.current) {
        window.setTimeout(() => {
          if (handsFreeRef.current) startListeningRef.current();
        }, 300);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [cancelResponse]);

  const playChime = () => {
    if (speakerRef.current?.muted) return;
    try {
      const context = new AudioContext();
      const tone = context.createOscillator();
      const gain = context.createGain();
      const now = context.currentTime;
      tone.frequency.setValueAtTime(660, now);
      tone.frequency.linearRampToValueAtTime(990, now + 0.12);
      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.exponentialRampToValueAtTime(0.12, now + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.18);
      tone.connect(gain).connect(context.destination);
      tone.start();
      tone.stop(now + 0.2);
      window.setTimeout(() => void context.close(), 400);
    } catch {
      /* the chime is optional */
    }
  };

  const setBackendWake = (enabled: boolean) =>
    apiFetch("/api/wake/enable", { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ enabled }) });

  // Turns the wake word off completely (also closes the backend microphone).
  const disableWake = () => {
    wakeRef.current = false;
    setWakeMode(false);
    awakeUntilRef.current = 0;
    if (wakeBackendRef.current) {
      wakeBackendRef.current = false;
      setWakeBackend(false);
      void setBackendWake(false).catch(() => undefined);
    }
  };

  // Starts the offline detector and waits until its microphone is open.
  // The first start can take a while because the small model is downloaded once.
  const startBackendWake = async (): Promise<{ ok: boolean; seq: number; phrase: string; reason: string }> => {
    try {
      const first = await setBackendWake(true);
      if (!first.ok) return { ok: false, seq: 0, phrase: "", reason: "The wake word service is not available." };
      let info = await first.json();
      for (let attempt = 0; attempt < 90 && !info.error && !info.listening; attempt++) {
        await new Promise((resolve) => window.setTimeout(resolve, 1000));
        info = await (await apiFetch("/api/wake/status")).json();
      }
      if (info.listening && !info.error) return { ok: true, seq: info.seq ?? 0, phrase: info.phrase || "Hey Jarvis", reason: "" };
      void setBackendWake(false).catch(() => undefined);
      return { ok: false, seq: 0, phrase: "", reason: info.error || "The offline wake word did not start." };
    } catch {
      return { ok: false, seq: 0, phrase: "", reason: "Could not reach the wake word service." };
    }
  };

  const toggleWakeWord = async () => {
    if (wakeRef.current) {
      const usedBackend = wakeBackendRef.current;
      disableWake();
      if (!usedBackend && handsFreeRef.current) toggleHandsFree(); // the speech-name fallback used hands-free
      setNotice("");
      return;
    }
    awakeUntilRef.current = 0;
    setNotice("Starting the offline wake word...");
    const result = await startBackendWake();
    if (result.ok) {
      wakeRef.current = true;
      setWakeMode(true);
      wakeBackendRef.current = true;
      wakeSeqRef.current = result.seq;
      setWakeBackend(true);
      setNotice(`Say “${result.phrase}” to wake me.`);
      addActivity("Offline wake word on", "green");
      return;
    }
    // Fall back to spotting the name in the speech transcript.
    fallbackWakeRef.current(result.reason);
  };

  // ------------------------------------------
  // GREETING
  // ------------------------------------------

  const statusText: Record<AssistantState, string> = {
    STANDBY: "Ready when you are",
    LISTENING: "I'm listening...",
    THINKING: "Thinking about your request...",
    SPEAKING: "Speaking to you...",
    ERROR: "Connection problem",
  };

  const currentConversation =
    conversations.find((item) => item.id === conversationId);

  // ==========================================
  // HOLOGRAPHIC CONTROL CENTRE
  // ==========================================

  const stateName = assistantState.toLowerCase();
  const stateText: Record<AssistantState, string> = {
    STANDBY: "Ready",
    LISTENING: "Listening...",
    THINKING: "Thinking...",
    SPEAKING: "Speaking...",
    ERROR: "Something went wrong",
  };
  const hour = clock.getHours();
  const greeting = hour < 12 ? "Good Morning" : hour < 17 ? "Good Afternoon" : "Good Evening";
  const cpu = metrics?.cpu ?? null;
  const ramPercent = percentOf(metrics?.ram);
  const diskPercent = percentOf(metrics?.disk);
  const localUp_ = status?.ollama.available ?? false;
  const lastReply = [...messages].reverse().find((item) => item.role === "assistant" && item.content);
  const caption = interimTranscript
    ? `You: ${interimTranscript}`
    : notice || (assistantState === "ERROR" ? statusText.ERROR : lastReply?.content);

  const ask = (text: string) => {
    setView("chat");
    void sendMessage(text);
  };

  const nextMode = () => setMode((m) => (m === "local" ? "hybrid" : m === "hybrid" ? "online" : "local"));

  const header = (
    <header className="greet">
      <div className="when">
        <span>{clock.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" })}</span>
        <strong>{clock.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })}</strong>
      </div>
      <div>
        <h1>{greeting}, Commander.</h1>
        <p>How can I assist you today?</p>
      </div>
    </header>
  );

  const tray = (
    <div className="tray">
      <span className={`chip ${mode === "local" ? "local" : "cloud"}`} title={mode === "local" ? "Everything stays on this computer" : "Questions may be sent to Claude (Anthropic); each answer says where it was made"}>{mode === "local" ? "Local only" : "Cloud AI on"}</span>
      <span className={online ? "" : "dim"} title={online ? "Network connected" : "No network"}><Icon name="wifi" /></span>
      <button type="button" onClick={toggleMute} title={muted ? "Voice is off" : "Voice is on"} aria-label={muted ? "Turn voice on" : "Turn voice off"}>
        <Icon name={muted ? "muted" : "sound"} />
      </button>
      <span title={battery ? `Battery ${battery.level}%${battery.charging ? ", charging" : ""}` : "Battery not reported"} className={battery ? "" : "dim"}><Icon name="battery" /></span>
      <button type="button" className="avatar" onClick={() => setView("settings")} aria-label="Settings"><Icon name="user" /></button>
    </div>
  );

  const command = (
    <form
      className="command"
      onSubmit={(event) => {
        event.preventDefault();
        void sendMessage();
      }}
    >
      <button type="button" onClick={() => (listening ? stopListening() : startListening())} aria-label={listening ? "Stop listening" : "Talk"}>
        <Icon name={listening ? "stop" : "mic"} />
      </button>
      <input ref={commandRef} value={message} onChange={(event) => setMessage(event.target.value)} placeholder="Speak or type a command..." aria-label="Message" />
      <button type="submit" aria-label="Send" disabled={loading || !message.trim()}><Icon name="send" /></button>
    </form>
  );

  const micBlock = (
    <div className="mic-row">
      <Wave state={stateName} />
      <button
        type="button"
        className={`mic ${listening ? "recording" : ""}`}
        aria-label={listening ? "Stop listening" : "Talk to A.E.G.I.S."}
        onClick={() => (listening ? stopListening() : startListening())}
      >
        <Icon name={listening ? "stop" : "mic"} />
      </button>
      <Wave state={stateName} flip />
    </div>
  );

  const systemCard = (
    <div className="panel card">
      <div className="card-head">
        <h3><Icon name="pulse" /> System Status</h3>
        <span className={`live ${metrics ? "" : "off"}`}>{metrics ? "Live" : "Offline"}</span>
      </div>
      <div className="rings">
        <Ring label="CPU" percent={cpu} />
        <Ring label="RAM" percent={ramPercent} />
        <Ring label="Storage" percent={diskPercent} />
        <Ring label="Battery" percent={battery?.level ?? null} />
      </div>
      <Spark values={history.cpu} />
    </div>
  );

  const eventList = (limit: number, removable = false) => (
    <ul className="events">
      {reminders.length === 0 && <li className="none">No upcoming events.</li>}
      {reminders.slice(0, limit).map((item) => (
        <li key={item.id}>
          <div>
            <span>{item.title}</span>
            <small>{dueText(item.due)}</small>
          </div>
          {removable && (
            <button type="button" aria-label={`Delete ${item.title}`} onClick={() => void updateReminders(`/${item.id}`, { method: "DELETE" })}>×</button>
          )}
        </li>
      ))}
    </ul>
  );

  const eventsCard = (
    <div className="panel purple card">
      <div className="card-head">
        <h3><Icon name="calendar" /> Upcoming Events</h3>
        <button type="button" className="link" onClick={() => setView("calendar")}>View Calendar →</button>
      </div>
      {eventList(2)}
    </div>
  );

  const activityList = (limit: number) => (
    <ul className="activity">
      {activity.slice(0, limit).map((item) => (
        <li key={item.id} className={item.tone}>
          <span>{item.text}</span>
          <time>{item.time}</time>
        </li>
      ))}
    </ul>
  );

  const activityCard = (
    <div className="panel purple card">
      <div className="card-head">
        <h3><Icon name="notes" /> Recent Activity</h3>
        <button type="button" className="link" onClick={() => setView("monitor")}>View All →</button>
      </div>
      {activityList(4)}
    </div>
  );

  const intelligenceCard = (
    <div className="panel card intelligence">
      <div className="card-head">
        <h3><Icon name="brain" /> AI Intelligence</h3>
        <button type="button" className="pill" onClick={nextMode}>Switch Model →</button>
      </div>
      <strong>{mode !== "local" && status?.claude.configured ? status.claude.model : status?.ollama.model ?? "Not connected"}</strong>
      <span className={`live ${backendUp ? "" : "off"}`}>{backendUp ? `Active · ${mode} mode` : "Backend offline"}</span>
      <p><Icon name="bolt" /> Response Speed <b>{responseSpeed === null ? "—" : `~ ${responseSpeed.toFixed(1)}s`}</b></p>
      <div className="brain-art" aria-hidden="true"><Icon name="brain" /></div>
    </div>
  );

  const toggles = (
    <div className="button-row">
      <button type="button" className={handsFree ? "on" : ""} onClick={toggleHandsFree}>Hands-free {handsFree ? "on" : "off"}</button>
      <button type="button" className={wakeMode ? "on" : ""} onClick={() => void toggleWakeWord()}>Wake word {wakeMode ? "on" : "off"}</button>
      <button type="button" className={webSearch ? "on" : ""} onClick={() => setWebSearch((v) => !v)}>Web search {webSearch ? "auto" : "off"}</button>
      <button type="button" className={muted ? "" : "on"} onClick={toggleMute}>Voice {muted ? "off" : "on"}</button>
    </div>
  );

  const modePicker = (
    <label className="mode-picker">
      AI mode
      <select value={mode} onChange={(event) => setMode(event.target.value as Mode)}>
        <option value="local">Local</option>
        <option value="hybrid">Hybrid</option>
        <option value="online">Online</option>
      </select>
    </label>
  );

  const conversationList = (
    <div className="panel side-list">
      <h3>Conversations</h3>
      <button type="button" className="wide" onClick={startNewConversation}>＋ New conversation</button>
      {historyLoading && <p className="muted">Loading...</p>}
      {historyError && <p className="muted">{historyError}</p>}
      {conversations.map((c) => (
        <div key={c.id} className={`conversation ${conversationId === c.id ? "selected" : ""}`}>
          <button type="button" onClick={() => { void openConversation(c.id); setView("chat"); }}>
            <span>{c.title}</span>
            <small>{formatDate(c.updated_at)} · {c.message_count} messages</small>
          </button>
          <button type="button" aria-label={`Delete ${c.title}`} onClick={() => void deleteConversation(c.id)}>×</button>
        </div>
      ))}
    </div>
  );

  const buttons = (list: string[]) => (
    <div className="button-row">
      {list.map((item) => <button key={item} type="button" onClick={() => ask(item)}>{item}</button>)}
    </div>
  );

  const quickTools: [string, string, () => void][] = [
    ["code", "Open VS Code", () => ask("Open VS Code")],
    ["globe", "Web Search", () => { setWebSearch(true); setMessage("Search the web for "); commandRef.current?.focus(); }],
    ["calc", "Calculator", () => ask("Open calculator")],
    ["notes", "Tasks & Notes", () => setView("tasks")],
    ["pencil", "Notepad", () => ask("Open notepad")],
    ["apps", "More Apps", () => setView("apps")],
  ];

  return (
    <main className={`hud state-${stateName} ${view === "home" ? "is-home" : "is-page"}`}>
      <nav className="side panel">
        <button type="button" className="brand" onClick={() => setView("home")}>
          <img src="/logo.svg" alt="" />
          <strong>A.E.G.I.S.</strong>
          <small>INTELLIGENT ASSISTANT</small>
        </button>
        <div className="nav-list">
          {VIEWS.map(([id, label, icon]) => (
            <button key={id} type="button" className={view === id ? "active" : ""} onClick={() => setView(id)}>
              <Icon name={icon} />
              <span>{label}</span>
            </button>
          ))}
        </div>
        <div className="panel local">
          <Icon name="brain" />
          <div>
            <strong>Local AI</strong>
            <span>{status?.ollama.model ?? "Qwen"}</span>
            <span className={`live ${localUp_ ? "" : "off"}`}>{localUp_ ? "Connected" : "Offline"}</span>
          </div>
        </div>
        <small className="motto">THINK • ASSIST • EMPOWER</small>
      </nav>

      {header}
      {tray}

      {view === "home" ? (
        <>
          <section className="left">
            <blockquote className="panel quote">
              <p>“I’m here.<br />Always.”</p>
              <cite>— A.E.G.I.S.</cite>
            </blockquote>
            <div className="panel card">
              <h3><Icon name="apps" /> Quick Tools</h3>
              <div className="tools">
                {quickTools.map(([icon, label, run]) => (
                  <button key={label} type="button" onClick={run}><Icon name={icon} /><span>{label}</span></button>
                ))}
              </div>
            </div>
            <div className="panel weather">
              <Icon name={weather?.day === false ? "moon" : "sun"} />
              <div>
                <strong>{weather ? `${weather.temperature}°C` : "—"}</strong>
                <span>{weather?.label ?? "Weather unavailable"}</span>
                <small>{CITY.name} · <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a></small>
              </div>
            </div>
          </section>

          <section className="centre">
            <Hologram state={stateName} />
            <div className="caption" aria-live="polite">{caption}</div>
            {micBlock}
            <div className="state-text">{stateText[assistantState]}</div>
            {command}
          </section>

          <section className="right">
            {systemCard}
            {eventsCard}
            {activityCard}
            {intelligenceCard}
          </section>
        </>
      ) : (
        <section className="workspace">
          <div className="workspace-body">
            {view === "chat" && (
              <div className="split">
                {conversationList}
                <div className="panel page">
                  <div className="card-head">
                    <h3>{currentConversation?.title || "Your conversation"}</h3>
                    {modePicker}
                  </div>
                  <div className="messages">
                    {messages.map((item, index) => (
                      <div key={index} className={`bubble ${item.role}`}>
                        <small>{item.role === "assistant" ? "A.E.G.I.S." : "YOU"}</small>
                        <p>{item.content || "Thinking..."}</p>
                        {item.role === "assistant" && item.provider && item.content && (
                          <span className={`privacy ${item.sentOnline ? "online" : "local"}`}>
                            {item.sentOnline ? "Sent to Claude (online)" : "Answered on this PC"}
                            {item.fallbackReason ? ` · ${item.fallbackReason}` : ""}
                          </span>
                        )}
                        {item.confirm && index === messages.length - 1 && !loading && (
                          <div className="confirm-row">
                            <button type="button" onClick={() => void sendMessage("yes")}>Yes, do it</button>
                            <button type="button" onClick={() => void sendMessage("no")}>No, cancel</button>
                          </div>
                        )}
                        {item.sources && item.sources.length > 0 && (
                          <div className="sources">
                            {item.sources.map((source) => (
                              <a key={source.url} href={source.url} target="_blank" rel="noreferrer">{source.title}</a>
                            ))}
                          </div>
                        )}
                        {item.suggestions && (
                          <iframe className="suggestions" title="Google Search suggestions" sandbox="allow-popups allow-popups-to-escape-sandbox" srcDoc={`<base target="_blank">${item.suggestions}`} />
                        )}
                      </div>
                    ))}
                    <div ref={messagesEndRef} />
                  </div>
                  <small className="muted">{PROVIDER_LABELS[provider] ?? provider} · {conversationId?.startsWith("temp-") ? "History is off (not saved)" : conversationId ? "Conversation saved" : "New conversation"}</small>
                </div>
              </div>
            )}

            {view === "voice" && (
              <div className="panel page centred">
                <Hologram state={stateName} />
                <p>{interimTranscript || stateText[assistantState]}</p>
                {micBlock}
                {toggles}
                <p className="muted">With the wake word on, say “{wakeBackend ? "Hey Jarvis" : "Aegis"}” and then your request. Press Esc to stop an answer.</p>
              </div>
            )}

            {view === "automation" && (
              <div className="panel page">
                <h3>Automation</h3>
                <p className="muted">Click a command, or say it. Only approved actions can run.</p>
                {buttons(AUTOMATIONS)}
              </div>
            )}

            {view === "apps" && (
              <div className="panel page">
                <h3>Applications and websites</h3>
                {buttons(APPLICATIONS)}
              </div>
            )}

            {view === "monitor" && (
              <div className="page-grid">
                <Gauge icon="cpu" label="CPU" value={cpu === null ? "—" : `${cpu}%`} percent={cpu} history={history.cpu} />
                <Gauge icon="ram" label="RAM" tone="purple" percent={ramPercent} history={history.ram}
                  value={metrics?.ram ? `${gb(metrics.ram.used).toFixed(1)} GB` : "—"}
                  detail={metrics?.ram ? `of ${gb(metrics.ram.total).toFixed(0)} GB` : undefined} />
                <Gauge icon="data" label="Storage" percent={diskPercent} history={history.disk}
                  value={diskPercent === null ? "—" : `${diskPercent}%`}
                  detail={metrics?.disk ? `${gb(metrics.disk.used).toFixed(0)} of ${gb(metrics.disk.total).toFixed(0)} GB` : undefined} />
                <div className="panel page span">
                  <h3>Activity since this page opened</h3>
                  {activityList(30)}
                </div>
              </div>
            )}

            {view === "memory" && (
              <div className="split">
                {conversationList}
                <div className="panel page">
                  <h3>Long-term memory and notes</h3>
                  <ul className="events">
                    {facts.length === 0 && <li className="none">Say “Remember that…” to save a note.</li>}
                    {facts.map((fact) => (
                      <li key={fact.id}>
                        <div><span>{fact.content}</span></div>
                        <button type="button" aria-label={`Forget ${fact.content}`} onClick={() => void updateFacts(`/${fact.id}`, { method: "DELETE" })}>×</button>
                      </li>
                    ))}
                  </ul>
                  <form
                    className="add"
                    onSubmit={(event) => {
                      event.preventDefault();
                      if (!newFact.trim()) return;
                      void updateFacts("", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content: newFact }) });
                      setNewFact("");
                    }}
                  >
                    <input value={newFact} onChange={(event) => setNewFact(event.target.value)} placeholder="Add a note" aria-label="Add a memory note" maxLength={300} />
                    <button type="submit">Save</button>
                  </form>
                </div>
              </div>
            )}

            {view === "calendar" && (
              <div className="panel page">
                <h3>Calendar and reminders</h3>
                <form
                  className="add"
                  onSubmit={(event) => {
                    event.preventDefault();
                    if (!newTitle.trim() || !newDue) return;
                    void updateReminders("", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title: newTitle, due: newDue }) });
                    setNewTitle("");
                    setNewDue("");
                  }}
                >
                  <input value={newTitle} onChange={(event) => setNewTitle(event.target.value)} placeholder="Event name" aria-label="Event name" maxLength={120} required />
                  <input type="datetime-local" value={newDue} onChange={(event) => setNewDue(event.target.value)} aria-label="Date and time" required />
                  <button type="submit">Add</button>
                </form>
                {eventList(50, true)}
                <p className="muted">A.E.G.I.S. reads a reminder aloud when it is due, while this page is open.</p>
              </div>
            )}

            {view === "settings" && (
              <div className="stack">
              <div className="panel page">
                <h3>Settings</h3>
                {modePicker}
                {toggles}
                <p className="muted">The Claude key and model names are set in the .env file. Restart the backend after changing them.</p>
              </div>
              <SecurityPanel user={user} onSignOut={onSignOut} onHistoryCleared={() => { startNewConversation(); void loadConversations(); }} />
              </div>
            )}

            {view === "tasks" && <TasksNotes refreshKey={dataVersion} />}
          </div>
          {command}
        </section>
      )}
    </main>
  );
}

export default App;
