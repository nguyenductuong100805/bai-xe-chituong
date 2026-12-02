import { useMemo, useState } from "react";
import { Calendar, ChevronLeft, ChevronRight, Filter, Lock, Plus, Search } from "lucide-react";
import {
  CONTRACT_STATUS_META,
  RENTAL_TYPE_LABEL,
  STATUS_META,
  formatDate,
  formatVND,
  formatVehicleName,
} from "../utils/format";
import { formatProvinceLabel, matchesProvince } from "../utils/provinces";
import ProvinceSelectOptions from "./ProvinceSelectOptions";

function toISODate(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

const BOOKING_CELL_STYLE = {
  AWAITING_DEPOSIT: {
    bar: "bg-amber-400 text-amber-950 hover:bg-amber-500",
    short: "Chờ cọc",
  },
  DEPOSIT_SUBMITTED: {
    bar: "bg-sky-500 text-white hover:bg-sky-600",
    short: "Đối soát",
  },
  CONFIRMED: {
    bar: "bg-blue-600 text-white hover:bg-blue-700",
    short: "Giữ lịch",
  },
  PENDING_HANDOVER: {
    bar: "bg-blue-600 text-white hover:bg-blue-700",
    short: "Giữ lịch",
  },
  NEGOTIATING_CANCEL: {
    bar: "bg-orange-500 text-white hover:bg-orange-600",
    short: "Thương lượng",
  },
  ACTIVE: {
    bar: "bg-[#00236f] text-white hover:bg-[#1e3a8a]",
    short: "Đang chạy",
  },
  COMPLETED: {
    bar: "bg-emerald-600 text-white hover:bg-emerald-700",
    short: "Hoàn thành",
  },
};

export default function CalendarBoard({
  vehicles,
  contracts,
  onQuickBook,
  onSelectContract,
}) {
  const todayIso = toISODate(new Date());
  const [viewMode, setViewMode] = useState("MONTH"); // MONTH | DAY
  const [currentMonth, setCurrentMonth] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });
  const [selectedDay, setSelectedDay] = useState(todayIso);

  // Bộ lọc tìm kiếm trực quan ngay trên bảng lịch
  const [keyword, setKeyword] = useState("");
  const [cityFilter, setCityFilter] = useState("");
  const [rentalTypeFilter, setRentalTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const daysInMonth = useMemo(() => {
    const year = currentMonth.getFullYear();
    const month = currentMonth.getMonth();
    const totalDays = new Date(year, month + 1, 0).getDate();
    const dowLabels = ["CN", "T2", "T3", "T4", "T5", "T6", "T7"];
    return Array.from({ length: totalDays }, (_, idx) => {
      const d = new Date(year, month, idx + 1);
      const dateStr = toISODate(d);
      return {
        dateStr,
        dayNum: idx + 1,
        dow: dowLabels[d.getDay()],
        isWeekend: d.getDay() === 0 || d.getDay() === 6,
        isToday: dateStr === todayIso,
      };
    });
  }, [currentMonth, todayIso]);

  const findContractForVehicleOnDate = (vehicleId, dateStr) => {
    const calendarStatuses = Object.keys(BOOKING_CELL_STYLE);
    return contracts.find(
      (c) =>
        c.vehicle_id === vehicleId &&
        calendarStatuses.includes(c.status) &&
        c.start_date <= dateStr &&
        c.expected_end_date >= dateStr
    );
  };

  const filteredVehicles = useMemo(() => {
    return vehicles.filter((v) => {
      if (cityFilter && !matchesProvince(v.location_city, cityFilter)) return false;
      if (rentalTypeFilter && v.rental_type !== rentalTypeFilter) return false;
      if (statusFilter === "AVAILABLE" && v.status !== "AVAILABLE") return false;
      if (statusFilter === "RENTED" && v.status !== "RENTED") return false;
      if (statusFilter === "MAINTENANCE" && v.status !== "MAINTENANCE") return false;
      if (keyword.trim()) {
        const kw = keyword.toLowerCase().trim();
        const hay = `${v.license_plate} ${v.brand} ${v.model} ${v.driver_name || ""} ${v.location_district || ""} ${v.location_city || ""} ${formatProvinceLabel(v.location_city)}`.toLowerCase();
        if (!hay.includes(kw)) return false;
      }
      return true;
    });
  }, [vehicles, cityFilter, rentalTypeFilter, statusFilter, keyword]);

  const shiftMonth = (delta) => {
    setCurrentMonth(
      (prev) => new Date(prev.getFullYear(), prev.getMonth() + delta, 1)
    );
  };

  const jumpToCurrentMonth = () => {
    const now = new Date();
    setCurrentMonth(new Date(now.getFullYear(), now.getMonth(), 1));
    setSelectedDay(todayIso);
  };

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      {/* Tiêu đề & Chuyển đổi Tháng / Ngày */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <div className="rounded-xl bg-[#f2f3ff] p-2 text-[#00236f]">
            <Calendar className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-extrabold text-[#131b2e]">
              Bảng Lịch Đặt Xe Trực Quan ({viewMode === "MONTH" ? "Theo Tháng" : "Theo Ngày"})
            </h2>
            <p className="text-xs text-slate-500">
              {onQuickBook
                ? "Ô có màu là ngày đã kín lịch (khóa đặt trùng); bấm vào ô trống để đặt xe."
                : "Ô có màu là ngày xe đã kín lịch; bấm vào ô đang có lịch để xem chi tiết đơn thuê."}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={jumpToCurrentMonth}
            className="whitespace-nowrap rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Hôm nay
          </button>

          <div className="inline-flex rounded-xl bg-slate-100 p-1 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setViewMode("MONTH")}
              className={`whitespace-nowrap rounded-lg px-3 py-1.5 transition ${
                viewMode === "MONTH" ? "bg-white text-[#00236f] shadow-xs" : "text-slate-600"
              }`}
            >
              Lịch Tháng
            </button>
            <button
              type="button"
              onClick={() => setViewMode("DAY")}
              className={`whitespace-nowrap rounded-lg px-3 py-1.5 transition ${
                viewMode === "DAY" ? "bg-white text-[#00236f] shadow-xs" : "text-slate-600"
              }`}
            >
              Lịch Ngày
            </button>
          </div>

          {viewMode === "MONTH" ? (
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => shiftMonth(-1)}
                className="rounded-lg border border-slate-200 p-1.5 hover:bg-slate-50"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <span className="min-w-[130px] whitespace-nowrap text-center text-sm font-bold text-[#131b2e]">
                Tháng {currentMonth.getMonth() + 1} / {currentMonth.getFullYear()}
              </span>
              <button
                type="button"
                onClick={() => shiftMonth(1)}
                className="rounded-lg border border-slate-200 p-1.5 hover:bg-slate-50"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <input
              type="date"
              className="rounded-xl border border-slate-200 px-3 py-1.5 text-sm font-semibold"
              value={selectedDay}
              onChange={(e) => setSelectedDay(e.target.value)}
            />
          )}
        </div>
      </div>

      {/* Thanh Bộ Lọc Tìm Xe Nhanh */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 bg-slate-50/70 px-5 py-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-1.5">
            <Search className="h-3.5 w-3.5 text-slate-400" />
            <input
              placeholder="Tìm biển số, tên xe, tài xế..."
              className="w-48 bg-transparent text-xs focus:outline-none"
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
            />
          </div>

          <select
            className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700"
            value={cityFilter}
            onChange={(e) => setCityFilter(e.target.value)}
          >
            <ProvinceSelectOptions
              includeAllOption
              allLabel="Tất cả khu vực"
              vehiclesForActiveGroup={vehicles}
            />
          </select>

          <div className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs">
            <Filter className="h-3.5 w-3.5 text-slate-400" />
            <select
              className="bg-transparent font-semibold text-slate-700 focus:outline-none"
              value={rentalTypeFilter}
              onChange={(e) => setRentalTypeFilter(e.target.value)}
            >
              <option value="">Tất cả hình thức</option>
              <option value="SELF_DRIVE">Xe tự lái</option>
              <option value="WITH_DRIVER">Xe có tài xế</option>
            </select>
          </div>

          <select
            className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">Tất cả tình trạng ({vehicles.length})</option>
            <option value="AVAILABLE">Đang sẵn sàng</option>
            <option value="RENTED">Đang cho thuê</option>
            <option value="MAINTENANCE">Đang bảo dưỡng</option>
          </select>
        </div>

        {/* Chú thích màu sắc rõ ràng trên 1 dòng */}
        <div className="flex flex-wrap items-center gap-3 text-[11px] font-semibold text-slate-600">
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="h-3 w-3 rounded border border-emerald-400 bg-emerald-50" />{" "}
            {onQuickBook ? "Trống lịch (Bấm đặt)" : "Trống lịch"}
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="h-3 w-3 rounded bg-amber-400" /> Chờ chuyển cọc
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="h-3 w-3 rounded bg-blue-600" /> Đã giữ lịch
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="h-3 w-3 rounded bg-[#00236f]" /> Đang trong chuyến
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="h-3 w-3 rounded bg-emerald-600" /> Đã hoàn thành
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="h-3 w-3 rounded bg-rose-400" /> Bảo dưỡng
          </span>
        </div>
      </div>

      {viewMode === "MONTH" ? (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50">
                <th className="sticky left-0 z-20 min-w-[290px] border-r border-slate-200 bg-slate-50 px-4 py-2.5 font-bold text-slate-700">
                  Phương tiện / Biển số / Trạng thái ({filteredVehicles.length})
                </th>
                {daysInMonth.map((d) => (
                  <th
                    key={d.dateStr}
                    className={`min-w-[38px] border-r border-slate-100 px-1 py-2 text-center ${
                      d.isToday
                        ? "bg-[#00236f] text-white"
                        : d.isWeekend
                        ? "bg-rose-50/70 text-rose-600"
                        : "text-slate-600"
                    }`}
                  >
                    <div className="text-[10px] font-medium opacity-80">{d.dow}</div>
                    <div className="font-extrabold">{d.dayNum}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredVehicles.length === 0 ? (
                <tr>
                  <td colSpan={daysInMonth.length + 1} className="px-6 py-10 text-center text-sm text-slate-400">
                    Không tìm thấy xe phù hợp với bộ lọc hiện tại.
                  </td>
                </tr>
              ) : (
                filteredVehicles.map((v) => {
                  const meta = STATUS_META[v.status] || STATUS_META.AVAILABLE;
                  return (
                    <tr key={v.id} className="hover:bg-slate-50/60">
                      {/* Cột cố định bên trái: căn thẳng hàng, tuyệt đối không xuống dòng vỡ badge */}
                      <td className="sticky left-0 z-10 min-w-[290px] border-r border-slate-200 bg-white px-4 py-3">
                        <div className="truncate text-sm font-bold text-slate-900">
                          {formatVehicleName(v.brand, v.model)}
                        </div>
                        <div className="mt-1.5 flex items-center gap-1.5 whitespace-nowrap">
                          <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-bold text-[#00236f]">
                            {v.license_plate}
                          </span>
                          <span className="rounded bg-[#f2f3ff] px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                            {RENTAL_TYPE_LABEL[v.rental_type]}
                          </span>
                          <span
                            className={`ml-auto inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${meta.badge}`}
                          >
                            <span className={`h-1.5 w-1.5 rounded-full ${meta.dot}`} />
                            {meta.label}
                          </span>
                        </div>
                      </td>

                      {daysInMonth.map((d) => {
                        const c = findContractForVehicleOnDate(v.id, d.dateStr);
                        if (c) {
                          const cellStyle =
                            BOOKING_CELL_STYLE[c.status] || BOOKING_CELL_STYLE.CONFIRMED;
                          const stLabel =
                            CONTRACT_STATUS_META[c.status]?.label || "Đã kín lịch";
                          return (
                            <td
                              key={d.dateStr}
                              onClick={() => onSelectContract?.(c)}
                              title={`KÍN LỊCH • ${c.contract_code}\nKhách: ${c.customer?.full_name || "Khách thuê"}\nTrạng thái: ${stLabel}`}
                              className="cursor-pointer border-r border-slate-100 p-0.5 text-center"
                            >
                              <div
                                className={`flex h-8 items-center justify-center rounded-md text-[9px] font-bold transition ${cellStyle.bar}`}
                              >
                                {d.dateStr === c.start_date ? "●" : ""}
                              </div>
                            </td>
                          );
                        }

                        if (v.status === "MAINTENANCE") {
                          return (
                            <td
                              key={d.dateStr}
                              title="Xe đang bảo dưỡng — tạm khóa đặt lịch"
                              className="border-r border-slate-100 bg-rose-50/60 p-0.5"
                            >
                              <div className="h-8 rounded-md bg-rose-300/70" />
                            </td>
                          );
                        }

                        if (!onQuickBook) {
                          return (
                            <td
                              key={d.dateStr}
                              title={`Xe trống lịch ngày ${formatDate(d.dateStr)}`}
                              className="border-r border-slate-100 p-0.5"
                            >
                              <div className="h-8 rounded-md" />
                            </td>
                          );
                        }

                        return (
                          <td
                            key={d.dateStr}
                            onClick={() => onQuickBook(v, d.dateStr)}
                            title={`Trống lịch ngày ${formatDate(d.dateStr)} — Bấm để đặt xe ${v.license_plate}`}
                            className="group cursor-pointer border-r border-slate-100 p-0.5 hover:bg-emerald-50"
                          >
                            <div className="flex h-8 items-center justify-center rounded-md border border-transparent text-[10px] font-bold text-emerald-700 opacity-0 transition group-hover:border-emerald-300 group-hover:opacity-100">
                              +
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 p-5 md:grid-cols-2 lg:grid-cols-3">
          {filteredVehicles.map((v) => {
            const c = findContractForVehicleOnDate(v.id, selectedDay);
            const meta = STATUS_META[v.status] || STATUS_META.AVAILABLE;
            const cMeta = c ? CONTRACT_STATUS_META[c.status] : null;
            return (
              <div
                key={v.id}
                className="flex flex-col justify-between rounded-2xl border border-slate-200 p-4 transition hover:shadow-md"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="truncate font-bold text-slate-900">
                        {formatVehicleName(v.brand, v.model)}
                      </h3>
                      <div className="mt-1 flex items-center gap-1.5 whitespace-nowrap text-xs text-slate-500">
                        <span className="font-mono font-bold text-[#00236f]">{v.license_plate}</span>
                        <span>•</span>
                        <span>{RENTAL_TYPE_LABEL[v.rental_type]}</span>
                      </div>
                    </div>
                    <span
                      className={`shrink-0 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${meta.badge}`}
                    >
                      {meta.label}
                    </span>
                  </div>

                  {c ? (
                    <div className="mt-3 rounded-xl border border-blue-200 bg-blue-50/70 p-3 text-xs text-slate-800">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-bold text-[#00236f]">{c.contract_code}</span>
                        <span className={`whitespace-nowrap rounded-full border px-2 py-0.5 text-[10px] font-bold ${cMeta?.cls || ""}`}>
                          {cMeta?.label || "Kín lịch"}
                        </span>
                      </div>
                      <div className="mt-1">
                        Khách thuê: <strong>{c.customer?.full_name}</strong>
                      </div>
                      <div className="text-[11px] text-slate-500">
                        {formatDate(c.start_date)} → {formatDate(c.expected_end_date)}
                      </div>
                    </div>
                  ) : (
                    <div className="mt-3 text-xs text-slate-600">
                      Giá ngày: <strong>{formatVND(v.daily_rate)}</strong> • Giá tháng:{" "}
                      <strong>{formatVND(v.monthly_rate)}</strong>
                    </div>
                  )}
                </div>

                <div className="mt-4">
                  {c ? (
                    c.status === "ACTIVE" ? (
                      <button
                        type="button"
                        onClick={() => onSelectContract?.(c)}
                        className="w-full rounded-xl bg-emerald-600 py-2 text-xs font-bold text-white hover:bg-emerald-700"
                      >
                        Nghiệm thu & Trả xe
                      </button>
                    ) : (
                      <div className="flex items-center justify-center gap-1.5 rounded-xl bg-amber-50 py-2 text-xs font-bold text-amber-900">
                        <Lock className="h-3.5 w-3.5" /> Đã kín lịch ngày {formatDate(selectedDay)}
                      </div>
                    )
                  ) : v.status === "MAINTENANCE" ? (
                    <div className="rounded-xl bg-rose-50 py-2 text-center text-xs font-semibold text-rose-700">
                      Đang bảo dưỡng
                    </div>
                  ) : onQuickBook ? (
                    <button
                      type="button"
                      onClick={() => onQuickBook(v, selectedDay)}
                      className="flex w-full items-center justify-center gap-1 rounded-xl bg-[#00236f] py-2 text-xs font-bold text-white hover:bg-[#1e3a8a]"
                    >
                      <Plus className="h-3.5 w-3.5" /> Đặt xe ngày {formatDate(selectedDay)}
                    </button>
                  ) : (
                    <div className="rounded-xl bg-emerald-50 py-2 text-center text-xs font-semibold text-emerald-700">
                      ✓ Đang trống lịch ngày {formatDate(selectedDay)}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
