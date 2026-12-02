import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, MessageSquare, Send, X, XCircle } from "lucide-react";
import { api } from "../api/client";
import { ROLE_LABEL_VI, formatMoneyInput, formatVND, parseMoneyInput } from "../utils/format";

export default function ContractChatModal({
  contract,
  actorRole,
  actorName,
  onClose,
  onUpdated,
}) {
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [refundInput, setRefundInput] = useState(Math.round((contract.deposit_amount || 0) * 0.5));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const boxRef = useRef(null);
  const lastCountRef = useRef(0);

  const loadMessages = useCallback(async (force = false) => {
    try {
      const list = await api.getContractMessages(contract.id);
      if (!Array.isArray(list)) return;
      setMessages((prev) => {
        if (
          !force &&
          prev.length === list.length &&
          prev[prev.length - 1]?.id === list[list.length - 1]?.id
        ) {
          return prev;
        }
        return list;
      });
    } catch {
      // Giữ nguyên tin nhắn đang hiển thị nếu mạng chập chờn
    }
  }, [contract.id]);

  useEffect(() => {
    lastCountRef.current = 0;
    loadMessages(true);
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") {
        loadMessages(false);
      }
    }, 5000);
    return () => clearInterval(timer);
  }, [loadMessages]);

  useEffect(() => {
    if (messages.length > lastCountRef.current && boxRef.current) {
      boxRef.current.scrollTop = boxRef.current.scrollHeight;
    }
    lastCountRef.current = messages.length;
  }, [messages]);

  const handleSend = async (e) => {
    e.preventDefault();
    const content = text.trim();
    if (!content || loading) return;
    setError("");

    const tempId = `temp-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      {
        id: tempId,
        contract_id: contract.id,
        sender_role: actorRole,
        sender_name: actorName || "Tôi",
        message: content,
        proposed_refund_amount: null,
        created_at: new Date().toISOString(),
      },
    ]);
    setText("");
    setLoading(true);
    try {
      const saved = await api.sendContractMessage(contract.id, {
        sender_role: actorRole,
        sender_name: actorName || "Thành viên",
        message: content,
      });
      setMessages((prev) => prev.map((m) => (m.id === tempId ? saved : m)));
      onUpdated?.();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== tempId));
      setText(content);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleResolve = async (accept) => {
    setLoading(true);
    setError("");
    try {
      await api.resolveNegotiation(contract.id, {
        accept,
        refund_amount: accept ? Number(refundInput) : 0,
        note: accept ? "Đã thống nhất hủy chuyến qua trao đổi." : "Không đồng ý hủy chuyến.",
        actor_name: actorName,
      });
      await loadMessages(true);
      onUpdated?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
      <div className="flex h-[560px] w-full max-w-lg flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <div className="flex shrink-0 items-center justify-between border-b bg-[#00236f] px-5 py-3.5 text-white">
          <div className="flex items-center gap-2">
            <MessageSquare className="h-5 w-5" />
            <div>
              <h3 className="text-sm font-bold">
                Trò chuyện trực tiếp — {contract.contract_code}
              </h3>
              <p className="text-[11px] text-[#dce1ff]">
                Tiền cọc: {formatVND(contract.deposit_amount)} &bull; Khách: {contract.customer?.full_name}
              </p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 hover:bg-white/10">
            <X className="h-5 w-5" />
          </button>
        </div>

        {error && (
          <div className="shrink-0 border-b border-red-200 bg-red-50 px-4 py-2 text-xs font-semibold text-red-700">
            {error}
          </div>
        )}

        <div ref={boxRef} className="min-h-0 flex-1 space-y-2.5 overflow-y-auto bg-[#faf8ff] p-4 text-xs">
          {messages.length === 0 ? (
            <p className="py-12 text-center text-slate-400">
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
                    <div className="mb-0.5 text-[10px] font-bold opacity-80">
                      {m.sender_name} ({ROLE_LABEL_VI[m.sender_role] || "Thành viên"})
                    </div>
                    <div className="whitespace-pre-line break-words leading-relaxed">{m.message}</div>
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
        </div>

        {contract.status === "NEGOTIATING_CANCEL" && actorRole !== "CUSTOMER" && (
          <div className="shrink-0 border-t border-amber-200 bg-amber-50 p-3 text-xs">
            <div className="font-bold text-amber-900">Xử lý đề nghị hủy chuyến của khách:</div>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <input
                type="text"
                inputMode="numeric"
                className="w-36 rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-[#00236f]"
                value={formatMoneyInput(refundInput)}
                onChange={(e) => setRefundInput(parseMoneyInput(e.target.value))}
              />
              <button
                type="button"
                disabled={loading}
                onClick={() => handleResolve(true)}
                className="flex items-center gap-1 whitespace-nowrap rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-700"
              >
                <CheckCircle2 className="h-3.5 w-3.5" /> Đồng ý & Hoàn cọc
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => handleResolve(false)}
                className="flex items-center gap-1 whitespace-nowrap rounded-lg bg-rose-600 px-3 py-1.5 font-semibold text-white hover:bg-rose-700"
              >
                <XCircle className="h-3.5 w-3.5" /> Từ chối
              </button>
            </div>
          </div>
        )}

        <form onSubmit={handleSend} className="flex shrink-0 gap-2 border-t bg-white p-3">
          <input
            placeholder="Nhập tin nhắn trao đổi..."
            className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs focus:border-[#00236f] focus:outline-none"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button
            type="submit"
            disabled={!text.trim()}
            className="flex items-center gap-1 whitespace-nowrap rounded-xl bg-[#00236f] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1e3a8a] disabled:opacity-40"
          >
            <Send className="h-3.5 w-3.5" /> Gửi
          </button>
        </form>
      </div>
    </div>
  );
}
