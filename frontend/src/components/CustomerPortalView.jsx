import { useState } from "react";
import { Car, Clock, Compass, FileText, LogOut, MessageSquare, Save, Upload, User } from "lucide-react";
import { api } from "../api/client";
import { CONTRACT_STATUS_META, RENTAL_TYPE_LABEL, formatDate, formatDateTime, formatVND } from "../utils/format";
import BookingModal from "./BookingModal";
import ChatWidget from "./ChatWidget";
import ContractChatModal from "./ContractChatModal";
import HandoverConfirmModal from "./HandoverConfirmModal";
import LiveRentalTimer from "./LiveRentalTimer";
import MessagesInboxView from "./MessagesInboxView";
import MiotoExplore from "./MiotoExplore";
import VehicleDetailModal from "./VehicleDetailModal";

export default function CustomerPortalView({
  auth,
  vehicles,
  contracts,
  messagesSummary = {},
  onRefresh,
  onProfileUpdated,
  onLogout,
}) {
  const [tab, setTab] = useState("EXPLORE"); // EXPLORE | CONTRACTS | MESSAGES | PROFILE
  const [detailVehicleId, setDetailVehicleId] = useState(null);
  const [bookingTarget, setBookingTarget] = useState(null);
  const [handoverContract, setHandoverContract] = useState(null);
  const [chatContract, setChatContract] = useState(null);
  const [uploadingDepositId, setUploadingDepositId] = useState(null);
  const [actionMsg, setActionMsg] = useState("");

  const customer = auth.customer || {};
  const [profileForm, setProfileForm] = useState({
    full_name: customer.full_name || auth.full_name || "",
    date_of_birth: customer.date_of_birth || "",
    phone: customer.phone || "",
    email: customer.email || "",
    id_card: customer.id_card || "",
    driver_license: customer.driver_license || "",
    address: customer.address || "",
    emergency_contact: customer.emergency_contact || "",
  });
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState("");

  const myContracts = contracts.filter(
    (c) => c.customer_id === customer.id || c.customer?.phone?.trim() === customer.phone?.trim()
  );
  const unreadCount = myContracts.filter((c) => {
    const s = messagesSummary[String(c.id)];
    return s && s.count > 0 && s.last_sender_role !== "CUSTOMER";
  }).length;

  const handleUploadContractDeposit = async (contract, file) => {
    if (!file) return;
    setUploadingDepositId(contract.id);
    setActionMsg("");
    try {
      const { url } = await api.uploadVehicleMedia(file);
      await api.submitDeposit(contract.id, {
        deposit_proof_image_url: url,
        actor_name: profileForm.full_name,
        note: "Khách hàng nộp ảnh biên lai chuyển khoản cọc",
      });
      setActionMsg(`Đã gửi ảnh biên lai cọc cho hợp đồng ${contract.contract_code}!`);
      onRefresh();
    } catch (err) {
      window.alert(err.message);
    } finally {
      setUploadingDepositId(null);
    }
  };

  const handlePolicyCancel = async (c) => {
    try {
      const preview = await api.previewCancellation(c.id, "CUSTOMER");
      const reason = window.prompt(
        `[Chính sách hủy tự động]\n${preview.explanation}\n\nNhập lý do hủy đơn ${c.contract_code} (tối thiểu 3 ký tự):`
      );
      if (!reason || reason.trim().length < 3) return;
      await api.cancelContract(c.id, {
        mode: "IMMEDIATE",
        cancelled_by: "CUSTOMER",
        reason: reason.trim(),
        sender_name: profileForm.full_name,
      });
      setActionMsg(`Đã hủy hợp đồng ${c.contract_code}. Hoàn cọc: ${formatVND(preview.refund_amount)}.`);
      onRefresh();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleStartNegotiateCancel = async (c) => {
    const reason = window.prompt("Nhập lý do bận không thuê nữa để gửi thương lượng cho Tài xế/Chủ xe:");
    if (!reason || reason.trim().length < 3) return;
    try {
      await api.cancelContract(c.id, {
        mode: "NEGOTIATE",
        cancelled_by: "CUSTOMER",
        reason: reason.trim(),
        sender_name: profileForm.full_name,
        proposed_refund_amount: Math.round(c.deposit_amount * 0.5),
      });
      onRefresh();
      setChatContract(c);
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setSaving(true);
    setSaveMsg("");
    try {
      const updated = await api.updateProfile(auth.user_id, {
        ...profileForm,
        date_of_birth: profileForm.date_of_birth || null,
      });
      onProfileUpdated(updated);
      setSaveMsg("Đã lưu hồ sơ khách hàng thành công!");
    } catch (err) {
      setSaveMsg(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex min-h-screen bg-[#faf8ff] text-[#131b2e]">
      {/* Sidebar Khách hàng */}
      <aside className="hidden w-64 flex-col border-r border-slate-200/80 bg-white lg:flex">
        <div className="border-b border-slate-100 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#00236f] text-white">
              <Car className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-extrabold text-[#00236f]">Nhà Xe Chí Tường</div>
              <div className="text-[11px] text-slate-500">Cổng Khách Hàng</div>
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          <button
            onClick={() => setTab("EXPLORE")}
            className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold ${
              tab === "EXPLORE"
                ? "bg-[#00236f] text-white"
                : "text-[#444651] hover:bg-[#f2f3ff]"
            }`}
          >
            <Compass className="h-4 w-4" /> Thuê xe (Tự lái / Có tài xế)
          </button>
          <button
            onClick={() => setTab("CONTRACTS")}
            className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold ${
              tab === "CONTRACTS"
                ? "bg-[#00236f] text-white"
                : "text-[#444651] hover:bg-[#f2f3ff]"
            }`}
          >
            <FileText className="h-4 w-4" /> Hợp đồng của tôi ({myContracts.length})
          </button>
          <button
            onClick={() => setTab("MESSAGES")}
            className={`flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold ${
              tab === "MESSAGES"
                ? "bg-[#00236f] text-white"
                : "text-[#444651] hover:bg-[#f2f3ff]"
            }`}
          >
            <span className="flex items-center gap-3">
              <MessageSquare className="h-4 w-4" /> Tin nhắn Chủ xe
            </span>
            {unreadCount > 0 ? (
              <span className="rounded-full bg-rose-600 px-2 py-0.5 text-[10px] font-bold text-white">
                {unreadCount} mới
              </span>
            ) : (
              <span className="text-xs opacity-70">({myContracts.length})</span>
            )}
          </button>
          <button
            onClick={() => setTab("PROFILE")}
            className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold ${
              tab === "PROFILE"
                ? "bg-[#00236f] text-white"
                : "text-[#444651] hover:bg-[#f2f3ff]"
            }`}
          >
            <User className="h-4 w-4" /> Hồ sơ Khách hàng
          </button>
        </nav>

        <div className="border-t border-slate-100 p-4">
          <button
            onClick={onLogout}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <LogOut className="h-4 w-4" /> Đăng xuất
          </button>
        </div>
      </aside>

      {/* Main */}
      <div className="flex flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200/80 bg-white px-6 py-3.5">
          <div className="flex items-center gap-2 lg:hidden">
            <button
              onClick={() => setTab("EXPLORE")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                tab === "EXPLORE" ? "bg-[#00236f] text-white" : "bg-slate-100"
              }`}
            >
              Thuê xe
            </button>
            <button
              onClick={() => setTab("CONTRACTS")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                tab === "CONTRACTS" ? "bg-[#00236f] text-white" : "bg-slate-100"
              }`}
            >
              Hợp đồng
            </button>
            <button
              onClick={() => setTab("MESSAGES")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                tab === "MESSAGES" ? "bg-[#00236f] text-white" : "bg-slate-100"
              }`}
            >
              Tin nhắn {unreadCount > 0 ? `(${unreadCount})` : ""}
            </button>
            <button
              onClick={() => setTab("PROFILE")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                tab === "PROFILE" ? "bg-[#00236f] text-white" : "bg-slate-100"
              }`}
            >
              Hồ sơ
            </button>
          </div>

          <div className="text-sm font-bold text-[#131b2e]">
            Xin chào, {profileForm.full_name}
          </div>

          <button
            onClick={onLogout}
            className="flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 lg:hidden"
          >
            <LogOut className="h-3.5 w-3.5" /> Đăng xuất
          </button>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6">
          {tab === "EXPLORE" && (
            <MiotoExplore
              vehicles={vehicles}
              onViewDetail={(id) => setDetailVehicleId(id)}
              onBook={(vehicle) =>
                setBookingTarget({
                  vehicle,
                  initialDate: new Date().toISOString().slice(0, 10),
                })
              }
            />
          )}

          {tab === "CONTRACTS" && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
                <h2 className="text-lg font-bold text-[#131b2e]">Hợp đồng & Đơn đặt xe của tôi</h2>
                <p className="text-xs text-slate-500">
                  Theo dõi tiến trình duyệt đơn, chuyển cọc giữ chỗ, biên bản giao nhận 2 bên, bộ đếm giờ chạy và chính sách hoàn cọc minh bạch.
                </p>
                {actionMsg && (
                  <div className="mt-3 rounded-xl bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-800">
                    {actionMsg}
                  </div>
                )}
              </div>

              {myContracts.length === 0 ? (
                <div className="rounded-2xl border border-slate-200/80 bg-white p-6 text-sm text-slate-500">
                  Bạn chưa có đơn đặt xe nào. Hãy chọn xe ở mục Thuê xe để đặt ngay.
                </div>
              ) : (
                <div className="space-y-3">
                  {myContracts.map((c) => {
                    const st = CONTRACT_STATUS_META[c.status] || {
                      label: c.status,
                      cls: "bg-slate-100 text-slate-700",
                    };
                    const canCancelByPolicy = [
                      "REQUESTED",
                      "AWAITING_DEPOSIT",
                      "DEPOSIT_SUBMITTED",
                      "CONFIRMED",
                      "PENDING_HANDOVER",
                      "NEGOTIATING_CANCEL",
                    ].includes(c.status);
                    const canHandover = c.status === "CONFIRMED" || c.status === "PENDING_HANDOVER";

                    return (
                      <div
                        key={c.id}
                        className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono text-xs font-bold text-[#00236f]">
                                {c.contract_code}
                              </span>
                              <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${st.cls}`}>
                                {st.label}
                              </span>
                              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">
                                {RENTAL_TYPE_LABEL[c.rental_type]}
                              </span>
                            </div>
                            <h3 className="mt-1 text-base font-bold text-slate-900">
                              {c.vehicle?.brand} {c.vehicle?.model} ({c.vehicle?.license_plate})
                            </h3>
                            <p className="text-xs text-slate-500">
                              Lịch: {formatDate(c.start_date)} → {formatDate(c.expected_end_date)} &bull; Tổng:{" "}
                              <strong>{formatVND(c.total_amount)}</strong> &bull; Cọc giữ chỗ:{" "}
                              <strong>{formatVND(c.deposit_amount)}</strong> &bull; Trả khi nhận xe:{" "}
                              <strong>{formatVND(c.remaining_amount_on_pickup ?? Math.max(0, c.total_amount - c.deposit_amount))}</strong>
                            </p>
                          </div>

                          {c.status === "ACTIVE" && (
                            <LiveRentalTimer
                              handoverAt={c.actual_handover_at}
                              fallbackStartAt={c.created_at}
                              expectedEndAt={c.expected_end_datetime}
                            />
                          )}
                        </div>

                        {c.status === "REQUESTED" && c.approval_deadline_at && (
                          <div className="mt-2 flex items-center gap-1.5 rounded-xl bg-purple-50 px-3 py-2 text-xs text-purple-800">
                            <Clock className="h-3.5 w-3.5" />
                            Đang chờ chủ xe duyệt trước <strong>{formatDateTime(c.approval_deadline_at)}</strong> (chưa cần chuyển cọc).
                          </div>
                        )}

                        {c.status === "AWAITING_DEPOSIT" && (
                          <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-900">
                            <div className="font-bold">
                              Đơn đã giữ chỗ tạm thời — Vui lòng chuyển cọc {formatVND(c.deposit_amount)}
                              {c.deposit_deadline_at ? ` trước ${formatDateTime(c.deposit_deadline_at)}` : ""}:
                            </div>
                            <label className="mt-2 inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 font-semibold text-white hover:bg-emerald-700">
                              <Upload className="h-3.5 w-3.5" />
                              {uploadingDepositId === c.id ? "Đang tải biên lai..." : "Tải ảnh biên lai đã chuyển cọc"}
                              <input
                                type="file"
                                accept="image/*"
                                className="hidden"
                                onChange={(e) => handleUploadContractDeposit(c, e.target.files?.[0])}
                              />
                            </label>
                          </div>
                        )}

                        {c.rental_type === "WITH_DRIVER" && c.vehicle?.driver_name && (
                          <div className="mt-2 rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-700">
                            Tài xế phụ trách: <strong>{c.vehicle.driver_name}</strong> &bull; SĐT:{" "}
                            <strong className="font-mono">{c.vehicle.driver_phone}</strong>
                          </div>
                        )}

                        {(c.status === "CANCELLED" || c.status === "EXPIRED" || c.status === "REJECTED") && (
                          <div className="mt-2 rounded-xl bg-rose-50 px-3 py-2 text-xs text-rose-700">
                            Lý do kết thúc: {c.cancel_reason || st.label} &bull; Hoàn cọc:{" "}
                            <strong>{formatVND(c.refund_amount)}</strong>
                          </div>
                        )}

                        {/* Actions */}
                        <div className="mt-4 flex flex-wrap gap-2">
                          <button
                            onClick={() => setChatContract(c)}
                            className="flex items-center gap-1.5 rounded-xl bg-[#00236f] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#1e3a8a]"
                          >
                            <MessageSquare className="h-3.5 w-3.5" /> Nhắn tin với Tài xế / Chủ xe
                          </button>

                          {canHandover && (
                            <button
                              onClick={() => setHandoverContract(c)}
                              className="rounded-xl border border-[#00236f] bg-[#f2f3ff] px-3.5 py-2 text-xs font-semibold text-[#00236f] hover:bg-[#e2e7ff]"
                            >
                              {c.customer_handover_confirmed
                                ? "Đã xác nhận nhận xe ✓ (Chờ chủ xe)"
                                : "Xác nhận nhận xe tại chỗ (+ Ảnh)"}
                            </button>
                          )}

                          {canHandover && (
                            <button
                              onClick={() => handleStartNegotiateCancel(c)}
                              className="rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                            >
                              Thương lượng hủy cuốc
                            </button>
                          )}

                          {canCancelByPolicy && (
                            <button
                              onClick={() => handlePolicyCancel(c)}
                              className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                            >
                              Hủy theo chính sách (Xem mức hoàn cọc)
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {tab === "MESSAGES" && (
            <MessagesInboxView
              contracts={myContracts}
              messagesSummary={messagesSummary}
              actorRole="CUSTOMER"
              actorName={profileForm.full_name}
              onRefresh={onRefresh}
            />
          )}

          {tab === "PROFILE" && (
            <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs">
              <h2 className="text-xl font-bold text-[#131b2e]">Hồ sơ Khách hàng</h2>
              <p className="text-xs text-slate-500">
                Thông tin liên lạc đầy đủ phục vụ lập hợp đồng điện tử và xác minh nhận xe tại Nhà Xe Chí Tường.
              </p>

              {saveMsg && (
                <div className="mt-4 rounded-xl bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-800">
                  {saveMsg}
                </div>
              )}

              <form onSubmit={handleSaveProfile} className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Họ và tên *</label>
                  <input
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={profileForm.full_name}
                    onChange={(e) => setProfileForm({ ...profileForm, full_name: e.target.value })}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Ngày tháng năm sinh</label>
                  <input
                    type="date"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={profileForm.date_of_birth}
                    onChange={(e) => setProfileForm({ ...profileForm, date_of_birth: e.target.value })}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Số điện thoại *</label>
                  <input
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={profileForm.phone}
                    onChange={(e) => setProfileForm({ ...profileForm, phone: e.target.value })}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Email liên hệ</label>
                  <input
                    type="email"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={profileForm.email}
                    onChange={(e) => setProfileForm({ ...profileForm, email: e.target.value })}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Số CCCD / CMND *</label>
                  <input
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={profileForm.id_card}
                    onChange={(e) => setProfileForm({ ...profileForm, id_card: e.target.value })}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Số Giấy phép lái xe (GPLX)</label>
                  <input
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={profileForm.driver_license}
                    onChange={(e) =>
                      setProfileForm({ ...profileForm, driver_license: e.target.value })
                    }
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Địa chỉ thường trú / Giao nhận xe</label>
                  <input
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={profileForm.address}
                    onChange={(e) => setProfileForm({ ...profileForm, address: e.target.value })}
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Liên hệ khẩn cấp (Họ tên & SĐT người thân)</label>
                  <input
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={profileForm.emergency_contact}
                    onChange={(e) =>
                      setProfileForm({ ...profileForm, emergency_contact: e.target.value })
                    }
                  />
                </div>

                <div className="sm:col-span-2 flex justify-end">
                  <button
                    type="submit"
                    disabled={saving}
                    className="flex items-center gap-2 rounded-xl bg-[#00236f] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#1e3a8a]"
                  >
                    <Save className="h-4 w-4" />
                    {saving ? "Đang lưu..." : "Lưu hồ sơ khách hàng"}
                  </button>
                </div>
              </form>
            </div>
          )}
        </main>
      </div>

      {detailVehicleId && (
        <VehicleDetailModal
          vehicleId={detailVehicleId}
          onClose={() => setDetailVehicleId(null)}
          onBook={(vehicle) => {
            setDetailVehicleId(null);
            setBookingTarget({
              vehicle,
              initialDate: new Date().toISOString().slice(0, 10),
            });
          }}
        />
      )}

      {bookingTarget && (
        <BookingModal
          vehicle={bookingTarget.vehicle}
          initialDate={bookingTarget.initialDate}
          defaultCustomer={profileForm}
          isCustomerMode={true}
          onClose={() => setBookingTarget(null)}
          onSuccess={() => {
            setBookingTarget(null);
            onRefresh();
            setTab("CONTRACTS");
          }}
        />
      )}

      {handoverContract && (
        <HandoverConfirmModal
          contract={handoverContract}
          actorRole="CUSTOMER"
          onClose={() => setHandoverContract(null)}
          onSuccess={() => {
            setHandoverContract(null);
            onRefresh();
          }}
        />
      )}

      {chatContract && (
        <ContractChatModal
          contract={chatContract}
          actorRole="CUSTOMER"
          actorName={profileForm.full_name}
          onClose={() => setChatContract(null)}
          onUpdated={onRefresh}
        />
      )}

      <ChatWidget />
    </div>
  );
}
