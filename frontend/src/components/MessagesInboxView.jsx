import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, Eye, MessageSquare, Send, XCircle } from "lucide-react";
import { api } from "../api/client";
import {
  CONTRACT_STATUS_META,
  ROLE_LABEL_VI,
  formatDate,
  formatMoneyInput,
  formatPickupScheduleSummary,
  formatVND,
  formatVehicleName,
  parseMoneyInput,
} from "../utils/format";
import ContractDetailModal from "./ContractDetailModal";

export default function MessagesInboxView({
  contracts = [],
  messagesSummary = {},
  actorRole,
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
  const [sendError, setSendError] = useState("");
  const [detailModalOpen, setDetailModalOpen] = useState(false);
  const messagesBoxRef = useRef(null);
  const lastCountRef = useRef(0);

  useEffect(() => {
    if ((!selectedId || !sortedContracts.some((c) => c.id === selectedId)) && sortedContracts.length > 0) {
      setSelectedId(sortedContracts[0].id);
    }
  }, [sortedContracts, selectedId]);

  const activeContract =
    sortedContracts.find((c) => c.id === selectedId) || sortedContracts[0] || null;
  const activeContractId = activeContract?.id || null;

  useEffect(() => {
    if (activeContract) {
      setRefundInput(Math.round((activeContract.deposit_amount || 0) * 0.5));
      setSendError("");
    }
  }, [activeContractId, activeContract?.status]);

  const scrollToBottom = useCallback(() => {
    const el = messagesBoxRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, []);

  const loadMessages = useCallback(async (cid, force = false) => {
    if (!cid) return;
    try {
      const list = await api.getContractMessages(cid);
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
      // Giữ nguyên danh sách tin nhắn đang hiển thị nếu mạng chập chờn
    }
  }, []);

  useEffect(() => {
    if (!activeContractId) return;
    lastCountRef.current = 0;
    loadMessages(activeContractId, true);
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") {
        loadMessages(activeContractId, false);
      }
    }, 5000);
    return () => clearInterval(timer);
  }, [activeContractId, loadMessages]);

  useEffect(() => {
    if (messages.length > lastCountRef.current) {
      scrollToBottom();
    }
    lastCountRef.current = messages.length;
  }, [messages, scrollToBottom]);

  const handleSend = async (e) => {
    e.preventDefault();
    const content = text.trim();
    if (!activeContract || !content || sending) return;
    setSendError("");

    // Hiển thị tin nhắn tức thì (0ms) để người dùng không phải chờ mạng
    const tempId = `temp-${Date.now()}`;
    const optimisticMsg = {
      id: tempId,
      contract_id: activeContract.id,
      sender_role: actorRole,
      sender_name: actorName || "Tôi",
      message: content,
      proposed_refund_amount: null,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticMsg]);
    setText("");
    setSending(true);

    try {
      const saved = await api.sendContractMessage(activeContract.id, {
        sender_role: actorRole,
        sender_name: actorName || "Thành viên",
        message: content,
      });
      setMessages((prev) => prev.map((m) => (m.id === tempId ? saved : m)));
      onRefresh?.();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== tempId));
      setText(content);
      setSendError(err.message);
    } finally {
      setSending(false);
    }
  };

  const handleConfirmDeposit = async () => {
    if (!activeContract) return;
    try {
      await api.confirmDeposit(activeContract.id);
      onRefresh?.();
    } catch (err) {
      setSendError(err.message);
    }
  };

  const handleResolveNegotiation = async (accept) => {
    if (!activeContract) return;
    setSending(true);
    setSendError("");
    try {
      await api.resolveNegotiation(activeContract.id, {
        accept,
        refund_amount: accept ? Number(refundInput) : 0,
        note: accept ? "Đã đồng ý hủy chuyến qua hộp thư tin nhắn." : "Từ chối hủy chuyến.",
        actor_name: actorName,
      });
      await loadMessages(activeContract.id, true);
      onRefresh?.();
    } catch (err) {
      setSendError(err.message);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold text-[#131b2e]">Hộp thư Tin nhắn & Trao đổi trực tiếp</h2>
        <p className="text-xs text-slate-500">
          Trò chuyện nhanh giữa Khách thuê xe và Chủ xe / Tài xế theo từng hợp đồng.
        </p>
      </div>

      {sortedContracts.length === 0 ? (
        <div className="rounded-2xl border border-slate-200/80 bg-white p-8 text-center text-sm text-slate-500">
          Chưa có hợp đồng hoặc cuộc trò chuyện nào. Khi có đơn đặt xe, hộp thư sẽ hiển thị tại đây.
        </div>
      ) : (
        <div className="grid grid-cols-1 overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm lg:h-[640px] lg:grid-cols-12">
          {/* Cột trái: Danh sách hội thoại */}
          <div className="flex max-h-64 min-h-0 flex-col border-b border-slate-200 lg:col-span-4 lg:max-h-none lg:border-b-0 lg:border-r">
            <div className="shrink-0 border-b border-slate-100 bg-slate-50 px-4 py-3 text-xs font-bold uppercase tracking-wider text-slate-600">
              Danh sách cuộc trò chuyện ({sortedContracts.length})
            </div>
            <div className="min-h-0 flex-1 divide-y divide-slate-100 overflow-y-auto">
              {sortedContracts.map((c) => {
                const sum = messagesSummary[String(c.id)];
                const isSelected = activeContract?.id === c.id;
                const hasUnreadFromOther =
                  sum && sum.count > 0 && sum.last_sender_role !== actorRole;
                const stMeta = CONTRACT_STATUS_META[c.status] || {
                  label: "Đang xử lý",
                  cls: "bg-slate-100 text-slate-700 border-slate-200",
                };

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
                      <div className="flex items-center gap-1.5">
                        <span className={`whitespace-nowrap rounded-full border px-2 py-0.5 text-[10px] font-bold ${stMeta.cls}`}>
                          {stMeta.label}
                        </span>
                        {hasUnreadFromOther && (
                          <span className="whitespace-nowrap rounded-full bg-rose-600 px-2 py-0.5 text-[10px] font-bold text-white">
                            Mới
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="mt-1 truncate text-xs font-bold text-slate-900">
                      {formatVehicleName(c.vehicle?.brand, c.vehicle?.model)} ({c.vehicle?.license_plate})
                    </div>

                    <div className="mt-0.5 truncate text-[11px] text-slate-600">
                      {actorRole === "CUSTOMER"
                        ? `Chủ xe / Tài xế: ${c.vehicle?.driver_name || c.vehicle?.owner_name || "Bãi Xe Chí Tường"}`
                        : `Khách thuê: ${c.customer?.full_name || "Khách"} (${c.customer?.phone || ""})`}
                    </div>

                    <div className="mt-1.5 truncate text-[11px] text-slate-500">
                      {sum?.last_message ? (
                        <span>
                          <strong className="text-slate-700">{sum.last_sender_name}:</strong>{" "}
                          {sum.last_message}
                        </span>
                      ) : (
                        <span className="italic text-slate-400">Bấm để gửi tin nhắn trao đổi</span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Cột phải: Khung trò chuyện trực tiếp (luôn cố định chiều cao, không bị cắt mất tin nhắn) */}
          <div className="flex h-[520px] min-h-0 flex-col lg:col-span-8 lg:h-full">
            {activeContract && (
              <>
                <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-5 py-3.5">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <MessageSquare className="h-4 w-4 shrink-0 text-[#00236f]" />
                      <span className="text-sm font-extrabold text-[#131b2e]">
                        {formatVehicleName(activeContract.vehicle?.brand, activeContract.vehicle?.model)} —{" "}
                        {activeContract.vehicle?.license_plate}
                      </span>
                      <span
                        className={`whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${
                          CONTRACT_STATUS_META[activeContract.status]?.cls || "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {CONTRACT_STATUS_META[activeContract.status]?.label || "Đang xử lý"}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Khách: <strong>{activeContract.customer?.full_name}</strong> ({activeContract.customer?.phone})
                      {" • "}<span className="font-semibold text-[#004e5c]">{formatPickupScheduleSummary(activeContract)}</span>
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setDetailModalOpen(true)}
                      className="inline-flex items-center gap-1 whitespace-nowrap rounded-xl border border-[#00236f] bg-[#f2f3ff] px-3 py-1.5 text-xs font-bold text-[#00236f] hover:bg-[#e2e7ff]"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      {actorRole !== "CUSTOMER" &&
                      ["REQUESTED", "AWAITING_DEPOSIT", "DEPOSIT_SUBMITTED"].includes(
                        activeContract.status
                      )
                        ? "Xem chi tiết đơn & Duyệt"
                        : "Xem chi tiết đơn"}
                    </button>

                    {actorRole !== "CUSTOMER" &&
                      !activeContract.deposit_confirmed &&
                      activeContract.status === "DEPOSIT_SUBMITTED" && (
                        <button
                          type="button"
                          onClick={handleConfirmDeposit}
                          className="whitespace-nowrap rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-700"
                        >
                          Duyệt nhận cọc ({formatVND(activeContract.deposit_amount)})
                        </button>
                      )}
                  </div>
                </div>

                {sendError && (
                  <div className="shrink-0 border-b border-red-200 bg-red-50 px-4 py-2 text-xs font-semibold text-red-700">
                    {sendError}
                  </div>
                )}

                {/* Luồng tin nhắn cuộn độc lập */}
                <div
                  ref={messagesBoxRef}
                  className="min-h-0 flex-1 space-y-3 overflow-y-auto bg-[#faf8ff] p-4 text-xs"
                >
                  {messages.length === 0 ? (
                    <div className="py-16 text-center text-slate-400">
                      Chưa có tin nhắn nào trong đơn này. Hãy nhập nội dung bên dưới để bắt đầu trò chuyện!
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
                            className={`max-w-[80%] rounded-2xl px-4 py-2.5 shadow-2xs ${
                              isMine
                                ? "bg-[#00236f] text-white"
                                : "border border-slate-200 bg-white text-slate-800"
                            }`}
                          >
                            <div className="mb-1 flex items-center gap-2 text-[10px] font-bold opacity-80">
                              <span>
                                {m.sender_name} ({ROLE_LABEL_VI[m.sender_role] || "Thành viên"})
                              </span>
                              <span>• {new Date(m.created_at).toLocaleTimeString("vi-VN")}</span>
                            </div>
                            <div className="whitespace-pre-line break-words leading-relaxed">
                              {m.message}
                            </div>
                            {m.proposed_refund_amount !== null &&
                              m.proposed_refund_amount !== undefined && (
                                <div className="mt-1.5 rounded bg-emerald-500/20 px-2 py-1 text-[11px] font-bold">
                                  Đề xuất hoàn cọc: {formatVND(m.proposed_refund_amount)}
                                </div>
                              )}
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>

                {activeContract.status === "NEGOTIATING_CANCEL" && actorRole !== "CUSTOMER" && (
                  <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-t border-amber-200 bg-amber-50 px-4 py-2.5 text-xs">
                    <span className="font-bold text-amber-900">
                      Khách đề nghị thương lượng hủy chuyến (Cọc đã nộp: {formatVND(activeContract.deposit_amount)}):
                    </span>
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        inputMode="numeric"
                        className="w-36 rounded-lg border border-amber-300 bg-white px-2.5 py-1 font-semibold text-[#00236f]"
                        value={formatMoneyInput(refundInput)}
                        onChange={(e) => setRefundInput(parseMoneyInput(e.target.value))}
                      />
                      <button
                        type="button"
                        disabled={sending}
                        onClick={() => handleResolveNegotiation(true)}
                        className="flex items-center gap-1 whitespace-nowrap rounded-lg bg-emerald-600 px-3 py-1.5 font-bold text-white hover:bg-emerald-700"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Đồng ý & Hoàn cọc
                      </button>
                      <button
                        type="button"
                        disabled={sending}
                        onClick={() => handleResolveNegotiation(false)}
                        className="flex items-center gap-1 whitespace-nowrap rounded-lg bg-rose-600 px-3 py-1.5 font-bold text-white hover:bg-rose-700"
                      >
                        <XCircle className="h-3.5 w-3.5" /> Từ chối
                      </button>
                    </div>
                  </div>
                )}

                <form
                  onSubmit={handleSend}
                  className="flex shrink-0 items-center gap-2 border-t border-slate-200 bg-white p-3"
                >
                  <input
                    placeholder="Nhập tin nhắn gửi trực tiếp..."
                    className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs focus:border-[#00236f] focus:bg-white focus:outline-none"
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                  />
                  <button
                    type="submit"
                    disabled={!text.trim()}
                    className="flex items-center gap-1.5 whitespace-nowrap rounded-xl bg-[#00236f] px-5 py-2.5 text-xs font-bold text-white hover:bg-[#1e3a8a] disabled:opacity-40"
                  >
                    <Send className="h-3.5 w-3.5" /> Gửi ngay
                  </button>
                </form>
              </>
            )}
          </div>
        </div>
      )}

      {detailModalOpen && activeContract && (
        <ContractDetailModal
          contract={activeContract}
          viewerRole={actorRole}
          actorName={actorName}
          onClose={() => setDetailModalOpen(false)}
          onUpdated={onRefresh}
        />
      )}
    </div>
  );
}
