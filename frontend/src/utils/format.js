export const formatVND = (amount) => {
  if (amount === null || amount === undefined || Number.isNaN(Number(amount))) return "0 ₫";
  const n = Math.round(Number(amount));
  const sign = n < 0 ? "-" : "";
  const formatted = Math.abs(n)
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${sign}${formatted} ₫`;
};

/**
 * Định dạng số tiền trực tiếp trong ô nhập: cứ mỗi 3 chữ số tự động thêm dấu chấm "."
 * Ví dụ: 1500000 -> "1.500.000"
 */
export const formatMoneyInput = (val) => {
  if (val === null || val === undefined || val === "") return "";
  const digits = String(val).replace(/\D/g, "");
  if (!digits) return "";
  const normalized = digits.replace(/^0+(?=\d)/, "");
  return normalized.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
};

/**
 * Lọc chuỗi người dùng gõ trong ô tiền tệ (có dấu chấm) về chuỗi số nguyên sạch để lưu state / gửi lên server.
 */
export const parseMoneyInput = (raw, { allowEmpty = false } = {}) => {
  const digits = String(raw ?? "").replace(/\D/g, "");
  if (!digits) return allowEmpty ? "" : "0";
  return digits.replace(/^0+(?=\d)/, "");
};

export const formatDate = (dateStr) => {
  if (!dateStr) return "—";
  const [y, m, d] = String(dateStr).slice(0, 10).split("-");
  return `${d}/${m}/${y}`;
};

export const formatDateTime = (dtStr) => {
  if (!dtStr) return "—";
  const d = new Date(dtStr);
  if (Number.isNaN(d.getTime())) return dtStr;
  return d.toLocaleString("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
};

/**
 * Chuẩn hóa tên xe hiển thị: nếu dòng xe đã chứa sẵn hãng xe (VD: brand="Mazda", model="Mazda 3"
 * hoặc brand="Xe Tăng", model="Xe tăng") thì tự động khử phần trùng để không bao giờ hiện "Mazda Mazda 3".
 */
export const formatVehicleName = (brand, model, year) => {
  const b = String(brand || "").trim();
  const m = String(model || "").trim();
  let combined = "";
  if (b && m) {
    const bLow = b.toLowerCase();
    const mLow = m.toLowerCase();
    if (mLow === bLow) {
      combined = b;
    } else if (mLow.startsWith(bLow + " ") || mLow.startsWith(bLow + "-")) {
      combined = m;
    } else {
      combined = `${b} ${m}`;
    }
  } else {
    combined = b || m || "Phương tiện";
  }
  const cleanTitle = combined.charAt(0).toUpperCase() + combined.slice(1);
  return year ? `${cleanTitle} ${year}` : cleanTitle;
};

export const STATUS_META = {
  AVAILABLE: {
    label: "Sẵn sàng",
    badge: "bg-emerald-100 text-emerald-800 border-emerald-200",
    dot: "bg-emerald-500",
  },
  RENTED: {
    label: "Đang cho thuê",
    badge: "bg-blue-100 text-blue-800 border-blue-200",
    dot: "bg-blue-500",
  },
  MAINTENANCE: {
    label: "Đang bảo dưỡng",
    badge: "bg-amber-100 text-amber-800 border-amber-200",
    dot: "bg-amber-500",
  },
};

/**
 * Gộp trạng thái vận hành và trạng thái hiển thị của xe thành 1 nhãn duy nhất, gọn gàng, không mâu thuẫn.
 */
export const getUnifiedVehicleBadge = (v) => {
  const listing = v?.listing_status || "APPROVED";
  if (listing === "PENDING_REVIEW") {
    return {
      label: "Chờ duyệt đăng xe",
      badge: "bg-amber-100 text-amber-800 border-amber-300",
      dot: "bg-amber-500",
    };
  }
  if (listing === "REJECTED") {
    return {
      label: "Cần chỉnh sửa lại",
      badge: "bg-rose-100 text-rose-800 border-rose-200",
      dot: "bg-rose-500",
    };
  }
  if (v?.status === "RENTED") {
    return {
      label: "Đang cho thuê",
      badge: "bg-blue-100 text-blue-800 border-blue-200",
      dot: "bg-blue-500",
    };
  }
  if (v?.status === "MAINTENANCE") {
    return {
      label: "Đang bảo dưỡng",
      badge: "bg-amber-100 text-amber-800 border-amber-200",
      dot: "bg-amber-500",
    };
  }
  if (listing === "PAUSED") {
    return {
      label: "Đang ẩn khỏi sàn",
      badge: "bg-slate-200 text-slate-700 border-slate-300",
      dot: "bg-slate-500",
    };
  }
  return {
    label: "Sẵn sàng đón khách",
    badge: "bg-emerald-100 text-emerald-800 border-emerald-200",
    dot: "bg-emerald-500",
  };
};

export const formatPickupScheduleSummary = (c) => {
  if (!c) return "";
  const timePart = c.start_datetime
    ? formatDateTime(c.start_datetime)
    : formatDate(c.start_date);
  if (c.rental_type === "WITH_DRIVER") {
    const loc = c.pickup_location ? ` tại ${c.pickup_location}` : "";
    return `Tài xế đón lúc ${timePart}${loc}`;
  }
  if (c.delivery_address && c.delivery_address.trim()) {
    return `Giao xe tận nơi lúc ${timePart} tại ${c.delivery_address}`;
  }
  return `Khách lấy xe tại bãi lúc ${timePart}`;
};

export const LISTING_STATUS_META = {
  DRAFT: {
    label: "Bản nháp",
    cls: "bg-slate-100 text-slate-700 border-slate-300",
  },
  PENDING_REVIEW: {
    label: "Chờ duyệt đăng xe",
    cls: "bg-amber-100 text-amber-800 border-amber-300",
  },
  APPROVED: {
    label: "Đang mở nhận khách",
    cls: "bg-emerald-100 text-emerald-800 border-emerald-200",
  },
  REJECTED: {
    label: "Cần chỉnh sửa lại",
    cls: "bg-rose-100 text-rose-800 border-rose-200",
  },
  PAUSED: {
    label: "Tạm ngừng nhận khách",
    cls: "bg-slate-200 text-slate-700 border-slate-300",
  },
};

export const LICENSE_STATUS_META = {
  UNSUBMITTED: {
    label: "Chưa gửi bằng lái",
    cls: "bg-slate-100 text-slate-700 border-slate-300",
  },
  PENDING: {
    label: "Đang chờ duyệt",
    cls: "bg-amber-100 text-amber-800 border-amber-300",
  },
  VERIFIED: {
    label: "Đã xác thực bằng lái ✓",
    cls: "bg-emerald-100 text-emerald-800 border-emerald-200",
  },
  REJECTED: {
    label: "Cần gửi lại ảnh rõ hơn",
    cls: "bg-rose-100 text-rose-800 border-rose-200",
  },
};

export const LICENSE_CLASS_OPTIONS_2024 = [
  { value: "B_AUTO", label: "Hạng B — Chỉ lái số tự động (đến 08 chỗ không kể ghế lái)" },
  { value: "B", label: "Hạng B — Số sàn & tự động (đến 08 chỗ không kể ghế lái)" },
  { value: "C1", label: "Hạng C1 — Xe tải 3.5–7.5 tấn & các xe hạng B" },
  { value: "C", label: "Hạng C — Xe tải trên 7.5 tấn & các xe hạng B, C1" },
  { value: "D1", label: "Hạng D1 — Xe chở người trên 08 đến 16 chỗ" },
  { value: "D2", label: "Hạng D2 — Xe chở người trên 16 đến 29 chỗ" },
  { value: "D", label: "Hạng D — Xe chở người trên 29 chỗ" },
];

export const CONTRACT_STATUS_META = {
  REQUESTED: {
    label: "Chờ chủ xe chốt lịch",
    cls: "bg-purple-100 text-purple-800 border-purple-200",
  },
  AWAITING_DEPOSIT: {
    label: "Đã chốt lịch • Chờ chuyển cọc",
    cls: "bg-amber-100 text-amber-800 border-amber-200",
  },
  DEPOSIT_SUBMITTED: {
    label: "Đã gửi cọc • Chờ chủ xe duyệt",
    cls: "bg-sky-100 text-sky-800 border-sky-200",
  },
  CONFIRMED: {
    label: "Đã duyệt thuê • Chờ giao xe",
    cls: "bg-blue-100 text-blue-800 border-blue-200",
  },
  PENDING_HANDOVER: {
    label: "Đã duyệt thuê • Chờ giao xe",
    cls: "bg-blue-100 text-blue-800 border-blue-200",
  },
  NEGOTIATING_CANCEL: {
    label: "Đang thương lượng hủy",
    cls: "bg-orange-100 text-orange-800 border-orange-200",
  },
  ACTIVE: {
    label: "Đang trong chuyến đi",
    cls: "bg-indigo-100 text-[#00236f] border-indigo-200",
  },
  COMPLETED: {
    label: "Đã hoàn thành chuyến",
    cls: "bg-emerald-100 text-emerald-800 border-emerald-200",
  },
  CANCELLED: {
    label: "Đã hủy chuyến",
    cls: "bg-rose-100 text-rose-800 border-rose-200",
  },
  EXPIRED: {
    label: "Quá hạn giữ đơn",
    cls: "bg-slate-200 text-slate-700 border-slate-300",
  },
  REJECTED: {
    label: "Chủ xe từ chối",
    cls: "bg-red-100 text-red-800 border-red-200",
  },
};

export const RENTAL_TYPE_LABEL = {
  SELF_DRIVE: "Tự lái",
  WITH_DRIVER: "Có tài xế",
};

export const CHAUFFEUR_PACKAGE_OPTIONS = [
  {
    value: "CITY_DAILY",
    label: "Nội thành trọn gói theo ngày",
    hint: "Phù hợp đi công tác, cưới hỏi, di chuyển linh hoạt trong thành phố cả ngày",
  },
  {
    value: "CITY_HOURLY",
    label: "Nội thành tính theo giờ (tối thiểu 4 giờ)",
    hint: "Tiết kiệm khi chỉ cần đưa đón sân bay, gặp đối tác vài tiếng trong ngày",
  },
  {
    value: "INTERCITY_KM",
    label: "Liên tỉnh tính theo số km lộ trình",
    hint: "Tính cước minh bạch theo quãng đường dự kiến đi tỉnh",
  },
  {
    value: "INTERCITY_TRIP",
    label: "Liên tỉnh trọn gói theo chuyến",
    hint: "Trọn gói xe và tài xế phục vụ xuyên suốt hành trình đi tỉnh nhiều điểm",
  },
];

export const CHAUFFEUR_PACKAGE_LABEL = {
  NONE: "Tự lái",
  CITY_HOURLY: "Nội thành theo giờ",
  CITY_DAILY: "Nội thành theo ngày",
  INTERCITY_KM: "Liên tỉnh theo km",
  INTERCITY_TRIP: "Liên tỉnh trọn gói chuyến",
};

export const INCIDENT_TYPE_META = {
  ACCIDENT: "Va chạm / trầy xước xe",
  TRAFFIC_FINE: "Vi phạm giao thông / phạt nguội",
  VEHICLE_BREAKDOWN: "Xe gặp sự cố kỹ thuật trên đường",
  BILLING_DISPUTE: "Khiếu nại chi phí / tiền cọc",
  OTHER: "Vấn đề phát sinh khác",
};

export const INCIDENT_STATUS_META = {
  OPEN: {
    label: "Mới gửi báo cáo",
    cls: "bg-rose-100 text-rose-800 border-rose-200",
  },
  UNDER_REVIEW: {
    label: "Đang xác minh",
    cls: "bg-amber-100 text-amber-800 border-amber-200",
  },
  RESOLVED: {
    label: "Đã có quyết định phân xử",
    cls: "bg-emerald-100 text-emerald-800 border-emerald-200",
  },
  CLOSED: {
    label: "Đã đóng hồ sơ",
    cls: "bg-slate-200 text-slate-700 border-slate-300",
  },
};

export const SEVERITY_META = {
  LOW: { label: "Mức nhẹ", cls: "bg-slate-100 text-slate-700" },
  MEDIUM: { label: "Trung bình", cls: "bg-amber-100 text-amber-800" },
  HIGH: { label: "Nghiêm trọng", cls: "bg-rose-100 text-rose-800" },
};

export const ROLE_LABEL_VI = {
  CUSTOMER: "Khách thuê",
  DRIVER: "Chủ xe / Tài xế",
  OWNER: "Chủ xe",
  ADMIN: "Quản trị viên",
  SYSTEM: "Hệ thống tự động",
};

export const VEHICLE_TRIGGER_LABEL_VI = {
  INITIAL_REGISTER: "Đăng ký xe mới",
  START_RENTAL: "Bàn giao xe cho khách",
  SEND_TO_MAINTENANCE: "Đưa xe đi bảo dưỡng",
  RETURN_GOOD: "Nhận lại xe bình thường",
  RETURN_NEED_MAINTENANCE: "Nhận xe & chuyển bảo dưỡng",
  FINISH_MAINTENANCE: "Hoàn tất bảo dưỡng",
};
