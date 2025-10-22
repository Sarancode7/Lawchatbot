import { useState, useRef, useEffect } from "react";
import { Send, Trash2, Scale, MessageSquare, Loader2, Upload, FileText, AlertCircle } from "lucide-react";

function ChatBox() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [uploadedFIR, setUploadedFIR] = useState(null);
  const [firUploading, setFirUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [backendConnected, setBackendConnected] = useState(true);
  const chatEndRef = useRef(null);
  const fileInputRef = useRef(null);

  useEffect(() => {
    checkBackendConnection();
  }, []);

  const checkBackendConnection = async () => {
    try {
      const res = await fetch("http://127.0.0.1:8000/health", { 
        signal: AbortSignal.timeout(5000) 
      });
      setBackendConnected(res.ok);
    } catch {
      setBackendConnected(false);
    }
  };

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = async () => {
    if (!input.trim() || loading) return;

    if (!backendConnected) {
      setMessages((prev) => [...prev, {
        sender: "system",
        text: "Cannot connect to server. Please check if backend is running.",
        timestamp: new Date()
      }]);
      return;
    }

    const userMessage = { sender: "user", text: input, timestamp: new Date() };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setLoading(true);

    try {
      const res = await fetch("http://127.0.0.1:8000/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ 
          question: input,
          session_id: "user-session-1"
        }),
      });

      const data = await res.json();
      const botMessage = {
        sender: "bot",
        text: data.answer || "No response received",
        sources: Array.isArray(data.sources) ? data.sources : [],
        timestamp: new Date(),
        fir_context: data.fir_context || false
      };

      setMessages((prev) => [...prev, botMessage]);
    } catch (err) {
      console.error("Error:", err);
      setBackendConnected(false);
      setMessages((prev) => [...prev, { 
        sender: "system", 
        text: "Connection error. Backend may be offline.",
        timestamp: new Date()
      }]);
    } finally {
      setLoading(false);
    }
  };

  const handleFileUpload = async (file) => {
    if (!file) return;

    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setMessages((prev) => [...prev, {
        sender: "system",
        text: "Please upload PDF files only.",
        timestamp: new Date()
      }]);
      return;
    }

    // Show user uploaded message
    const userMessage = {
      sender: "user",
      text: file.name,
      timestamp: new Date(),
      isFile: true
    };
    setMessages((prev) => [...prev, userMessage]);

    setFirUploading(true);
    setUploadProgress("Uploading PDF...");

    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('session_id', 'user-session-1');

      const res = await fetch("http://127.0.0.1:8000/upload-fir", {
        method: "POST",
        body: formData,
      });

      const data = await res.json();

      if (data.fir_detected) {
        setUploadedFIR({
          filename: file.name,
          summary: data.fir_summary,
          details: data.extracted_details
        });

        // Bot response with analysis
        const botMessage = {
          sender: "bot",
          text: data.fir_summary || "FIR analyzed successfully.",
          timestamp: new Date(),
          isFIRAnalysis: true,
          fir_details: data.extracted_details
        };
        setMessages((prev) => [...prev, botMessage]);
      } else {
        setMessages((prev) => [...prev, {
          sender: "system",
          text: "This doesn't appear to be an FIR document.",
          timestamp: new Date()
        }]);
      }
    } catch (err) {
      console.error("Error:", err);
      setMessages((prev) => [...prev, {
        sender: "system",
        text: "Failed to upload FIR. Please try again.",
        timestamp: new Date()
      }]);
    } finally {
      setFirUploading(false);
      setUploadProgress("");
    }
  };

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

  const clearHistory = async () => {
    try {
      await fetch("http://127.0.0.1:8000/clear-history?session_id=user-session-1", {
        method: "POST",
      });
      setMessages([]);
      setUploadedFIR(null);
    } catch (err) {
      console.error("Error:", err);
    }
  };

  const formatTime = (timestamp) => {
    return timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  };

  // Format bot messages with proper structure
  const formatBotMessage = (text) => {
    if (!text) return null;

    // Clean text completely
    const cleaned = text
      .replace(/\*\*\*/g, '')
      .replace(/\*\*/g, '')
      .replace(/###/g, '')
      .replace(/🔹/g, '')
      .trim();

    // Split into lines
    const lines = cleaned.split('\n').filter(line => line.trim());

    return (
      <div className="space-y-3">
        {lines.map((line, idx) => {
          const trimmed = line.trim();
          
          // Check if it's a heading (short, ends with colon, or all caps)
          const isHeading = trimmed.endsWith(':') || 
                           (trimmed.length < 40 && /^[A-Z\s]+$/.test(trimmed));
          
          if (isHeading) {
            return (
              <div key={idx} className="font-semibold text-gray-800 mt-4 mb-2">
                {trimmed}
              </div>
            );
          } else if (trimmed.startsWith('•') || trimmed.startsWith('-')) {
            return (
              <div key={idx} className="ml-4 text-gray-700">
                • {trimmed.replace(/^[•\-]\s*/, '')}
              </div>
            );
          } else if (trimmed) {
            return (
              <div key={idx} className="text-gray-700 leading-relaxed">
                {trimmed}
              </div>
            );
          }
          return null;
        })}
      </div>
    );
  };

  return (
    <div 
      className="w-full max-w-4xl mx-auto h-screen flex flex-col bg-white shadow-2xl relative"
      onDragEnter={handleDrag}
      onDragLeave={handleDrag}
      onDragOver={handleDrag}
      onDrop={handleDrop}
    >
      {dragActive && (
        <div className="absolute inset-0 bg-blue-500 bg-opacity-20 flex items-center justify-center z-50 border-4 border-dashed border-blue-600">
          <div className="text-center">
            <Upload className="w-16 h-16 mx-auto mb-2 text-blue-700" />
            <p className="text-xl font-semibold text-blue-700">Drop FIR PDF here</p>
          </div>
        </div>
      )}

      {/* Header */}
      <div className="bg-gradient-to-r from-blue-600 to-blue-700 text-white p-4">
        <div className="flex justify-between items-center">
          <div className="flex items-center space-x-3">
            <Scale className="w-8 h-8" />
            <div>
              <h1 className="text-xl font-bold">Indian Legal Assistant</h1>
              <div className="flex items-center space-x-2">
                <p className="text-blue-100 text-sm">AI-powered legal guidance</p>
                {!backendConnected && (
                  <span className="flex items-center text-xs bg-red-500 px-2 py-1 rounded">
                    <AlertCircle className="w-3 h-3 mr-1" />
                    Offline
                  </span>
                )}
              </div>
            </div>
          </div>
          
          <button onClick={clearHistory} className="bg-white/20 hover:bg-white/30 px-3 py-2 rounded-lg transition">
            <Trash2 className="w-4 h-4 inline mr-1" />
            <span className="text-sm">Clear</span>
          </button>
        </div>
      </div>

      {/* Chat Messages */}
      <div className="flex-1 overflow-y-auto bg-gray-50 p-4">
        {messages.length === 0 ? (
          <div className="h-full flex items-center justify-center">
            <div className="text-center text-gray-500 max-w-md">
              <MessageSquare className="w-16 h-16 mx-auto mb-4 text-gray-300" />
              <h3 className="text-lg font-medium mb-2">Welcome to Legal Assistant</h3>
              <p className="mb-4">
                Ask questions about Indian law or upload FIR documents for analysis.
              </p>
              
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 mb-4">
                <Upload className="w-8 h-8 mx-auto mb-2 text-blue-600" />
                <p className="text-sm font-medium text-blue-800 mb-1">Upload FIR Document</p>
                <p className="text-xs text-blue-600">Drag & drop or click upload button</p>
              </div>

              <div className="space-y-2 text-sm text-gray-400">
                <p>• What is Section 420?</p>
                <p>• धारा 498A क्या है?</p>
                <p>• பிரிவு 302 என்ன?</p>
              </div>
            </div>
          </div>
        ) : (
          <div className="space-y-4 max-w-4xl mx-auto">
            {messages.map((msg, i) => (
              <div
                key={i}
                className={`flex ${
                  msg.sender === "user" ? "justify-end" : 
                  msg.sender === "system" ? "justify-center" : "justify-start"
                }`}
              >
                <div
                  className={`max-w-[80%] p-4 rounded-2xl shadow-sm ${
                    msg.sender === "user"
                      ? "bg-blue-600 text-white"
                      : msg.sender === "system"
                      ? "bg-yellow-50 border border-yellow-300 text-yellow-800"
                      : "bg-white border border-gray-200"
                  }`}
                >
                  {msg.isFile ? (
                    <div className="flex items-center space-x-2">
                      <FileText className="w-5 h-5" />
                      <span>{msg.text}</span>
                    </div>
                  ) : (
                    <div className="text-sm">
                      {msg.sender === "bot" ? formatBotMessage(msg.text) : msg.text}
                    </div>
                  )}

                  {msg.fir_details && Object.keys(msg.fir_details).length > 0 && (
                    <div className="mt-3 pt-3 border-t border-gray-200">
                      <p className="text-xs font-semibold text-gray-600 mb-2">Extracted Details:</p>
                      <div className="space-y-1 text-xs text-gray-600">
                        {Object.entries(msg.fir_details).map(([key, value]) => (
                          <p key={key}>
                            <span className="font-medium">{key.replace('_', ' ')}: </span>
                            {value}
                          </p>
                        ))}
                      </div>
                    </div>
                  )}

                  {msg.fir_context && (
                    <div className="mt-2 text-xs text-blue-600 flex items-center">
                      <FileText className="w-3 h-3 mr-1" />
                      Based on your FIR
                    </div>
                  )}
                  
                  <div className={`text-xs mt-2 ${
                    msg.sender === "user" ? "text-blue-100" : "text-gray-400"
                  }`}>
                    {formatTime(msg.timestamp)}
                  </div>
                </div>
              </div>
            ))}

            {(loading || firUploading) && (
              <div className="flex justify-start">
                <div className="bg-white border p-4 rounded-2xl shadow-sm">
                  <div className="flex items-center space-x-2 text-gray-500">
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span className="text-sm">
                      {uploadProgress || (loading ? "Thinking..." : "Processing...")}
                    </span>
                  </div>
                </div>
              </div>
            )}
            
            <div ref={chatEndRef} />
          </div>
        )}
      </div>

      {/* Input Area */}
      <div className="bg-white border-t p-4">
        <div className="max-w-4xl mx-auto flex space-x-3">
          <input
            type="file"
            ref={fileInputRef}
            onChange={(e) => e.target.files && handleFileUpload(e.target.files[0])}
            accept=".pdf"
            className="hidden"
          />
          
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={firUploading || !backendConnected}
            className="bg-gray-100 hover:bg-gray-200 disabled:bg-gray-50 disabled:cursor-not-allowed p-3 rounded-xl"
            title="Upload FIR"
          >
            <Upload className="w-5 h-5" />
          </button>

          <input
            type="text"
            placeholder={
              !backendConnected ? "Server offline..." :
              uploadedFIR ? "Ask about your FIR..." : 
              "Ask about Indian laws..."
            }
            value={input}
            onChange={(e) => setInput(e.target.value)}
            className="flex-1 px-4 py-3 border rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500"
            onKeyDown={(e) => e.key === "Enter" && sendMessage()}
            disabled={loading || !backendConnected}
          />
          
          <button
            onClick={sendMessage}
            disabled={!input.trim() || loading || !backendConnected}
            className="bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed text-white p-3 rounded-xl"
          >
            {loading ? <Loader2 className="w-5 h-5 animate-spin" /> : <Send className="w-5 h-5" />}
          </button>
        </div>
        
        <div className="text-xs text-gray-500 text-center mt-2">
          {!backendConnected ? (
            <span className="text-red-600 flex items-center justify-center">
              <AlertCircle className="w-3 h-3 mr-1" />
              Waiting to connect to server...
            </span>
          ) : (
            "This AI provides general legal information. Consult a lawyer for specific matters."
          )}
        </div>
      </div>
    </div>
  );
}

export default ChatBox;