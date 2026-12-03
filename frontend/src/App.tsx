
import { useCallback, useEffect, useRef, useState } from "react";
import "./App.css";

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
};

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

const API_BASE_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
const API_URL = `${API_BASE_URL}/api/chat/`;
const HISTORY_URL = `${API_BASE_URL}/api/chat/conversations`;
const VOICE_URL = `${API_BASE_URL}/api/voice`;
const STORAGE_KEY = "aegis_conversation_id";

function App() {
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

  const [voiceLevel, setVoiceLevel] = useState(0);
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

  // Voice interruption and incremental speech state.
  const assistantSpeakingRef = useRef(false);
  const interruptionTriggeredRef = useRef(false);
  const audioMeterGenerationRef = useRef(0);
  const speechQueueRef = useRef<string[]>([]);
  const speechPendingTextRef = useRef("");
  const speechUtteranceActiveRef = useRef(false);
  const speechStreamFinishedRef = useRef(false);
  const audioPlaybackRef = useRef<HTMLAudioElement | null>(null);
  const speechFetchAbortRef = useRef<AbortController | null>(null);
  const audioObjectUrlRef = useRef<string | null>(null);

  // Stop both the new server-generated Edge TTS audio and browser fallback.
  const stopSpeechOutput = () => {
    speechFetchAbortRef.current?.abort();
    speechFetchAbortRef.current = null;
    if (audioPlaybackRef.current) {
      audioPlaybackRef.current.onended = null;
      audioPlaybackRef.current.onerror = null;
      audioPlaybackRef.current.pause();
      audioPlaybackRef.current.removeAttribute("src");
      audioPlaybackRef.current.load();
      audioPlaybackRef.current = null;
    }
    if (audioObjectUrlRef.current) {
      URL.revokeObjectURL(audioObjectUrlRef.current);
      audioObjectUrlRef.current = null;
    }
    window.speechSynthesis?.cancel();
    speechUtteranceActiveRef.current = false;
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

      const response = await fetch(`${HISTORY_URL}?limit=50`);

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
  // OPEN SAVED CONVERSATION
  // ------------------------------------------

  const openConversation = useCallback(async (id: string) => {
    try {
      setHistoryError("");

      const response = await fetch(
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
  }, []);

  // ------------------------------------------
  // NEW CONVERSATION
  // ------------------------------------------

  const startNewConversation = () => {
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
      const response = await fetch(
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
      stopSpeechOutput();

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
    setVoiceLevel(0);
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
        setVoiceLevel(Math.min(100, Math.round(rms * 180)));

        // While A.E.G.I.S. is speaking, listen for sustained user speech.
        // Browser echo cancellation helps reduce false triggers from the speakers.
        if (assistantSpeakingRef.current && handsFreeRef.current) {
          if (rms > 0.08) {
            speechFrames += 1;
          } else {
            speechFrames = 0;
          }

          // About 200 ms of continuous microphone activity.
          if (speechFrames >= 12 && !interruptionTriggeredRef.current) {
            interruptionTriggeredRef.current = true;
            assistantSpeakingRef.current = false;

            // Stop the current spoken response immediately.
            stopSpeechOutput();
            stopAudioMeter();
            setAssistantState("LISTENING");

            // Give the browser a moment to release the audio output before
            // starting SpeechRecognition again.
            window.setTimeout(() => {
              if (
                handsFreeRef.current &&
                !manualStopRef.current &&
                !loadingRef.current &&
                !recognitionRef.current
              ) {
                void startListening();
              }
            }, 250);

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
        void startListening();
      }
    }, delay);
  };

  // ------------------------------------------
  // INCREMENTAL TEXT TO SPEECH
  // ------------------------------------------

  const finishSpeechPlayback = () => {
    speechUtteranceActiveRef.current = false;
    assistantSpeakingRef.current = false;
    stopAudioMeter();

    if (interruptionTriggeredRef.current) {
      // The user interrupted. Do not resume the old response.
      if (handsFreeRef.current) scheduleHandsFreeRestart(300);
      else setAssistantState("STANDBY");
      return;
    }

    if (handsFreeRef.current) {
      scheduleHandsFreeRestart();
    } else {
      setAssistantState("STANDBY");
    }
  };

  const playNextSpeechChunk = async () => {
    if (speechUtteranceActiveRef.current || interruptionTriggeredRef.current) return;

    const nextText = speechQueueRef.current.shift();
    if (!nextText) {
      if (speechStreamFinishedRef.current) finishSpeechPlayback();
      return;
    }

    speechUtteranceActiveRef.current = true;
    setAssistantState("SPEAKING");
    const controller = new AbortController();
    speechFetchAbortRef.current = controller;

    try {
      const response = await fetch(`${VOICE_URL}/speak`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: nextText }),
        signal: controller.signal,
      });
      if (!response.ok) {
        const detail = await response.json().catch(() => ({}));
        throw new Error(detail.detail || `Voice service returned ${response.status}`);
      }

      const audioBlob = await response.blob();
      if (controller.signal.aborted || interruptionTriggeredRef.current) return;
      const objectUrl = URL.createObjectURL(audioBlob);
      audioObjectUrlRef.current = objectUrl;
      const audio = new Audio(objectUrl);
      audioPlaybackRef.current = audio;

      audio.onplay = () => {
        assistantSpeakingRef.current = true;
        setAssistantState("SPEAKING");
        if (handsFreeRef.current) void startAudioMeter();
      };
      audio.onended = () => {
        if (audioObjectUrlRef.current === objectUrl) {
          URL.revokeObjectURL(objectUrl);
          audioObjectUrlRef.current = null;
        }
        audioPlaybackRef.current = null;
        speechFetchAbortRef.current = null;
        speechUtteranceActiveRef.current = false;
        assistantSpeakingRef.current = false;
        if (interruptionTriggeredRef.current) return;
        if (speechQueueRef.current.length > 0) void playNextSpeechChunk();
        else if (speechStreamFinishedRef.current) finishSpeechPlayback();
        else setAssistantState("THINKING");
      };
      audio.onerror = () => {
        if (audioObjectUrlRef.current === objectUrl) {
          URL.revokeObjectURL(objectUrl);
          audioObjectUrlRef.current = null;
        }
        audioPlaybackRef.current = null;
        speechUtteranceActiveRef.current = false;
        assistantSpeakingRef.current = false;
        if (interruptionTriggeredRef.current) return;
        setAssistantState("ERROR");
        if (speechQueueRef.current.length > 0) void playNextSpeechChunk();
        else if (speechStreamFinishedRef.current) finishSpeechPlayback();
      };
      await audio.play();
    } catch (error) {
      if (controller.signal.aborted || interruptionTriggeredRef.current) return;
      console.warn("Edge TTS unavailable; using browser speech fallback:", error);
      speechFetchAbortRef.current = null;

      if (!("speechSynthesis" in window)) {
        speechUtteranceActiveRef.current = false;
        assistantSpeakingRef.current = false;
        if (speechQueueRef.current.length > 0) void playNextSpeechChunk();
        else if (speechStreamFinishedRef.current) finishSpeechPlayback();
        return;
      }

      const utterance = new SpeechSynthesisUtterance(nextText);
      utterance.lang = "en-US";
      utterance.rate = 0.95;
      utterance.pitch = 0.85;
      const voices = window.speechSynthesis.getVoices();
      const selectedVoice = voices.find((voice) => /david|mark|guy|daniel|james|alex|tom/i.test(voice.name)) ?? voices.find((voice) => voice.lang.toLowerCase().startsWith("en"));
      if (selectedVoice) utterance.voice = selectedVoice;
      utterance.onstart = () => {
        assistantSpeakingRef.current = true;
        setAssistantState("SPEAKING");
        if (handsFreeRef.current) void startAudioMeter();
      };
      utterance.onend = () => {
        speechUtteranceActiveRef.current = false;
        assistantSpeakingRef.current = false;
        if (interruptionTriggeredRef.current) return;
        if (speechQueueRef.current.length > 0) void playNextSpeechChunk();
        else if (speechStreamFinishedRef.current) finishSpeechPlayback();
        else setAssistantState("THINKING");
      };
      utterance.onerror = () => {
        speechUtteranceActiveRef.current = false;
        assistantSpeakingRef.current = false;
        if (speechQueueRef.current.length > 0) void playNextSpeechChunk();
        else if (speechStreamFinishedRef.current) finishSpeechPlayback();
      };
      window.speechSynthesis.resume();
      window.speechSynthesis.speak(utterance);
    }
  };

  // Queue complete sentences as soon as they arrive from the language model.
  const queueSpeechText = (incomingText: string) => {
    if (interruptionTriggeredRef.current || !incomingText) return;
    speechPendingTextRef.current += incomingText;

    while (true) {
      const match = speechPendingTextRef.current.match(/^([\s\S]*?[.!?。！？])(?:\s+|$)/);
      if (match) {
        const sentence = match[1].trim();
        speechPendingTextRef.current = speechPendingTextRef.current.slice(match[0].length);
        if (sentence) speechQueueRef.current.push(sentence);
        continue;
      }

      // Start speaking before the model finishes a long first sentence.
      // Prefer a natural pause (comma/semicolon/colon); otherwise split at a
      // nearby word boundary so the first spoken phrase starts sooner.
      if (speechPendingTextRef.current.length >= 72) {
        const pending = speechPendingTextRef.current;
        const punctuationMatches = [...pending.slice(0, 82).matchAll(/[,;:]/g)];
        const punctuationAt = punctuationMatches.length
          ? punctuationMatches[punctuationMatches.length - 1].index
          : -1;
        const splitAt = punctuationAt >= 42
          ? punctuationAt + 1
          : pending.lastIndexOf(" ", 72);

        if (splitAt >= 42) {
          speechQueueRef.current.push(pending.slice(0, splitAt).trim());
          speechPendingTextRef.current = pending.slice(splitAt).trimStart();
          continue;
        }
      }
      break;
    }

    if (speechQueueRef.current.length > 0) playNextSpeechChunk();
  };

  const finishSpeechStream = () => {
    speechStreamFinishedRef.current = true;
    const remainder = speechPendingTextRef.current.trim();
    speechPendingTextRef.current = "";
    if (remainder && !interruptionTriggeredRef.current) {
      speechQueueRef.current.push(remainder);
    }
    if (!speechUtteranceActiveRef.current) playNextSpeechChunk();
  };

  // ------------------------------------------
  // SEND MESSAGE TO FASTAPI + SQLITE
  // ------------------------------------------

  const sendMessage = async (voiceMessage?: string) => {
    const text = (voiceMessage ?? message).trim();
    if (!text || loadingRef.current) return;

    loadingRef.current = true;
    setLoading(true);
    speechQueueRef.current = [];
    speechPendingTextRef.current = "";
    speechUtteranceActiveRef.current = false;
    speechStreamFinishedRef.current = false;
    interruptionTriggeredRef.current = false;
    assistantSpeakingRef.current = false;
    stopSpeechOutput();
    setAssistantState("THINKING");
    setInterimTranscript("");
    setMessages((previous) => [
      ...previous,
      { role: "user", content: text },
      { role: "assistant", content: "" },
    ]);
    setMessage("");

    let streamedReply = "";
    let streamError = "";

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

    try {
      let response = await fetch(`${API_URL}stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, mode, conversation_id: conversationId }),
      });

      // Start a fresh conversation if the previously saved ID no longer exists.
      if (response.status === 404 && conversationId) {
        setConversationId(null);
        try { localStorage.removeItem(STORAGE_KEY); } catch (error) {
          console.warn("Unable to clear saved ID:", error);
        }
        response = await fetch(`${API_URL}stream`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: text, mode, conversation_id: null }),
        });
      }

      if (!response.ok) throw new Error(`Backend error: ${response.status}`);
      if (!response.body) throw new Error("The backend did not provide a streaming response.");

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      const processEvent = (rawEvent: string) => {
        const dataLine = rawEvent.split("\n").find((line) => line.startsWith("data:"));
        if (!dataLine) return;
        const payload = JSON.parse(dataLine.slice(5).trim());

        if (payload.type === "conversation" && typeof payload.conversation_id === "string") {
          setConversationId(payload.conversation_id);
          try { localStorage.setItem(STORAGE_KEY, payload.conversation_id); } catch (error) {
            console.warn("Unable to save conversation ID:", error);
          }
        } else if (payload.type === "meta") {
          setProvider(payload.provider ?? "unknown");
        } else if (payload.type === "token" && typeof payload.text === "string") {
          streamedReply += payload.text;
          updateAssistantMessage(streamedReply);
          queueSpeechText(payload.text);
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

      if (streamError && !streamedReply) throw new Error(streamError);
      if (streamError) {
        updateAssistantMessage(`${streamedReply}\n\n[Streaming interrupted: ${streamError}]`);
      }
      if (!streamedReply && !streamError) {
        streamedReply = "I received an empty response from my AI engine.";
        updateAssistantMessage(streamedReply);
      }

      void loadConversations();
      finishSpeechStream();
    } catch (error) {
      console.error("A.E.G.I.S. streaming connection error:", error);
      const messageText = error instanceof Error ? error.message : "Unknown streaming error.";
      updateAssistantMessage(
        streamedReply
          ? `${streamedReply}\n\n[Connection interrupted: ${messageText}]`
          : "I cannot connect to my backend. Please check whether the A.E.G.I.S. server is running."
      );
      if (streamedReply) finishSpeechStream();
      else setAssistantState("ERROR");
    } finally {
      loadingRef.current = false;
      setLoading(false);
    }
  };

  // ------------------------------------------
  // SPEECH RECOGNITION
  // ------------------------------------------

  const startListening = () => {
    if (recognitionRef.current || loadingRef.current) return;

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

    const recognition = new SpeechRecognitionClass();
    let submitted = false;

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
      let finalTranscript = "";
      let interim = "";

      for (
        let i = event.resultIndex;
        i < event.results.length;
        i++
      ) {
        const result = event.results[i];
        const transcript = result[0].transcript;

        if (result.isFinal) {
          finalTranscript += transcript + " ";
        } else {
          interim += transcript;
        }
      }

      setInterimTranscript(interim.trim());

      if (finalTranscript.trim() && !submitted) {
        submitted = true;
        recognition.stop();
        void sendMessage(finalTranscript.trim());
      }
    };

    recognition.onerror = (event) => {
      console.error("Speech recognition error:", event.error);

      if (
        event.error !== "no-speech" &&
        event.error !== "aborted"
      ) {
        setAssistantState("ERROR");
      }
    };

    recognition.onend = () => {
      if (recognitionRef.current === recognition) {
        recognitionRef.current = null;
      }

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
      manualStopRef.current = true;
      assistantSpeakingRef.current = false;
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

  // ------------------------------------------
  // GREETING
  // ------------------------------------------

  const getGreeting = () => {
    const hour = clock.getHours();

    if (hour < 12) return "Good morning";
    if (hour < 17) return "Good afternoon";

    return "Good evening";
  };

  const statusText: Record<AssistantState, string> = {
    STANDBY: "Ready when you are",
    LISTENING: "I'm listening...",
    THINKING: "Thinking about your request...",
    SPEAKING: "Speaking to you...",
    ERROR: "Connection problem",
  };

  const currentConversation =
    conversations.find((item) => item.id === conversationId);

  const voiceBars = Array.from({ length: 40 }, (_, index) => {
    const variation =
      0.45 + (Math.sin(index * 0.72) + 1) * 0.25;

    const height =
      assistantState === "LISTENING"
        ? 5 + voiceLevel * variation * 0.65
        : assistantState === "SPEAKING"
          ? 14
          : 4;

    return {
      id: index,
      height: Math.min(68, height),
    };
  });

  // ==========================================
  // FRIENDLY DASHBOARD
  // ==========================================

  return (
    <main className="app-shell friendly-dashboard">
      <div className="background-grid" />
      <div className="ambient-glow glow-one" />
      <div className="ambient-glow glow-two" />

      {/* SIMPLE HEADER */}

      <header className="topbar">
        <div className="brand">
          <div className="brand-symbol">
            <span>A</span>
          </div>

          <div className="brand-details">
            <h1>A.E.G.I.S.</h1>
            <span>YOUR PERSONAL AI ASSISTANT</span>
          </div>
        </div>

        <div className="topbar-right">
          <div className={`system-pill ${assistantState.toLowerCase()}`}>
            <span className="status-light" />
            {statusText[assistantState]}
          </div>

          <div className="system-clock">
            {clock.toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
            })}
          </div>
        </div>
      </header>

      <div className="dashboard-layout friendly-layout">

        {/* LEFT: RECENT CONVERSATIONS */}

        <aside className="sidebar friendly-sidebar">
          <div className="memory-welcome">
            <span className="sidebar-heading">YOUR WORKSPACE</span>

            <button
              type="button"
              className="new-chat-button"
              onClick={startNewConversation}
            >
              <span>＋</span>
              New conversation
            </button>
          </div>

          <div className="memory-section">
            <div className="memory-section-header">
              <span>RECENT CONVERSATIONS</span>

              <button
                type="button"
                title="Refresh conversations"
                onClick={() => void loadConversations()}
                aria-label="Refresh conversations"
              >
                ↻
              </button>
            </div>

            <div className="memory-list">
              {historyLoading && (
                <p className="memory-empty">Loading conversations...</p>
              )}

              {!historyLoading && conversations.length === 0 && (
                <p className="memory-empty">
                  Your conversations will appear here.
                </p>
              )}

              {conversations.map((conversation) => (
                <div
                  key={conversation.id}
                  className={`memory-item ${
                    conversationId === conversation.id
                      ? "selected"
                      : ""
                  }`}
                >
                  <button
                    type="button"
                    className="memory-open"
                    onClick={() =>
                      void openConversation(conversation.id)
                    }
                    title={conversation.title}
                  >
                    <span className="memory-title">
                      {conversation.title}
                    </span>

                    <small>
                      {formatDate(conversation.updated_at)}
                      {" · "}
                      {conversation.message_count} messages
                    </small>
                  </button>

                  <button
                    type="button"
                    className="memory-delete"
                    onClick={() =>
                      void deleteConversation(conversation.id)
                    }
                    title="Delete conversation"
                    aria-label={`Delete ${conversation.title}`}
                  >
                    ×
                  </button>
                </div>
              ))}
            </div>

            {historyError && (
              <p className="memory-error">{historyError}</p>
            )}
          </div>

          <div className="sidebar-bottom friendly-sidebar-bottom">
            <div className="connection-indicator">
              <span className="status-light" />
              LOCAL AI AVAILABLE
            </div>

            <div className="sidebar-version">
              A.E.G.I.S. VERSION 1.0.0
            </div>
          </div>
        </aside>

        {/* CENTER: ASSISTANT WORKSPACE */}

        <section className="main-content friendly-main">

          {/* WELCOME */}

          <div className="welcome-section friendly-welcome">
            <div>
              <span className="eyebrow">
                <span className="eyebrow-line" />
                YOUR PERSONAL ASSISTANT
              </span>

              <h2>
                {getGreeting()}, <span>Commander.</span>
              </h2>

              <p>
                What can I help you with today?
              </p>
            </div>
          </div>

          {/* USEFUL STATUS CARDS */}

          <div className="workspace-summary">
            <div className="summary-card">
              <div className="summary-icon">
                <span>✧</span>
              </div>
              <div>
                <span>AI ASSISTANT</span>
                <strong>Qwen 2.5 · 3B</strong>
                <small>Local intelligence</small>
              </div>
            </div>

            <div className="summary-card">
              <div className="summary-icon">
                <span>◖</span>
              </div>
              <div>
                <span>VOICE INTERACTION</span>
                <strong>
                  {listening ? "Listening" :
                    assistantState === "SPEAKING" ? "Speaking" : "Ready"}
                </strong>
                <small>Speech input and output</small>
              </div>
            </div>

            <div className="summary-card">
              <div className="summary-icon">
                <span>▤</span>
              </div>
              <div>
                <span>CONVERSATION MEMORY</span>
                <strong>
                  {conversations.length} saved chats
                </strong>
                <small>Stored on this laptop</small>
              </div>
            </div>
          </div>

          {/* LIVE NEURAL CORE — ORIGINAL VISUAL FOCUS */}

          <section
            className={`command-center state-${assistantState.toLowerCase()}`}
          >
            <div className="command-label">
              <span>YOUR A.E.G.I.S. ASSISTANT</span>

              <span className="core-id">
                {provider === "ollama" ? "LOCAL AI CONNECTED" : provider.toUpperCase()}
              </span>
            </div>

            <div className="core-visual">
              <div
                className={`core-orb state-${assistantState.toLowerCase()}`}
              >
                <div className="orb-outer-ring" />
                <div className="orb-mid-ring" />
                <div className="orb-inner-ring" />
                <div className="orb-particles" />

                <div className="orb-center">
                  <span>A</span>
                </div>

                <div className="orb-crosshair crosshair-one" />
                <div className="orb-crosshair crosshair-two" />
              </div>
            </div>

            <div className="core-state">
              <div className="core-state-title">
                <span className="live-dot" />
                {statusText[assistantState].toUpperCase()}
              </div>

              <p>
                {assistantState === "LISTENING"
                  ? "Go ahead, I'm listening to you."
                  : assistantState === "THINKING"
                    ? "Let me think about that..."
                    : assistantState === "SPEAKING"
                      ? "Here's what I have for you."
                      : assistantState === "ERROR"
                        ? "Please check your backend connection."
                        : "I'm here whenever you need me."}
              </p>
            </div>

            {/* LIVE VOICE WAVEFORM */}

            <div
              className={`voice-visualizer ${assistantState.toLowerCase()}`}
            >
              <div className="wave-label">
                <span>LIVE VOICE ACTIVITY</span>

                <span>
                  {assistantState === "LISTENING"
                    ? `YOUR VOICE · ${voiceLevel}%`
                    : assistantState === "SPEAKING"
                      ? "A.E.G.I.S. VOICE"
                      : "VOICE READY"}
                </span>
              </div>

              <div
                className={`wave-bars ${assistantState.toLowerCase()}`}
                aria-label="Live voice activity"
              >
                {voiceBars.map((bar) => (
                  <span
                    key={bar.id}
                    className="wave-bar"
                    style={{
                      height: `${bar.height}px`,
                      animationDelay: `${bar.id * 0.025}s`,
                    }}
                  />
                ))}
              </div>

              <div className="transcript-preview">
                {interimTranscript
                  ? `YOU: ${interimTranscript}`
                  : assistantState === "LISTENING"
                    ? "Speak now..."
                    : assistantState === "SPEAKING"
                      ? "A.E.G.I.S. is responding..."
                      : "Your voice assistant is ready."}
              </div>
            </div>

            {/* SIMPLE VOICE CONTROLS */}

            <div className="voice-controls">
              <button
                className={`primary-voice-button ${
                  listening ? "recording" : ""
                }`}
                onClick={() =>
                  listening
                    ? stopListening()
                    : startListening()
                }
                disabled={loading}
              >
                <span className="mic-symbol">
                  {listening ? "■" : "🎙"}
                </span>

                {listening ? "STOP LISTENING" : "TALK TO A.E.G.I.S."}
              </button>

              <button
                className={`handsfree-button ${
                  handsFree ? "enabled" : ""
                }`}
                onClick={toggleHandsFree}
              >
                <span className="handsfree-indicator" />
                HANDS-FREE {handsFree ? "ON" : "OFF"}
              </button>
            </div>
          </section>

          {/* CHAT */}

          <section className="chat-panel friendly-chat">
            <div className="chat-header">
              <div>
                <span className="eyebrow">LET'S TALK</span>

                <h3>
                  {currentConversation?.title || "Your conversation"}
                </h3>
              </div>

              <div className="mode-control">
                <span>AI MODE</span>

                <select
                  value={mode}
                  onChange={(event) =>
                    setMode(event.target.value as Mode)
                  }
                  aria-label="AI mode"
                >
                  <option value="local">LOCAL AI</option>
                  <option value="hybrid">HYBRID</option>
                  <option value="online">ONLINE</option>
                </select>
              </div>
            </div>

            <div className="messages">
              {messages.map((item, index) => (
                <div
                  key={index}
                  className={`message-row ${item.role}`}
                >
                  <div className="message-avatar">
                    {item.role === "assistant" ? "A" : "U"}
                  </div>

                  <div className="message-content">
                    <span className="message-label">
                      {item.role === "assistant" ? "A.E.G.I.S." : "YOU"}
                    </span>

                    <p>{item.content}</p>
                  </div>
                </div>
              ))}

              {loading && (
                <div className="message-row assistant">
                  <div className="message-avatar">A</div>

                  <div className="message-content">
                    <span className="message-label">A.E.G.I.S.</span>
                    <p className="thinking-text">
                      Thinking <span>•••</span>
                    </p>
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>

            <form
              className="input-area"
              onSubmit={(event) => {
                event.preventDefault();
                void sendMessage();
              }}
            >
              <span className="input-prompt">›</span>

              <input
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                placeholder="Ask A.E.G.I.S. anything..."
                aria-label="Message"
              />

              <button
                type="submit"
                className="send-button"
                disabled={loading || !message.trim()}
              >
                {loading ? "..." : "SEND ↗"}
              </button>
            </form>

            <div className="friendly-chat-footer">
              <span>
                {conversationId
                  ? "CONVERSATION SAVED"
                  : "NEW CONVERSATION"}
              </span>

              <span>
                {provider.toUpperCase()} AI
              </span>
            </div>
          </section>

          <footer className="main-footer">
            A.E.G.I.S. · YOUR PERSONAL INTELLIGENT ASSISTANT
          </footer>
        </section>
      </div>
    </main>
  );
}

export default App;
