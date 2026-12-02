import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CalendarPlus,
  Car,
  Clock,
  Compass,
  ExternalLink,
  Eye,
  FileText,
  Lock,
  LogOut,
  MapPin,
  MessageSquare,
  Phone,
  QrCode,
  Save,
  ShieldAlert,
  ShieldCheck,
  Star,
  Upload,
  User,
} from "lucide-react";
import { api } from "../api/client";
import {
  CHAUFFEUR_PACKAGE_LABEL,
  CONTRACT_STATUS_META,
  INCIDENT_STATUS_META,
  INCIDENT_TYPE_META,
  LICENSE_CLASS_OPTIONS_2024,
  LICENSE_STATUS_META,
  RENTAL_TYPE_LABEL,
  formatDate,
  formatDateTime,
  formatPickupScheduleSummary,
  formatVND,
  formatVehicleName,
} from "../utils/format";
import BookingModal from "./BookingModal";
import ChatWidget from "./ChatWidget";
import ContractChatModal from "./ContractChatModal";
import ContractDetailModal from "./ContractDetailModal";
import DirectAdminChatView from "./DirectAdminChatView";
import HandoverConfirmModal from "./HandoverConfirmModal";
import IncidentReportModal from "./IncidentReportModal";
import LiveRentalTimer from "./LiveRentalTimer";
import MessagesInboxView from "./MessagesInboxView";
import MiotoExplore from "./MiotoExplore";
import NotificationBell from "./NotificationBell";
import TripExtensionModal from "./TripExtensionModal";
import TwoWayReviewModal from "./TwoWayReviewModal";
import VehicleDetailModal from "./VehicleDetailModal";

