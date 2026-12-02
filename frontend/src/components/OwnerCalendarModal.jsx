import { useEffect, useMemo, useState } from "react";
import { Calendar, ChevronLeft, ChevronRight, Lock, Unlock, X } from "lucide-react";
import { api } from "../api/client";
import { formatMoneyInput, formatVND, parseMoneyInput } from "../utils/format";

function toISODate(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export default function OwnerCalendarModal({ vehicle, onClose, onUpdated }) {
  const [currentMonth, setCurrentMonth] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });
  const [entriesMap, setEntriesMap] = useState({});
  const [bookedSlots, setBookedSlots] = useState([]);
  const [rangeForm, setRangeForm] = useState(() => {
    const today = toISODate(new Date());
    return {
      start_date: today,
      end_date: today,
      is_blocked: false,
      custom_daily_rate: "",
      note: "",
    };
  });
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const monthBounds = useMemo(() => {
    const y = currentMonth.getFullYear();
    const m = currentMonth.getMonth();
    const first = new Date(y, m, 1);
    const last = new Date(y, m + 1, 0);
    return { firstStr: toISODate(first), lastStr: toISODate(last), totalDays: last.getDate() };
  }, [currentMonth]);

  const loadCalendar = async () => {
    try {
      const [calList, sched] = await Promise.all([
        api.getVehicleCalendar(vehicle.id, monthBounds.firstStr, monthBounds.lastStr),
        api.getVehicleSchedule(vehicle.id).catch(() => []),
      ]);
      const map = {};
      calList.forEach((item) => {
        map[item.calendar_date] = item;
      });
      setEntriesMap(map);
      setBookedSlots(sched || []);
    } catch (e) {
      setErr(e.message);
    }
  };

  useEffect(() => {
    loadCalendar();
  }, [vehicle.id, monthBounds.firstStr, monthBounds.lastStr]);

  const days = useMemo(() => {
    const y = currentMonth.getFullYear();
    const m = currentMonth.getMonth();
    return Array.from({ length: monthBounds.totalDays }, (_, i) => {
      const d = new Date(y, m, i + 1);
      const dateStr = toISODate(d);
      const isBooked = bookedSlots.some((s) => {
        const st = String(s.start_datetime).slice(0, 10);
        const en = String(s.expected_end_datetime).slice(0, 10);
        return st <= dateStr && en >= dateStr;
      });
      return {
        dateStr,
        dayNum: i + 1,
        weekday: d.toLocaleDateString("vi-VN", { weekday: "short" }),
        isWeekend: d.getDay() === 0 || d.getDay() === 6,
        entry: entriesMap[dateStr] || null,
        isBooked,
      };
    });
  }, [currentMonth, monthBounds.totalDays, entriesMap, bookedSlots]);

  const handleSelectDay = (d) => {
    setRangeForm((prev) => ({
      ...prev,
      start_date: d.dateStr,
      end_date: d.dateStr,
      is_blocked: Boolean(d.entry?.is_blocked),
      custom_daily_rate: d.entry?.custom_daily_rate || "",
      note: d.entry?.note || "",
    }));
  };

  const handleSaveRange = async (e) => {
    e.preventDefault();
    setSaving(true);
    setErr("");
    setMsg("");
    try {
      await api.upsertVehicleCalendarBulk(vehicle.id, {
        start_date: rangeForm.start_date,
        end_date: rangeForm.end_date,
        is_blocked: rangeForm.is_blocked,
        custom_daily_rate: rangeForm.custom_daily_rate ? Number(rangeForm.custom_daily_rate) : null,
        note: rangeForm.note || null,
      });
      setMsg("Đã lưu thiết lập lịch xe thành công!");
      await loadCalendar();
      onUpdated?.();
    } catch (error) {
      setErr(error.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl bg-[#f2f3ff] p-2 text-[#00236f]">
              <Calendar className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Quản Lý Lịch Bận & Giá Riêng Theo Ngày
              </h3>
              <p className="text-xs text-slate-500">
                {vehicle.brand} {vehicle.model} ({vehicle.license_plate}) — Giá gốc:{" "}
                <strong>{formatVND(vehicle.daily_rate)}/ngày</strong>
              </p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-5 p-6">
          {/* Thanh chuyển tháng */}
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3 text-xs text-slate-600">
              <span className="inline-flex items-center gap-1">
                <span className="h-3 w-3 rounded bg-rose-200" /> Đã chặn bận
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-3 w-3 rounded bg-indigo-200" /> Có giá riêng
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-3 w-3 rounded bg-blue-500" /> Khách đã đặt
              </span>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  setCurrentMonth((p) => new Date(p.getFullYear(), p.getMonth() - 1, 1))
                }
                className="rounded-lg border border-slate-200 p-1.5 hover:bg-slate-50"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <span className="min-w-[120px] text-center text-sm font-bold text-[#00236f]">
                Tháng {currentMonth.getMonth() + 1}/{currentMonth.getFullYear()}
              </span>
              <button
                type="button"
                onClick={() =>
                  setCurrentMonth((p) => new Date(p.getFullYear(), p.getMonth() + 1, 1))
                }
                className="rounded-lg border border-slate-200 p-1.5 hover:bg-slate-50"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Lưới ngày trong tháng */}
          <div className="grid grid-cols-4 gap-2 sm:grid-cols-7">
            {days.map((d) => {
              const isSelected =
                d.dateStr >= rangeForm.start_date && d.dateStr <= rangeForm.end_date;
              let cardCls = "border-slate-200 bg-white hover:border-[#00236f]";
              if (d.isBooked) {
                cardCls = "border-blue-400 bg-blue-50 text-blue-900";
              } else if (d.entry?.is_blocked) {
                cardCls = "border-rose-300 bg-rose-50 text-rose-800";
              } else if (d.entry?.custom_daily_rate) {
                cardCls = "border-indigo-300 bg-indigo-50 text-indigo-900";
              }
              if (isSelected) {
                cardCls += " ring-2 ring-[#00236f]";
              }

              return (
                <button
                  key={d.dateStr}
                  type="button"
                  onClick={() => handleSelectDay(d)}
                  className={`flex flex-col items-start justify-between rounded-xl border p-2 text-left text-xs transition ${cardCls}`}
                >
                  <div className="flex w-full items-center justify-between">
                    <span className="font-bold">{d.dayNum}</span>
                    <span className="text-[10px] opacity-70">{d.weekday}</span>
                  </div>
                  <div className="mt-2 text-[10px] font-semibold">
                    {d.isBooked
                      ? "Đã có khách"
                      : d.entry?.is_blocked
                      ? "Chặn bận"
                      : d.entry?.custom_daily_rate
                      ? formatVND(d.entry.custom_daily_rate)
                      : formatVND(vehicle.daily_rate)}
                  </div>
                </button>
              );
            })}
          </div>

          {/* Form cập nhật khoảng ngày */}
          <form onSubmit={handleSaveRange} className="space-y-3 rounded-2xl border border-slate-200 bg-slate-50 p-4">
            <div className="text-xs font-bold text-[#131b2e]">
              Thiết lập cho ngày / khoảng ngày đã chọn:
            </div>
            {err && (
              <div className="rounded-xl bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
                {err}
              </div>
            )}
            {msg && (
              <div className="rounded-xl bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800">
                {msg}
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">Từ ngày</label>
                <input
                  type="date"
                  required
                  className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs"
                  value={rangeForm.start_date}
                  onChange={(e) => setRangeForm({ ...rangeForm, start_date: e.target.value })}
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">Đến ngày</label>
                <input
                  type="date"
                  required
                  className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs"
                  value={rangeForm.end_date}
                  onChange={(e) => setRangeForm({ ...rangeForm, end_date: e.target.value })}
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                  Giá riêng / ngày (VNĐ, để trống = giá mặc định)
                </label>
                <input
                  type="text"
                  inputMode="numeric"
                  placeholder={formatMoneyInput(vehicle.daily_rate)}
                  className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-[#00236f]"
                  value={formatMoneyInput(rangeForm.custom_daily_rate)}
                  onChange={(e) =>
                    setRangeForm({
                      ...rangeForm,
                      custom_daily_rate: parseMoneyInput(e.target.value, { allowEmpty: true }),
                    })
                  }
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="flex cursor-pointer items-center gap-2 text-xs font-bold text-rose-700">
                <input
                  type="checkbox"
                  className="h-4 w-4 accent-rose-600"
                  checked={rangeForm.is_blocked}
                  onChange={(e) => setRangeForm({ ...rangeForm, is_blocked: e.target.checked })}
                />
                {rangeForm.is_blocked ? (
                  <span className="flex items-center gap-1">
                    <Lock className="h-3.5 w-3.5" /> Đang chặn lịch bận (Khách không thể đặt)
                  </span>
                ) : (
                  <span className="flex items-center gap-1 text-slate-700">
                    <Unlock className="h-3.5 w-3.5" /> Mở cho khách đặt bình thường
                  </span>
                )}
              </label>

              <input
                placeholder="Ghi chú (VD: Lễ Tết, đi bảo dưỡng...)"
                className="flex-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs"
                value={rangeForm.note}
                onChange={(e) => setRangeForm({ ...rangeForm, note: e.target.value })}
              />

              <button
                type="submit"
                disabled={saving}
                className="rounded-xl bg-[#00236f] px-4 py-2 text-xs font-bold text-white hover:bg-[#1e3a8a] disabled:opacity-50"
              >
                {saving ? "Đang lưu..." : "Áp dụng lên lịch"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
