import { useEffect, useState } from "react";
import { CheckCircle2, Clock, FileText, Fuel, Gauge, MessageSquare, Plus } from "lucide-react";
import { api } from "../api/client";
import {
  CHAUFFEUR_PACKAGE_LABEL,
  CONTRACT_STATUS_META,
  RENTAL_TYPE_LABEL,
  ROLE_LABEL_VI,
  formatDate,
  formatDateTime,
  formatVND,
  formatVehicleName,
} from "../utils/format";
import ContractChatModal from "./ContractChatModal";
import HandoverConfirmModal from "./HandoverConfirmModal";
import LiveRentalTimer from "./LiveRentalTimer";

export default function ContractsWorkspaceView({
  contracts,
  onRefresh,
  onReturnCheckout,
  onOpenNewBooking,
}) {
  const [filterType, setFilterType] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [selectedId, setSelectedId] = useState(null);
  const [handoverContract, setHandoverContract] = useState(null);
  const [chatContract, setChatContract] = useState(null);

  const filtered = contracts.filter((c) => {
    if (filterType && c.rental_type !== filterType) return false;
    if (filterStatus && c.status !== filterStatus) return false;
    return true;
  });

  useEffect(() => {
    if (!selectedId && filtered.length > 0) {
      setSelectedId(filtered[0].id);
    }
  }, [filtered, selectedId]);

  const selectedContract =
    contracts.find((c) => c.id === selectedId) || filtered[0] || null;

  const activeCount = contracts.filter((c) => c.status === "ACTIVE").length;
  const completedCount = contracts.filter((c) => c.status === "COMPLETED").length;
  const selfDriveCount = contracts.filter((c) => c.rental_type === "SELF_DRIVE").length;
  const withDriverCount = contracts.filter((c) => c.rental_type === "WITH_DRIVER").length;

  const handleAdminApprove = async (c) => {
    try {
      await api.approveBooking(c.id, {
        actor_role: "ADMIN",
        actor_name: "Admin Bãi Xe Chí Tường",
      });
      onRefresh?.();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleAdminConfirmDeposit = async (c) => {
    try {
      await api.confirmDeposit(c.id, {
        actor_role: "ADMIN",
        actor_name: "Admin Bãi Xe Chí Tường",
      });
      onRefresh?.();
    } catch (err) {
      window.alert(err.message);
    }
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Hệ thống quản lý hợp đồng thuê xe trực tuyến
          </p>
          <h2 className="mt-1 text-2xl font-bold tracking-tight text-[#131b2e]">
            Quản lý Đơn đặt & Hợp đồng thuê xe
          </h2>
          <p className="text-sm text-[#444651]">
            Theo dõi xuyên suốt từ lúc khách đặt xe, chuyển tiền cọc, bàn giao nhận xe đến khi trả xe và tất toán.
          </p>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <div className="text-xs font-semibold text-slate-500">Tất cả đơn</div>
          <div className="mt-1 text-2xl font-extrabold text-[#131b2e]">{contracts.length}</div>
        </div>
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <div className="text-xs font-semibold text-slate-500">Đang trong chuyến đi</div>
          <div className="mt-1 text-2xl font-extrabold text-[#00236f]">{activeCount}</div>
        </div>
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <div className="text-xs font-semibold text-slate-500">Đã hoàn thành chuyến</div>
          <div className="mt-1 text-2xl font-extrabold text-emerald-700">{completedCount}</div>
        </div>
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <div className="text-xs font-semibold text-slate-500">Tự lái / Có tài xế</div>
          <div className="mt-1 text-sm font-bold text-slate-800">
            {selfDriveCount} Tự lái &bull; {withDriverCount} Có tài xế
          </div>
        </div>
      </div>

      {/* Filter Pills */}
      <div className="flex flex-wrap items-center gap-2">
        <button
          onClick={() => setFilterType("")}
          className={`rounded-xl px-3.5 py-2 text-xs font-semibold ${
            filterType === "" ? "bg-[#00236f] text-white" : "border border-slate-200 bg-white text-slate-700"
          }`}
        >
          Tất cả đơn
        </button>
        <button
          onClick={() => setFilterType("SELF_DRIVE")}
          className={`rounded-xl px-3.5 py-2 text-xs font-semibold ${
            filterType === "SELF_DRIVE"
              ? "bg-[#00236f] text-white"
              : "border border-slate-200 bg-white text-slate-700"
          }`}
        >
          Thuê tự lái ({selfDriveCount})
        </button>
        <button
          onClick={() => setFilterType("WITH_DRIVER")}
          className={`rounded-xl px-3.5 py-2 text-xs font-semibold ${
            filterType === "WITH_DRIVER"
              ? "bg-[#00236f] text-white"
              : "border border-slate-200 bg-white text-slate-700"
          }`}
        >
          Thuê có tài xế ({withDriverCount})
        </button>

        <select
          className="ml-auto rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium"
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
        >
          <option value="">Tất cả trạng thái</option>
          <option value="REQUESTED">Chờ chủ xe duyệt</option>
          <option value="AWAITING_DEPOSIT">Chờ chuyển cọc</option>
          <option value="DEPOSIT_SUBMITTED">Chờ đối soát cọc</option>
          <option value="CONFIRMED">Đã giữ lịch • Chờ giao xe</option>
          <option value="NEGOTIATING_CANCEL">Đang thương lượng hủy</option>
          <option value="ACTIVE">Đang chạy</option>
          <option value="COMPLETED">Đã hoàn tất</option>
          <option value="CANCELLED">Đã hủy</option>
          <option value="EXPIRED">Hết hạn tự động</option>
          <option value="REJECTED">Bị từ chối</option>
        </select>
      </div>

      {/* 2-Column Workspace */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Danh sách Hợp đồng (8 cols) */}
        <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs lg:col-span-8">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
            <h3 className="flex items-center gap-2 text-sm font-bold text-[#131b2e]">
              <FileText className="h-4 w-4 text-[#00236f]" /> Danh sách Hợp đồng ({filtered.length})
            </h3>
            <span className="text-xs text-slate-400">Chọn 1 dòng để xem biên bản & nhật ký trạng thái</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Mã HĐ</th>
                  <th className="px-4 py-3">Khách hàng</th>
                  <th className="px-4 py-3">Phương tiện</th>
                  <th className="px-4 py-3">Lịch trình</th>
                  <th className="px-4 py-3 text-right">Tổng tiền</th>
                  <th className="px-4 py-3 text-center">Trạng thái</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((c) => {
                  const isSelected = selectedContract?.id === c.id;
                  const st = CONTRACT_STATUS_META[c.status] || {
                    label: c.status,
                    cls: "bg-slate-100 text-slate-700",
                  };
                  return (
                    <tr
                      key={c.id}
                      onClick={() => setSelectedId(c.id)}
                      className={`cursor-pointer transition ${
                        isSelected ? "bg-[#eaedff]/70" : "hover:bg-slate-50"
                      }`}
                    >
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-bold text-[#00236f]">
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
                            <div className="whitespace-nowrap text-xs text-slate-500">{c.customer?.phone}</div>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-semibold text-slate-900">
                          {formatVehicleName(c.vehicle?.brand, c.vehicle?.model)}
                        </div>
                        <div className="whitespace-nowrap text-xs text-slate-500">
                          {c.vehicle?.license_plate} &bull; {RENTAL_TYPE_LABEL[c.rental_type]}
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-600">
                        <div>{formatDate(c.start_date)}</div>
                        <div>→ {formatDate(c.expected_end_date)}</div>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right font-bold text-slate-900">
                        <div>{formatVND(c.total_amount)}</div>
                        {c.total_extra_fee > 0 && (
                          <div className="text-[11px] font-medium text-rose-600">
                            + {formatVND(c.total_extra_fee)} PS
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3 text-center">
                        <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${st.cls}`}>
                          {c.status === "ACTIVE" ? <Clock className="h-3 w-3" /> : <CheckCircle2 className="h-3 w-3" />}
                          {st.label}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Panel Xem nhanh Biên bản Kỹ thuật số (4 cols) */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs lg:col-span-4">
          {selectedContract ? (
            <div className="space-y-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                    Biên bản kỹ thuật số
                  </div>
                  <h3 className="text-lg font-extrabold text-[#00236f]">
                    {selectedContract.contract_code}
                  </h3>
                </div>
                <span
                  className={`rounded-full border px-2.5 py-1 text-[11px] font-bold ${
                    CONTRACT_STATUS_META[selectedContract.status]?.cls || "bg-slate-100"
                  }`}
                >
                  {CONTRACT_STATUS_META[selectedContract.status]?.label || selectedContract.status}
                </span>
              </div>

              {selectedContract.vehicle?.image_url && (
                <div className="overflow-hidden rounded-xl bg-slate-100">
                  <img
                    src={selectedContract.vehicle.image_url}
                    alt={selectedContract.vehicle.model}
                    className="h-36 w-full object-cover"
                  />
                </div>
              )}

              {/* Chỉ số đồng hồ km */}
              <div className="rounded-xl bg-[#f2f3ff] p-3.5">
                <div className="mb-2 flex items-center justify-between text-xs font-bold text-[#131b2e]">
                  <span className="flex items-center gap-1.5">
                    <Gauge className="h-4 w-4 text-[#00236f]" /> Đồng hồ km & Quãng đường
                  </span>
                  <span className="text-[11px] text-[#00687a]">
                    Định mức {selectedContract.vehicle?.daily_km_limit} km/ngày
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg bg-white p-2.5">
                    <div className="text-slate-400">Số km lúc giao</div>
                    <div className="mt-0.5 text-sm font-extrabold text-slate-900">
                      {selectedContract.handover_odometer.toLocaleString()} km
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5">
                    <div className="text-slate-400">
                      {selectedContract.return_odometer ? "Số km lúc trả" : "Số km hiện tại"}
                    </div>
                    <div className="mt-0.5 text-sm font-extrabold text-[#00236f]">
                      {(
                        selectedContract.return_odometer ??
                        selectedContract.vehicle?.current_odometer ??
                        0
                      ).toLocaleString()}{" "}
                      km
                    </div>
                  </div>
                </div>
              </div>

              {selectedContract.rental_type === "WITH_DRIVER" && (
                <div className="rounded-xl border border-cyan-200 bg-cyan-50/50 p-3 text-xs text-slate-700">
                  <div className="font-bold text-[#004e5c]">
                    Gói xe có tài xế: {CHAUFFEUR_PACKAGE_LABEL[selectedContract.chauffeur_package] || "Theo ngày"}
                  </div>
                  {(selectedContract.pickup_location || selectedContract.dropoff_location) && (
                    <div className="mt-1">
                      Lộ trình: <strong>{selectedContract.pickup_location || "—"}</strong> →{" "}
                      <strong>{selectedContract.dropoff_location || "—"}</strong>
                    </div>
                  )}
                  {selectedContract.overnight_nights > 0 && (
                    <div className="mt-0.5">
                      Lưu trú qua đêm: <strong>{selectedContract.overnight_nights} đêm</strong> (
                      {formatVND(selectedContract.overnight_fee)})
                    </div>
                  )}
                </div>
              )}

              {/* Mức nhiên liệu */}
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5 text-xs">
                <div className="mb-2 flex items-center justify-between font-bold text-slate-800">
                  <span className="flex items-center gap-1.5">
                    <Fuel className="h-4 w-4 text-[#00687a]" /> Mức nhiên liệu / Pin
                  </span>
                  <span>
                    Giao: {selectedContract.handover_fuel_percent}%
                    {selectedContract.return_fuel_percent !== null &&
                      ` → Trả: ${selectedContract.return_fuel_percent}%`}
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full rounded-full bg-[#00687a]"
                    style={{
                      width: `${
                        selectedContract.return_fuel_percent ??
                        selectedContract.handover_fuel_percent
                      }%`,
                    }}
                  />
                </div>
              </div>

              {/* Tóm tắt tài chính */}
              <div className="space-y-1.5 rounded-xl border border-slate-200 p-3.5 text-xs">
                <div className="flex justify-between text-slate-600">
                  <span>Tiền thuê + Tài xế:</span>
                  <span className="font-semibold">
                    {formatVND(selectedContract.base_rental_fee + selectedContract.driver_fee)}
                  </span>
                </div>
                {selectedContract.duration_discount > 0 && (
                  <div className="flex justify-between text-emerald-700">
                    <span>Chiết khấu dài ngày:</span>
                    <span>- {formatVND(selectedContract.duration_discount)}</span>
                  </div>
                )}
                <div className="flex justify-between text-slate-600">
                  <span>Bảo hiểm + Giao xe + Phí sàn:</span>
                  <span className="font-semibold">
                    {formatVND(
                      selectedContract.insurance_fee +
                        selectedContract.delivery_fee +
                        (selectedContract.platform_service_fee || 0)
                    )}
                  </span>
                </div>
                {selectedContract.discount_amount > 0 && (
                  <div className="flex justify-between text-emerald-700">
                    <span>Mã khuyến mãi ({selectedContract.promo_code}):</span>
                    <span>- {formatVND(selectedContract.discount_amount)}</span>
                  </div>
                )}
                <div className="flex justify-between text-slate-600">
                  <span>Tiền cọc giữ chỗ:</span>
                  <span className="font-semibold text-emerald-700">
                    {formatVND(selectedContract.deposit_amount)} ({selectedContract.deposit_confirmed ? "Đã XN ✓" : "Chưa XN"})
                  </span>
                </div>
                <div className="flex justify-between text-slate-600">
                  <span>Phí phát sinh trả xe:</span>
                  <span className="font-semibold text-rose-600">
                    {formatVND(selectedContract.total_extra_fee)}
                  </span>
                </div>
                <div className="flex justify-between border-t border-slate-200 pt-2 text-sm font-extrabold text-[#00236f]">
                  <span>Tổng giá trị HĐ:</span>
                  <span>{formatVND(selectedContract.total_amount)}</span>
                </div>
              </div>

              {/* Nhật ký xử lý đơn */}
              {selectedContract.state_logs?.length > 0 && (
                <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs">
                  <div className="mb-1.5 font-bold text-slate-700">
                    Lịch sử cập nhật đơn ({selectedContract.state_logs.length}):
                  </div>
                  <div className="max-h-32 space-y-1.5 overflow-y-auto">
                    {selectedContract.state_logs.map((lg) => {
                      const fromLabel = lg.from_status
                        ? CONTRACT_STATUS_META[lg.from_status]?.label || "Bước trước"
                        : "Tạo đơn mới";
                      const toLabel =
                        CONTRACT_STATUS_META[lg.to_status]?.label || "Đã cập nhật";
                      const roleLabel = ROLE_LABEL_VI[lg.actor_role] || "Hệ thống";
                      return (
                        <div key={lg.id} className="rounded-lg bg-white p-2 text-[11px] shadow-2xs">
                          <div className="font-bold text-[#00236f]">
                            {fromLabel} → {toLabel} ({roleLabel})
                          </div>
                          {lg.reason && <div className="text-slate-600">{lg.reason}</div>}
                          <div className="text-[10px] text-slate-400">{formatDateTime(lg.created_at)}</div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {selectedContract.status === "ACTIVE" && (
                <LiveRentalTimer
                  handoverAt={selectedContract.actual_handover_at}
                  fallbackStartAt={selectedContract.created_at}
                  expectedEndAt={selectedContract.expected_end_datetime}
                />
              )}

              {selectedContract.deposit_proof_image_url && (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-3 text-xs">
                  <div className="mb-1.5 font-bold text-emerald-900">
                    Ảnh biên lai chuyển khoản cọc ({selectedContract.deposit_confirmed ? "Đã xác nhận ✓" : "Chờ xác nhận"}):
                  </div>
                  <img
                    src={selectedContract.deposit_proof_image_url}
                    alt="Bill cọc"
                    className="max-h-36 w-full rounded-lg border bg-white object-contain"
                  />
                </div>
              )}

              <div className="space-y-2">
                <button
                  onClick={() => setChatContract(selectedContract)}
                  className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-slate-200 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-50"
                >
                  <MessageSquare className="h-4 w-4 text-[#00236f]" /> Xem Chat / Phân xử tranh chấp
                </button>

                {selectedContract.status === "REQUESTED" && (
                  <button
                    onClick={() => handleAdminApprove(selectedContract)}
                    className="w-full rounded-xl bg-purple-600 py-2.5 text-xs font-bold text-white hover:bg-purple-700"
                  >
                    Duyệt yêu cầu đặt xe (Chuyển chờ cọc)
                  </button>
                )}

                {(selectedContract.status === "DEPOSIT_SUBMITTED" ||
                  selectedContract.status === "AWAITING_DEPOSIT") && (
                  <button
                    onClick={() => handleAdminConfirmDeposit(selectedContract)}
                    className="w-full rounded-xl bg-emerald-600 py-2.5 text-xs font-bold text-white hover:bg-emerald-700"
                  >
                    Xác nhận đã nhận tiền cọc (Giữ lịch chính thức)
                  </button>
                )}

                {(selectedContract.status === "CONFIRMED" ||
                  selectedContract.status === "PENDING_HANDOVER") && (
                  <button
                    onClick={() => setHandoverContract(selectedContract)}
                    className="w-full rounded-xl bg-amber-600 py-2.5 text-xs font-bold text-white hover:bg-amber-700"
                  >
                    Xác nhận bàn giao xe & Bắt đầu chuyến đi
                  </button>
                )}

                {selectedContract.status === "ACTIVE" && (
                  <button
                    onClick={() => onReturnCheckout(selectedContract)}
                    className="w-full rounded-xl bg-[#00236f] py-3 text-xs font-bold text-white shadow-sm hover:bg-[#1e3a8a]"
                  >
                    Nghiệm thu & Chốt thanh toán trả xe
                  </button>
                )}
              </div>
            </div>
          ) : (
            <div className="py-12 text-center text-xs text-slate-400">
              Chưa có hợp đồng nào được chọn
            </div>
          )}
        </div>
      </div>

      {handoverContract && (
        <HandoverConfirmModal
          contract={handoverContract}
          actorRole="ADMIN"
          onClose={() => setHandoverContract(null)}
          onSuccess={() => {
            setHandoverContract(null);
            onRefresh?.();
          }}
        />
      )}

      {chatContract && (
        <ContractChatModal
          contract={chatContract}
          actorRole="ADMIN"
          actorName="Admin Bãi Xe Chí Tường"
          onClose={() => setChatContract(null)}
          onUpdated={onRefresh}
        />
      )}
    </div>
  );
}