export default function CustomerPortalView({
  auth,
  vehicles,
  contracts,
  messagesSummary = {},
  directUnreadCount = 0,
  notificationsInbox = null,
  onDirectUnreadChange,
  onRefresh,
  onProfileUpdated,
  onLogout,
}) {
  const [tab, setTabState] = useState(() => {
    try {
      return sessionStorage.getItem("chituong_customer_tab") || "EXPLORE";
    } catch {
      return "EXPLORE";
    }
  });
  const setTab = (nextTab) => {
    setTabState(nextTab);
    try {
      sessionStorage.setItem("chituong_customer_tab", nextTab);
    } catch {
      // ignore storage errors
    }
  };
  const [detailVehicleId, setDetailVehicleId] = useState(null);
  const [bookingTarget, setBookingTarget] = useState(null);
  const [handoverContract, setHandoverContract] = useState(null);
  const [chatContract, setChatContract] = useState(null);
  const [extensionContract, setExtensionContract] = useState(null);
  const [reviewContract, setReviewContract] = useState(null);
  const [incidentContract, setIncidentContract] = useState(null);
  const [detailContract, setDetailContract] = useState(null);
  const [adminUnreadCount, setAdminUnreadCount] = useState(directUnreadCount || 0);
  const [kycSignedLinks, setKycSignedLinks] = useState(null);
  const [uploadingDepositId, setUploadingDepositId] = useState(null);
  const [uploadingLicense, setUploadingLicense] = useState(false);
  const [uploadingAvatar, setUploadingAvatar] = useState(false);
  const [showLicenseForm, setShowLicenseForm] = useState(false);
  const [licensePreviews, setLicensePreviews] = useState({ front: "", back: "" });
  const [actionMsg, setActionMsg] = useState("");

  const customer = auth.customer || {};
  const currentAvatar = customer.avatar_url || auth.avatar_url || "";
  const [profileForm, setProfileForm] = useState({
    full_name: customer.full_name || auth.full_name || "",
    avatar_url: currentAvatar,
    date_of_birth: customer.date_of_birth || "",
    phone: customer.phone || "",
    email: customer.email || "",
    id_card: customer.id_card || "",
    driver_license: customer.driver_license || "",
    license_class: customer.license_class || "B",
    license_front_url: customer.license_front_url || "",
    license_back_url: customer.license_back_url || "",
    address: customer.address || "",
    emergency_contact: customer.emergency_contact || "",
  });
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState("");

  const syncFreshProfile = () => {
    if (!auth?.user_id) return;
    api
      .getProfile(auth.user_id)
      .then((fresh) => {
        if (
          fresh?.customer &&
          (fresh.customer.license_status !== customer.license_status ||
            fresh.customer.license_class !== customer.license_class ||
            fresh.customer.avatar_url !== customer.avatar_url)
        ) {
          onProfileUpdated(fresh);
        }
      })
      .catch(() => {});
  };

  useEffect(() => {
    const latestAvatar = customer.avatar_url || auth?.avatar_url || "";
    if (latestAvatar) {
      setProfileForm((prev) =>
        prev.avatar_url === latestAvatar ? prev : { ...prev, avatar_url: latestAvatar }
      );
    }
  }, [customer.avatar_url, auth?.avatar_url]);

  useEffect(() => {
    setAdminUnreadCount(directUnreadCount || 0);
  }, [directUnreadCount]);

  const publicVehicles = vehicles.filter(
    (v) => !v.listing_status || v.listing_status === "APPROVED"
  );

  const myContracts = contracts.filter(
    (c) => c.customer_id === customer.id || c.customer?.phone?.trim() === customer.phone?.trim()
  );
  const unreadCount = myContracts.filter((c) => {
    const s = messagesSummary[String(c.id)];
    return s && s.count > 0 && s.last_sender_role !== "CUSTOMER";
  }).length;

  const licenseStatus = customer.license_status || "UNSUBMITTED";
  const licenseBadge = LICENSE_STATUS_META[licenseStatus] || LICENSE_STATUS_META.UNSUBMITTED;

  const handleUploadLicensePhoto = async (side, file) => {
    if (!file) return;
    setUploadingLicense(true);
    setSaveMsg("");
    try {
      let uploaded;
      try {
        uploaded = await api.uploadPrivateKycDocument(file);
      } catch {
        uploaded = await api.uploadVehicleMedia(file);
      }
      setProfileForm((prev) => ({
        ...prev,
        [side === "FRONT" ? "license_front_url" : "license_back_url"]: uploaded.url,
      }));
      setLicensePreviews((prev) => ({
        ...prev,
        [side === "FRONT" ? "front" : "back"]: uploaded.previewUrl || uploaded.url,
      }));
      setSaveMsg(
        side === "FRONT"
          ? "Đã tải xong ảnh mặt trước bằng lái. Nhấn 'Gửi hồ sơ bằng lái chờ xác thực' để hoàn tất!"
          : "Đã tải xong ảnh mặt sau bằng lái."
      );
    } catch (err) {
      setSaveMsg(err.message);
    } finally {
      setUploadingLicense(false);
    }
  };

  const handleUploadAvatar = async (file) => {
    if (!file) return;
    setUploadingAvatar(true);
    setSaveMsg("");
    try {
      const uploaded = await api.uploadVehicleMedia(file);
      setProfileForm((prev) => ({ ...prev, avatar_url: uploaded.url }));
      if (auth?.user_id) {
        const fresh = await api.updateAvatar(auth.user_id, uploaded.url);
        onProfileUpdated(fresh);
      }
      onRefresh?.();
      setSaveMsg("✓ Đã lưu ảnh đại diện mới thành công (tự động đồng bộ trên toàn hệ thống)!");
    } catch (err) {
      setSaveMsg(err.message);
    } finally {
      setUploadingAvatar(false);
    }
  };

  const handleOpenMyKycSignedLinks = async () => {
    if (!customer.id) return;
    try {
      const links = await api.getCustomerKycSignedUrls(customer.id);
      setKycSignedLinks(links);
    } catch (err) {
      setSaveMsg(err.message);
    }
  };

  const handleSubmitLicenseVerification = async () => {
    if (!customer.id) return;
    if (!profileForm.driver_license || !profileForm.license_front_url) {
      setSaveMsg("Vui lòng nhập Số GPLX và tải lên ít nhất Ảnh mặt trước GPLX trước khi gửi duyệt.");
      return;
    }
    setSaving(true);
    setSaveMsg("");
    try {
      await api.submitCustomerLicense(customer.id, {
        driver_license: profileForm.driver_license,
        license_class: profileForm.license_class || "B",
        license_front_url: profileForm.license_front_url,
        license_back_url: profileForm.license_back_url || null,
      });
      const refreshed = await api.getProfile(auth.user_id);
      onProfileUpdated(refreshed);
      setSaveMsg("Đã gửi hồ sơ GPLX chờ Admin xác thực thành công!");
    } catch (err) {
      setSaveMsg(err.message);
    } finally {
      setSaving(false);
    }
  };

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
      <aside className="hidden w-64 flex-col border-r border-slate-200/80 bg-white lg:flex">
        <div className="border-b border-slate-100 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#00236f] text-white">
              <Car className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-extrabold text-[#00236f]">Bãi Xe Chí Tường</div>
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
            onClick={() => setTab("ADMIN_MESSAGES")}
            className={`flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold ${
              tab === "ADMIN_MESSAGES"
                ? "bg-[#00236f] text-white"
                : "text-[#444651] hover:bg-[#f2f3ff]"
            }`}
          >
            <span className="flex items-center gap-3">
              <ShieldCheck className="h-4 w-4" /> Tin nhắn từ Admin
            </span>
            {adminUnreadCount > 0 && (
              <span className="rounded-full bg-rose-600 px-2 py-0.5 text-[10px] font-bold text-white">
                {adminUnreadCount} mới
              </span>
            )}
          </button>
          <button
            onClick={() => setTab("PROFILE")}
            className={`flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold ${
              tab === "PROFILE"
                ? "bg-[#00236f] text-white"
                : "text-[#444651] hover:bg-[#f2f3ff]"
            }`}
          >
            <span className="flex items-center gap-3">
              <User className="h-4 w-4" /> Hồ sơ & Xác thực GPLX
            </span>
            {licenseStatus !== "VERIFIED" && (
              <span className="h-2 w-2 rounded-full bg-amber-500" title="GPLX chưa xác thực" />
            )}
          </button>
        </nav>

        <div className="m-3 space-y-2.5 rounded-2xl bg-[#f2f3ff] p-3.5 text-xs">
          <div className="flex items-center gap-2.5">
            {profileForm.avatar_url ? (
              <img
                src={profileForm.avatar_url}
                alt={profileForm.full_name}
                className="h-9 w-9 shrink-0 rounded-full border border-slate-200 object-cover"
              />
            ) : (
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#00236f] text-xs font-bold text-white">
                {(profileForm.full_name || "K").charAt(0).toUpperCase()}
              </div>
            )}
            <div className="min-w-0">
              <div className="truncate font-bold text-[#131b2e]">{profileForm.full_name}</div>
              <div className="truncate font-mono text-[11px] text-slate-500">
                @{auth?.username || "khach"}
              </div>
            </div>
          </div>
          <button
            onClick={onLogout}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <LogOut className="h-4 w-4" /> Đăng xuất
          </button>
        </div>
      </aside>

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
              Chủ xe {unreadCount > 0 ? `(${unreadCount})` : ""}
            </button>
            <button
              onClick={() => setTab("ADMIN_MESSAGES")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                tab === "ADMIN_MESSAGES" ? "bg-[#00236f] text-white" : "bg-slate-100"
              }`}
            >
              Admin {adminUnreadCount > 0 ? `(${adminUnreadCount})` : ""}
            </button>
            <button
              onClick={() => setTab("PROFILE")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                tab === "PROFILE" ? "bg-[#00236f] text-white" : "bg-slate-100"
              }`}
            >
              Hồ sơ & GPLX
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 text-sm font-bold text-[#131b2e]">
            {profileForm.avatar_url ? (
              <img
                src={profileForm.avatar_url}
                alt={profileForm.full_name}
                className="h-8 w-8 rounded-full border border-slate-200 object-cover"
              />
            ) : (
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#00236f] text-xs font-bold text-white">
                {(profileForm.full_name || "K").charAt(0).toUpperCase()}
              </div>
            )}
            <div className="leading-tight">
              <div>Xin chào, {profileForm.full_name}</div>
              {auth?.username && (
                <div className="font-mono text-[11px] font-semibold text-slate-500">
                  @{auth.username}
                </div>
              )}
            </div>
            <button
              type="button"
              onClick={() => setTab("PROFILE")}
              className={`whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${licenseBadge.cls}`}
            >
              GPLX: {licenseBadge.label}
              {customer.license_class ? ` (${customer.license_class})` : ""}
            </button>
          </div>

          <div className="flex items-center gap-2">
            <NotificationBell
              role="CUSTOMER"
              recipientId={customer.id}
              externalInbox={notificationsInbox}
              onInboxLoaded={(items) => {
                const list = Array.isArray(items) ? items : [];
                if (
                  customer.license_status === "PENDING" &&
                  list.some((n) => n.category === "LICENSE" && !n.is_read)
                ) {
                  syncFreshProfile();
                }
              }}
            />
            <button
              onClick={onLogout}
              className="flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 lg:hidden"
            >
              <LogOut className="h-3.5 w-3.5" /> Đăng xuất
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6">
          {tab === "EXPLORE" && (
            <div className="space-y-4">
              {licenseStatus !== "VERIFIED" && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
                  <div className="flex items-center gap-2">
                    <ShieldAlert className="h-4 w-4 shrink-0 text-amber-600" />
                    <span>
                      <strong>Lưu ý đặt xe Tự lái:</strong> GPLX của bạn đang ở trạng thái{" "}
                      <strong>{licenseBadge.label}</strong>
                      {customer.license_reject_reason ? ` (${customer.license_reject_reason})` : ""}. Bạn vẫn đặt được xe <strong>Có tài xế</strong>, hoặc xác thực GPLX để thuê xe Tự lái.
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setTab("PROFILE")}
                    className="rounded-xl bg-amber-600 px-3 py-1.5 font-bold text-white hover:bg-amber-700"
                  >
                    Xác thực GPLX ngay
                  </button>
                </div>
              )}

              <MiotoExplore
                vehicles={publicVehicles}
                contracts={contracts}
                onViewDetail={(id) => setDetailVehicleId(id)}
                onBook={(vehicle) =>
                  setBookingTarget({
                    vehicle,
                    initialDate: new Date().toISOString().slice(0, 10),
                  })
                }
              />
            </div>
          )}

          {tab === "CONTRACTS" && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
                <h2 className="text-lg font-bold text-[#131b2e]">Hợp đồng & Đơn đặt xe của tôi</h2>
                <p className="text-xs text-slate-500">
                  Theo dõi duyệt đơn, chuyển cọc, bàn giao 2 bên, gia hạn chuyến đi khi đang chạy và đánh giá 2 chiều sau khi hoàn tất.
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
                    const hasCustomerReviewed = (c.reviews || []).some(
                      (r) => r.reviewer_role === "CUSTOMER"
                    );
                    const pendingExt = (c.extensions || []).find((e) => e.status === "PENDING");

                    return (
                      <div
                        key={c.id}
                        className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="whitespace-nowrap font-mono text-xs font-bold text-[#00236f]">
                                {c.contract_code}
                              </span>
                              <span className={`whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${st.cls}`}>
                                {st.label}
                              </span>
                              <span className="whitespace-nowrap rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">
                                {RENTAL_TYPE_LABEL[c.rental_type]}
                              </span>
                            </div>
                            <h3 className="mt-1 text-base font-bold text-slate-900">
                              {formatVehicleName(c.vehicle?.brand, c.vehicle?.model)} ({c.vehicle?.license_plate})
                            </h3>
                            <p className="text-xs text-slate-500">
                              Lịch: {formatDate(c.start_date)} → {formatDate(c.expected_end_date)} &bull; Tổng:{" "}
                              <strong>{formatVND(c.total_amount)}</strong> &bull; Cọc:{" "}
                              <strong>{formatVND(c.deposit_amount)}</strong>
                            </p>
                            <p className="mt-1 text-xs font-semibold text-[#00236f]">
                              ⏰ {formatPickupScheduleSummary(c)}
                            </p>
                            {c.rental_type === "WITH_DRIVER" && (
                              <p className="mt-1 text-xs font-medium text-[#004e5c]">
                                Gói: <strong>{CHAUFFEUR_PACKAGE_LABEL[c.chauffeur_package] || "Có tài xế"}</strong>
                                {c.pickup_location ? ` • Đón: ${c.pickup_location}` : ""}
                                {c.dropoff_location ? ` → Đến: ${c.dropoff_location}` : ""}
                                {c.overnight_nights > 0 ? ` • Lưu trú: ${c.overnight_nights} đêm` : ""}
                              </p>
                            )}
                            {c.contact_unlocked ? (
                              <div className="mt-1.5 flex flex-wrap items-center gap-3 text-xs text-emerald-800">
                                <span className="inline-flex items-center gap-1 font-semibold">
                                  <Phone className="h-3.5 w-3.5" />
                                  Chủ xe / Tài xế: {c.vehicle?.driver_name || c.vehicle?.owner_name || "Nhà xe"} ({c.vehicle?.driver_phone || "Đang cập nhật"})
                                </span>
                                {c.vehicle?.vehicle_address && (
                                  <span className="inline-flex items-center gap-1">
                                    <MapPin className="h-3.5 w-3.5" />
                                    Điểm nhận xe: <strong>{c.vehicle.vehicle_address}</strong>
                                  </span>
                                )}
                              </div>
                            ) : (
                              <div className="mt-1.5 flex items-center gap-1.5 text-[11px] text-slate-500">
                                <Lock className="h-3 w-3 text-slate-400" />
                                Số điện thoại chủ xe và địa chỉ nhận xe chi tiết sẽ mở hiển thị ngay sau khi đơn được xác nhận tiền cọc.
                              </div>
                            )}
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
                            Đang chờ chủ xe duyệt trước <strong>{formatDateTime(c.approval_deadline_at)}</strong>.
                          </div>
                        )}

                        {c.status === "AWAITING_DEPOSIT" && (
                          <div className="mt-3 rounded-xl border border-emerald-300 bg-emerald-50/70 p-3.5 text-xs text-emerald-950">
                            <div className="font-extrabold">
                              ✓ Chủ xe đã chốt lịch giao xe / đón khách! Vui lòng chuyển khoản cọc{" "}
                              {formatVND(c.deposit_amount)}
                              {c.deposit_deadline_at ? ` trước ${formatDateTime(c.deposit_deadline_at)}` : ""}:
                            </div>
                            <div className="mt-2 flex flex-wrap gap-2">
                              <button
                                type="button"
                                onClick={() => setDetailContract(c)}
                                className="inline-flex items-center gap-1.5 rounded-xl bg-[#00236f] px-3.5 py-2 font-bold text-white hover:bg-[#1e3a8a]"
                              >
                                <QrCode className="h-3.5 w-3.5" /> Xem số tài khoản / Mã QR Chủ xe & Nộp biên lai
                              </button>
                              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 font-semibold text-white hover:bg-emerald-700">
                                <Upload className="h-3.5 w-3.5" />
                                {uploadingDepositId === c.id ? "Đang tải..." : "Tải nhanh ảnh biên lai cọc"}
                                <input
                                  type="file"
                                  accept="image/*"
                                  className="hidden"
                                  onChange={(e) => handleUploadContractDeposit(c, e.target.files?.[0])}
                                />
                              </label>
                            </div>
                          </div>
                        )}

                        {pendingExt && (
                          <div className="mt-2 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs text-indigo-900">
                            Đang chờ chủ xe duyệt gia hạn đến <strong>{formatDateTime(pendingExt.requested_end_datetime)}</strong> (+{formatVND(pendingExt.additional_amount)}).
                          </div>
                        )}

                        {c.reviews?.length > 0 && (
                          <div className="mt-3 space-y-1.5 rounded-xl bg-slate-50 p-3 text-xs">
                            <div className="font-bold text-slate-700">Đánh giá hai chiều của chuyến đi:</div>
                            {c.reviews.map((rv) => (
                              <div key={rv.id} className="flex items-center justify-between text-slate-600">
                                <span>
                                  <strong>{rv.reviewer_role === "CUSTOMER" ? "Bạn đánh giá Xe/Chủ xe" : "Chủ xe đánh giá bạn"}:</strong>{" "}
                                  {rv.comment}
                                </span>
                                <span className="font-bold text-amber-500">{rv.rating} ★</span>
                              </div>
                            ))}
                          </div>
                        )}

                        {(c.status === "CANCELLED" || c.status === "EXPIRED" || c.status === "REJECTED") && (
                          <div className="mt-2 rounded-xl bg-rose-50 px-3 py-2 text-xs text-rose-700">
                            Lý do kết thúc: {c.cancel_reason || st.label} &bull; Hoàn cọc:{" "}
                            <strong>{formatVND(c.refund_amount)}</strong>
                          </div>
                        )}

                        <div className="mt-4 flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => setDetailContract(c)}
                            className="flex items-center gap-1.5 rounded-xl border border-[#00236f] bg-white px-3.5 py-2 text-xs font-bold text-[#00236f] hover:bg-[#f2f3ff]"
                          >
                            <Eye className="h-3.5 w-3.5" /> Xem chi tiết đơn
                          </button>

                          <button
                            onClick={() => setChatContract(c)}
                            className="flex items-center gap-1.5 rounded-xl bg-[#00236f] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#1e3a8a]"
                          >
                            <MessageSquare className="h-3.5 w-3.5" /> Nhắn tin với Chủ xe
                          </button>

                          {canHandover && (
                            <>
                              <button
                                onClick={() => setHandoverContract(c)}
                                className="rounded-xl border border-[#00236f] bg-[#f2f3ff] px-3.5 py-2 text-xs font-semibold text-[#00236f] hover:bg-[#e2e7ff]"
                              >
                                {c.customer_handover_confirmed
                                  ? "Đã xác nhận nhận xe ✓ (Chờ chủ xe)"
                                  : "Xác nhận nhận xe tại chỗ (+ Ảnh)"}
                              </button>
                              <button
                                onClick={() => handleStartNegotiateCancel(c)}
                                className="rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                              >
                                Thương lượng hủy cuốc
                              </button>
                            </>
                          )}

                          {canCancelByPolicy && (
                            <button
                              onClick={() => handlePolicyCancel(c)}
                              className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                            >
                              Hủy theo chính sách
                            </button>
                          )}

                          {c.status === "ACTIVE" && !pendingExt && (
                            <button
                              onClick={() => setExtensionContract(c)}
                              className="flex items-center gap-1.5 rounded-xl border border-indigo-300 bg-indigo-50 px-3.5 py-2 text-xs font-bold text-[#00236f] hover:bg-indigo-100"
                            >
                              <CalendarPlus className="h-3.5 w-3.5" /> Gia hạn chuyến đi
                            </button>
                          )}

                          {c.status === "COMPLETED" && !hasCustomerReviewed && (
                            <button
                              onClick={() => setReviewContract(c)}
                              className="flex items-center gap-1.5 rounded-xl bg-amber-500 px-3.5 py-2 text-xs font-bold text-white hover:bg-amber-600"
                            >
                              <Star className="h-3.5 w-3.5" /> Đánh giá Xe & Chủ xe
                            </button>
                          )}

                          {["CONFIRMED", "PENDING_HANDOVER", "NEGOTIATING_CANCEL", "ACTIVE", "COMPLETED", "CANCELLED"].includes(
                            c.status
                          ) && (
                            <button
                              onClick={() => setIncidentContract(c)}
                              className="flex items-center gap-1.5 rounded-xl border border-rose-200 bg-white px-3.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                            >
                              <AlertTriangle className="h-3.5 w-3.5" />
                              Sự cố / Khiếu nại {c.incidents?.length ? `(${c.incidents.length})` : ""}
                            </button>
                          )}
                        </div>

                        {c.incidents?.length > 0 && (
                          <div className="mt-3 space-y-1.5 rounded-xl border border-rose-100 bg-rose-50/40 p-3 text-xs">
                            {c.incidents.map((inc) => (
                              <div key={inc.id} className="flex flex-wrap items-center justify-between gap-2">
                                <span>
                                  <strong>{INCIDENT_TYPE_META[inc.incident_type] || "Sự cố"}:</strong> {inc.description}
                                  {inc.admin_resolution_note && (
                                    <span className="ml-1 font-semibold text-emerald-800">
                                      • Kết luận BQT: {inc.admin_resolution_note}
                                    </span>
                                  )}
                                </span>
                                <span
                                  className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                                    INCIDENT_STATUS_META[inc.status]?.cls || "bg-white"
                                  }`}
                                >
                                  {INCIDENT_STATUS_META[inc.status]?.label || "Đang xử lý"}
                                </span>
                              </div>
                            ))}
                          </div>
                        )}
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

          {tab === "ADMIN_MESSAGES" && (
            <DirectAdminChatView
              mode="USER"
              currentUser={auth}
              onUnreadChanged={(cnt) => {
                setAdminUnreadCount(cnt);
                onDirectUnreadChange?.(cnt);
              }}
            />
          )}

          {tab === "PROFILE" && (
            <div className="space-y-5">
              {/* Khối Xác thực GPLX theo Luật 2024 */}
              <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="flex items-center gap-2 text-lg font-bold text-[#131b2e]">
                      <ShieldCheck className="h-5 w-5 text-emerald-600" />
                      Xác thực Giấy phép lái xe (GPLX) — Luật TTATGTĐB 2024
                    </h2>
                    <p className="text-xs text-slate-500">
                      Bắt buộc xác thực GPLX trước khi đặt xe <strong>Tự lái</strong>. Thuê xe Có tài xế không cần GPLX.
                    </p>
                  </div>
                  <span className={`whitespace-nowrap rounded-full border px-3 py-1 text-xs font-bold ${licenseBadge.cls}`}>
                    {licenseBadge.label}
                  </span>
                </div>

                {customer.license_status === "REJECTED" && customer.license_reject_reason && (
                  <div className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-semibold text-rose-700">
                    Lý do Admin từ chối: {customer.license_reject_reason}
                  </div>
                )}

                {licenseStatus === "VERIFIED" && !showLicenseForm ? (
                  <div className="mt-4 rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-900">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="text-sm font-extrabold text-emerald-900">
                          ✓ Bằng lái xe hạng {customer.license_class || "B"} đã được xác thực thành công!
                        </div>
                        <p className="mt-1 text-emerald-800">
                          Số GPLX: <strong className="font-mono">{customer.driver_license || profileForm.driver_license}</strong> &bull; Bạn đã đủ điều kiện đặt mọi dòng xe Tự lái và Có tài xế trên Bãi Xe Chí Tường.
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {(customer.license_front_url || profileForm.license_front_url) && (
                          <button
                            type="button"
                            onClick={handleOpenMyKycSignedLinks}
                            className="rounded-xl border border-emerald-300 bg-white px-3.5 py-2 font-bold text-emerald-800 hover:bg-emerald-100"
                          >
                            Xem lại ảnh bằng lái (Link 5p)
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => setShowLicenseForm(true)}
                          className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          Cập nhật bằng lái mới
                        </button>
                      </div>
                    </div>

                    {kycSignedLinks && (kycSignedLinks.license_front_url || kycSignedLinks.license_back_url) && (
                      <div className="mt-3 rounded-xl border border-sky-200 bg-white p-3 text-xs text-sky-900">
                        <div className="font-bold">
                          Ảnh bằng lái trong kho bảo mật (đường dẫn tự động hết hạn sau {Math.round((kycSignedLinks.expires_in_seconds || 300) / 60)} phút):
                        </div>
                        <div className="mt-2.5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                          {kycSignedLinks.license_front_url && (
                            <div className="space-y-1.5 rounded-xl border border-slate-200 bg-slate-50 p-2">
                              <img
                                src={kycSignedLinks.license_front_url}
                                alt="Mặt trước bằng lái"
                                className="h-36 w-full rounded-lg bg-white object-contain"
                              />
                              <a
                                href={kycSignedLinks.license_front_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 font-bold text-[#00236f] hover:underline"
                              >
                                <ExternalLink className="h-3.5 w-3.5" /> Mở ảnh mặt trước ở tab mới
                              </a>
                            </div>
                          )}
                          {kycSignedLinks.license_back_url && (
                            <div className="space-y-1.5 rounded-xl border border-slate-200 bg-slate-50 p-2">
                              <img
                                src={kycSignedLinks.license_back_url}
                                alt="Mặt sau bằng lái"
                                className="h-36 w-full rounded-lg bg-white object-contain"
                              />
                              <a
                                href={kycSignedLinks.license_back_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 font-bold text-[#00236f] hover:underline"
                              >
                                <ExternalLink className="h-3.5 w-3.5" /> Mở ảnh mặt sau ở tab mới
                              </a>
                            </div>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <>
                    <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-600">
                          Số GPLX (12 chữ số) *
                        </label>
                        <input
                          placeholder="VD: 790123456789"
                          className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                          value={profileForm.driver_license}
                          onChange={(e) =>
                            setProfileForm({ ...profileForm, driver_license: e.target.value })
                          }
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-600">
                          Hạng GPLX theo Luật 2024 (hiệu lực 01/01/2025) *
                        </label>
                        <select
                          className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                          value={profileForm.license_class}
                          onChange={(e) =>
                            setProfileForm({ ...profileForm, license_class: e.target.value })
                          }
                        >
                          {LICENSE_CLASS_OPTIONS_2024.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div>
                        <label className="mb-1 flex items-center gap-1 text-xs font-semibold text-slate-600">
                          <Upload className="h-3.5 w-3.5" /> Ảnh mặt trước GPLX *
                          {uploadingLicense && <span className="text-blue-600">(Đang tải...)</span>}
                        </label>
                        <input
                          type="file"
                          accept="image/*"
                          onChange={(e) => handleUploadLicensePhoto("FRONT", e.target.files?.[0])}
                          className="w-full rounded-xl border border-dashed border-slate-300 p-2 text-xs"
                        />
                        {(licensePreviews.front ||
                          (profileForm.license_front_url &&
                            (profileForm.license_front_url.startsWith("data:image/") ||
                              profileForm.license_front_url.startsWith("http")))) && (
                          <img
                            src={licensePreviews.front || profileForm.license_front_url}
                            alt="Xem trước mặt trước bằng lái"
                            className="mt-2 h-28 rounded-xl border bg-slate-50 object-contain"
                          />
                        )}
                        {profileForm.license_front_url && (
                          <div className="mt-1.5 text-xs font-semibold text-emerald-700">
                            ✓ Đã đính kèm ảnh mặt trước bằng lái
                          </div>
                        )}
                      </div>

                      <div>
                        <label className="mb-1 flex items-center gap-1 text-xs font-semibold text-slate-600">
                          <Upload className="h-3.5 w-3.5" /> Ảnh mặt sau bằng lái (Tùy chọn)
                        </label>
                        <input
                          type="file"
                          accept="image/*"
                          onChange={(e) => handleUploadLicensePhoto("BACK", e.target.files?.[0])}
                          className="w-full rounded-xl border border-dashed border-slate-300 p-2 text-xs"
                        />
                        {(licensePreviews.back ||
                          (profileForm.license_back_url &&
                            (profileForm.license_back_url.startsWith("data:image/") ||
                              profileForm.license_back_url.startsWith("http")))) && (
                          <img
                            src={licensePreviews.back || profileForm.license_back_url}
                            alt="Xem trước mặt sau bằng lái"
                            className="mt-2 h-28 rounded-xl border bg-slate-50 object-contain"
                          />
                        )}
                        {profileForm.license_back_url && (
                          <div className="mt-1.5 text-xs font-semibold text-emerald-700">
                            ✓ Đã đính kèm ảnh mặt sau bằng lái
                          </div>
                        )}
                      </div>
                    </div>

                    {kycSignedLinks && (kycSignedLinks.license_front_url || kycSignedLinks.license_back_url) && (
                      <div className="mt-3 rounded-xl border border-sky-200 bg-sky-50/70 p-3 text-xs text-sky-900">
                        <div className="font-bold">
                          Ảnh bằng lái trong kho bảo mật (đường dẫn tự động hết hạn sau {Math.round((kycSignedLinks.expires_in_seconds || 300) / 60)} phút):
                        </div>
                        <div className="mt-2.5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                          {kycSignedLinks.license_front_url && (
                            <div className="space-y-1.5 rounded-xl border border-slate-200 bg-white p-2">
                              <img
                                src={kycSignedLinks.license_front_url}
                                alt="Mặt trước bằng lái"
                                className="h-36 w-full rounded-lg bg-slate-50 object-contain"
                              />
                              <a
                                href={kycSignedLinks.license_front_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 font-bold text-[#00236f] hover:underline"
                              >
                                <ExternalLink className="h-3.5 w-3.5" /> Mở mặt trước ở tab mới
                              </a>
                            </div>
                          )}
                          {kycSignedLinks.license_back_url && (
                            <div className="space-y-1.5 rounded-xl border border-slate-200 bg-white p-2">
                              <img
                                src={kycSignedLinks.license_back_url}
                                alt="Mặt sau bằng lái"
                                className="h-36 w-full rounded-lg bg-slate-50 object-contain"
                              />
                              <a
                                href={kycSignedLinks.license_back_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 font-bold text-[#00236f] hover:underline"
                              >
                                <ExternalLink className="h-3.5 w-3.5" /> Mở mặt sau ở tab mới
                              </a>
                            </div>
                          )}
                        </div>
                      </div>
                    )}

                    <div className="mt-4 flex flex-wrap justify-end gap-2">
                      {licenseStatus === "VERIFIED" && (
                        <button
                          type="button"
                          onClick={() => setShowLicenseForm(false)}
                          className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                        >
                          Thu gọn
                        </button>
                      )}
                      {(customer.license_front_url || profileForm.license_front_url) && (
                        <button
                          type="button"
                          onClick={handleOpenMyKycSignedLinks}
                          className="rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          Tạo link bảo mật xem lại ảnh bằng lái
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={saving || uploadingLicense}
                        onClick={handleSubmitLicenseVerification}
                        className="rounded-xl bg-emerald-600 px-5 py-2.5 text-xs font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
                      >
                        {licenseStatus === "PENDING"
                          ? "Cập nhật lại hồ sơ đang chờ duyệt"
                          : "Gửi hồ sơ bằng lái chờ xác thực"}
                      </button>
                    </div>
                  </>
                )}
              </div>

              {/* Thông tin cá nhân */}
              <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs">
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-bold text-[#131b2e]">Thông tin cá nhân Khách hàng</h2>
                  <span className="text-xs font-semibold text-amber-600">
                    Điểm uy tín khách thuê: {customer.rating_as_renter || 5.0} ★
                  </span>
                </div>

                {saveMsg && (
                  <div className="mt-4 rounded-xl bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-800">
                    {saveMsg}
                  </div>
                )}

                <form onSubmit={handleSaveProfile} className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div className="sm:col-span-2 flex flex-wrap items-center gap-4 rounded-xl border border-slate-100 bg-slate-50 p-3.5">
                    {profileForm.avatar_url ? (
                      <img
                        src={profileForm.avatar_url}
                        alt={profileForm.full_name}
                        className="h-16 w-16 rounded-full border border-slate-200 object-cover"
                      />
                    ) : (
                      <div className="flex h-16 w-16 items-center justify-center rounded-full bg-[#00236f] text-xl font-extrabold text-white">
                        {(profileForm.full_name || "K").charAt(0).toUpperCase()}
                      </div>
                    )}
                    <div className="flex-1 text-xs">
                      <div className="font-bold text-slate-800">
                        Ảnh đại diện tài khoản {auth?.username ? `(@${auth.username})` : ""}
                      </div>
                      <p className="mt-0.5 text-slate-500">
                        Hiển thị trên hồ sơ cá nhân, đánh giá chuyến đi và bảng quản lý khách hàng.
                      </p>
                      <label className="mt-2 inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-semibold text-[#00236f] hover:bg-slate-100">
                        <Upload className="h-3.5 w-3.5" />
                        {uploadingAvatar ? "Đang tải ảnh..." : "Tải ảnh đại diện mới"}
                        <input
                          type="file"
                          accept="image/*"
                          className="hidden"
                          onChange={(e) => handleUploadAvatar(e.target.files?.[0])}
                        />
                      </label>
                    </div>
                  </div>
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
                    <label className="mb-1 block text-xs font-semibold text-slate-600">Ngày sinh</label>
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
                    <label className="mb-1 block text-xs font-semibold text-slate-600">Email</label>
                    <input
                      type="email"
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                      value={profileForm.email}
                      onChange={(e) => setProfileForm({ ...profileForm, email: e.target.value })}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-600">Số CCCD *</label>
                    <input
                      required
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                      value={profileForm.id_card}
                      onChange={(e) => setProfileForm({ ...profileForm, id_card: e.target.value })}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-600">Liên hệ khẩn cấp</label>
                    <input
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                      value={profileForm.emergency_contact}
                      onChange={(e) =>
                        setProfileForm({ ...profileForm, emergency_contact: e.target.value })
                      }
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-xs font-semibold text-slate-600">Địa chỉ thường trú</label>
                    <input
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                      value={profileForm.address}
                      onChange={(e) => setProfileForm({ ...profileForm, address: e.target.value })}
                    />
                  </div>

                  <div className="sm:col-span-2 flex justify-end">
                    <button
                      type="submit"
                      disabled={saving}
                      className="flex items-center gap-2 rounded-xl bg-[#00236f] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#1e3a8a]"
                    >
                      <Save className="h-4 w-4" />
                      {saving ? "Đang lưu..." : "Lưu thông tin cá nhân"}
                    </button>
                  </div>
                </form>
              </div>
            </div>
          )}
        </main>
      </div>

      {detailVehicleId && (
        <VehicleDetailModal
          vehicleId={detailVehicleId}
          currentUser={auth}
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
          existingCustomerContracts={myContracts}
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

      {extensionContract && (
        <TripExtensionModal
          contract={extensionContract}
          onClose={() => setExtensionContract(null)}
          onSuccess={() => {
            setExtensionContract(null);
            setActionMsg("Đã gửi yêu cầu gia hạn chuyến cho Chủ xe!");
            onRefresh();
          }}
        />
      )}

      {reviewContract && (
        <TwoWayReviewModal
          contract={reviewContract}
          reviewerRole="CUSTOMER"
          authorName={profileForm.full_name}
          onClose={() => setReviewContract(null)}
          onSuccess={() => {
            setReviewContract(null);
            setActionMsg("Cảm ơn bạn đã gửi đánh giá chuyến đi!");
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

      {incidentContract && (
        <IncidentReportModal
          contract={incidentContract}
          reporterRole="CUSTOMER"
          reporterName={profileForm.full_name}
          onClose={() => setIncidentContract(null)}
          onSuccess={() => {
            setIncidentContract(null);
            setActionMsg("Đã gửi báo cáo sự cố/khiếu nại lên Ban quản trị!");
            onRefresh();
          }}
        />
      )}

      {detailContract && (
        <ContractDetailModal
          contract={detailContract}
          viewerRole="CUSTOMER"
          actorName={profileForm.full_name}
          onClose={() => setDetailContract(null)}
          onUpdated={() => {
            onRefresh();
            setActionMsg("Đã cập nhật thông tin hợp đồng thành công!");
          }}
        />
      )}

      <ChatWidget />
    </div>
  );
}
