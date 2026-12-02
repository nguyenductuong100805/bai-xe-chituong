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
