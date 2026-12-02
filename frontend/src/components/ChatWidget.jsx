import { useEffect, useRef, useState } from "react";
import { Bot, MessageCircle, Send, Sparkles, X } from "lucide-react";
import { api } from "../api/client";

const QUICK_QUESTIONS = [
  "Hiện có những xe nào đang rảnh?",
  "Thủ tục & giấy tờ thuê xe tự lái cần gì?",
  "Chính sách đặt cọc và thế chấp ra sao?",
  "Phí phát sinh quá giờ, vượt km tính thế nào?",
];

export default function ChatWidget() {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState([
    {
      role: "model",
      text: "Xin chào! Mình là Trợ lý AI của Bãi Xe Chí Tường. Bạn muốn hỏi về xe đang rảnh, giá thuê, thủ tục đặt cọc hay quy định thuê xe ạ?",
    },
  ]);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, open]);

  const sendMessage = async (text) => {
    const trimmed = text.trim();
    if (!trimmed || loading) return;

    const historyToSend = messages.slice(1);
    setMessages((prev) => [...prev, { role: "user", text: trimmed }]);
    setInput("");
    setLoading(true);

    try {
      const res = await api.askChatbot(trimmed, historyToSend);
      setMessages((prev) => [...prev, { role: "model", text: res.reply }]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "model", text: `Xin lỗi, hiện không thể kết nối trợ lý: ${err.message}` },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed bottom-5 right-5 z-50">
      {!open ? (
        <button
          onClick={() => setOpen(true)}
          className="flex items-center gap-2 rounded-full bg-[#00236f] px-4 py-3 text-xs font-bold text-white shadow-xl transition hover:scale-105 hover:bg-[#1e3a8a]"
        >
          <MessageCircle className="h-5 w-5" />
          <span>Hỏi Trợ lý AI</span>
        </button>
      ) : (
        <div className="flex h-[500px] w-[350px] max-w-[92vw] flex-col overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-2xl">
          {/* Header */}
          <div className="flex items-center justify-between bg-gradient-to-r from-[#00236f] to-[#1e3a8a] px-4 py-3.5 text-white">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-white/15">
                <Bot className="h-5 w-5" />
              </div>
              <div>
                <div className="flex items-center gap-1 text-sm font-bold">
                  Trợ lý Bãi Xe Chí Tường <Sparkles className="h-3.5 w-3.5 text-amber-300" />
                </div>
                <div className="text-[11px] text-[#dce1ff]">Tư vấn xe & nội quy 24/7</div>
              </div>
            </div>
            <button
              onClick={() => setOpen(false)}
              className="rounded-lg p-1 text-white/80 hover:bg-white/10 hover:text-white"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          {/* Messages */}
          <div className="flex-1 space-y-3 overflow-y-auto bg-[#faf8ff] p-3.5 text-xs">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[85%] whitespace-pre-line rounded-2xl px-3.5 py-2.5 leading-relaxed shadow-2xs ${
                    m.role === "user"
                      ? "bg-[#00236f] text-white"
                      : "border border-slate-200 bg-white text-slate-800"
                  }`}
                >
                  {m.text}
                </div>
              </div>
            ))}

            {loading && (
              <div className="flex justify-start">
                <div className="rounded-2xl border border-slate-200 bg-white px-3.5 py-2 text-slate-500">
                  Đang tra cứu thông tin xe...
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {/* Quick Questions */}
          <div className="flex gap-1.5 overflow-x-auto border-t border-slate-100 bg-white px-3 py-2">
            {QUICK_QUESTIONS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => sendMessage(q)}
                disabled={loading}
                className="shrink-0 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:border-[#00236f] hover:text-[#00236f]"
              >
                {q}
              </button>
            ))}
          </div>

          {/* Input */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="flex items-center gap-2 border-t border-slate-200 bg-white p-2.5"
          >
            <input
              placeholder="Nhập câu hỏi của bạn..."
              className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs focus:border-[#00236f] focus:bg-white focus:outline-none"
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#00236f] text-white hover:bg-[#1e3a8a] disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
