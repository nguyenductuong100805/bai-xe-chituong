import {
  AlertTriangle,
  Car,
  CheckCircle2,
  ClipboardCheck,
  Download,
  Gavel,
  Navigation,
  RefreshCw,
  ShieldCheck,
  Wallet,
  Zap,
} from "lucide-react";
import {
  CONTRACT_STATUS_META,
  RENTAL_TYPE_LABEL,
  formatDate,
  formatVND,
  formatVehicleName,
} from "../utils/format";
import { summarizeVehicleProvinces } from "../utils/provinces";

export default function DashboardView({
  dashboard,
  vehicles,
  contracts,
  onRefresh,
  onOpenNewBooking,
  onCheckoutContract,
  onNavigate,
}) {
  const totalVehicles = dashboard?.total_vehicles || vehicles.length || 0;
  const availableCount = dashboard?.vehicle_status_counts?.AVAILABLE || 0;
  const rentedCount = dashboard?.vehicle_status_counts?.RENTED || 0;
  const maintCount = dashboard?.vehicle_status_counts?.MAINTENANCE || 0;
  const utilizationPct = totalVehicles > 0 ? Math.round((rentedCount / totalVehicles) * 100) : 0;

  const selfDriveCount = vehicles.filter((v) => v.rental_type === "SELF_DRIVE").length;
  const withDriverCount = vehicles.filter((v) => v.rental_type === "WITH_DRIVER").length;

  const statusCounts = dashboard?.contract_status_counts || {};
  const waitingApprovalOrDeposit =
    (statusCounts.REQUESTED || 0) +
    (statusCounts.AWAITING_DEPOSIT || 0) +
    (statusCounts.DEPOSIT_SUBMITTED || 0);
  const confirmedWaitingHandover = statusCounts.CONFIRMED || 0;
  const negotiatingCancel = statusCounts.NEGOTIATING_CANCEL || 0;
  const cancelledOrExpired =
    (statusCounts.CANCELLED || 0) +
    (statusCounts.EXPIRED || 0) +
    (statusCounts.REJECTED || 0);

  const segmentStats = [
    {
      label: "Xe 4–5 chỗ đô thị & gia đình nhỏ",
      items: vehicles.filter((v) => v.seats <= 5),
    },
    {
      label: "Xe 7 chỗ đa dụng gia đình",
      items: vehicles.filter((v) => v.seats === 7),
    },
    {
      label: "Xe du lịch 9–16 chỗ trở lên",
      items: vehicles.filter((v) => v.seats > 7),
    },
  ];

  const activeCityStats = summarizeVehicleProvinces(vehicles);
  const cityGroups =
    activeCityStats.length > 0
      ? activeCityStats
      : [
          { value: "TP.HCM", label: "TP. Hồ Chí Minh", total: 0, avail: 0 },
          { value: "Hà Nội", label: "TP. Hà Nội", total: 0, avail: 0 },
          { value: "Đà Nẵng", label: "TP. Đà Nẵng", total: 0, avail: 0 },
        ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-emerald-600">
            <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
            Cập nhật trực tiếp theo thời gian thực
          </div>
          <h2 className="mt-1 text-2xl font-bold tracking-tight text-[#131b2e]">
            Tổng quan Vận hành Đội xe & Doanh thu
          </h2>
          <p className="text-sm text-[#444651]">
            Theo dõi tình trạng {totalVehicles} đầu xe, hồ sơ chờ duyệt, sự cố phát sinh và doanh thu toàn hệ thống.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={onRefresh}
            className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Làm mới dữ liệu
          </button>
          <button
            onClick={() => onNavigate("CONTRACTS")}
            className="flex items-center gap-1.5 rounded-xl bg-[#00236f] px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-[#1e3a8a]"
          >
            <Download className="h-3.5 w-3.5" /> Quản lý đơn đặt xe
          </button>
        </div>
      </div>

      {/* 5 Thẻ chỉ số chính */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
              Tổng số phương tiện
            </span>
            <span className="rounded-lg bg-slate-100 p-2 text-slate-600">
              <Car className="h-4 w-4" />
            </span>
          </div>
          <div className="mt-2 flex items-baseline gap-1.5">
            <span className="text-3xl font-extrabold text-[#131b2e]">{totalVehicles}</span>
            <span className="text-xs font-medium text-slate-500">xe</span>
          </div>
          <p className="mt-3 text-xs text-slate-500">
            {selfDriveCount} Tự lái | {withDriverCount} Có tài xế
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
              Xe đang phục vụ khách
            </span>
            <span className="rounded-lg bg-cyan-50 p-2 text-[#00687a]">
              <Navigation className="h-4 w-4" />
            </span>
          </div>
          <div className="mt-2 flex items-baseline gap-1.5">
            <span className="text-3xl font-extrabold text-[#131b2e]">{rentedCount}</span>
            <span className="text-xs font-medium text-slate-500">/ {totalVehicles}</span>
          </div>
          <div className="mt-3 flex items-center justify-between text-xs">
            <span className="text-slate-500">Tỷ lệ khai thác</span>
            <span className="rounded-full bg-[#acedff] px-2 py-0.5 text-[11px] font-bold text-[#004e5c]">
              {utilizationPct}% công suất
            </span>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
              Xe sẵn sàng đón khách
            </span>
            <span className="rounded-lg bg-emerald-50 p-2 text-emerald-600">
              <CheckCircle2 className="h-4 w-4" />
            </span>
          </div>
          <div className="mt-2 flex items-baseline gap-1.5">
            <span className="text-3xl font-extrabold text-emerald-700">{availableCount}</span>
            <span className="text-xs font-medium text-slate-500">xe trống</span>
          </div>
          <p className="mt-3 text-xs text-slate-500">Sẵn sàng nhận lịch đặt mới</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
              Xe đang bảo dưỡng
            </span>
            <span className="rounded-lg bg-rose-50 p-2 text-rose-600">
              <AlertTriangle className="h-4 w-4" />
            </span>
          </div>
          <div className="mt-2 flex items-baseline gap-1.5">
            <span className="text-3xl font-extrabold text-rose-600">
              {String(maintCount).padStart(2, "0")}
            </span>
            <span className="text-xs font-medium text-slate-500">xe tại xưởng</span>
          </div>
          <p className="mt-3 text-xs font-medium text-rose-600">
            Tạm ngưng nhận chuyến để bảo dưỡng
          </p>
        </div>

        <div className="rounded-2xl bg-gradient-to-br from-[#00236f] to-[#1e3a8a] p-5 text-white shadow-md">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold uppercase tracking-wider text-[#90a8ff]">
              Tổng doanh thu hoàn thành
            </span>
            <span className="rounded-lg bg-white/10 p-2 text-white">
              <Wallet className="h-4 w-4" />
            </span>
          </div>
          <div className="mt-2 text-2xl font-extrabold">
            {formatVND(dashboard?.total_revenue || 0)}
          </div>
          <div className="mt-3 flex items-center justify-between text-xs text-[#dce1ff]">
            <span>{dashboard?.completed_contracts || 0} chuyến xong</span>
            <span>Phí sàn: {formatVND(dashboard?.total_platform_fees || 0)}</span>
          </div>
        </div>
      </div>

      {/* Hàng thống kê theo đầy đủ trạng thái đơn mới & Hàng chờ kiểm duyệt (Giai đoạn 3.3) */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <h3 className="flex items-center gap-2 text-sm font-bold text-[#131b2e]">
            <ClipboardCheck className="h-4 w-4 text-[#00236f]" />
            Thống kê đơn đặt xe theo từng bước xử lý
          </h3>
          <div className="mt-3 grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-3">
            <div className="rounded-xl bg-amber-50 p-3">
              <div className="text-amber-800">Chờ duyệt / Chờ cọc</div>
              <div className="mt-1 text-xl font-extrabold text-amber-900">{waitingApprovalOrDeposit}</div>
            </div>
            <div className="rounded-xl bg-blue-50 p-3">
              <div className="text-blue-800">Đã giữ lịch chờ giao</div>
              <div className="mt-1 text-xl font-extrabold text-blue-900">{confirmedWaitingHandover}</div>
            </div>
            <div className="rounded-xl bg-indigo-50 p-3">
              <div className="text-[#00236f]">Đang trong chuyến</div>
              <div className="mt-1 text-xl font-extrabold text-[#00236f]">{dashboard?.active_contracts || 0}</div>
            </div>
            <div className="rounded-xl bg-orange-50 p-3">
              <div className="text-orange-800">Thương lượng hủy</div>
              <div className="mt-1 text-xl font-extrabold text-orange-900">{negotiatingCancel}</div>
            </div>
            <div className="rounded-xl bg-emerald-50 p-3">
              <div className="text-emerald-800">Đã hoàn thành</div>
              <div className="mt-1 text-xl font-extrabold text-emerald-900">{dashboard?.completed_contracts || 0}</div>
            </div>
            <div className="rounded-xl bg-slate-100 p-3">
              <div className="text-slate-600">Đã hủy / Quá hạn</div>
              <div className="mt-1 text-xl font-extrabold text-slate-800">{cancelledOrExpired}</div>
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <h3 className="flex items-center gap-2 text-sm font-bold text-[#131b2e]">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            Hồ sơ cần Ban quản trị kiểm duyệt & phân xử
          </h3>
          <div className="mt-3 grid grid-cols-1 gap-2.5 text-xs sm:grid-cols-3">
            <button
              type="button"
              onClick={() => onNavigate("DRIVERS")}
              className="rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 text-left hover:bg-amber-100/70"
            >
              <div className="font-semibold text-amber-900">Bằng lái chờ duyệt</div>
              <div className="mt-1 text-2xl font-extrabold text-amber-800">
                {dashboard?.pending_license_count || 0}
              </div>
              <div className="mt-1 text-[11px] text-amber-700">Bấm để kiểm tra & duyệt →</div>
            </button>

            <button
              type="button"
              onClick={() => onNavigate("FLEET")}
              className="rounded-xl border border-sky-200 bg-sky-50/70 p-3.5 text-left hover:bg-sky-100/70"
            >
              <div className="font-semibold text-sky-900">Xe mới chờ duyệt</div>
              <div className="mt-1 text-2xl font-extrabold text-sky-800">
                {dashboard?.pending_vehicle_count || 0}
              </div>
              <div className="mt-1 text-[11px] text-sky-700">Bấm để mở duyệt xe →</div>
            </button>

            <button
              type="button"
              onClick={() => onNavigate("INCIDENTS")}
              className="rounded-xl border border-rose-200 bg-rose-50/70 p-3.5 text-left hover:bg-rose-100/70"
            >
              <div className="flex items-center justify-between font-semibold text-rose-900">
                <span>Sự cố & Khiếu nại</span>
                <Gavel className="h-3.5 w-3.5" />
              </div>
              <div className="mt-1 text-2xl font-extrabold text-rose-700">
                {dashboard?.open_incidents_count || 0}
              </div>
              <div className="mt-1 text-[11px] text-rose-700">Bấm để vào phân xử →</div>
            </button>
          </div>
        </div>
      </div>

      {/* Công suất khai thác & Phân bổ trạm bãi */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs lg:col-span-2">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-base font-bold text-[#131b2e]">
                Tỷ lệ khai thác theo Nhóm chỗ ngồi
              </h3>
              <p className="text-xs text-slate-500">
                Số lượng xe đang phục vụ khách trên tổng số xe từng phân khúc
              </p>
            </div>
            <button
              onClick={() => onNavigate("CALENDAR")}
              className="text-xs font-semibold text-[#00236f] hover:underline"
            >
              Xem lịch tháng →
            </button>
          </div>

          <div className="mt-5 space-y-4">
            {segmentStats.map((seg) => {
              const total = seg.items.length;
              const rented = seg.items.filter((v) => v.status === "RENTED").length;
              const pct = total > 0 ? Math.round((rented / total) * 100) : 0;
              return (
                <div key={seg.label}>
                  <div className="mb-1.5 flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-800">{seg.label}</span>
                    <span className="font-bold text-[#00236f]">
                      {rented} / {total} xe ({pct}%)
                    </span>
                  </div>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#eaedff]">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-[#00236f] to-[#00687a] transition-all"
                      style={{ width: `${Math.max(pct, total > 0 ? 8 : 0)}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <h3 className="text-base font-bold text-[#131b2e]">
            Phân bổ xe theo Tỉnh / Thành ({activeCityStats.length} khu vực)
          </h3>
          <p className="text-xs text-slate-500">
            Tự động tổng hợp số lượng xe sẵn sàng đón khách tại từng tỉnh thành trên cả nước
          </p>

          <div className="mt-4 max-h-64 space-y-3 overflow-y-auto pr-1">
            {cityGroups.map((g) => (
              <div
                key={g.value}
                className="flex items-center justify-between rounded-xl border border-slate-100 bg-[#f2f3ff]/70 p-3.5"
              >
                <div>
                  <div className="text-sm font-bold text-[#131b2e]">Khu vực {g.label}</div>
                  <div className="text-xs text-slate-500">Tổng đội xe: {g.total} xe</div>
                </div>
                <span
                  className={`whitespace-nowrap rounded-xl px-2.5 py-1 text-xs font-bold ${
                    g.avail > 0
                      ? "bg-emerald-100 text-emerald-800"
                      : "bg-rose-100 text-rose-700"
                  }`}
                >
                  {g.avail} xe trống
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Bảng Đơn đặt xe & Giao nhận Gần Đây */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-[#131b2e]">
              Đơn đặt xe & Lịch giao nhận gần đây
            </h3>
            <p className="text-xs text-slate-500">
              Hiển thị chính xác trạng thái hiện tại của từng đơn thuê xe
            </p>
          </div>
          <button
            onClick={() => onNavigate("CONTRACTS")}
            className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-semibold text-[#00236f] hover:bg-slate-50"
          >
            Xem tất cả ({contracts.length})
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="border-b border-slate-200 bg-slate-50/80 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Mã đơn</th>
                <th className="px-4 py-3">Khách hàng</th>
                <th className="px-4 py-3">Phương tiện & Biển số</th>
                <th className="px-4 py-3">Hình thức</th>
                <th className="px-4 py-3">Thời gian thuê</th>
                <th className="px-4 py-3">Trạng thái</th>
                <th className="px-4 py-3 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {contracts.slice(0, 6).map((c) => {
                const isActive = c.status === "ACTIVE";
                const stMeta = CONTRACT_STATUS_META[c.status] || {
                  label: "Đang xử lý",
                  cls: "bg-slate-100 text-slate-700 border-slate-200",
                };
                return (
                  <tr key={c.id} className="hover:bg-[#f2f3ff]/50">
                    <td className="px-4 py-3 font-mono text-xs font-bold text-[#00236f]">
                      {c.contract_code}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2.5">
                        {c.customer?.avatar_url ? (
                          <img
                            src={c.customer.avatar_url}
                            alt={c.customer.full_name}
                            className="h-7 w-7 shrink-0 rounded-full border border-slate-200 object-cover"
                          />
                        ) : null}
                        <div>
                          <div className="font-semibold text-slate-900">{c.customer?.full_name}</div>
                          <div className="text-xs text-slate-500">{c.customer?.phone}</div>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">
                        {formatVehicleName(c.vehicle?.brand, c.vehicle?.model)}
                      </div>
                      <div className="whitespace-nowrap font-mono text-xs text-slate-500">
                        {c.vehicle?.license_plate}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-block whitespace-nowrap rounded-lg px-2 py-1 text-xs font-semibold ${
                          c.rental_type === "WITH_DRIVER"
                            ? "bg-[#acedff] text-[#004e5c]"
                            : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {RENTAL_TYPE_LABEL[c.rental_type]}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-600">
                      {formatDate(c.start_date)} → {formatDate(c.expected_end_date)}
                    </td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex items-center whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold ${stMeta.cls}`}>
                        {stMeta.label}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      {isActive ? (
                        <button
                          onClick={() => onCheckoutContract(c)}
                          className="rounded-xl bg-[#00236f] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#1e3a8a]"
                        >
                          Nghiệm thu & Trả xe
                        </button>
                      ) : (
                        <span className="text-xs font-medium text-slate-500">
                          {formatVND(c.total_amount)}
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
