import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  Camera,
  Car,
  CheckCircle2,
  Eye,
  FileText,
  LogOut,
  MessageSquare,
  PauseCircle,
  PlayCircle,
  PlusCircle,
  QrCode,
  Save,
  ShieldCheck,
  Star,
  Trash2,
  TrendingUp,
  Upload,
  User,
  Video,
} from "lucide-react";
import { api } from "../api/client";
import {
  CHAUFFEUR_PACKAGE_LABEL,
  CONTRACT_STATUS_META,
  LICENSE_CLASS_OPTIONS_2024,
  RENTAL_TYPE_LABEL,
  formatDate,
  formatDateTime,
  formatMoneyInput,
  formatPickupScheduleSummary,
  formatVND,
  formatVehicleName,
  getUnifiedVehicleBadge,
  parseMoneyInput,
} from "../utils/format";
import { formatProvinceLabel } from "../utils/provinces";
import ProvinceSelectOptions from "./ProvinceSelectOptions";
import ContractChatModal from "./ContractChatModal";
import ContractDetailModal from "./ContractDetailModal";
import DirectAdminChatView from "./DirectAdminChatView";
import HandoverConfirmModal from "./HandoverConfirmModal";
import IncidentReportModal from "./IncidentReportModal";
import LiveRentalTimer from "./LiveRentalTimer";
import MessagesInboxView from "./MessagesInboxView";
import NotificationBell from "./NotificationBell";
import OwnerCalendarModal from "./OwnerCalendarModal";
import OwnerRevenueView from "./OwnerRevenueView";
import ReturnCheckoutModal from "./ReturnCheckoutModal";
import TwoWayReviewModal from "./TwoWayReviewModal";

const PHOTO_SLOTS = [
  "1. Mặt trước xe",
  "2. Mặt sau xe",
  "3. Thân bên trái",
  "4. Thân bên phải",
  "5. Khoang nội thất",
];

const FEATURE_OPTIONS = [
  "Bluetooth",
  "Camera lùi",
  "Camera 360",
  "Camera hành trình",
  "Cảm biến va chạm",
  "Bản đồ GPS",
  "Thu phí không dừng ETC",
  "Cửa sổ trời",
  "Màn hình Android",
  "Túi khí an toàn",
  "Ghế trẻ em",
  "Cảnh báo tốc độ",
  "Lốp dự phòng",
  "Wifi & Nước suối",
];

const VN_PLATE_REGEX = /^[0-9]{2}[A-Z]{1,2}-[0-9]{3,5}(\.[0-9]{2})?$/;

export function filterAndValidatePlate(raw) {
  const cleaned = raw.toUpperCase().replace(/\s+/g, "");
  const isValid = VN_PLATE_REGEX.test(cleaned);
  return { cleaned, isValid };
}

