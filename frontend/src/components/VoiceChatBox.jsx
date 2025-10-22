import { useState, useRef, useEffect } from "react";
import {
  Send,
  Trash2,
  Scale,
  Loader2,
  Upload,
  FileText,
  AlertCircle,
  Mic,
  Volume2,
  StopCircle,
  Pause,
  Play,
  X,
} from "lucide-react";

function VoiceChatBox() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [uploadedFIR, setUploadedFIR] = useState(null);
  const [firUploading, setFirUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [backendConnected, setBackendConnected] = useState(true);

  // Voice states
  const [isRecording, setIsRecording] = useState(false);
  const [currentlyPlayingId, setCurrentlyPlayingId] = useState(null);
  const [audioState, setAudioState] = useState("stopped"); // stopped, playing, paused
  const [selectedLanguage, setSelectedLanguage] = useState("en");
  const [voiceProcessing, setVoiceProcessing] = useState(false);

  const chatEndRef = useRef(null);
  const fileInputRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);
  const audioPlayerRef = useRef(null);

  useEffect(() => {
    checkBackendConnection();
  }, []);

  const checkBackendConnection = async () => {
    try {
      const res = await fetch("http://127.0.0.1:8000/health", {
        signal: AbortSignal.timeout(5000),
      });
      setBackendConnected(res.ok);
    } catch {
      setBackendConnected(false);
    }
  };

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // ==================== AUDIO PLAYBACK CONTROLS ====================
  const playAudio = (audioUrl, messageId) => {
    if (audioPlayerRef.current) {
      // If already playing this audio, just resume
      if (currentlyPlayingId === messageId && audioState === "paused") {
        audioPlayerRef.current.play();
        setAudioState("playing");
        return;
      }

      // Stop any currently playing audio and play new one
      audioPlayerRef.current.pause();
      audioPlayerRef.current.currentTime = 0;
      audioPlayerRef.current.src = audioUrl;
      
      audioPlayerRef.current
        .play()
        .then(() => {
          setCurrentlyPlayingId(messageId);
          setAudioState("playing");
          console.log("Playing audio:", messageId);
        })
        .catch((err) => {
          console.error("Audio play error:", err);
          setAudioState("stopped");
        });
    }
  };

  const pauseAudio = () => {
    if (audioPlayerRef.current && audioState === "playing") {
      audioPlayerRef.current.pause();
      setAudioState("paused");
    }
  };

  const stopAudio = () => {
    if (audioPlayerRef.current) {
      audioPlayerRef.current.pause();
      audioPlayerRef.current.currentTime = 0;
      setAudioState("stopped");
      setCurrentlyPlayingId(null);
    }
  };

  const handleAudioEnded = () => {
    setAudioState("stopped");
    setCurrentlyPlayingId(null);
  };

  const handleAudioError = (e) => {
    console.error("Audio error:", e);
    setAudioState("stopped");
    setCurrentlyPlayingId(null);
  };

  // ==================== VOICE RECORDING ====================
  const startRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });

      mediaRecorderRef.current = new MediaRecorder(stream, {
        mimeType: "audio/webm;codecs=opus",
      });
      audioChunksRef.current = [];

      mediaRecorderRef.current.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorderRef.current.onstop = async () => {
        const audioBlob = new Blob(audioChunksRef.current, {
          type: "audio/webm",
        });

        console.log("Audio blob size:", audioBlob.size);

        await sendVoiceQuery(audioBlob);

        stream.getTracks().forEach((track) => track.stop());
      };

      mediaRecorderRef.current.start();
      setIsRecording(true);

      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          sender: "system",
          text: "🎤 Recording... Click the stop button when done",
          timestamp: new Date(),
          isRecording: true,
        },
      ]);
    } catch (error) {
      console.error("Microphone error:", error);
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          sender: "system",
          text: "❌ Microphone access denied. Please allow microphone permissions.",
          timestamp: new Date(),
        },
      ]);
    }
  };

  const stopRecording = () => {
    if (
      mediaRecorderRef.current &&
      mediaRecorderRef.current.state === "recording"
    ) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
      setMessages((prev) => prev.filter((msg) => !msg.isRecording));
    }
  };

  const sendVoiceQuery = async (audioBlob) => {
    setVoiceProcessing(true);

    const voiceMsg = {
      id: Date.now(),
      sender: "user",
      text: "🎤 Voice message",
      timestamp: new Date(),
      isVoice: true,
    };
    setMessages((prev) => [...prev, voiceMsg]);

    try {
      const formData = new FormData();
      formData.append("audio", audioBlob, "voice_query.webm");
      formData.append("session_id", "user-session-1");
      formData.append("language", selectedLanguage);

      console.log("Sending voice query with language:", selectedLanguage);

      const res = await fetch("http://127.0.0.1:8000/voice-query", {
        method: "POST",
        body: formData,
      });

      if (!res.ok) {
        const errorData = await res.json();
        throw new Error(errorData.detail || "Voice query failed");
      }

      const data = await res.json();
      console.log("Voice query response:", data);

      const transcribedText =
        data.question || data.transcribed_text || "Could not transcribe";

      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          sender: "system",
          text: `Transcribed: "${transcribedText}"`,
          timestamp: new Date(),
          isTranscription: true,
        },
      ]);

      const messageId = Date.now();
      const botMessage = {
        id: messageId,
        sender: "bot",
        text: data.answer || "No response received",
        sources: Array.isArray(data.sources) ? data.sources : [],
        timestamp: new Date(),
        fir_context: data.fir_context || false,
        audioUrl: data.audio_url
          ? `http://127.0.0.1:8000${data.audio_url}`
          : null,
      };

      setMessages((prev) => [...prev, botMessage]);

      // Auto-play audio response
      if (botMessage.audioUrl) {
        setTimeout(() => {
          playAudio(botMessage.audioUrl, messageId);
        }, 500);
      }
    } catch (err) {
      console.error("Voice query error:", err);
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          sender: "system",
          text: `❌ Failed to process voice: ${err.message}`,
          timestamp: new Date(),
        },
      ]);
    } finally {
      setVoiceProcessing(false);
    }
  };

  // ==================== TEXT MESSAGE ====================
  const sendMessage = async () => {
    if (!input.trim() || loading) return;

    if (!backendConnected) {
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          sender: "system",
          text: "❌ Cannot connect to server. Please check if backend is running.",
          timestamp: new Date(),
        },
      ]);
      return;
    }

    const userMessage = {
      id: Date.now(),
      sender: "user",
      text: input,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setLoading(true);

    try {
      const res = await fetch("http://127.0.0.1:8000/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: input,
          session_id: "user-session-1",
        }),
      });

      const data = await res.json();

      const botMessage = {
        id: Date.now(),
        sender: "bot",
        text: data.answer || "No response received",
        sources: Array.isArray(data.sources) ? data.sources : [],
        timestamp: new Date(),
        fir_context: data.fir_context || false,
      };

      setMessages((prev) => [...prev, botMessage]);
    } catch (err) {
      console.error("Chat error:", err);
      setBackendConnected(false);
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          sender: "system",
          text: "❌ Connection error. Backend may be offline.",
          timestamp: new Date(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  // ==================== FILE UPLOAD ====================
  const handleFileUpload = async (file) => {
    if (!file) return;

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          sender: "system",
          text: "⚠️ Please upload PDF files only.",
          timestamp: new Date(),
        },
      ]);
      return;
    }

    const userMessage = {
      id: Date.now(),
      sender: "user",
      text: `📄 ${file.name}`,
      timestamp: new Date(),
      isFile: true,
    };

    setMessages((prev) => [...prev, userMessage]);
    setFirUploading(true);
    setUploadProgress("Uploading PDF...");

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("session_id", "user-session-1");

      const res = await fetch("http://127.0.0.1:8000/upload-fir", {
        method: "POST",
        body: formData,
      });

      const data = await res.json();

      if (data.fir_detected) {
        setUploadedFIR({
          filename: file.name,
          summary: data.fir_summary,
          details: data.extracted_details,
        });

        const botMessage = {
          id: Date.now(),
          sender: "bot",
          text: data.fir_summary || "FIR analyzed successfully.",
          timestamp: new Date(),
          isFIRAnalysis: true,
          fir_details: data.extracted_details,
        };

        setMessages((prev) => [...prev, botMessage]);
      } else {
        setMessages((prev) => [
          ...prev,
          {
            id: Date.now(),
            sender: "system",
            text: "⚠️ This doesn't appear to be an FIR document.",
            timestamp: new Date(),
          },
        ]);
      }
    } catch (err) {
      console.error("Upload error:", err);
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          sender: "system",
          text: "❌ Failed to upload FIR. Please try again.",
          timestamp: new Date(),
        },
      ]);
    } finally {
      setFirUploading(false);
      setUploadProgress("");
    }
  };

  // ==================== DRAG & DROP ====================
  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFileUpload(e.dataTransfer.files[0]);
    }
  };

  // ==================== UTILITY ====================
  const clearHistory = async () => {
    try {
      await fetch(
        "http://127.0.0.1:8000/clear-history?session_id=user-session-1",
        { method: "POST" }
      );
      setMessages([]);
      setUploadedFIR(null);
      stopAudio(); // Stop any playing audio
    } catch (err) {
      console.error("Clear history error:", err);
    }
  };

  const formatTime = (timestamp) => {
    return timestamp.toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const formatBotMessage = (text) => {
    if (!text) return null;

    const cleaned = text
      .replace(/\*\*\*/g, "")
      .replace(/\*\*/g, "")
      .replace(/###/g, "")
      .replace(/🔹/g, "")
      .trim();

    const lines = cleaned.split("\n").filter((line) => line.trim());

    return (
      <div className="space-y-2">
        {lines.map((line, idx) => (
          <p key={idx} className="leading-relaxed">
            {line}
          </p>
        ))}
      </div>
    );
  };

  // ==================== RENDER ====================
  return (
    <div
      className="flex flex-col h-screen bg-gradient-to-br from-blue-50 via-white to-purple-50"
      onDragEnter={handleDrag}
      onDragLeave={handleDrag}
      onDragOver={handleDrag}
      onDrop={handleDrop}
    >
      {/* HEADER */}
      <header className="bg-gradient-to-r from-blue-600 to-purple-600 text-white p-4 shadow-lg">
        <div className="max-w-5xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Scale className="w-8 h-8" />
            <div>
              <h1 className="text-2xl font-bold">Indian Legal Assistant</h1>
              <p className="text-sm text-blue-100">🎤 Voice & AI-powered</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <select
              value={selectedLanguage}
              onChange={(e) => setSelectedLanguage(e.target.value)}
              className="px-4 py-2 rounded-lg bg-white/20 backdrop-blur text-white border border-white/30 focus:outline-none focus:ring-2 focus:ring-white/50"
            >
              <option value="en" className="text-gray-800">
                English
              </option>
              <option value="hi" className="text-gray-800">
                हिन्दी (Hindi)
              </option>
              <option value="ta" className="text-gray-800">
                தமிழ் (Tamil)
              </option>
            </select>

            <button
              onClick={clearHistory}
              className="flex items-center gap-2 px-4 py-2 bg-white/20 backdrop-blur rounded-lg hover:bg-white/30 transition"
            >
              <Trash2 className="w-4 h-4" />
              Clear
            </button>
          </div>
        </div>
      </header>

      {/* CONNECTION STATUS */}
      {!backendConnected && (
        <div className="bg-red-100 border-l-4 border-red-500 text-red-700 p-3">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-5 h-5" />
            <span className="font-medium">
              Backend not connected. Please start your FastAPI server.
            </span>
          </div>
        </div>
      )}

      {/* FIR UPLOAD STATUS */}
      {uploadedFIR && (
        <div className="bg-green-100 border-l-4 border-green-500 p-3 max-w-5xl mx-auto w-full">
          <div className="flex items-center gap-2">
            <FileText className="w-5 h-5 text-green-600" />
            <span className="font-medium text-green-800">
              FIR Document Loaded: {uploadedFIR.filename}
            </span>
          </div>
        </div>
      )}

      {/* CHAT MESSAGES */}
      <div className="flex-1 overflow-y-auto p-4">
        <div className="max-w-4xl mx-auto space-y-4">
          {messages.length === 0 && (
            <div className="text-center text-gray-500 mt-20">
              <Scale className="w-16 h-16 mx-auto mb-4 text-blue-400" />
              <h2 className="text-2xl font-semibold mb-2">
                Welcome to Indian Legal Assistant
              </h2>
              <p className="text-gray-600 mb-6">
                Ask questions about IPC, CrPC, Constitution, or upload FIR
                documents
              </p>
              <div className="flex justify-center gap-4 text-sm">
                <div className="flex items-center gap-2">
                  <Mic className="w-5 h-5 text-purple-500" />
                  <span>Voice Input</span>
                </div>
                <div className="flex items-center gap-2">
                  <FileText className="w-5 h-5 text-blue-500" />
                  <span>FIR Upload</span>
                </div>
                <div className="flex items-center gap-2">
                  <Volume2 className="w-5 h-5 text-green-500" />
                  <span>Audio Response</span>
                </div>
              </div>
            </div>
          )}

          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex ${
                msg.sender === "user" ? "justify-end" : "justify-start"
              }`}
            >
              <div
                className={`max-w-2xl rounded-2xl p-4 shadow-md ${
                  msg.sender === "user"
                    ? "bg-gradient-to-r from-blue-500 to-purple-500 text-white"
                    : msg.sender === "system"
                    ? msg.isRecording
                      ? "bg-red-100 border-2 border-red-300 text-red-800 animate-pulse"
                      : msg.isTranscription
                      ? "bg-purple-100 border-l-4 border-purple-500 text-purple-800"
                      : "bg-yellow-100 border-l-4 border-yellow-500 text-yellow-800"
                    : "bg-white border border-gray-200"
                }`}
              >
                {msg.sender === "bot" ? (
                  <>
                    {formatBotMessage(msg.text)}

                    {/* Audio Controls */}
                    {msg.audioUrl && (
                      <div className="mt-3 flex items-center gap-2">
                        {currentlyPlayingId === msg.id &&
                        audioState === "playing" ? (
                          <>
                            <button
                              onClick={pauseAudio}
                              className="flex items-center gap-2 px-3 py-2 bg-yellow-500 text-white rounded-lg hover:bg-yellow-600 transition"
                              title="Pause"
                            >
                              <Pause className="w-4 h-4" />
                              Pause
                            </button>
                            <button
                              onClick={stopAudio}
                              className="flex items-center gap-2 px-3 py-2 bg-red-500 text-white rounded-lg hover:bg-red-600 transition"
                              title="Stop"
                            >
                              <X className="w-4 h-4" />
                              Stop
                            </button>
                          </>
                        ) : currentlyPlayingId === msg.id &&
                          audioState === "paused" ? (
                          <>
                            <button
                              onClick={() => playAudio(msg.audioUrl, msg.id)}
                              className="flex items-center gap-2 px-3 py-2 bg-green-500 text-white rounded-lg hover:bg-green-600 transition"
                              title="Resume"
                            >
                              <Play className="w-4 h-4" />
                              Resume
                            </button>
                            <button
                              onClick={stopAudio}
                              className="flex items-center gap-2 px-3 py-2 bg-red-500 text-white rounded-lg hover:bg-red-600 transition"
                              title="Stop"
                            >
                              <X className="w-4 h-4" />
                              Stop
                            </button>
                          </>
                        ) : (
                          <button
                            onClick={() => playAudio(msg.audioUrl, msg.id)}
                            className="flex items-center gap-2 px-3 py-2 bg-green-500 text-white rounded-lg hover:bg-green-600 transition"
                            title="Play Audio Response"
                          >
                            <Volume2 className="w-4 h-4" />
                            Play Audio Response
                          </button>
                        )}
                      </div>
                    )}

                    {/* Sources */}
                    {msg.sources && msg.sources.length > 0 && (
                      <div className="mt-3 pt-3 border-t border-gray-200">
                        <p className="text-xs font-semibold text-gray-600 mb-2">
                          📚 Sources:
                        </p>
                        {msg.sources.map((source, i) => (
                          <div
                            key={i}
                            className="text-xs bg-gray-50 p-2 rounded mb-1"
                          >
                            {source.content?.substring(0, 150)}...
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                ) : (
                  <p className="whitespace-pre-wrap">{msg.text}</p>
                )}

                <p
                  className={`text-xs mt-2 ${
                    msg.sender === "user" ? "text-blue-100" : "text-gray-500"
                  }`}
                >
                  {formatTime(msg.timestamp)}
                </p>
              </div>
            </div>
          ))}

          {(loading || voiceProcessing) && (
            <div className="flex justify-start">
              <div className="bg-white rounded-2xl p-4 shadow-md border border-gray-200">
                <Loader2 className="w-6 h-6 animate-spin text-blue-500" />
              </div>
            </div>
          )}

          <div ref={chatEndRef} />
        </div>
      </div>

      {/* DRAG & DROP OVERLAY */}
      {dragActive && (
        <div className="fixed inset-0 bg-blue-500/20 backdrop-blur-sm flex items-center justify-center z-50">
          <div className="bg-white p-8 rounded-2xl shadow-2xl">
            <Upload className="w-16 h-16 mx-auto text-blue-500 mb-4" />
            <p className="text-xl font-semibold">Drop FIR PDF here</p>
          </div>
        </div>
      )}

      {/* INPUT BAR */}
      <div className="border-t bg-white p-4 shadow-lg">
        <div className="max-w-4xl mx-auto flex items-center gap-3">
          <button
            onClick={() => fileInputRef.current?.click()}
            className="p-3 rounded-full bg-gray-100 hover:bg-gray-200 transition"
            title="Upload FIR PDF"
          >
            <Upload className="w-5 h-5 text-gray-600" />
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf"
            onChange={(e) => handleFileUpload(e.target.files[0])}
            className="hidden"
          />

          <button
            onClick={isRecording ? stopRecording : startRecording}
            disabled={voiceProcessing}
            className={`p-3 rounded-full transition ${
              isRecording
                ? "bg-red-500 hover:bg-red-600 animate-pulse"
                : voiceProcessing
                ? "bg-gray-300"
                : "bg-gradient-to-r from-purple-500 to-pink-500 hover:from-purple-600 hover:to-pink-600"
            }`}
            title={isRecording ? "Stop Recording" : "Start Voice Recording"}
          >
            {isRecording ? (
              <StopCircle className="w-5 h-5 text-white" />
            ) : (
              <Mic className="w-5 h-5 text-white" />
            )}
          </button>

          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyPress={(e) => e.key === "Enter" && sendMessage()}
            placeholder="Type or speak your question..."
            className="flex-1 px-4 py-3 border border-gray-300 rounded-full focus:outline-none focus:ring-2 focus:ring-blue-500"
            disabled={loading}
          />

          <button
            onClick={sendMessage}
            disabled={loading || !input.trim()}
            className="p-3 rounded-full bg-gradient-to-r from-blue-500 to-purple-500 hover:from-blue-600 hover:to-purple-600 disabled:opacity-50 disabled:cursor-not-allowed transition"
            title="Send Message"
          >
            <Send className="w-5 h-5 text-white" />
          </button>
        </div>

        <p className="text-center text-xs text-gray-500 mt-2">
          This AI provides general legal information. Consult a lawyer for
          specific matters.
        </p>
      </div>

      {/* Hidden Audio Player */}
      <audio
        ref={audioPlayerRef}
        onEnded={handleAudioEnded}
        onError={handleAudioError}
        className="hidden"
      />
    </div>
  );
}

export default VoiceChatBox;
