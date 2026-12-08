import { useEffect, useState } from "react";
import { CalendarPlus, X } from "lucide-react";
import { api } from "../api/client";
import { formatDate, formatVND } from "../utils/format";

export default function TripExtensionModal({ contract, onClose, onSuccess }) {
  const nextDayStr = (() => {
    const base = new Date(contract.expected_end_date);
    base.setDate(base.getDate() + 1);
    return base.toISOString().slice(0, 10);
  })();

  const [requestedEndDate, setRequestedEndDate] = useState(nextDayStr);
  const [requestedEndTime, setRequestedEndTime] = useState("20:00");
  const [note, setNote] = useState("Xin phép gia hạn thêm lịch trình chuyến đi");
  const [quote, setQuote] = useState(null);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const q = await api.previewExtension(contract.id, {
          requested_end_date: requestedEndDate,
          requested_end_time: requestedEndTime,
        });
        if (active) {
          setQuote(q);
          setError("");
        }
      } catch (err) {
        if (active) {
          setQuote(null);
          setError(err.message);
        }
      }
    }, 200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [contract.id, requestedEndDate, requestedEndTime]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api.requestExtension(contract.id, {
        requested_end_date: requestedEndDate,
        requested_end_time: requestedEndTime,
        note,
      });
      onSuccess();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="max-h-[92vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl bg-indigo-50 p-2 text-[#00236f]">
              <CalendarPlus className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">Yêu Cầu Gia Hạn Chuyến Đi</h3>
              <p className="text-xs text-slate-500">
                {contract.contract_code} • Hạn trả hiện tại: {formatDate(contract.expected_end_date)}
              </p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-6">
          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-700">
              {error}
            </div>
          )}

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Ngày trả mới *</label>
              <input
                type="date"
                required
                min={contract.expected_end_date}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                value={requestedEndDate}
                onChange={(e) => setRequestedEndDate(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Giờ trả mới *</label>
              <input
                type="time"
                required
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                value={requestedEndTime}
                onChange={(e) => setRequestedEndTime(e.target.value)}
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Lời nhắn gửi Chủ xe</label>
            <input
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </div>

          {quote && (
            <div className="space-y-1.5 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs">
              <div className="font-bold text-slate-700">
                Chi phí gia hạn tự động (+{quote.billable_days} ngày):
              </div>
              {quote.breakdown_lines
                .filter((b) => b.code !== "DEPOSIT_AMOUNT" && b.code !== "REMAINING_ON_PICKUP")
                .map((b) => (
                  <div
                    key={b.code}
                    className={`flex items-start justify-between gap-3 ${
                      b.code === "TOTAL_AMOUNT"
                        ? "border-t border-slate-200 pt-2 text-sm font-extrabold text-[#00236f]"
                        : "text-slate-600"
                    }`}
                  >
                    <span className="min-w-0 break-words">{b.label}:</span>
                    <span className="shrink-0 whitespace-nowrap tabular-nums">
                      {b.kind === "DISCOUNT" ? `- ${formatVND(b.amount)}` : formatVND(b.amount)}
                    </span>
                  </div>
                ))}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600"
            >
              Đóng
            </button>
            <button
              type="submit"
              disabled={submitting || !!error || !quote}
              className="rounded-xl bg-[#00236f] px-5 py-2 text-xs font-bold text-white hover:bg-[#1e3a8a] disabled:opacity-50"
            >
              {submitting ? "Đang gửi..." : "Gửi yêu cầu gia hạn"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
