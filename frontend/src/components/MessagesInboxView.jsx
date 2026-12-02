import { useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, MessageSquare, Send, XCircle } from "lucide-react";
import { api } from "../api/client";
import { formatDate, formatVND } from "../utils/format";

export default function MessagesInboxView({
  contracts = [],
  messagesSummary = {},
  actorRole, // "CUSTOMER" | "DRIVER" | "ADMIN"
  actorName,
  onRefresh,
}) {
  const sortedContracts = useMemo(() => {
    return [...contracts].sort((a, b) => {
      const sa = messagesSummary[String(a.id)];
      const sb = messagesSummary[String(b.id)];
      const ta = sa?.last_at ? new Date(sa.last_at).getTime() : new Date(a.created_at).getTime();
      const tb = sb?.last_at ? new Date(sb.last_at).getTime() : new Date(b.created_at).getTime();
      return tb - ta;
    });
  }, [contracts, messagesSummary]);

  const [selectedId, setSelectedId] = useState(() => sortedContracts[0]?.id || null);
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [refundInput, setRefundInput] = useState(0);
  const [sending, setSending] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    if (!selectedId && sortedContracts.length > 0) {
      setSelectedId(sortedContracts[0].id);
    }
  }, [sortedContracts, selectedId]);

  const activeContract =
    sortedContracts.find((c) => c.id === selectedId) || sortedContracts[0] || null;

  useEffect(() => {
    if (activeContract) {
      setRefundInput(Math.round(activeContract.deposit_amount * 0.5));
    }
  }, [activeContract?.id]);

  const loadMessages = async (cid) => {
    if (!cid) return;
    try {
      const list = await api.getContractMessages(cid);
      setMessages(list);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (!activeContract) return;
    loadMessages(activeContract.id);
    const timer = setInterval(() => {
      loadMessages(activeContract.id);
    }, 3000);
    return () => clearInterval(timer);
  }, [activeContract?.id]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!activeContract || !text.trim() || sending) return;
    setSending(true);
    try {
      await api.sendContractMessage(activeContract.id, {
        sender_role: actorRole,
        sender_name: actorName,
        message: text.trim(),
      });
      setText("");
      await loadMessages(activeContract.id);
      onRefresh?.();
    } finally {
      setSending(false);
    }
  };

  const handleConfirmDeposit = async () => {
    if (!activeContract) return;
    await api.confirmDeposit(activeContract.id);
    onRefresh?.();
  };

  const handleResolveNegotiation = async (accept) => {
    if (!activeContract) return;
    setSending(true);
    try {
      await api.resolveNegotiation(activeContract.id, {
        accept,
        refund_amount: accept ? Number(refundInput) : 0,
        note: accept ? "Đã đồng ý hủy cuốc qua hộp thư tin nhắn." : "Từ chối hủy cuốc.",
        actor_name: actorName,
      });
      await loadMessages(activeContract.id);
      onRefresh?.();
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold text-[#131b2e]">Hộp thư Tin nhắn & Trao đổi trực tiếp</h2>
        <p className="text-xs text-slate-500">
          Nhắn tin trực tiếp giữa Khách thuê xe ↔ Chủ xe / Tài xế theo từng hợp đồng (tự động cập nhật thời gian thực).
        </p>
      </div>

      {sortedContracts.length === 0 ? (
        <div className="rounded-2xl border border-slate-200/80 bg-white p-8 text-center text-sm text-slate-500">
          Chưa có hợp đồng / cuộc trò chuyện nào. Khi có đơn đặt xe, hộp thư trao đổi sẽ xuất hiện tại đây.
        </div>
      ) : (
        <div className="grid h-[620px] grid-cols-1 overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm lg:grid-cols-12">
          {/* Cột trái: Danh sách hội thoại */}
          <div className="flex flex-col border-b border-slate-200 lg:col-span-4 lg:border-b-0 lg:border-r">
            <div className="border-b border-slate-100 bg-slate-50 px-4 py-3 text-xs font-bold uppercase tracking-wider text-slate-600">
              Danh sách cuộc trò chuyện ({sortedContracts.length})
            </div>
            <div className="flex-1 divide-y divide-slate-100 overflow-y-auto">
              {sortedContracts.map((c) => {
                const sum = messagesSummary[String(c.id)];
                const isSelected = activeContract?.id === c.id;
                const hasUnreadFromOther =
                  sum && sum.count > 0 && sum.last_sender_role !== actorRole;

                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => setSelectedId(c.id)}
                    className={`w-full px-4 py-3.5 text-left transition ${
                      isSelected ? "bg-[#eaedff]" : "hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] font-bold text-[#00236f]">
                        {c.contract_code}
                      </span>
                      {hasUnreadFromOther ? (
                        <span className="rounded-full bg-rose-600 px-2 py-0.5 text-[10px] font-bold text-white">
                          Tin mới ({sum.count})
                        </span>
                      ) : sum?.count ? (
                        <span className="rounded-full bg-slate-200 px-2 py-0.5 text-[10px] font-semibold text-slate-700">
                          {sum.count} tin
                        </span>
                      ) : null}
                    </div>

                    <div className="mt-1 text-xs font-bold text-slate-900">
                      {c.vehicle?.brand} {c.vehicle?.model} ({c.vehicle?.license_plate})
                    </div>

                    <div className="mt-0.5 text-[11px] text-slate-600">
                      {actorRole === "CUSTOMER"
                        ? `Chủ xe / TX: ${c.vehicle?.driver_name || c.vehicle?.owner_name || "Nhà xe"}`
                        : `Khách thuê: ${c.customer?.full_name || "Khách"} (${c.customer?.phone || ""})`}
                    </div>

                    <div className="mt-1.5 truncate text-[11px] text-slate-500">
                      {sum?.last_message ? (
                        <span>
                          <strong className="text-slate-700">{sum.last_sender_name}:</strong>{" "}
                          {sum.last_message}
                        </span>
                      ) : (
                        <span className="italic text-slate-400">Chưa có tin nhắn — bấm để nhắn ngay</span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Cột phải: Khung chat trực tiếp */}
          <div className="flex flex-col lg:col-span-8">
            {activeContract && (
              <>
                {/* Chat Header */}
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-5 py-3.5">
                  <div>
                    <div className="flex items-center gap-2">
                      <MessageSquare className="h-4 w-4 text-[#00236f]" />
                      <span className="text-sm font-extrabold text-[#131b2e]">
                        {activeContract.vehicle?.brand} {activeContract.vehicle?.model} —{" "}
                        {activeContract.vehicle?.license_plate}
                      </span>
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-700">
                        {activeContract.status}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Khách: <strong>{activeContract.customer?.full_name}</strong> ({activeContract.customer?.phone})
                      {" • "}Chủ xe/TX: <strong>{activeContract.vehicle?.driver_name || activeContract.vehicle?.owner_name || "Nhà xe"}</strong>
                      {" • "}Lịch: {formatDate(activeContract.start_date)} → {formatDate(activeContract.expected_end_date)}
                    </p>
                  </div>

                  {actorRole !== "CUSTOMER" && !activeContract.deposit_confirmed && activeContract.status !== "CANCELLED" && (
                    <button
                      type="button"
                      onClick={handleConfirmDeposit}
                      className="rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-700"
                    >
                      Xác nhận đã nhận cọc ({formatVND(activeContract.deposit_amount)})
                    </button>
                  )}
                </div>

                {/* Messages Stream */}
                <div className="flex-1 space-y-3 overflow-y-auto bg-[#faf8ff] p-4 text-xs">
                  {messages.length === 0 ? (
                    <div className="py-16 text-center text-slate-400">
                      Chưa có tin nhắn nào trong hợp đồng này. Hãy gửi tin nhắn đầu tiên bên dưới!
                    </div>
                  ) : (
                    messages.map((m) => {
                      const isMine = m.sender_role === actorRole;
                      return (
                        <div
                          key={m.id}
                          className={`flex ${isMine ? "justify-end" : "justify-start"}`}
                        >
                          <div
                            className={`max-w-[78%] rounded-2xl px-4 py-2.5 shadow-2xs ${
                              isMine
                                ? "bg-[#00236f] text-white"
                                : "border border-slate-200 bg-white text-slate-800"
                            }`}
                          >
                            <div className="mb-1 flex items-center gap-2 text-[10px] font-bold opacity-75">
                              <span>
                                {m.sender_name} ({m.sender_role === "CUSTOMER" ? "Khách thuê" : m.sender_role === "DRIVER" ? "Chủ xe / Tài xế" : "Admin"})
                              </span>
                              <span>• {new Date(m.created_at).toLocaleTimeString("vi-VN")}</span>
                            </div>
                            <div className="whitespace-pre-line leading-relaxed">{m.message}</div>
                            {m.proposed_refund_amount !== null && m.proposed_refund_amount !== undefined && (
                              <div className="mt-1.5 rounded bg-emerald-500/20 px-2 py-1 text-[11px] font-bold">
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

                {/* Bar xử lý thương lượng hủy cho Tài xế / Admin */}
                {activeContract.status === "NEGOTIATING_CANCEL" && actorRole !== "CUSTOMER" && (
                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-amber-200 bg-amber-50 px-4 py-2.5 text-xs">
                    <span className="font-bold text-amber-900">
                      Khách đang xin thương lượng hủy cuốc (Cọc: {formatVND(activeContract.deposit_amount)}):
                    </span>
                    <div className="flex items-center gap-2">
                      <input
                        type="number"
                        min="0"
                        max={activeContract.deposit_amount}
                        step="50000"
                        className="w-32 rounded-lg border border-amber-300 bg-white px-2.5 py-1 font-semibold"
                        value={refundInput}
                        onChange={(e) => setRefundInput(e.target.value)}
                      />
                      <button
                        type="button"
                        disabled={sending}
                        onClick={() => handleResolveNegotiation(true)}
                        className="flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 font-bold text-white hover:bg-emerald-700"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Đồng ý hủy & Hoàn
                      </button>
                      <button
                        type="button"
                        disabled={sending}
                        onClick={() => handleResolveNegotiation(false)}
                        className="flex items-center gap-1 rounded-lg bg-rose-600 px-3 py-1.5 font-bold text-white hover:bg-rose-700"
                      >
                        <XCircle className="h-3.5 w-3.5" /> Từ chối
                      </button>
                    </div>
                  </div>
                )}

                {/* Input gửi tin */}
                <form
                  onSubmit={handleSend}
                  className="flex items-center gap-2 border-t border-slate-200 bg-white p-3"
                >
                  <input
                    placeholder="Nhập tin nhắn gửi trực tiếp..."
                    className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs focus:border-[#00236f] focus:bg-white focus:outline-none"
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                  />
                  <button
                    type="submit"
                    disabled={sending || !text.trim()}
                    className="flex items-center gap-1.5 rounded-xl bg-[#00236f] px-5 py-2.5 text-xs font-bold text-white hover:bg-[#1e3a8a] disabled:opacity-40"
                  >
                    <Send className="h-3.5 w-3.5" /> Gửi tin nhắn
                  </button>
                </form>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
