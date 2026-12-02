import { useCallback, useEffect, useState } from "react";
import { Calendar, CheckCircle2, Coins, Percent, TrendingUp, Wallet } from "lucide-react";
import { api } from "../api/client";
import { formatDate, formatVND } from "../utils/format";

export default function OwnerRevenueView({ driverId }) {
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const loadReport = useCallback(
    async (customStart = startDate, customEnd = endDate) => {
      if (!driverId) return;
      setLoading(true);
      setError("");
      try {
        const res = await api.getOwnerRevenueReport({
          driver_id: driverId,
          start_date: customStart || undefined,
          end_date: customEnd || undefined,
        });
        setReport(res);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    },
    [driverId, startDate, endDate]
  );

  useEffect(() => {
    loadReport("", "");
  }, [driverId]);

  const applyPreset = (type) => {
    const today = new Date();
    const yyyy = today.getFullYear();
    const mm = String(today.getMonth() + 1).padStart(2, "0");
    const dd = String(today.getDate()).padStart(2, "0");
    const todayIso = `${yyyy}-${mm}-${dd}`;

    if (type === "ALL") {
      setStartDate("");
      setEndDate("");
      loadReport("", "");
      return;
    }
    if (type === "THIS_MONTH") {
      const firstDay = `${yyyy}-${mm}-01`;
      setStartDate(firstDay);
      setEndDate(todayIso);
      loadReport(firstDay, todayIso);
      return;
    }
    if (type === "LAST_30") {
      const past = new Date(today.getTime() - 30 * 86400000);
      const pIso = past.toISOString().slice(0, 10);
      setStartDate(pIso);
      setEndDate(todayIso);
      loadReport(pIso, todayIso);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4 rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
        <div>
          <h2 className="text-xl font-bold text-[#131b2e]">
            Báo cáo Doanh thu & Thực nhận của Chủ xe
          </h2>
          <p className="text-xs text-slate-500">
            Thống kê chi tiết tổng tiền thuê thu được, phí dịch vụ nền tảng khấu trừ và số tiền thực nhận về tài khoản theo kỳ.
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-2 text-xs">
          <div>
            <label className="mb-1 block font-semibold text-slate-500">Từ ngày</label>
            <input
              type="date"
              className="rounded-xl border border-slate-200 px-3 py-1.5"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
          </div>
          <div>
            <label className="mb-1 block font-semibold text-slate-500">Đến ngày</label>
            <input
              type="date"
              className="rounded-xl border border-slate-200 px-3 py-1.5"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
            />
          </div>
          <button
            type="button"
            onClick={() => loadReport(startDate, endDate)}
            className="rounded-xl bg-[#00236f] px-4 py-2 font-bold text-white hover:bg-[#1e3a8a]"
          >
            Xem báo cáo
          </button>
          <button
            type="button"
            onClick={() => applyPreset("THIS_MONTH")}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 font-semibold text-slate-700 hover:bg-slate-100"
          >
            Tháng này
          </button>
          <button
            type="button"
            onClick={() => applyPreset("LAST_30")}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 font-semibold text-slate-700 hover:bg-slate-100"
          >
            30 ngày qua
          </button>
          <button
            type="button"
            onClick={() => applyPreset("ALL")}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 font-semibold text-slate-600 hover:bg-slate-50"
          >
            Toàn thời gian
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-semibold text-red-700">
          {error}
        </div>
      )}

      {/* 4 Thẻ chỉ số tài chính */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-bold uppercase text-slate-500">
            <span>Tổng thu từ các chuyến</span>
            <TrendingUp className="h-4 w-4 text-[#00236f]" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-[#131b2e]">
            {formatVND(report?.gross_revenue || 0)}
          </div>
          <p className="mt-2 text-xs text-slate-500">
            {report?.completed_trips || 0} chuyến đã hoàn thành • {report?.active_trips || 0} đang chạy
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-bold uppercase text-slate-500">
            <span>Phí dịch vụ nền tảng</span>
            <Percent className="h-4 w-4 text-amber-600" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-amber-700">
            - {formatVND(report?.platform_service_fees || 0)}
          </div>
          <p className="mt-2 text-xs text-slate-500">Khấu trừ phí vận hành & bảo trợ sàn</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-bold uppercase text-slate-500">
            <span>Phụ phí trả xe thu thêm</span>
            <Coins className="h-4 w-4 text-sky-600" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-sky-700">
            {formatVND(report?.extra_fees_collected || 0)}
          </div>
          <p className="mt-2 text-xs text-slate-500">Gồm quá giờ, vượt km, xăng, vệ sinh</p>
        </div>

        <div className="rounded-2xl bg-gradient-to-br from-emerald-700 to-teal-700 p-5 text-white shadow-md">
          <div className="flex items-center justify-between text-xs font-bold uppercase text-emerald-100">
            <span>Thực nhận về Chủ xe</span>
            <Wallet className="h-4 w-4 text-white" />
          </div>
          <div className="mt-2 text-2xl font-extrabold">
            {formatVND(report?.net_earnings || 0)}
          </div>
          <p className="mt-2 text-xs text-emerald-100">Tổng thu trừ phí dịch vụ nền tảng</p>
        </div>
      </div>

      {/* Bảng đối soát từng hợp đồng */}
      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h3 className="flex items-center gap-2 text-sm font-bold text-[#131b2e]">
            <Calendar className="h-4 w-4 text-[#00236f]" />
            Bảng kê đối soát từng chuyến xe hoàn thành ({report?.items?.length || 0})
          </h3>
          {loading && <span className="text-xs font-semibold text-blue-600">Đang cập nhật...</span>}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Mã đơn</th>
                <th className="px-4 py-3">Xe & Biển số</th>
                <th className="px-4 py-3">Khách thuê</th>
                <th className="px-4 py-3">Ngày tất toán</th>
                <th className="px-4 py-3 text-right">Tổng tiền chuyến</th>
                <th className="px-4 py-3 text-right">Phí nền tảng</th>
                <th className="px-4 py-3 text-right">Thực nhận</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {!report?.items || report.items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-xs text-slate-400">
                    Chưa có chuyến xe hoàn thành nào trong khoảng thời gian đã chọn.
                  </td>
                </tr>
              ) : (
                report.items.map((item) => (
                  <tr key={item.contract_id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-mono text-xs font-bold text-[#00236f]">
                      {item.contract_code}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{item.vehicle_name}</div>
                      <div className="font-mono text-xs text-slate-500">{item.license_plate}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-700">{item.customer_name}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {formatDate(item.completed_date)}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-slate-800">
                      {formatVND(item.gross_amount)}
                      {item.extra_fees > 0 && (
                        <div className="text-[11px] text-sky-600">
                          (Phụ phí: +{formatVND(item.extra_fees)})
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right font-medium text-amber-700">
                      - {formatVND(item.platform_service_fee)}
                    </td>
                    <td className="px-4 py-3 text-right font-extrabold text-emerald-700">
                      <span className="inline-flex items-center gap-1">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {formatVND(item.net_owner_earning)}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