export default function DriverPortalView({
  auth,
  vehicles,
  contracts = [],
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
      return sessionStorage.getItem("chituong_driver_tab") || "DRIVER_CONTRACTS";
    } catch {
      return "DRIVER_CONTRACTS";
    }
  });
  const setTab = (nextTab) => {
    setTabState(nextTab);
    try {
      sessionStorage.setItem("chituong_driver_tab", nextTab);
    } catch {
      // ignore storage errors
    }
  };
  const driver = auth.driver || {};
  const [handoverContract, setHandoverContract] = useState(null);
  const [chatContract, setChatContract] = useState(null);
  const [checkoutContract, setCheckoutContract] = useState(null);
  const [calendarVehicle, setCalendarVehicle] = useState(null);
  const [reviewContract, setReviewContract] = useState(null);
  const [incidentContract, setIncidentContract] = useState(null);
  const [detailContract, setDetailContract] = useState(null);
  const [customerKycPreview, setCustomerKycPreview] = useState(null);
  const [adminUnreadCount, setAdminUnreadCount] = useState(directUnreadCount || 0);

  const [profileForm, setProfileForm] = useState({
    full_name: driver.full_name || auth.full_name || "",
    avatar_url: driver.avatar_url || auth.avatar_url || "",
    date_of_birth: driver.date_of_birth || "",
    phone: driver.phone || "",
    email: driver.email || "",
    id_card: driver.id_card || "",
    address: driver.address || "",
    license_class: driver.license_class || "B2",
    license_image_url: driver.license_image_url || "",
    bank_name: driver.bank_name || "",
    bank_account_number: driver.bank_account_number || "",
    bank_account_name: driver.bank_account_name || "",
    payment_qr_url: driver.payment_qr_url || "",
  });
  const [uploadingAvatar, setUploadingAvatar] = useState(false);
  const [profileMsg, setProfileMsg] = useState("");

  useEffect(() => {
    const latestAvatar = driver.avatar_url || auth?.avatar_url || "";
    if (latestAvatar) {
      setProfileForm((prev) =>
        prev.avatar_url === latestAvatar ? prev : { ...prev, avatar_url: latestAvatar }
      );
    }
  }, [driver.avatar_url, auth?.avatar_url]);

  useEffect(() => {
    setAdminUnreadCount(directUnreadCount || 0);
  }, [directUnreadCount]);

  const [vehicleForm, setVehicleForm] = useState({
    brand: "",
    model: "",
    year: 2024,
    seats: 5,
    color: "Trắng",
    rental_type: "WITH_DRIVER",
    fuel_type: "Xăng",
    transmission: "Số tự động",
    license_plate: "",
    location_city: "TP.HCM",
    location_district: "Quận 1",
    vehicle_address: "",
    owner_name: driver.full_name || auth.full_name || "",
    daily_rate: 1000000,
    weekend_rate: "",
    monthly_rate: 22000000,
    driver_daily_fee: 500000,
    chauffeur_hourly_rate: 150000,
    chauffeur_intercity_per_km: 12000,
    driver_overnight_fee: 350000,
    fuel_consumption: "7.0L/100km",
    instant_book: true,
    no_collateral: false,
    delivery_available: true,
    delivery_free_km: 5,
    delivery_fee_per_km: 15000,
    daily_km_limit: 250,
    extra_km_fee: 5000,
    late_hour_fee: 100000,
    notes: "",
  });
  const [selectedFeatures, setSelectedFeatures] = useState([
    "Bluetooth",
    "Camera lùi",
    "Cảm biến va chạm",
    "Bản đồ GPS",
    "Thu phí không dừng ETC",
  ]);
  const [plateError, setPlateError] = useState("");
  const [mediaError, setMediaError] = useState("");
  const [vehicleMsg, setVehicleMsg] = useState("");
  const [submittingVehicle, setSubmittingVehicle] = useState(false);
  const [uploadingMedia, setUploadingMedia] = useState(false);

  const [vehiclePhotos, setVehiclePhotos] = useState([null, null, null, null, null]);
  const [walkaroundVideoUrl, setWalkaroundVideoUrl] = useState("");

  const myVehicles = vehicles.filter(
    (v) => v.driver_id === driver.id || (driver.phone && v.driver_phone?.trim() === driver.phone.trim())
  );
  const myVehicleIds = new Set(myVehicles.map((v) => v.id));
  const driverContracts = contracts.filter(
    (c) =>
      !driver.id ||
      c.vehicle?.driver_id === driver.id ||
      myVehicleIds.has(c.vehicle_id) ||
      (driver.phone && c.vehicle?.driver_phone?.trim() === driver.phone.trim())
  );
  const unreadCount = driverContracts.filter((c) => {
    const s = messagesSummary[String(c.id)];
    return s && s.count > 0 && s.last_sender_role !== "DRIVER";
  }).length;

  const handleAvatarUpload = async (file) => {
    if (!file) return;
    setUploadingAvatar(true);
    setProfileMsg("");
    try {
      const { url } = await api.uploadVehicleMedia(file);
      setProfileForm((prev) => ({ ...prev, avatar_url: url }));
      if (auth?.user_id) {
        const fresh = await api.updateAvatar(auth.user_id, url);
        onProfileUpdated(fresh);
      }
      onRefresh?.();
      setProfileMsg("✓ Đã lưu ảnh đại diện mới thành công (tự động đồng bộ trên toàn hệ thống)!");
    } catch (err) {
      setProfileMsg(err.message);
    } finally {
      setUploadingAvatar(false);
    }
  };

  const handleQrUpload = async (file) => {
    if (!file) return;
    const { url } = await api.uploadVehicleMedia(file);
    setProfileForm((prev) => ({ ...prev, payment_qr_url: url }));
  };

  const handleConfirmDeposit = async (contractId) => {
    try {
      await api.confirmDeposit(contractId, {
        actor_role: "DRIVER",
        actor_name: profileForm.full_name,
      });
      onRefresh();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleApproveRequest = async (contractId) => {
    try {
      await api.approveBooking(contractId, {
        actor_role: "DRIVER",
        actor_name: profileForm.full_name,
      });
      onRefresh();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleRejectRequest = async (contractId, isDeposit = false) => {
    const reason = window.prompt(
      isDeposit
        ? "Nhập lý do từ chối ảnh biên lai cọc (tối thiểu 3 ký tự):"
        : "Nhập lý do từ chối yêu cầu thuê xe (tối thiểu 3 ký tự):"
    );
    if (!reason || reason.trim().length < 3) return;
    try {
      await api.rejectBooking(contractId, {
        actor_role: "DRIVER",
        actor_name: profileForm.full_name,
        reason: reason.trim(),
      });
      onRefresh();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleResolveExtension = async (contractId, extId, approve) => {
    const note = approve
      ? "Chủ xe đồng ý gia hạn chuyến"
      : window.prompt("Nhập lý do từ chối gia hạn chuyến:", "Xe đã có lịch bận sau đó") || "";
    if (!approve && !note) return;
    try {
      await api.resolveExtension(contractId, extId, {
        approve,
        actor_name: profileForm.full_name,
        note,
      });
      onRefresh();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleToggleInstantBook = async (v) => {
    try {
      await api.updateVehicleListingSettings(v.id, {
        instant_book: !v.instant_book,
      });
      onRefresh();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleListingAction = async (v, action) => {
    try {
      await api.updateVehicleListingSettings(v.id, { action });
      onRefresh();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleOwnerCancelConfirmed = async (c) => {
    try {
      const preview = await api.previewCancellation(c.id, "DRIVER");
      const reason = window.prompt(
        `[Cảnh báo Chủ xe hủy đơn]\n${preview.explanation}\n\nNhập lý do bắt buộc phải hủy đơn:`
      );
      if (!reason || reason.trim().length < 3) return;
      await api.cancelContract(c.id, {
        mode: "IMMEDIATE",
        cancelled_by: "DRIVER",
        reason: reason.trim(),
        sender_name: profileForm.full_name,
      });
      onRefresh();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleLicenseUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const { url } = await api.uploadVehicleMedia(file);
      setProfileForm((prev) => ({ ...prev, license_image_url: url }));
    } catch (err) {
      setProfileMsg(err.message);
    }
  };

  const handleViewCustomerKyc = async (customerId, customerName) => {
    try {
      const links = await api.getCustomerKycSignedUrls(customerId);
      setCustomerKycPreview({ ...links, customerName });
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setProfileMsg("");
    try {
      const updated = await api.updateProfile(auth.user_id, {
        ...profileForm,
        date_of_birth: profileForm.date_of_birth || null,
      });
      onProfileUpdated(updated);
      setProfileMsg("Đã cập nhật hồ sơ tài xế & thông tin nhận thanh toán!");
    } catch (err) {
      setProfileMsg(err.message);
    }
  };

  const handlePlateChange = (val) => {
    const upper = val.toUpperCase().replace(/[^0-9A-Z.-]/g, "");
    setVehicleForm((prev) => ({ ...prev, license_plate: upper }));
    if (upper.length > 0 && !VN_PLATE_REGEX.test(upper)) {
      setPlateError("Biển số phải đúng chuẩn Việt Nam (VD: 51H-886.99 hoặc 30A-12345)");
    } else {
      setPlateError("");
    }
  };

  const handlePhotoSlotUpload = async (slotIndex, file) => {
    if (!file) return;
    setMediaError("");
    setUploadingMedia(true);
    try {
      const { url } = await api.uploadVehicleMedia(file);
      setVehiclePhotos((prev) => {
        const next = [...prev];
        next[slotIndex] = url;
        return next;
      });
    } catch (err) {
      setMediaError(err.message);
    } finally {
      setUploadingMedia(false);
    }
  };

  const handleVideoUpload = async (file) => {
    if (!file) return;
    setMediaError("");
    setUploadingMedia(true);
    try {
      const { url } = await api.uploadVehicleMedia(file);
      setWalkaroundVideoUrl(url);
    } catch (err) {
      setMediaError(err.message);
    } finally {
      setUploadingMedia(false);
    }
  };

  const handleRegisterVehicle = async (e) => {
    e.preventDefault();
    setVehicleMsg("");
    setMediaError("");
    const { cleaned, isValid } = filterAndValidatePlate(vehicleForm.license_plate);
    if (!isValid) {
      setPlateError("Biển số xe không hợp lệ! Vui lòng nhập đúng định dạng (VD: 51H-886.99).");
      return;
    }

    const uploadedPhotos = vehiclePhotos.filter(Boolean);
    if (uploadedPhotos.length < 5) {
      setMediaError(`Vui lòng tải lên đủ 5 tấm ảnh của xe (hiện tại mới có ${uploadedPhotos.length}/5 ảnh).`);
      return;
    }
    if (!walkaroundVideoUrl) {
      setMediaError("Vui lòng tải lên 1 video quay xung quanh chiếc xe.");
      return;
    }

    setSubmittingVehicle(true);
    try {
      await api.createVehicle({
        ...vehicleForm,
        license_plate: cleaned,
        year: Number(vehicleForm.year),
        seats: Number(vehicleForm.seats),
        daily_rate: Number(vehicleForm.daily_rate),
        weekend_rate: vehicleForm.weekend_rate ? Number(vehicleForm.weekend_rate) : null,
        monthly_rate: Number(vehicleForm.monthly_rate),
        driver_daily_fee: Number(vehicleForm.driver_daily_fee),
        chauffeur_hourly_rate:
          vehicleForm.rental_type === "WITH_DRIVER"
            ? Number(vehicleForm.chauffeur_hourly_rate) || 150000
            : null,
        chauffeur_intercity_per_km:
          vehicleForm.rental_type === "WITH_DRIVER"
            ? Number(vehicleForm.chauffeur_intercity_per_km) || 12000
            : null,
        driver_overnight_fee: Number(vehicleForm.driver_overnight_fee) || 350000,
        delivery_free_km: Number(vehicleForm.delivery_free_km),
        delivery_fee_per_km: Number(vehicleForm.delivery_fee_per_km),
        daily_km_limit: Number(vehicleForm.daily_km_limit),
        extra_km_fee: Number(vehicleForm.extra_km_fee),
        late_hour_fee: Number(vehicleForm.late_hour_fee),
        features: selectedFeatures.join(","),
        driver_id: driver.id || null,
        driver_name: profileForm.full_name,
        driver_phone: profileForm.phone,
        image_url: uploadedPhotos[0],
        gallery_images: uploadedPhotos,
        walkaround_video_url: walkaroundVideoUrl,
      });
      setVehicleMsg(
        "Đã gửi hồ sơ đăng ký xe! Xe đang ở trạng thái Chờ Admin phê duyệt trước khi hiển thị công khai trên trang tìm kiếm."
      );
      setVehicleForm((prev) => ({ ...prev, brand: "", model: "", license_plate: "", vehicle_address: "" }));
      setVehiclePhotos([null, null, null, null, null]);
      setWalkaroundVideoUrl("");
      onRefresh();
    } catch (err) {
      setPlateError(err.message);
    } finally {
      setSubmittingVehicle(false);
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
              <div className="text-[11px] text-slate-500">Cổng Tài Xế Đối Tác</div>
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          <button
            onClick={() => setTab("REGISTER_VEHICLE")}
            className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold ${
              tab === "REGISTER_VEHICLE"
                ? "bg-[#00236f] text-white"
                : "text-[#444651] hover:bg-[#f2f3ff]"
            }`}
          >
            <PlusCircle className="h-4 w-4" /> Đăng ký xe mới
          </button>
          <button
            onClick={() => setTab("DRIVER_CONTRACTS")}
            className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold ${
              tab === "DRIVER_CONTRACTS"
                ? "bg-[#00236f] text-white"
                : "text-[#444651] hover:bg-[#f2f3ff]"
            }`}
          >
            <FileText className="h-4 w-4" /> Đơn đặt & Giao nhận ({driverContracts.length})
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
              <MessageSquare className="h-4 w-4" /> Tin nhắn khách hàng
            </span>
            {unreadCount > 0 ? (
              <span className="rounded-full bg-rose-600 px-2 py-0.5 text-[10px] font-bold text-white">
                {unreadCount} mới
              </span>
            ) : (
              <span className="text-xs opacity-70">({driverContracts.length})</span>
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
            onClick={() => setTab("MY_VEHICLES")}
            className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold ${
              tab === "MY_VEHICLES"
                ? "bg-[#00236f] text-white"
                : "text-[#444651] hover:bg-[#f2f3ff]"
            }`}
          >
            <Car className="h-4 w-4" /> Xe của tôi ({myVehicles.length})
          </button>
          <button
            onClick={() => setTab("REVENUE")}
            className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold ${
              tab === "REVENUE"
                ? "bg-[#00236f] text-white"
                : "text-[#444651] hover:bg-[#f2f3ff]"
            }`}
          >
            <TrendingUp className="h-4 w-4" /> Doanh thu của tôi
          </button>
          <button
            onClick={() => setTab("PROFILE")}
            className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold ${
              tab === "PROFILE"
                ? "bg-[#00236f] text-white"
                : "text-[#444651] hover:bg-[#f2f3ff]"
            }`}
          >
            <User className="h-4 w-4" /> Hồ sơ & Bằng lái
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
                {(profileForm.full_name || "T").charAt(0).toUpperCase()}
              </div>
            )}
            <div className="min-w-0">
              <div className="truncate font-bold text-[#131b2e]">{profileForm.full_name}</div>
              <div className="truncate font-mono text-[11px] text-slate-500">
                @{auth?.username || "taixe"}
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
              onClick={() => setTab("REGISTER_VEHICLE")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                tab === "REGISTER_VEHICLE" ? "bg-[#00236f] text-white" : "bg-slate-100"
              }`}
            >
              Đăng ký xe
            </button>
            <button
              onClick={() => setTab("DRIVER_CONTRACTS")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                tab === "DRIVER_CONTRACTS" ? "bg-[#00236f] text-white" : "bg-slate-100"
              }`}
            >
              Đơn đặt ({driverContracts.length})
            </button>
            <button
              onClick={() => setTab("MESSAGES")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                tab === "MESSAGES" ? "bg-[#00236f] text-white" : "bg-slate-100"
              }`}
            >
              Khách {unreadCount > 0 ? `(${unreadCount})` : ""}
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
              onClick={() => setTab("MY_VEHICLES")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                tab === "MY_VEHICLES" ? "bg-[#00236f] text-white" : "bg-slate-100"
              }`}
            >
              Xe của tôi
            </button>
            <button
              onClick={() => setTab("REVENUE")}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold ${
                tab === "REVENUE" ? "bg-[#00236f] text-white" : "bg-slate-100"
              }`}
            >
              Doanh thu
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

          <div className="flex flex-wrap items-center gap-2.5 text-sm font-bold text-[#131b2e]">
            {profileForm.avatar_url ? (
              <img
                src={profileForm.avatar_url}
                alt={profileForm.full_name}
                className="h-8 w-8 rounded-full border border-slate-200 object-cover"
              />
            ) : (
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#00236f] text-xs font-bold text-white">
                {(profileForm.full_name || "T").charAt(0).toUpperCase()}
              </div>
            )}
            <div className="leading-tight">
              <div>
                Tài xế / Chủ xe: {profileForm.full_name} (Hạng {profileForm.license_class})
              </div>
              {auth?.username && (
                <div className="font-mono text-[11px] font-semibold text-slate-500">
                  @{auth.username}
                </div>
              )}
            </div>
            {driver.penalty_points > 0 && (
              <span className="whitespace-nowrap rounded-full bg-rose-100 px-2 py-0.5 text-[11px] text-rose-700">
                Điểm phạt: {driver.penalty_points}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <NotificationBell
              role="DRIVER"
              recipientId={driver.id}
              externalInbox={notificationsInbox}
            />
            <button
              onClick={onLogout}
              className="flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 lg:hidden"
            >
              <LogOut className="h-3.5 w-3.5" /> Đăng xuất
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-5xl flex-1 p-4 sm:p-6">
          {tab === "REGISTER_VEHICLE" && (
            <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs">
              <h2 className="text-xl font-bold text-[#131b2e]">
                Đăng ký Xe Mới Vào Hệ Thống Bãi Xe Chí Tường
              </h2>
              <p className="text-xs text-slate-500">
                Biển số xe được kiểm tra định dạng tự động để tránh nhập sai quy chuẩn.
              </p>

              {vehicleMsg && (
                <div className="mt-4 flex items-center gap-2 rounded-xl bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
                  <CheckCircle2 className="h-4 w-4" /> {vehicleMsg}
                </div>
              )}

              <form onSubmit={handleRegisterVehicle} className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Hãng xe *</label>
                  <input
                    required
                    placeholder="VD: Toyota, Mazda, Kia, VinFast..."
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.brand}
                    onChange={(e) => setVehicleForm({ ...vehicleForm, brand: e.target.value })}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Tên xe / Dòng xe *</label>
                  <input
                    required
                    placeholder="VD: Vios G, Carnival, VF8..."
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.model}
                    onChange={(e) => setVehicleForm({ ...vehicleForm, model: e.target.value })}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    Biển số xe * (Chuẩn VN)
                  </label>
                  <input
                    required
                    placeholder="VD: 51H-886.99 hoặc 30A-12345"
                    className={`w-full rounded-xl border px-3 py-2 font-mono text-sm uppercase ${
                      plateError ? "border-red-400 bg-red-50/40" : "border-slate-200"
                    }`}
                    value={vehicleForm.license_plate}
                    onChange={(e) => handlePlateChange(e.target.value)}
                  />
                  {plateError && <p className="mt-1 text-[11px] font-medium text-red-600">{plateError}</p>}
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Người đứng tên xe *</label>
                  <input
                    required
                    placeholder="Họ tên chủ sở hữu trên cà vẹt"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.owner_name}
                    onChange={(e) => setVehicleForm({ ...vehicleForm, owner_name: e.target.value })}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Loại hình cho thuê</label>
                  <select
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.rental_type}
                    onChange={(e) => setVehicleForm({ ...vehicleForm, rental_type: e.target.value })}
                  >
                    <option value="WITH_DRIVER">Có tài xế</option>
                    <option value="SELF_DRIVE">Tự lái</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Số chỗ ngồi</label>
                  <select
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.seats}
                    onChange={(e) => setVehicleForm({ ...vehicleForm, seats: Number(e.target.value) })}
                  >
                    <option value={4}>4 chỗ</option>
                    <option value={5}>5 chỗ</option>
                    <option value={7}>7 chỗ</option>
                    <option value={16}>16 chỗ</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Nhiên liệu</label>
                  <select
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.fuel_type}
                    onChange={(e) => setVehicleForm({ ...vehicleForm, fuel_type: e.target.value })}
                  >
                    <option value="Xăng">Xăng</option>
                    <option value="Dầu">Dầu Diesel</option>
                    <option value="Điện">Điện (EV)</option>
                    <option value="Hybrid">Hybrid</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Truyền động</label>
                  <select
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.transmission}
                    onChange={(e) => setVehicleForm({ ...vehicleForm, transmission: e.target.value })}
                  >
                    <option value="Số tự động">Số tự động</option>
                    <option value="Số sàn">Số sàn</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    Tỉnh / Thành phố *
                  </label>
                  <select
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.location_city}
                    onChange={(e) => setVehicleForm({ ...vehicleForm, location_city: e.target.value })}
                  >
                    <ProvinceSelectOptions />
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    Quận / Huyện / Thành phố *
                  </label>
                  <input
                    required
                    placeholder="VD: Quận 7, TP. Thủ Đức, Gia Nghĩa, Dĩ An..."
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.location_district}
                    onChange={(e) =>
                      setVehicleForm({ ...vehicleForm, location_district: e.target.value })
                    }
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    Địa chỉ bãi đậu / Giao nhận xe cụ thể *
                  </label>
                  <input
                    required
                    placeholder="Số nhà, tên đường, phường/xã..."
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.vehicle_address}
                    onChange={(e) =>
                      setVehicleForm({ ...vehicleForm, vehicle_address: e.target.value })
                    }
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Giá thuê / ngày (VNĐ)</label>
                  <input
                    type="text"
                    inputMode="numeric"
                    required
                    placeholder="VD: 1.000.000"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold text-[#00236f]"
                    value={formatMoneyInput(vehicleForm.daily_rate)}
                    onChange={(e) =>
                      setVehicleForm({ ...vehicleForm, daily_rate: parseMoneyInput(e.target.value) })
                    }
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Giá thuê / tháng (VNĐ)</label>
                  <input
                    type="text"
                    inputMode="numeric"
                    required
                    placeholder="VD: 22.000.000"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold text-[#00236f]"
                    value={formatMoneyInput(vehicleForm.monthly_rate)}
                    onChange={(e) =>
                      setVehicleForm({ ...vehicleForm, monthly_rate: parseMoneyInput(e.target.value) })
                    }
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Mức tiêu hao nhiên liệu</label>
                  <input
                    placeholder="VD: 7.0L/100km hoặc 450km/lần sạc"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.fuel_consumption}
                    onChange={(e) =>
                      setVehicleForm({ ...vehicleForm, fuel_consumption: e.target.value })
                    }
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    Giới hạn quãng đường (km/ngày)
                  </label>
                  <input
                    type="number"
                    min="50"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.daily_km_limit}
                    onChange={(e) =>
                      setVehicleForm({ ...vehicleForm, daily_km_limit: e.target.value })
                    }
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    Phí vượt giới hạn (VNĐ/km)
                  </label>
                  <input
                    type="text"
                    inputMode="numeric"
                    placeholder="VD: 5.000"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold"
                    value={formatMoneyInput(vehicleForm.extra_km_fee)}
                    onChange={(e) =>
                      setVehicleForm({ ...vehicleForm, extra_km_fee: parseMoneyInput(e.target.value) })
                    }
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    Phí quá giờ chủ xe quy định (VNĐ/giờ)
                  </label>
                  <input
                    type="text"
                    inputMode="numeric"
                    placeholder="VD: 100.000"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold"
                    value={formatMoneyInput(vehicleForm.late_hour_fee)}
                    onChange={(e) =>
                      setVehicleForm({ ...vehicleForm, late_hour_fee: parseMoneyInput(e.target.value) })
                    }
                  />
                </div>

                {vehicleForm.rental_type === "WITH_DRIVER" && (
                  <div className="sm:col-span-2 grid grid-cols-1 gap-3 rounded-2xl border border-cyan-200 bg-cyan-50/40 p-4 sm:grid-cols-4">
                    <div className="sm:col-span-4 text-xs font-bold text-[#004e5c]">
                      Biểu phí gói dịch vụ Có tài xế (Nội thành / Liên tỉnh / Lưu trú qua đêm)
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                        Phí tài xế theo ngày (VNĐ/ngày)
                      </label>
                      <input
                        type="text"
                        inputMode="numeric"
                        className="w-full rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold"
                        value={formatMoneyInput(vehicleForm.driver_daily_fee)}
                        onChange={(e) =>
                          setVehicleForm({
                            ...vehicleForm,
                            driver_daily_fee: parseMoneyInput(e.target.value),
                          })
                        }
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                        Phí tài xế nội thành theo giờ (VNĐ/giờ)
                      </label>
                      <input
                        type="text"
                        inputMode="numeric"
                        className="w-full rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold"
                        value={formatMoneyInput(vehicleForm.chauffeur_hourly_rate)}
                        onChange={(e) =>
                          setVehicleForm({
                            ...vehicleForm,
                            chauffeur_hourly_rate: parseMoneyInput(e.target.value),
                          })
                        }
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                        Cước liên tỉnh theo quãng đường (VNĐ/km)
                      </label>
                      <input
                        type="text"
                        inputMode="numeric"
                        className="w-full rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold"
                        value={formatMoneyInput(vehicleForm.chauffeur_intercity_per_km)}
                        onChange={(e) =>
                          setVehicleForm({
                            ...vehicleForm,
                            chauffeur_intercity_per_km: parseMoneyInput(e.target.value),
                          })
                        }
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                        Phụ phí tài xế nghỉ qua đêm (VNĐ/đêm)
                      </label>
                      <input
                        type="text"
                        inputMode="numeric"
                        className="w-full rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold"
                        value={formatMoneyInput(vehicleForm.driver_overnight_fee)}
                        onChange={(e) =>
                          setVehicleForm({
                            ...vehicleForm,
                            driver_overnight_fee: parseMoneyInput(e.target.value),
                          })
                        }
                      />
                    </div>
                  </div>
                )}

                {/* Chính sách giao xe & thế chấp của Chủ xe */}
                <div className="sm:col-span-2 grid grid-cols-1 gap-3 rounded-2xl border border-slate-200 bg-slate-50/60 p-4 sm:grid-cols-2">
                  <div className="sm:col-span-2 text-xs font-bold text-[#00236f]">
                    Quy trình nhận khách: Mọi đơn đặt xe sẽ gửi cho bạn xem giờ lấy xe & bấm chốt lịch duyệt trước, sau đó khách mới bắt đầu chuyển khoản tiền cọc 30%.
                  </div>
                  <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-slate-800">
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-[#00236f]"
                      checked={vehicleForm.no_collateral}
                      onChange={(e) =>
                        setVehicleForm({ ...vehicleForm, no_collateral: e.target.checked })
                      }
                    />
                    Hỗ trợ Miễn thế chấp (chỉ cần CCCD gắn chip)
                  </label>
                  <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-slate-800">
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-[#00236f]"
                      checked={vehicleForm.delivery_available}
                      onChange={(e) =>
                        setVehicleForm({ ...vehicleForm, delivery_available: e.target.checked })
                      }
                    />
                    Hỗ trợ Giao xe tận nơi cho khách
                  </label>
                  {vehicleForm.delivery_available && (
                    <>
                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-slate-500">
                          Miễn phí giao trong bán kính (km)
                        </label>
                        <input
                          type="number"
                          min="0"
                          className="w-full rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-sm"
                          value={vehicleForm.delivery_free_km}
                          onChange={(e) =>
                            setVehicleForm({ ...vehicleForm, delivery_free_km: e.target.value })
                          }
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-slate-500">
                          Phí giao thêm ngoài bán kính (VNĐ/km)
                        </label>
                        <input
                          type="text"
                          inputMode="numeric"
                          className="w-full rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold"
                          value={formatMoneyInput(vehicleForm.delivery_fee_per_km)}
                          onChange={(e) =>
                            setVehicleForm({
                              ...vehicleForm,
                              delivery_fee_per_km: parseMoneyInput(e.target.value),
                            })
                          }
                        />
                      </div>
                    </>
                  )}
                </div>

                {/* Các tiện nghi trên xe */}
                <div className="sm:col-span-2 rounded-2xl border border-slate-200 p-4">
                  <label className="mb-2.5 block text-xs font-bold text-[#131b2e]">
                    Các tiện nghi trên xe (Chọn các trang bị có trên xe của bạn)
                  </label>
                  <div className="flex flex-wrap gap-2">
                    {FEATURE_OPTIONS.map((feat) => {
                      const active = selectedFeatures.includes(feat);
                      return (
                        <button
                          key={feat}
                          type="button"
                          onClick={() =>
                            setSelectedFeatures((prev) =>
                              active ? prev.filter((f) => f !== feat) : [...prev, feat]
                            )
                          }
                          className={`rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                            active
                              ? "border-emerald-500 bg-emerald-50 text-emerald-700"
                              : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                          }`}
                        >
                          {active ? "✓ " : "+ "}
                          {feat}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-600">
                    Mô tả & Lưu ý thêm của chủ xe
                  </label>
                  <input
                    placeholder="VD: Xe gia đình giữ kỹ, không hút thuốc trong xe..."
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={vehicleForm.notes}
                    onChange={(e) => setVehicleForm({ ...vehicleForm, notes: e.target.value })}
                  />
                </div>

                {/* Nội quy chung của sàn Bãi Xe Chí Tường */}
                <div className="sm:col-span-2 rounded-2xl border border-blue-200 bg-[#f2f3ff] p-4 text-xs text-slate-700">
                  <div className="font-bold text-[#00236f]">
                    Nội quy chung của sàn Bãi Xe Chí Tường (áp dụng tự động):
                  </div>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4">
                    <li>Khách thuê đặt cọc giữ chỗ <strong>30%</strong> tổng giá trị đơn và xuất trình CCCD + GPLX hợp lệ.</li>
                    <li>Bảo hiểm chuyến đi theo biểu phí sàn (95.000đ/ngày); bù nhiên liệu thiếu 150.000đ / 10% bình.</li>
                    <li>Tình trạng sẵn sàng, đang cho thuê và bảo dưỡng của xe luôn được cập nhật tự động theo từng chuyến đi.</li>
                  </ul>
                </div>

                {/* Khu vực bắt buộc: 5 tấm ảnh xe & 1 video quay xung quanh xe */}
                <div className="sm:col-span-2 space-y-4 rounded-2xl border border-slate-200 bg-slate-50/70 p-4">
                  <div>
                    <div className="flex items-center justify-between">
                      <label className="flex items-center gap-1.5 text-xs font-bold text-[#131b2e]">
                        <Camera className="h-4 w-4 text-[#00236f]" />
                        5 Tấm ảnh thực tế của xe * ({vehiclePhotos.filter(Boolean).length}/5)
                      </label>
                      {uploadingMedia && (
                        <span className="text-[11px] font-semibold text-blue-600">Đang tải file...</span>
                      )}
                    </div>
                    <div className="mt-2.5 grid grid-cols-2 gap-3 sm:grid-cols-5">
                      {PHOTO_SLOTS.map((slotLabel, idx) => {
                        const url = vehiclePhotos[idx];
                        return (
                          <div
                            key={slotLabel}
                            className="flex flex-col items-center justify-between rounded-xl border border-dashed border-slate-300 bg-white p-2 text-center"
                          >
                            <span className="mb-1.5 text-[11px] font-semibold text-slate-600">
                              {slotLabel}
                            </span>
                            {url ? (
                              <div className="relative w-full">
                                <img
                                  src={url}
                                  alt={slotLabel}
                                  className="h-20 w-full rounded-lg object-cover"
                                />
                                <button
                                  type="button"
                                  onClick={() =>
                                    setVehiclePhotos((prev) => {
                                      const n = [...prev];
                                      n[idx] = null;
                                      return n;
                                    })
                                  }
                                  className="absolute right-1 top-1 rounded-full bg-red-600 p-1 text-white shadow"
                                >
                                  <Trash2 className="h-3 w-3" />
                                </button>
                              </div>
                            ) : (
                              <label className="flex h-20 w-full cursor-pointer flex-col items-center justify-center rounded-lg bg-slate-50 text-[11px] text-slate-500 hover:bg-slate-100">
                                <Upload className="mb-1 h-4 w-4 text-slate-400" />
                                Chọn ảnh
                                <input
                                  type="file"
                                  accept="image/*"
                                  className="hidden"
                                  onChange={(e) => handlePhotoSlotUpload(idx, e.target.files?.[0])}
                                />
                              </label>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  <div>
                    <label className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-[#131b2e]">
                      <Video className="h-4 w-4 text-[#00236f]" />
                      1 Video quay xung quanh chiếc xe * (.mp4, .webm, .mov)
                    </label>
                    {walkaroundVideoUrl ? (
                      <div className="space-y-2">
                        <video
                          controls
                          src={walkaroundVideoUrl}
                          className="max-h-56 w-full rounded-xl border border-slate-200 bg-black"
                        />
                        <button
                          type="button"
                          onClick={() => setWalkaroundVideoUrl("")}
                          className="flex items-center gap-1 text-xs font-semibold text-red-600 hover:underline"
                        >
                          <Trash2 className="h-3.5 w-3.5" /> Xóa video để chọn lại
                        </button>
                      </div>
                    ) : (
                      <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white py-5 text-xs text-slate-500 hover:bg-slate-50">
                        <Video className="mb-1.5 h-6 w-6 text-slate-400" />
                        <span>Nhấn để chọn 1 video quay 360° xung quanh xe</span>
                        <input
                          type="file"
                          accept="video/*"
                          className="hidden"
                          onChange={(e) => handleVideoUpload(e.target.files?.[0])}
                        />
                      </label>
                    )}
                  </div>

                  {mediaError && (
                    <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-red-700">
                      {mediaError}
                    </div>
                  )}
                </div>

                <div className="sm:col-span-2 flex justify-end">
                  <button
                    type="submit"
                    disabled={submittingVehicle || !!plateError}
                    className="rounded-xl bg-[#00236f] px-6 py-2.5 text-sm font-bold text-white hover:bg-[#1e3a8a] disabled:opacity-50"
                  >
                    {submittingVehicle ? "Đang lưu..." : "Đăng ký xe lên hệ thống"}
                  </button>
                </div>
              </form>
            </div>
          )}

          {tab === "DRIVER_CONTRACTS" && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
                <h2 className="text-lg font-bold text-[#131b2e]">
                  Đơn đặt xe, Xác nhận cọc & Giao nhận ({driverContracts.length})
                </h2>
                <p className="text-xs text-slate-500">
                  Kiểm tra bill chuyển khoản cọc của khách, xác nhận giao nhận tại chỗ và trả lời thương lượng hủy.
                </p>
              </div>

              {driverContracts.length === 0 ? (
                <div className="rounded-2xl border border-slate-200/80 bg-white p-6 text-sm text-slate-500">
                  Chưa có đơn đặt nào cho xe của bạn.
                </div>
              ) : (
                <div className="space-y-3">
                  {driverContracts.map((c) => {
                    const st = CONTRACT_STATUS_META[c.status] || {
                      label: c.status,
                      cls: "bg-slate-100 text-slate-700",
                    };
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
                            </div>
                            <h3 className="mt-1 text-base font-bold text-slate-900">
                              {formatVehicleName(c.vehicle?.brand, c.vehicle?.model)} ({c.vehicle?.license_plate})
                            </h3>
                            <p className="text-xs text-slate-600">
                              Khách: <strong>{c.customer?.full_name}</strong> ({c.customer?.phone}) &bull;{" "}
                              {formatDate(c.start_date)} → {formatDate(c.expected_end_date)} &bull; Tổng:{" "}
                              <strong>{formatVND(c.total_amount)}</strong> &bull; Cọc:{" "}
                              <strong>{formatVND(c.deposit_amount)}</strong>
                            </p>
                            <p className="mt-1 text-xs font-bold text-[#00236f]">
                              ⏰ {formatPickupScheduleSummary(c)}
                            </p>
                            {c.handover_notes && (
                              <p className="mt-0.5 text-xs text-slate-600">
                                Lời nhắn của khách: <em>"{c.handover_notes}"</em>
                              </p>
                            )}
                            {c.rental_type === "WITH_DRIVER" && (
                              <p className="mt-1 text-xs font-medium text-[#004e5c]">
                                Gói: <strong>{CHAUFFEUR_PACKAGE_LABEL[c.chauffeur_package] || "Có tài xế"}</strong>
                                {c.pickup_location ? ` • Đón: ${c.pickup_location}` : ""}
                                {c.dropoff_location ? ` → Đến: ${c.dropoff_location}` : ""}
                                {c.overnight_nights > 0 ? ` • Ngủ qua đêm: ${c.overnight_nights} đêm` : ""}
                              </p>
                            )}
                            {!c.contact_unlocked && (
                              <p className="mt-1 text-[11px] text-slate-500">
                                Số điện thoại và giấy tờ khách thuê được ẩn bảo mật cho tới khi đơn được xác nhận tiền cọc.
                              </p>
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

                        {c.deposit_proof_image_url && (
                          <div
                            onClick={() => setDetailContract(c)}
                            className="mt-3 flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/50 p-3 text-xs hover:bg-emerald-50"
                          >
                            <div className="flex items-center gap-3">
                              <img
                                src={c.deposit_proof_image_url}
                                alt="Bill cọc"
                                className="h-16 w-16 rounded-lg border bg-white object-cover"
                              />
                              <div>
                                <div className="font-bold text-emerald-950">
                                  Khách đã gửi ảnh biên lai chuyển khoản cọc ({formatVND(c.deposit_amount)})
                                </div>
                                <div className="text-slate-600">
                                  Trạng thái:{" "}
                                  <strong>
                                    {c.deposit_confirmed
                                      ? "Đã xác nhận nhận tiền ✓"
                                      : "Chờ bạn kiểm tra chi tiết & duyệt cho thuê"}
                                  </strong>
                                </div>
                              </div>
                            </div>
                            <span className="whitespace-nowrap rounded-lg bg-white px-3 py-1.5 font-bold text-[#00236f] shadow-2xs">
                              Xem chi tiết →
                            </span>
                          </div>
                        )}

                        <div className="mt-3 flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => setDetailContract(c)}
                            className="flex items-center gap-1.5 rounded-xl border border-[#00236f] bg-[#f2f3ff] px-3.5 py-2 text-xs font-bold text-[#00236f] hover:bg-[#e2e7ff]"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            {["REQUESTED", "DEPOSIT_SUBMITTED", "AWAITING_DEPOSIT"].includes(c.status)
                              ? "Xem chi tiết đơn & Duyệt"
                              : "Xem chi tiết đơn"}
                          </button>

                          <button
                            onClick={() => setChatContract(c)}
                            className={`flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold ${
                              c.status === "NEGOTIATING_CANCEL"
                                ? "border border-amber-400 bg-amber-100 text-amber-900"
                                : "bg-[#00236f] text-white hover:bg-[#1e3a8a]"
                            }`}
                          >
                            <MessageSquare className="h-3.5 w-3.5" />
                            {c.status === "NEGOTIATING_CANCEL"
                              ? "Xử lý thương lượng hủy cuốc!"
                              : "Nhắn tin với khách"}
                          </button>

                          {c.status === "REQUESTED" && (
                            <>
                              <button
                                onClick={() => handleApproveRequest(c.id)}
                                className="rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                              >
                                Chốt lịch & Mở chuyển cọc cho khách
                              </button>
                              <button
                                onClick={() => handleRejectRequest(c.id, false)}
                                className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                              >
                                Từ chối yêu cầu
                              </button>
                            </>
                          )}

                          {c.status === "DEPOSIT_SUBMITTED" && (
                            <>
                              <button
                                onClick={() => handleConfirmDeposit(c.id)}
                                className="rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                              >
                                Xác nhận cọc • Duyệt cho thuê xe
                              </button>
                              <button
                                onClick={() => handleRejectRequest(c.id, true)}
                                className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                              >
                                Từ chối biên lai sai
                              </button>
                            </>
                          )}

                          {(c.status === "CONFIRMED" || c.status === "PENDING_HANDOVER") && (
                            <>
                              <button
                                onClick={() => setHandoverContract(c)}
                                className="rounded-xl border border-[#00236f] bg-[#f2f3ff] px-3.5 py-2 text-xs font-semibold text-[#00236f] hover:bg-[#e2e7ff]"
                              >
                                {c.owner_handover_confirmed
                                  ? "Đã xác nhận giao xe ✓ (Chờ khách)"
                                  : "Xác nhận giao xe tại chỗ (+ Ảnh)"}
                              </button>
                              <button
                                onClick={() => handleOwnerCancelConfirmed(c)}
                                className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                              >
                                Chủ xe hủy đơn
                              </button>
                            </>
                          )}

                          {c.status === "ACTIVE" && (
                            <button
                              onClick={() => setCheckoutContract(c)}
                              className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                            >
                              Nghiệm thu & Trả xe (+ Ảnh)
                            </button>
                          )}

                          {c.status === "COMPLETED" &&
                            !(c.reviews || []).some((r) => r.reviewer_role === "OWNER") && (
                              <button
                                onClick={() => setReviewContract(c)}
                                className="flex items-center gap-1.5 rounded-xl bg-amber-500 px-3.5 py-2 text-xs font-bold text-white hover:bg-amber-600"
                              >
                                <Star className="h-3.5 w-3.5" /> Đánh giá Khách thuê
                              </button>
                            )}

                          {c.contact_unlocked && c.rental_type === "SELF_DRIVE" && (
                            <button
                              type="button"
                              onClick={() => handleViewCustomerKyc(c.customer_id, c.customer?.full_name)}
                              className="flex items-center gap-1.5 rounded-xl border border-sky-200 bg-sky-50 px-3.5 py-2 text-xs font-semibold text-sky-800 hover:bg-sky-100"
                            >
                              <Eye className="h-3.5 w-3.5" /> Xem bằng lái khách (Link tạm 5p)
                            </button>
                          )}

                          {["CONFIRMED", "PENDING_HANDOVER", "NEGOTIATING_CANCEL", "ACTIVE", "COMPLETED", "CANCELLED"].includes(
                            c.status
                          ) && (
                            <button
                              type="button"
                              onClick={() => setIncidentContract(c)}
                              className="flex items-center gap-1.5 rounded-xl border border-rose-200 bg-white px-3.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                            >
                              <AlertTriangle className="h-3.5 w-3.5" />
                              Sự cố / Khiếu nại {c.incidents?.length ? `(${c.incidents.length})` : ""}
                            </button>
                          )}
                        </div>

                        {/* Xử lý yêu cầu gia hạn chuyến từ khách */}
                        {(c.extensions || [])
                          .filter((ext) => ext.status === "PENDING")
                          .map((ext) => (
                            <div
                              key={ext.id}
                              className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-indigo-200 bg-indigo-50 p-3 text-xs text-indigo-900"
                            >
                              <div>
                                <strong>Yêu cầu gia hạn chuyến:</strong> đến{" "}
                                <strong>{formatDateTime(ext.requested_end_datetime)}</strong> (+
                                {ext.extra_days} ngày • phụ thu{" "}
                                <strong>{formatVND(ext.additional_amount)}</strong>)
                                {ext.customer_note ? ` — "${ext.customer_note}"` : ""}
                              </div>
                              <div className="flex gap-2">
                                <button
                                  onClick={() => handleResolveExtension(c.id, ext.id, true)}
                                  className="rounded-lg bg-emerald-600 px-3 py-1.5 font-bold text-white hover:bg-emerald-700"
                                >
                                  Đồng ý gia hạn
                                </button>
                                <button
                                  onClick={() => handleResolveExtension(c.id, ext.id, false)}
                                  className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 font-bold text-rose-700 hover:bg-rose-50"
                                >
                                  Từ chối
                                </button>
                              </div>
                            </div>
                          ))}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {tab === "MESSAGES" && (
            <MessagesInboxView
              contracts={driverContracts}
              messagesSummary={messagesSummary}
              actorRole="DRIVER"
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

          {tab === "MY_VEHICLES" && (
            <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs">
              <h2 className="text-lg font-bold text-[#131b2e]">Danh sách xe bạn đã đăng ký</h2>
              {myVehicles.length === 0 ? (
                <p className="mt-4 text-sm text-slate-500">Bạn chưa đăng ký xe nào.</p>
              ) : (
                <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                  {myVehicles.map((v) => {
                    const uni = getUnifiedVehicleBadge(v);
                    return (
                      <div key={v.id} className="rounded-xl border border-slate-200 p-4 text-xs">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="text-sm font-bold text-slate-900">
                              {formatVehicleName(v.brand, v.model, v.year)}
                            </div>
                            <div className="font-mono font-semibold text-[#00236f]">
                              {v.license_plate} &bull; {RENTAL_TYPE_LABEL[v.rental_type]} &bull;{" "}
                              {v.rating} ★ ({v.trips_count} chuyến)
                            </div>
                          </div>
                          <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 font-bold ${uni.badge}`}>
                            <span className={`h-1.5 w-1.5 rounded-full ${uni.dot}`} />
                            {uni.label}
                          </span>
                        </div>

                        {v.listing_status === "REJECTED" && v.listing_reject_reason && (
                          <div className="mt-2 rounded-lg bg-rose-50 px-2.5 py-1.5 text-[11px] font-semibold text-rose-700">
                            Lý do từ chối: {v.listing_reject_reason}
                          </div>
                        )}

                        <div className="mt-2 space-y-1 text-slate-600">
                          <div>Nhiên liệu: {v.fuel_type} &bull; {v.transmission} &bull; {v.seats} chỗ</div>
                          <div>
                            Địa chỉ xe: {v.vehicle_address || `${v.location_district}, ${formatProvinceLabel(v.location_city)}`}
                          </div>
                          <div>Đơn giá gốc: <strong>{formatVND(v.daily_rate)}/ngày</strong></div>
                        </div>

                        <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
                          <button
                            type="button"
                            onClick={() => setCalendarVehicle(v)}
                            className="flex items-center gap-1 rounded-lg bg-[#00236f] px-2.5 py-1.5 font-semibold text-white hover:bg-[#1e3a8a]"
                          >
                            <Calendar className="h-3.5 w-3.5" /> Lịch bận & Giá theo ngày
                          </button>

                          {v.listing_status === "APPROVED" && (
                            <button
                              type="button"
                              onClick={() => handleListingAction(v, "PAUSE")}
                              className="flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
                            >
                              <PauseCircle className="h-3.5 w-3.5" /> Tạm ẩn
                            </button>
                          )}

                          {v.listing_status === "PAUSED" && (
                            <button
                              type="button"
                              onClick={() => handleListingAction(v, "RESUME")}
                              className="flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1.5 font-semibold text-white hover:bg-emerald-700"
                            >
                              <PlayCircle className="h-3.5 w-3.5" /> Mở nhận khách
                            </button>
                          )}

                          {(v.listing_status === "DRAFT" || v.listing_status === "REJECTED") && (
                            <button
                              type="button"
                              onClick={() => handleListingAction(v, "SUBMIT_REVIEW")}
                              className="rounded-lg bg-amber-600 px-2.5 py-1.5 font-semibold text-white hover:bg-amber-700"
                            >
                              Gửi duyệt lại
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

          {tab === "REVENUE" && <OwnerRevenueView driverId={driver.id} />}

          {tab === "PROFILE" && (
            <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-xs">
              <h2 className="text-xl font-bold text-[#131b2e]">Hồ sơ Tài xế & Bằng lái</h2>
              {profileMsg && (
                <div className="mt-4 rounded-xl bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-800">
                  {profileMsg}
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
                      {(profileForm.full_name || "T").charAt(0).toUpperCase()}
                    </div>
                  )}
                  <div className="flex-1 text-xs">
                    <div className="font-bold text-slate-800">
                      Ảnh đại diện tài khoản tài xế {auth?.username ? `(@${auth.username})` : ""}
                    </div>
                    <p className="mt-0.5 text-slate-500">
                      Hiển thị trên hồ sơ tài xế đối tác, thẻ xe và bảng quản lý nhân sự của Bãi Xe Chí Tường.
                    </p>
                    <label className="mt-2 inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-semibold text-[#00236f] hover:bg-slate-100">
                      <Upload className="h-3.5 w-3.5" />
                      {uploadingAvatar ? "Đang tải ảnh..." : "Tải ảnh đại diện mới"}
                      <input
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={(e) => handleAvatarUpload(e.target.files?.[0])}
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
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Hạng bằng lái</label>
                  <select
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={profileForm.license_class}
                    onChange={(e) => setProfileForm({ ...profileForm, license_class: e.target.value })}
                  >
                    {LICENSE_CLASS_OPTIONS_2024.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Địa chỉ liên hệ</label>
                  <input
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={profileForm.address}
                    onChange={(e) => setProfileForm({ ...profileForm, address: e.target.value })}
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-slate-600">
                    <Upload className="h-3.5 w-3.5" /> Ảnh bằng lái xe (Upload ảnh)
                  </label>
                  <input
                    type="file"
                    accept="image/*"
                    onChange={handleLicenseUpload}
                    className="w-full rounded-xl border border-dashed border-slate-300 p-2 text-xs"
                  />
                  {profileForm.license_image_url && (
                    <img
                      src={profileForm.license_image_url}
                      alt="Ảnh bằng lái"
                      className="mt-2 h-32 rounded-xl border object-cover"
                    />
                  )}
                </div>

                {/* Thông tin tài khoản & Mã QR nhận cọc 30% */}
                <div className="sm:col-span-2 grid grid-cols-1 gap-3 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4 sm:grid-cols-2">
                  <div className="sm:col-span-2 flex items-center gap-2 text-xs font-bold text-emerald-900">
                    <QrCode className="h-4 w-4 text-emerald-700" />
                    Thông tin thanh toán & Mã QR nhận cọc của Tài xế / Chủ xe
                  </div>
                  <input
                    placeholder="Tên ngân hàng (VD: Vietcombank, MB, Techcombank)"
                    className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                    value={profileForm.bank_name}
                    onChange={(e) => setProfileForm({ ...profileForm, bank_name: e.target.value })}
                  />
                  <input
                    placeholder="Số tài khoản ngân hàng"
                    className="rounded-xl border border-slate-200 bg-white px-3 py-2 font-mono text-sm"
                    value={profileForm.bank_account_number}
                    onChange={(e) =>
                      setProfileForm({ ...profileForm, bank_account_number: e.target.value })
                    }
                  />
                  <input
                    placeholder="Tên chủ tài khoản"
                    className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm sm:col-span-2"
                    value={profileForm.bank_account_name}
                    onChange={(e) =>
                      setProfileForm({ ...profileForm, bank_account_name: e.target.value })
                    }
                  />
                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-xs font-semibold text-slate-600">
                      Upload ảnh Mã QR chuyển khoản ngân hàng
                    </label>
                    <input
                      type="file"
                      accept="image/*"
                      onChange={(e) => handleQrUpload(e.target.files?.[0])}
                      className="w-full rounded-xl border border-dashed border-emerald-300 bg-white p-2 text-xs"
                    />
                    {profileForm.payment_qr_url && (
                      <img
                        src={profileForm.payment_qr_url}
                        alt="Mã QR"
                        className="mt-2 h-32 rounded-xl border bg-white object-contain"
                      />
                    )}
                  </div>
                </div>

                <div className="sm:col-span-2 flex justify-end">
                  <button
                    type="submit"
                    className="flex items-center gap-2 rounded-xl bg-[#00236f] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#1e3a8a]"
                  >
                    <Save className="h-4 w-4" /> Lưu hồ sơ tài xế
                  </button>
                </div>
              </form>
            </div>
          )}
        </main>
      </div>

      {handoverContract && (
        <HandoverConfirmModal
          contract={handoverContract}
          actorRole="DRIVER"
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
          actorRole="DRIVER"
          actorName={profileForm.full_name}
          onClose={() => setChatContract(null)}
          onUpdated={onRefresh}
        />
      )}

      {checkoutContract && (
        <ReturnCheckoutModal
          contract={checkoutContract}
          onClose={() => setCheckoutContract(null)}
          onSuccess={() => {
            setCheckoutContract(null);
            onRefresh();
          }}
        />
      )}

      {calendarVehicle && (
        <OwnerCalendarModal
          vehicle={calendarVehicle}
          onClose={() => setCalendarVehicle(null)}
          onUpdated={onRefresh}
        />
      )}

      {reviewContract && (
        <TwoWayReviewModal
          contract={reviewContract}
          reviewerRole="OWNER"
          authorName={profileForm.full_name}
          onClose={() => setReviewContract(null)}
          onSuccess={() => {
            setReviewContract(null);
            onRefresh();
          }}
        />
      )}

      {incidentContract && (
        <IncidentReportModal
          contract={incidentContract}
          reporterRole="DRIVER"
          reporterName={profileForm.full_name}
          onClose={() => setIncidentContract(null)}
          onSuccess={() => {
            setIncidentContract(null);
            onRefresh();
          }}
        />
      )}

      {detailContract && (
        <ContractDetailModal
          contract={detailContract}
          viewerRole="DRIVER"
          actorName={profileForm.full_name}
          onClose={() => setDetailContract(null)}
          onUpdated={onRefresh}
        />
      )}

      {customerKycPreview && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-5 shadow-2xl">
            <h3 className="text-base font-bold text-slate-900">
              Hồ sơ bằng lái của khách: {customerKycPreview.customerName}
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Đường dẫn bảo mật tự động hết hiệu lực sau {Math.round((customerKycPreview.expires_in_seconds || 300) / 60)} phút.
            </p>
            <div className="mt-4 space-y-2 text-xs">
              {customerKycPreview.license_front_url ? (
                <a
                  href={customerKycPreview.license_front_url}
                  target="_blank"
                  rel="noreferrer"
                  className="block rounded-xl border border-sky-200 bg-sky-50 px-4 py-2.5 font-bold text-[#00236f] hover:bg-sky-100"
                >
                  Mở xem ảnh mặt trước bằng lái →
                </a>
              ) : (
                <div className="text-slate-400">Khách chưa đính kèm ảnh mặt trước.</div>
              )}
              {customerKycPreview.license_back_url && (
                <a
                  href={customerKycPreview.license_back_url}
                  target="_blank"
                  rel="noreferrer"
                  className="block rounded-xl border border-sky-200 bg-sky-50 px-4 py-2.5 font-bold text-[#00236f] hover:bg-sky-100"
                >
                  Mở xem ảnh mặt sau bằng lái →
                </a>
              )}
            </div>
            <div className="mt-4 flex justify-end">
              <button
                type="button"
                onClick={() => setCustomerKycPreview(null)}
                className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
              >
                Đóng
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
