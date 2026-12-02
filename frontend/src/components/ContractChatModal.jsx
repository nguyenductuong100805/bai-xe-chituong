import { useEffect, useRef, useState } from "react";
import { CheckCircle2, MessageSquare, Send, X, XCircle } from "lucide-react";
import { api } from "../api/client";
import { formatVND } from "../utils/format";

export default function ContractChatModal({
  contract,
  actorRole, // "CUSTOMER" | "DRIVER" | "ADMIN"
  actorName,
  onClose,
  onUpdated,
}) {
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [refundInput, setRefundInput] = useState(Math.round(contract.deposit_amount * 0.5));
  const [loading, setLoading] = useState(false);
  const endRef = useRef(null);

  const loadMessages = async () => {
    const list = await api.getContractMessages(contract.id);
    setMessages(list);
  };

  useEffect(() => {
    loadMessages();
    const timer = setInterval(() => {
      loadMessages().catch(() => {});
    }, 3000);
    return () => clearInterval(timer);
  }, [contract.id]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!text.trim()) return;
    setLoading(true);
    try {
      await api.sendContractMessage(contract.id, {
        sender_role: actorRole,
        sender_name: actorName,
        message: text.trim(),
      });
      setText("");
      await loadMessages();
    } finally {
      setLoading(false);
    }
  };

  const handleResolve = async (accept) => {
    setLoading(true);
    try {
      await api.resolveNegotiation(contract.id, {
        accept,
        refund_amount: accept ? Number(refundInput) : 0,
        note: accept ? "Đã thống nhất hủy cuốc qua thương lượng." : "Không đồng ý hủy cuốc.",
        actor_name: actorName,
      });
      await loadMessages();
      onUpdated?.();
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
      <div className="flex h-[560px] w-full max-w-lg flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b bg-[#00236f] px-5 py-3.5 text-white">
          <div className="flex items-center gap-2">
            <MessageSquare className="h-5 w-5" />
            <div>
              <h3 className="text-sm font-bold">
                Thương lượng & Trao đổi — {contract.contract_code}
              </h3>
              <p className="text-[11px] text-[#dce1ff]">
                Cọc: {formatVND(contract.deposit_amount)} &bull; Khách: {contract.customer?.full_name}
              </p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 hover:bg-white/10">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-2.5 overflow-y-auto bg-[#faf8ff] p-4 text-xs">
          {messages.length === 0 ? (
            <p className="py-8 text-center text-slate-400">
              Chưa có tin nhắn nào. Hãy bắt đầu trao đổi trực tiếp tại đây.
            </p>
          ) : (
            messages.map((m) => {
              const isMine = m.sender_role === actorRole;
              return (
                <div key={m.id} className={`flex ${isMine ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`max-w-[82%] rounded-2xl px-3.5 py-2.5 shadow-2xs ${
                      isMine
                        ? "bg-[#00236f] text-white"
                        : "border border-slate-200 bg-white text-slate-800"
                    }`}
                  >
                    <div className="mb-0.5 text-[10px] font-bold opacity-75">
                      {m.sender_name} ({m.sender_role})
                    </div>
                    <div className="whitespace-pre-line">{m.message}</div>
                    {m.proposed_refund_amount !== null && m.proposed_refund_amount !== undefined && (
                      <div className="mt-1 rounded bg-emerald-500/20 px-2 py-0.5 text-[11px] font-bold">
                        Đề xuất hoàn cọc: {formatVND(m.proposed_refund_amount)}
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}
          <div ref={endRef} />
        </div>

        {/* Khu vực Tài xế / Admin chốt thương lượng hủy */}
        {contract.status === "NEGOTIATING_CANCEL" && actorRole !== "CUSTOMER" && (
          <div className="border-t border-amber-200 bg-amber-50 p-3 text-xs">
            <div className="font-bold text-amber-900">Xử lý yêu cầu hủy cuốc của khách:</div>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <input
                type="number"
                min="0"
                max={contract.deposit_amount}
                step="50000"
                className="w-36 rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 text-xs font-semibold"
                value={refundInput}
                onChange={(e) => setRefundInput(e.target.value)}
              />
              <button
                type="button"
                disabled={loading}
                onClick={() => handleResolve(true)}
                className="flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-700"
              >
                <CheckCircle2 className="h-3.5 w-3.5" /> Đồng ý hủy & Hoàn
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => handleResolve(false)}
                className="flex items-center gap-1 rounded-lg bg-rose-600 px-3 py-1.5 font-semibold text-white hover:bg-rose-700"
              >
                <XCircle className="h-3.5 w-3.5" /> Từ chối
              </button>
            </div>
          </div>
        )}

        <form onSubmit={handleSend} className="flex gap-2 border-t bg-white p-3">
          <input
            placeholder="Nhập tin nhắn trao đổi..."
            className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs focus:border-[#00236f] focus:outline-none"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button
            type="submit"
            disabled={loading || !text.trim()}
            className="flex items-center gap-1 rounded-xl bg-[#00236f] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1e3a8a] disabled:opacity-40"
          >
            <Send className="h-3.5 w-3.5" /> Gửi
          </button>
        </form>
      </div>
    </div>
  );
}
