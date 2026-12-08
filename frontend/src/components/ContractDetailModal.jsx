import { useEffect, useState } from "react";
import {
  CalendarClock,
  CheckCircle2,
  ExternalLink,
  Eye,
  FileText,
  MapPin,
  QrCode,
  Upload,
  User,
  X,
  XCircle,
} from "lucide-react";
import { api } from "../api/client";
import {
  CHAUFFEUR_PACKAGE_LABEL,
  CONTRACT_STATUS_META,
  RENTAL_TYPE_LABEL,
  formatDate,
  formatDateTime,
  formatPickupScheduleSummary,
  formatVND,
  formatVehicleName,
} from "../utils/format";

export default function ContractDetailModal({
  contract,
  viewerRole = "DRIVER", // DRIVER | CUSTOMER | ADMIN
  actorName = "",
  onClose,
  onUpdated,
}) {
  const [paymentInfo, setPaymentInfo] = useState(null);
  const [kycLinks, setKycLinks] = useState(null);
  const [scheduleNote, setScheduleNote] = useState(
    "Đồng ý chốt lịch giao xe / đón khách đúng thời gian khách hẹn."
  );
  const [uploadingReceipt, setUploadingReceipt] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!contract?.vehicle_id) return;
    api
      .getVehiclePaymentInfo(contract.vehicle_id)
      .then(setPaymentInfo)
      .catch(() => {});
  }, [contract?.vehicle_id]);

  if (!contract) return null;

  const stMeta = CONTRACT_STATUS_META[contract.status] || {
    label: contract.status,
    cls: "bg-slate-100 text-slate-700 border-slate-200",
  };
  const isOwnerOrAdmin = viewerRole === "DRIVER" || viewerRole === "ADMIN";
  const isCustomer = viewerRole === "CUSTOMER";

  const handleApproveSchedule = async () => {
    setSubmitting(true);
    setError("");
    try {
      await api.approveBooking(contract.id, {
        actor_role: viewerRole,
        actor_name: actorName,
        note: scheduleNote.trim() || "Chủ xe đã chốt lịch giao xe / đón khách, mở chuyển cọc.",
      });
      onUpdated?.();
      onClose?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmDeposit = async () => {
    setSubmitting(true);
    setError("");
    try {
      await api.confirmDeposit(contract.id, {
        actor_role: viewerRole,
        actor_name: actorName,
        note: "Chủ xe đã đối soát biên lai cọc và duyệt chính thức cho khách thuê xe.",
      });
      onUpdated?.();
      onClose?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleReject = async (isDepositStage) => {
    const reason = window.prompt(
      isDepositStage
        ? "Nhập lý do từ chối biên lai chuyển cọc (tối thiểu 3 ký tự):"
        : "Nhập lý do chưa thể nhận chuyến / từ chối lịch hẹn này (tối thiểu 3 ký tự):"
    );
    if (!reason || reason.trim().length < 3) return;
    setSubmitting(true);
    setError("");
    try {
      await api.rejectBooking(contract.id, {
        actor_role: viewerRole,
        actor_name: actorName,
        reason: reason.trim(),
      });
      onUpdated?.();
      onClose?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleCustomerUploadDeposit = async (file) => {
    if (!file) return;
    setUploadingReceipt(true);
    setError("");
    try {
      const { url } = await api.uploadVehicleMedia(file);
      await api.submitDeposit(contract.id, {
        deposit_proof_image_url: url,
        actor_name: actorName,
        note: "Khách hàng nộp ảnh biên lai chuyển khoản cọc 30%",
      });
      onUpdated?.();
      onClose?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploadingReceipt(false);
    }
  };

  const handleViewCustomerLicense = async () => {
    if (!contract.customer_id) return;
    try {
      const res = await api.getCustomerKycSignedUrls(contract.customer_id);
      setKycLinks(res);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
      <div className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white shadow-2xl">
        {/* Header */}
        <div className="sticky top-0 z-10 flex items-center justify-between border-b bg-white px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl bg-[#f2f3ff] p-2 text-[#00236f]">
              <FileText className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="font-mono text-base font-extrabold text-[#00236f]">
                  {contract.contract_code}
                </h3>
                <span className={`whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-bold ${stMeta.cls}`}>
                  {stMeta.label}
                </span>
              </div>
              <p className="text-xs text-slate-500">
                {formatVehicleName(contract.vehicle?.brand, contract.vehicle?.model)} ({contract.vehicle?.license_plate}) •{" "}
                {RENTAL_TYPE_LABEL[contract.rental_type]}
              </p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-4 p-6 text-xs">
          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 font-semibold text-red-700">
              {error}
            </div>
          )}

          {/* 1. Khối Lịch hẹn lấy xe / đón khách nổi bật */}
          <div className="rounded-2xl border border-indigo-200 bg-[#f2f3ff]/80 p-4">
            <div className="flex items-center gap-2 text-sm font-extrabold text-[#00236f]">
              <CalendarClock className="h-4 w-4" />
              Lịch hẹn lấy xe / Tài xế đến đón
            </div>
            <div className="mt-2 grid grid-cols-1 gap-2 text-slate-800 sm:grid-cols-2">
              <div className="rounded-xl bg-white p-3">
                <div className="text-[11px] text-slate-500">Thời điểm lấy xe / đón khách</div>
                <div className="mt-0.5 text-sm font-extrabold text-[#00236f]">
                  {contract.start_datetime
                    ? formatDateTime(contract.start_datetime)
                    : formatDate(contract.start_date)}
                </div>
              </div>
              <div className="rounded-xl bg-white p-3">
                <div className="text-[11px] text-slate-500">Thời điểm trả xe dự kiến</div>
                <div className="mt-0.5 text-sm font-extrabold text-slate-900">
                  {contract.expected_end_datetime
                    ? formatDateTime(contract.expected_end_datetime)
                    : formatDate(contract.expected_end_date)}
                </div>
              </div>
            </div>

            <div className="mt-2.5 space-y-1 text-slate-700">
              <div className="flex items-start gap-1.5 font-semibold text-[#004e5c]">
                <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{formatPickupScheduleSummary(contract)}</span>
              </div>
              {contract.rental_type === "WITH_DRIVER" && (
                <div className="pl-5">
                  Gói dịch vụ: <strong>{CHAUFFEUR_PACKAGE_LABEL[contract.chauffeur_package] || "Có tài xế"}</strong>
                  {contract.dropoff_location ? ` • Điểm đến: ${contract.dropoff_location}` : ""}
                  {contract.overnight_nights > 0 ? ` • Lưu trú qua đêm: ${contract.overnight_nights} đêm` : ""}
                </div>
              )}
              {contract.handover_notes && (
                <div className="mt-1.5 rounded-lg bg-white px-3 py-2 text-slate-700">
                  <strong>Ghi chú từ khách thuê:</strong> {contract.handover_notes}
                </div>
              )}
            </div>
          </div>

          {/* 2. Thông tin khách hàng */}
          <div className="rounded-2xl border border-slate-200 p-4">
            <div className="mb-2.5 flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
                <User className="h-4 w-4 text-[#00236f]" /> Thông tin người thuê xe
              </span>
              {isOwnerOrAdmin && contract.contact_unlocked && contract.rental_type === "SELF_DRIVE" && (
                <button
                  type="button"
                  onClick={handleViewCustomerLicense}
                  className="inline-flex items-center gap-1 rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1 font-semibold text-sky-800 hover:bg-sky-100"
                >
                  <Eye className="h-3.5 w-3.5" /> Xem bằng lái khách
                </button>
              )}
            </div>
            <div className="flex items-center gap-3">
              {contract.customer?.avatar_url ? (
                <img
                  src={contract.customer.avatar_url}
                  alt={contract.customer.full_name}
                  className="h-11 w-11 rounded-full border object-cover"
                />
              ) : (
                <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[#00236f] text-sm font-bold text-white">
                  {(contract.customer?.full_name || "KH").charAt(0).toUpperCase()}
                </div>
              )}
              <div className="space-y-0.5 text-slate-700">
                <div className="text-sm font-bold text-slate-900">{contract.customer?.full_name}</div>
                <div>
                  SĐT: <strong>{contract.customer?.phone}</strong> • CCCD:{" "}
                  <strong>{contract.customer?.id_card}</strong>
                </div>
              </div>
            </div>

            {kycLinks && (kycLinks.license_front_url || kycLinks.license_back_url) && (
              <div className="mt-3 grid grid-cols-1 gap-3 rounded-xl border border-sky-200 bg-sky-50/60 p-3 sm:grid-cols-2">
                {kycLinks.license_front_url && (
                  <div>
                    <img
                      src={kycLinks.license_front_url}
                      alt="Mặt trước GPLX"
                      className="h-28 w-full rounded-lg bg-white object-contain"
                    />
                  </div>
                )}
                {kycLinks.license_back_url && (
                  <div>
                    <img
                      src={kycLinks.license_back_url}
                      alt="Mặt sau GPLX"
                      className="h-28 w-full rounded-lg bg-white object-contain"
                    />
                  </div>
                )}
              </div>
            )}
          </div>

          {/* 3. Bảng chi tiết chi phí & Tiền cọc 30% */}
          <div className="space-y-1.5 rounded-2xl border border-slate-200 bg-slate-50/70 p-4">
            <div className="text-sm font-bold text-slate-900">Chi tiết chi phí & Tiền đặt cọc</div>
            <div className="flex items-start justify-between gap-3 text-slate-600">
              <span className="min-w-0 break-words">Tiền thuê xe cơ bản:</span>
              <strong className="shrink-0 whitespace-nowrap tabular-nums text-slate-900">
                {formatVND(contract.base_rental_fee)}
              </strong>
            </div>
            {contract.driver_fee > 0 && (
              <div className="flex items-start justify-between gap-3 text-slate-600">
                <span className="min-w-0 break-words">Phí phục vụ tài xế:</span>
                <strong className="shrink-0 whitespace-nowrap tabular-nums text-slate-900">
                  {formatVND(contract.driver_fee)}
                </strong>
              </div>
            )}
            {contract.overnight_fee > 0 && (
              <div className="flex items-start justify-between gap-3 text-slate-600">
                <span className="min-w-0 break-words">
                  Phụ phí tài xế nghỉ qua đêm ({contract.overnight_nights} đêm):
                </span>
                <strong className="shrink-0 whitespace-nowrap tabular-nums text-slate-900">
                  {formatVND(contract.overnight_fee)}
                </strong>
              </div>
            )}
            {contract.insurance_fee > 0 && (
              <div className="flex items-start justify-between gap-3 text-slate-600">
                <span className="min-w-0 break-words">Bảo hiểm chuyến đi:</span>
                <strong className="shrink-0 whitespace-nowrap tabular-nums text-slate-900">
                  {formatVND(contract.insurance_fee)}
                </strong>
              </div>
            )}
            {contract.delivery_fee > 0 && (
              <div className="flex items-start justify-between gap-3 text-slate-600">
                <span className="min-w-0 break-words">Phí giao xe tận nơi:</span>
                <strong className="shrink-0 whitespace-nowrap tabular-nums text-slate-900">
                  {formatVND(contract.delivery_fee)}
                </strong>
              </div>
            )}
            {contract.platform_service_fee > 0 && (
              <div className="flex items-start justify-between gap-3 text-slate-600">
                <span className="min-w-0 break-words">Phí dịch vụ hệ thống:</span>
                <strong className="shrink-0 whitespace-nowrap tabular-nums text-slate-900">
                  {formatVND(contract.platform_service_fee)}
                </strong>
              </div>
            )}
            {(contract.duration_discount > 0 || contract.discount_amount > 0) && (
              <div className="flex items-start justify-between gap-3 text-emerald-700">
                <span className="min-w-0 break-words">Ưu đãi / Giảm giá:</span>
                <strong className="shrink-0 whitespace-nowrap tabular-nums">
                  - {formatVND((contract.duration_discount || 0) + (contract.discount_amount || 0))}
                </strong>
              </div>
            )}
            <div className="flex items-start justify-between gap-3 border-t border-slate-200 pt-2 text-sm font-extrabold text-[#00236f]">
              <span className="min-w-0 break-words">Tổng cộng chuyến đi:</span>
              <span className="shrink-0 whitespace-nowrap tabular-nums">
                {formatVND(contract.total_amount)}
              </span>
            </div>
            <div className="flex items-start justify-between gap-3 rounded-xl bg-emerald-50 px-3 py-2 font-bold text-emerald-900">
              <span className="min-w-0 break-words">Tiền đặt cọc giữ xe (30%):</span>
              <span className="shrink-0 whitespace-nowrap tabular-nums">
                {formatVND(contract.deposit_amount)}
              </span>
            </div>
            <div className="flex items-start justify-between gap-3 px-1 text-slate-600">
              <span className="min-w-0 break-words">Phần còn lại thanh toán khi nhận/trả xe:</span>
              <strong className="shrink-0 whitespace-nowrap tabular-nums">
                {formatVND(contract.remaining_amount_on_pickup)}
              </strong>
            </div>
          </div>

          {/* 4. Khu vực Chuyển khoản cọc (cho Khách khi AWAITING_DEPOSIT) & Xem biên lai cọc (cho Chủ xe) */}
          {isCustomer && contract.status === "AWAITING_DEPOSIT" && (
            <div className="space-y-3 rounded-2xl border border-emerald-300 bg-emerald-50/70 p-4">
              <div className="flex items-center gap-2 text-sm font-extrabold text-emerald-900">
                <QrCode className="h-4 w-4" />
                Chủ xe đã chốt lịch! Vui lòng chuyển khoản cọc {formatVND(contract.deposit_amount)}
              </div>
              {paymentInfo && (paymentInfo.bank_account_number || paymentInfo.payment_qr_url) ? (
                <div className="flex flex-wrap items-center gap-4 rounded-xl bg-white p-3">
                  {paymentInfo.payment_qr_url && (
                    <img
                      src={paymentInfo.payment_qr_url}
                      alt="Mã QR nhận cọc"
                      className="h-32 w-32 rounded-lg border object-contain"
                    />
                  )}
                  <div className="space-y-1 text-slate-700">
                    <div>Ngân hàng: <strong>{paymentInfo.bank_name || "Đang cập nhật"}</strong></div>
                    <div>
                      Số tài khoản:{" "}
                      <strong className="font-mono text-sm text-[#00236f]">
                        {paymentInfo.bank_account_number || "—"}
                      </strong>
                    </div>
                    <div>
                      Chủ tài khoản: <strong>{paymentInfo.bank_account_name || paymentInfo.full_name}</strong>
                    </div>
                    <div className="text-[11px] text-slate-500">
                      Nội dung CK: <strong>COC {contract.contract_code}</strong>
                    </div>
                  </div>
                </div>
              ) : (
                <p className="text-slate-700">
                  Bạn có thể nhắn tin với Chủ xe để lấy số tài khoản nhận cọc rồi tải ảnh biên lai xác nhận bên dưới.
                </p>
              )}

              <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 font-bold text-white hover:bg-emerald-700">
                <Upload className="h-4 w-4" />
                {uploadingReceipt ? "Đang tải biên lai..." : "Tải ảnh biên lai đã chuyển khoản cọc"}
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => handleCustomerUploadDeposit(e.target.files?.[0])}
                />
              </label>
            </div>
          )}

          {contract.deposit_proof_image_url && (
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-sm font-bold text-emerald-900">
                  Ảnh biên lai chuyển khoản cọc của khách ({contract.deposit_confirmed ? "Đã xác nhận ✓" : "Chờ chủ xe duyệt"})
                </span>
                <a
                  href={contract.deposit_proof_image_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 font-bold text-[#00236f] hover:underline"
                >
                  <ExternalLink className="h-3.5 w-3.5" /> Phóng to ảnh gốc
                </a>
              </div>
              <img
                src={contract.deposit_proof_image_url}
                alt="Biên lai chuyển khoản cọc"
                className="max-h-72 w-full rounded-xl border bg-white object-contain"
              />
            </div>
          )}

          {/* 5. Thanh nút Phê duyệt trực tiếp cho Chủ xe / Admin */}
          {isOwnerOrAdmin && contract.status === "REQUESTED" && (
            <div className="space-y-3 rounded-2xl border border-purple-200 bg-purple-50/70 p-4">
              <div className="text-sm font-extrabold text-purple-950">
                Bước 1: Kiểm tra giờ lấy xe & Chốt lịch cho khách chuyển cọc
              </div>
              <input
                placeholder="Lời nhắn xác nhận giờ giao xe / đón khách gửi cho khách..."
                className="w-full rounded-xl border border-purple-200 bg-white px-3 py-2 text-xs"
                value={scheduleNote}
                onChange={(e) => setScheduleNote(e.target.value)}
              />
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={handleApproveSchedule}
                  className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-emerald-600 py-2.5 font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
                >
                  <CheckCircle2 className="h-4 w-4" /> Chốt lịch & Mở chuyển cọc cho khách
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => handleReject(false)}
                  className="flex items-center gap-1 rounded-xl border border-rose-200 bg-white px-4 py-2.5 font-bold text-rose-700 hover:bg-rose-50"
                >
                  <XCircle className="h-4 w-4" /> Từ chối
                </button>
              </div>
            </div>
          )}

          {isOwnerOrAdmin &&
            !contract.deposit_confirmed &&
            (contract.status === "DEPOSIT_SUBMITTED" || contract.status === "AWAITING_DEPOSIT") && (
              <div className="space-y-2.5 rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4">
                <div className="text-sm font-extrabold text-emerald-950">
                  Bước 2: Kiểm tra tiền cọc ({formatVND(contract.deposit_amount)}) & Duyệt cho thuê chính thức
                </div>
                {!contract.deposit_proof_image_url && (
                  <p className="text-amber-800">
                    Hiện khách chưa tải ảnh biên lai lên hệ thống (đang chờ khách chuyển cọc). Nếu bạn đã nhận được tiền trực tiếp thì vẫn có thể bấm duyệt ngay bên dưới.
                  </p>
                )}
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={handleConfirmDeposit}
                    className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-emerald-600 py-2.5 font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
                  >
                    <CheckCircle2 className="h-4 w-4" /> Đã nhận đủ cọc • Duyệt cho khách thuê xe
                  </button>
                  {contract.status === "DEPOSIT_SUBMITTED" && (
                    <button
                      type="button"
                      disabled={submitting}
                      onClick={() => handleReject(true)}
                      className="flex items-center gap-1 rounded-xl border border-rose-200 bg-white px-4 py-2.5 font-bold text-rose-700 hover:bg-rose-50"
                    >
                      <XCircle className="h-4 w-4" /> Từ chối biên lai sai
                    </button>
                  )}
                </div>
              </div>
            )}
        </div>
      </div>
    </div>
  );
}
