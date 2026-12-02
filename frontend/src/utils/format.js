export const formatVND = (amount) => {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return "0 ₫";
  return new Intl.NumberFormat("vi-VN", {
    style: "currency",
    currency: "VND",
    maximumFractionDigits: 0,
  }).format(amount);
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

export const STATUS_META = {
  AVAILABLE: {
    label: "Rảnh",
    badge: "bg-emerald-100 text-emerald-800 border-emerald-200",
    dot: "bg-emerald-500",
  },
  RENTED: {
    label: "Đang thuê",
    badge: "bg-blue-100 text-blue-800 border-blue-200",
    dot: "bg-blue-500",
  },
  MAINTENANCE: {
    label: "Bảo trì",
    badge: "bg-amber-100 text-amber-800 border-amber-200",
    dot: "bg-amber-500",
  },
};

export const LISTING_STATUS_META = {
  DRAFT: {
    label: "Bản nháp",
    cls: "bg-slate-100 text-slate-700 border-slate-300",
  },
  PENDING_REVIEW: {
    label: "Chờ Admin duyệt",
    cls: "bg-amber-100 text-amber-800 border-amber-300",
  },
  APPROVED: {
    label: "Đang hiển thị trên sàn",
    cls: "bg-emerald-100 text-emerald-800 border-emerald-200",
  },
  REJECTED: {
    label: "Từ chối duyệt",
    cls: "bg-rose-100 text-rose-800 border-rose-200",
  },
  PAUSED: {
    label: "Đang tạm ẩn",
    cls: "bg-slate-200 text-slate-700 border-slate-300",
  },
};

export const LICENSE_STATUS_META = {
  UNSUBMITTED: {
    label: "Chưa gửi xác thực",
    cls: "bg-slate-100 text-slate-700 border-slate-300",
  },
  PENDING: {
    label: "Chờ Admin duyệt",
    cls: "bg-amber-100 text-amber-800 border-amber-300",
  },
  VERIFIED: {
    label: "Đã xác thực GPLX ✓",
    cls: "bg-emerald-100 text-emerald-800 border-emerald-200",
  },
  REJECTED: {
    label: "Bị từ chối",
    cls: "bg-rose-100 text-rose-800 border-rose-200",
  },
};

export const LICENSE_CLASS_OPTIONS_2024 = [
  { value: "B_AUTO", label: "Hạng B — Chỉ số tự động (đến 08 chỗ không kể ghế lái)" },
  { value: "B", label: "Hạng B — Số sàn & tự động (đến 08 chỗ không kể ghế lái)" },
  { value: "C1", label: "Hạng C1 — Tải 3.5–7.5 tấn & xe hạng B" },
  { value: "C", label: "Hạng C — Tải trên 7.5 tấn & xe hạng B, C1" },
  { value: "D1", label: "Hạng D1 — Chở người trên 08 đến 16 chỗ" },
  { value: "D2", label: "Hạng D2 — Chở người trên 16 đến 29 chỗ" },
  { value: "D", label: "Hạng D — Chở người trên 29 chỗ" },
];

export const CONTRACT_STATUS_META = {
  REQUESTED: {
    label: "Chờ chủ xe duyệt",
    cls: "bg-purple-100 text-purple-800 border-purple-200",
  },
  AWAITING_DEPOSIT: {
    label: "Chờ chuyển cọc",
    cls: "bg-amber-100 text-amber-800 border-amber-200",
  },
  DEPOSIT_SUBMITTED: {
    label: "Chờ đối soát cọc",
    cls: "bg-sky-100 text-sky-800 border-sky-200",
  },
  CONFIRMED: {
    label: "Đã giữ lịch • Chờ giao xe",
    cls: "bg-blue-100 text-blue-800 border-blue-200",
  },
  PENDING_HANDOVER: {
    label: "Chờ nhận xe",
    cls: "bg-blue-100 text-blue-800 border-blue-200",
  },
  NEGOTIATING_CANCEL: {
    label: "Đang thương lượng hủy",
    cls: "bg-orange-100 text-orange-800 border-orange-200",
  },
  ACTIVE: {
    label: "Đang chạy",
    cls: "bg-indigo-100 text-[#00236f] border-indigo-200",
  },
  COMPLETED: {
    label: "Đã hoàn tất",
    cls: "bg-emerald-100 text-emerald-800 border-emerald-200",
  },
  CANCELLED: {
    label: "Đã hủy",
    cls: "bg-rose-100 text-rose-800 border-rose-200",
  },
  EXPIRED: {
    label: "Hết hạn tự động",
    cls: "bg-slate-200 text-slate-700 border-slate-300",
  },
  REJECTED: {
    label: "Bị từ chối",
    cls: "bg-red-100 text-red-800 border-red-200",
  },
};

export const RENTAL_TYPE_LABEL = {
  SELF_DRIVE: "Tự lái",
  WITH_DRIVER: "Có tài xế",
};
