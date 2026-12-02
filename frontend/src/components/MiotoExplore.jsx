import { useMemo, useState } from "react";
import {
  Calendar,
  Lock,
  MapPin,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Star,
  Truck,
  Users,
  Zap,
} from "lucide-react";
import {
  RENTAL_TYPE_LABEL,
  STATUS_META,
  formatDate,
  formatVND,
  formatVehicleName,
} from "../utils/format";

const HOLDING_STATUSES = new Set([
  "AWAITING_DEPOSIT",
  "DEPOSIT_SUBMITTED",
  "CONFIRMED",
  "PENDING_HANDOVER",
  "NEGOTIATING_CANCEL",
  "ACTIVE",
]);

export default function MiotoExplore({
  vehicles,
  contracts = [],
  onViewDetail,
  onBook,
}) {
  const todayIso = new Date().toISOString().slice(0, 10);
  const [checkDate, setCheckDate] = useState(todayIso);
  const [onlyAvailableOnDate, setOnlyAvailableOnDate] = useState(false);
  const [filters, setFilters] = useState({
    rental_type: "",
    city: "",
    seats: "",
    transmission: "",
    fuel_type: "",
    no_collateral: false,
    delivery_available: false,
    instant_book: false,
    keyword: "",
    sort_by: "rating_desc",
  });

  // Kiểm tra xe có bị khóa lịch vào ngày đang chọn (checkDate) hay không
  const busyVehicleMap = useMemo(() => {
    const map = {};
    if (!checkDate) return map;
    for (const c of contracts) {
      if (
        HOLDING_STATUSES.has(c.status) &&
        c.start_date <= checkDate &&
        c.expected_end_date >= checkDate
      ) {
        map[c.vehicle_id] = c;
      }
    }
    return map;
  }, [contracts, checkDate]);

  const filtered = useMemo(() => {
    const list = vehicles.filter((v) => {
      if (v.listing_status && v.listing_status !== "APPROVED") return false;
      if (filters.rental_type && v.rental_type !== filters.rental_type) return false;
      if (filters.city && v.location_city !== filters.city) return false;
      if (filters.seats && v.seats !== Number(filters.seats)) return false;
      if (filters.transmission && v.transmission !== filters.transmission) return false;
      if (filters.fuel_type && v.fuel_type !== filters.fuel_type) return false;
      if (filters.no_collateral && !v.no_collateral && v.rental_type !== "WITH_DRIVER") return false;
      if (filters.delivery_available && !v.delivery_available) return false;
      if (filters.instant_book && v.instant_book === false) return false;
      if (onlyAvailableOnDate && (v.status !== "AVAILABLE" || busyVehicleMap[v.id])) return false;
      if (filters.keyword) {
        const kw = filters.keyword.toLowerCase();
        const hay = `${v.brand} ${v.model} ${v.license_plate} ${v.location_district}`.toLowerCase();
        if (!hay.includes(kw)) return false;
      }
      return true;
    });

    return [...list].sort((a, b) => {
      if (filters.sort_by === "price_asc") return a.daily_rate - b.daily_rate;
      if (filters.sort_by === "price_desc") return b.daily_rate - a.daily_rate;
      if (filters.sort_by === "trips_desc") return b.trips_count - a.trips_count;
      return b.rating - a.rating || b.trips_count - a.trips_count;
    });
  }, [vehicles, filters, onlyAvailableOnDate, busyVehicleMap]);

  return (
    <div className="space-y-5">
      {/* Thanh tìm kiếm chính của Bãi Xe Chí Tường */}
      <div className="rounded-3xl bg-gradient-to-r from-[#00236f] via-[#173785] to-teal-700 p-6 text-white shadow-md">
        <div className="max-w-2xl">
          <h2 className="text-2xl font-extrabold tracking-tight">
            Bãi Xe Chí Tường — Thuê Xe Tự Lái & Có Tài Xế Đưa Đón
          </h2>
          <p className="mt-1 text-sm text-blue-100">
            Chọn ngày nhận xe để kiểm tra lịch trống tức thì, giá minh bạch, hỗ trợ giao xe tận nơi và miễn thế chấp với xe có tài xế.
          </p>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-3 rounded-2xl bg-white p-3 text-slate-800 shadow-lg md:grid-cols-5">
          <div className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2">
            <MapPin className="h-4 w-4 shrink-0 text-[#00236f]" />
            <select
              className="w-full bg-transparent text-sm font-medium focus:outline-none"
              value={filters.city}
              onChange={(e) => setFilters({ ...filters, city: e.target.value })}
            >
              <option value="">Tất cả khu vực</option>
              <option value="TP.HCM">TP. Hồ Chí Minh</option>
              <option value="Hà Nội">Hà Nội</option>
              <option value="Đà Nẵng">Đà Nẵng</option>
            </select>
          </div>

          <div className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2">
            <Users className="h-4 w-4 shrink-0 text-[#00236f]" />
            <select
              className="w-full bg-transparent text-sm font-medium focus:outline-none"
              value={filters.rental_type}
              onChange={(e) => setFilters({ ...filters, rental_type: e.target.value })}
            >
              <option value="">Tự lái & Có tài xế</option>
              <option value="SELF_DRIVE">Xe tự lái</option>
              <option value="WITH_DRIVER">Xe có tài xế</option>
            </select>
          </div>

          <div className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2">
            <Calendar className="h-4 w-4 shrink-0 text-[#00236f]" />
            <input
              type="date"
              title="Chọn ngày muốn thuê để kiểm tra xe trống lịch"
              className="w-full bg-transparent text-sm font-medium focus:outline-none"
              value={checkDate}
              onChange={(e) => setCheckDate(e.target.value)}
            />
          </div>

          <div className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2">
            <Search className="h-4 w-4 shrink-0 text-slate-400" />
            <input
              placeholder="Tìm hãng, dòng xe, quận..."
              className="w-full text-sm focus:outline-none"
              value={filters.keyword}
              onChange={(e) => setFilters({ ...filters, keyword: e.target.value })}
            />
          </div>

          <div className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2">
            <SlidersHorizontal className="h-4 w-4 shrink-0 text-slate-500" />
            <select
              className="w-full bg-transparent text-sm font-medium focus:outline-none"
              value={filters.sort_by}
              onChange={(e) => setFilters({ ...filters, sort_by: e.target.value })}
            >
              <option value="rating_desc">Đánh giá cao nhất</option>
              <option value="trips_desc">Nhiều chuyến nhất</option>
              <option value="price_asc">Giá thấp → cao</option>
              <option value="price_desc">Giá cao → thấp</option>
            </select>
          </div>
        </div>
      </div>

      {/* Bộ lọc chi tiết */}
      <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-slate-200 bg-white p-3.5 shadow-sm">
        <button
          type="button"
          onClick={() => setOnlyAvailableOnDate(!onlyAvailableOnDate)}
          className={`flex items-center gap-1 whitespace-nowrap rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
            onlyAvailableOnDate
              ? "border-[#00236f] bg-[#f2f3ff] text-[#00236f]"
              : "border-slate-200 text-slate-600 hover:bg-slate-50"
          }`}
        >
          Chỉ hiện xe trống ngày {formatDate(checkDate)}
        </button>

        <select
          className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-medium"
          value={filters.seats}
          onChange={(e) => setFilters({ ...filters, seats: e.target.value })}
        >
          <option value="">Tất cả số chỗ</option>
          <option value="4">4 chỗ</option>
          <option value="5">5 chỗ</option>
          <option value="7">7 chỗ</option>
          <option value="16">16 chỗ</option>
        </select>

        <select
          className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-medium"
          value={filters.transmission}
          onChange={(e) => setFilters({ ...filters, transmission: e.target.value })}
        >
          <option value="">Hộp số</option>
          <option value="Số tự động">Số tự động</option>
          <option value="Số sàn">Số sàn</option>
        </select>

        <select
          className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-medium"
          value={filters.fuel_type}
          onChange={(e) => setFilters({ ...filters, fuel_type: e.target.value })}
        >
          <option value="">Nhiên liệu</option>
          <option value="Xăng">Xăng</option>
          <option value="Dầu">Dầu</option>
          <option value="Điện">Điện</option>
        </select>

        <button
          type="button"
          onClick={() => setFilters({ ...filters, no_collateral: !filters.no_collateral })}
          className={`flex items-center gap-1 whitespace-nowrap rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
            filters.no_collateral
              ? "border-emerald-500 bg-emerald-50 text-emerald-700"
              : "border-slate-200 text-slate-600 hover:bg-slate-50"
          }`}
        >
          <ShieldCheck className="h-3.5 w-3.5" /> Miễn thế chấp
        </button>

        <button
          type="button"
          onClick={() => setFilters({ ...filters, delivery_available: !filters.delivery_available })}
          className={`flex items-center gap-1 whitespace-nowrap rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
            filters.delivery_available
              ? "border-emerald-500 bg-emerald-50 text-emerald-700"
              : "border-slate-200 text-slate-600 hover:bg-slate-50"
          }`}
        >
          <Truck className="h-3.5 w-3.5" /> Giao xe tận nơi
        </button>

        <button
          type="button"
          onClick={() => setFilters({ ...filters, instant_book: !filters.instant_book })}
          className={`flex items-center gap-1 whitespace-nowrap rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
            filters.instant_book
              ? "border-emerald-500 bg-emerald-50 text-emerald-700"
              : "border-slate-200 text-slate-600 hover:bg-slate-50"
          }`}
        >
          <Zap className="h-3.5 w-3.5" /> Đặt xe nhanh
        </button>

        <span className="ml-auto whitespace-nowrap text-xs font-semibold text-slate-500">
          Hiển thị <strong>{filtered.length}</strong> xe
        </span>
      </div>

      {/* Lưới thẻ xe */}
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {filtered.map((v) => {
          const meta = STATUS_META[v.status] || STATUS_META.AVAILABLE;
          const busyOnCheckDate = busyVehicleMap[v.id];
          const isMaintenance = v.status === "MAINTENANCE";
          const isBusyTodayOrSelected = Boolean(busyOnCheckDate) || v.status === "RENTED";

          return (
            <div
              key={v.id}
              className="group flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm transition hover:-translate-y-0.5 hover:shadow-lg"
            >
              <div
                onClick={() => onViewDetail(v.id)}
                className="relative h-48 cursor-pointer overflow-hidden bg-slate-100"
              >
                <img
                  src={
                    v.image_url ||
                    "https://images.unsplash.com/photo-1549317661-bd32c8ce0db2?auto=format&fit=crop&w=900&q=80"
                  }
                  alt={formatVehicleName(v.brand, v.model)}
                  className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                />
                {busyOnCheckDate ? (
                  <span className="absolute right-3 top-3 inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-rose-200 bg-rose-600 px-2.5 py-0.5 text-[11px] font-bold text-white shadow-sm">
                    <Lock className="h-3 w-3" /> Kín lịch {formatDate(checkDate)}
                  </span>
                ) : (
                  <span
                    className={`absolute right-3 top-3 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-bold shadow-sm ${meta.badge}`}
                  >
                    {meta.label}
                  </span>
                )}
                <div className="absolute bottom-2.5 left-2.5 flex flex-wrap gap-1.5">
                  {(v.no_collateral || v.rental_type === "WITH_DRIVER") && (
                    <span className="whitespace-nowrap rounded-lg bg-emerald-600/90 px-2 py-0.5 text-[10px] font-semibold text-white">
                      Miễn thế chấp
                    </span>
                  )}
                  {v.delivery_available && (
                    <span className="whitespace-nowrap rounded-lg bg-slate-900/75 px-2 py-0.5 text-[10px] font-semibold text-white">
                      Giao tận nơi
                    </span>
                  )}
                </div>
              </div>

              <div className="flex flex-1 flex-col justify-between p-4">
                <div>
                  <div className="flex items-center gap-1.5 whitespace-nowrap text-[11px] font-semibold text-slate-600">
                    <span className="rounded-md bg-slate-100 px-2 py-0.5">{v.transmission}</span>
                    <span className="rounded-md bg-slate-100 px-2 py-0.5">{v.fuel_type}</span>
                    <span className="rounded-md bg-[#f2f3ff] px-2 py-0.5 text-[#00236f]">
                      {RENTAL_TYPE_LABEL[v.rental_type]}
                    </span>
                  </div>

                  <h3
                    onClick={() => onViewDetail(v.id)}
                    className="mt-2 truncate cursor-pointer text-base font-extrabold text-slate-900 hover:text-[#00236f]"
                  >
                    {formatVehicleName(v.brand, v.model, v.year)}
                  </h3>

                  <p className="mt-1 flex items-center gap-1 text-xs text-slate-500">
                    <MapPin className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                    <span className="truncate">
                      {v.location_district}, {v.location_city} • {v.license_plate}
                    </span>
                  </p>
                </div>

                <div className="mt-4 border-t border-slate-100 pt-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 whitespace-nowrap text-xs text-slate-600">
                      <span className="flex items-center gap-0.5 font-bold text-amber-500">
                        <Star className="h-3.5 w-3.5 fill-amber-400" /> {v.rating}
                      </span>
                      <span>• {v.trips_count} chuyến</span>
                    </div>
                    <div className="whitespace-nowrap text-right">
                      <span className="text-base font-extrabold text-emerald-600">
                        {formatVND(v.daily_rate)}
                      </span>
                      <span className="text-[11px] text-slate-500">/ngày</span>
                    </div>
                  </div>

                  <div className="mt-3 flex gap-2">
                    <button
                      type="button"
                      onClick={() => onViewDetail(v.id)}
                      className={`flex-1 whitespace-nowrap rounded-xl py-2 text-xs font-semibold ${
                        onBook
                          ? "border border-slate-200 text-slate-700 hover:bg-slate-50"
                          : "bg-[#00236f] text-white hover:bg-[#1e3a8a]"
                      }`}
                    >
                      Xem chi tiết
                    </button>
                    {onBook &&
                      (isMaintenance ? (
                        <button
                          type="button"
                          disabled
                          className="flex-1 whitespace-nowrap rounded-xl bg-slate-200 py-2 text-xs font-semibold text-slate-500"
                        >
                          Đang bảo dưỡng
                        </button>
                      ) : isBusyTodayOrSelected ? (
                        <button
                          type="button"
                          onClick={() => onViewDetail(v.id)}
                          className="flex-1 whitespace-nowrap rounded-xl border border-amber-300 bg-amber-50 py-2 text-xs font-bold text-amber-900 hover:bg-amber-100"
                        >
                          Kín lịch • Xem ngày trống
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => onBook(v, checkDate)}
                          className="flex-1 whitespace-nowrap rounded-xl bg-emerald-600 py-2 text-xs font-bold text-white hover:bg-emerald-700"
                        >
                          Đặt xe ngay
                        </button>
                      ))}
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
