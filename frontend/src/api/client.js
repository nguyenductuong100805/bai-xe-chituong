const API_BASE = "/api";
const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL;
const SUPABASE_KEY = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;
const SUPABASE_BUCKET = "vehicle-media";

const AUTH_STORAGE_KEY = "nhaxechituong_auth";
const ADMIN_AUTH_STORAGE_KEY = "nhaxechituong_admin_auth";

const FIELD_LABELS_VI = {
  username: "Tên đăng nhập",
  password: "Mật khẩu",
  full_name: "Họ và tên",
  customer_name: "Họ tên người thuê",
  phone: "Số điện thoại",
  customer_phone: "Số điện thoại",
  id_card: "Số CCCD / Căn cước",
  customer_id_card: "Số CCCD / Căn cước",
  driver_license: "Số bằng lái xe",
  license_class: "Hạng bằng lái",
  license_front_url: "Ảnh mặt trước bằng lái",
  license_plate: "Biển số xe",
  reason: "Lý do",
  description: "Nội dung mô tả",
  admin_resolution_note: "Quyết định xử lý",
  comment: "Nhận xét",
  message: "Nội dung tin nhắn",
  estimated_trip_km: "Quãng đường dự kiến",
  overnight_nights: "Số đêm lưu trú",
};

const TECHNICAL_LEAK_PATTERN =
  /(\bSELECT\b|\bINSERT\s+INTO\b|\bUPDATE\b.*\bSET\b|\bDELETE\s+FROM\b|SQLAlchemy|psycopg2|sqlite3|Traceback|IntegrityError|OperationalError|SyntaxError|\[object Object\])/i;

function sanitizeUserMessage(rawText, status) {
  if (!rawText) {
    return status >= 500
      ? "Hệ thống đang bận xử lý dữ liệu, vui lòng thử lại sau giây lát."
      : "Thông tin chưa hợp lệ, vui lòng kiểm tra lại.";
  }
  const text = String(rawText).trim();
  if (!text || TECHNICAL_LEAK_PATTERN.test(text) || text.startsWith("<!DOCTYPE") || text.startsWith("<html")) {
    if (status === 409) {
      return "Thông tin bạn nhập bị trùng với dữ liệu đã có trên hệ thống. Vui lòng kiểm tra lại.";
    }
    if (status >= 500) {
      return "Hệ thống đang bận xử lý dữ liệu, vui lòng thử lại sau giây lát.";
    }
    return "Thông tin nhập vào chưa hợp lệ, vui lòng kiểm tra lại.";
  }
  return text;
}

function formatApiErrorDetail(detail, status) {
  if (!detail) return sanitizeUserMessage("", status);
  if (typeof detail === "string") return sanitizeUserMessage(detail, status);
  if (Array.isArray(detail)) {
    const combined = detail
      .map((item) => {
        if (typeof item === "string") return item;
        const rawField = Array.isArray(item?.loc) ? item.loc[item.loc.length - 1] : "";
        const fieldVi = FIELD_LABELS_VI[rawField] || "Thông tin nhập vào";
        let msg = item?.msg || "chưa hợp lệ";
        const minMatch = msg.match(/at least (\d+) character/i);
        if (minMatch) {
          msg = `cần có ít nhất ${minMatch[1]} ký tự`;
        } else if (/field required/i.test(msg)) {
          msg = "không được để trống";
        } else if (/greater than/i.test(msg)) {
          msg = "phải lớn hơn mức tối thiểu";
        } else {
          msg = msg.replace(/^Value error,\s*/i, "");
        }
        return `${fieldVi}: ${msg}`;
      })
      .join(" • ");
    return sanitizeUserMessage(combined, status);
  }
  if (typeof detail === "object") {
    return sanitizeUserMessage(detail.message || detail.error || "", status);
  }
  return sanitizeUserMessage(String(detail), status);
}

function getActiveAccessToken() {
  try {
    const cleanPath = window.location.pathname.replace(/\/+$/, "");
    const isAdminRoute =
      cleanPath === "/admin" ||
      cleanPath === "/admin.html" ||
      window.location.hash === "#/admin";
    const primaryKey = isAdminRoute ? ADMIN_AUTH_STORAGE_KEY : AUTH_STORAGE_KEY;
    const raw = localStorage.getItem(primaryKey) || localStorage.getItem(AUTH_STORAGE_KEY) || localStorage.getItem(ADMIN_AUTH_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed?.access_token || null;
  } catch {
    return null;
  }
}

function compressImageFile(file, maxDim = 1280, quality = 0.84) {
  return new Promise((resolve, reject) => {
    if (!file.type || !file.type.startsWith("image/")) {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error("Không thể đọc tệp trên thiết bị."));
      reader.readAsDataURL(file);
      return;
    }

    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        let { width, height } = img;
        if (width > maxDim || height > maxDim) {
          if (width >= height) {
            height = Math.round((height * maxDim) / width);
            width = maxDim;
          } else {
            width = Math.round((width * maxDim) / height);
            height = maxDim;
          }
        }
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, 0, 0, width, height);
        resolve(canvas.toDataURL("image/jpeg", quality));
      };
      img.onerror = () => resolve(reader.result);
      img.src = reader.result;
    };
    reader.onerror = () => reject(new Error("Không thể đọc tệp hình ảnh trên thiết bị."));
    reader.readAsDataURL(file);
  });
}

async function request(path, options = {}) {
  const token = getActiveAccessToken();
  const headers = {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });
  const text = await res.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = {
      detail:
        res.status === 413
          ? "Tệp tải lên vượt quá dung lượng cho phép (tối đa 4.5MB). Vui lòng chọn ảnh nhỏ hơn."
          : sanitizeUserMessage(text, res.status),
    };
  }
  if (!res.ok) {
    throw new Error(formatApiErrorDetail(data.detail, res.status));
  }
  return data;
}

export const api = {
  login: (payload) =>
    request("/auth/login", { method: "POST", body: JSON.stringify(payload) }),
  registerCustomer: (payload) =>
    request("/auth/register/customer", { method: "POST", body: JSON.stringify(payload) }),
  registerDriver: (payload) =>
    request("/auth/register/driver", { method: "POST", body: JSON.stringify(payload) }),
  getProfile: (userId) => request(`/auth/profile/${userId}`),
  updateProfile: (userId, payload) =>
    request(`/auth/profile/${userId}`, { method: "PUT", body: JSON.stringify(payload) }),
  updateAvatar: (userId, avatarUrl) =>
    request(`/auth/profile/${userId}/avatar`, {
      method: "PATCH",
      body: JSON.stringify({ avatar_url: avatarUrl }),
    }),
  getLicenseRules: () => request("/auth/license-rules"),
  submitCustomerLicense: (customerId, payload) =>
    request(`/auth/customers/${customerId}/submit-license`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  reviewCustomerLicense: (customerId, payload) =>
    request(`/auth/customers/${customerId}/review-license`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getCustomerKycSignedUrls: (customerId) =>
    request(`/auth/customers/${customerId}/kyc-signed-urls`),
  uploadPrivateKycDocument: async (file) => {
    const dataUrl = await compressImageFile(file, 1400, 0.85);
    const baseName = (file.name || "license").replace(/\.[^.]+$/, "");
    const res = await request("/auth/kyc-upload", {
      method: "POST",
      body: JSON.stringify({
        filename: `${baseName}.jpg`,
        content_base64: dataUrl,
      }),
    });
    return { url: res.storage_ref, previewUrl: dataUrl };
  },
  getCustomers: () => request("/auth/customers"),
  getDrivers: () => request("/auth/drivers"),
  askChatbot: (message, history = []) =>
    request("/chat", {
      method: "POST",
      body: JSON.stringify({ message, history }),
    }),
  getDashboard: () => request("/contracts/dashboard"),
  getOwnerRevenueReport: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    const q = qs.toString();
    return request(`/reports/owner-revenue${q ? `?${q}` : ""}`);
  },
  getIncidents: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    const q = qs.toString();
    return request(`/incidents${q ? `?${q}` : ""}`);
  },
  createIncident: (payload) =>
    request("/incidents", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resolveIncident: (incidentId, payload) =>
    request(`/incidents/${incidentId}/resolve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getPromos: () => request("/contracts/promos"),
  getPolicies: () => request("/contracts/policies"),
  updatePolicy: (key, payload) =>
    request(`/contracts/policies/${encodeURIComponent(key)}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getQuote: (payload) =>
    request("/contracts/quote", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getVehicles: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "" && v !== false) {
        qs.set(k, String(v));
      }
    });
    const q = qs.toString();
    return request(`/vehicles${q ? `?${q}` : ""}`);
  },
  getVehicleDetail: (id) => request(`/vehicles/${id}`),
  createVehicle: (payload) =>
    request("/vehicles", { method: "POST", body: JSON.stringify(payload) }),
  reviewVehicleListing: (vehicleId, payload) =>
    request(`/vehicles/${vehicleId}/review-listing`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateVehicleListingSettings: (vehicleId, payload) =>
    request(`/vehicles/${vehicleId}/listing-settings`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  uploadVehicleMedia: async (file) => {
    if (SUPABASE_URL && SUPABASE_KEY) {
      try {
        const ext = file.name.split(".").pop()?.toLowerCase() || "bin";
        const objectPath = `${Date.now()}-${Math.random().toString(36).slice(2, 10)}.${ext}`;
        const uploadRes = await fetch(
          `${SUPABASE_URL}/storage/v1/object/${SUPABASE_BUCKET}/${objectPath}`,
          {
            method: "POST",
            headers: {
              apikey: SUPABASE_KEY,
              Authorization: `Bearer ${SUPABASE_KEY}`,
              "Content-Type": file.type || "application/octet-stream",
              "x-upsert": "true",
            },
            body: file,
          }
        );
        if (uploadRes.ok) {
          return {
            url: `${SUPABASE_URL}/storage/v1/object/public/${SUPABASE_BUCKET}/${objectPath}`,
          };
        }
      } catch {
        // Tự động chuyển sang kênh lưu dự phòng phía máy chủ nếu kết nối kho ảnh bị gián đoạn
      }
    }

    const isImage = Boolean(file.type && file.type.startsWith("image/"));
    const dataUrl = await compressImageFile(file, 1280, 0.84);
    const filename = isImage
      ? `${(file.name || "image").replace(/\.[^.]+$/, "")}.jpg`
      : file.name;
    return request("/vehicles/upload-media", {
      method: "POST",
      body: JSON.stringify({
        filename,
        content_base64: dataUrl,
      }),
    });
  },
  addVehicleReview: (id, payload) =>
    request(`/vehicles/${id}/reviews`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  sendToMaintenance: (id, payload) =>
    request(`/vehicles/${id}/maintenance`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  finishMaintenance: (id, payload) =>
    request(`/vehicles/${id}/finish-maintenance`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getWorkspaceSync: () => request("/contracts/workspace-sync"),
  getContracts: (status) =>
    request(`/contracts${status ? `?status=${status}` : ""}`),
  getCalendarContracts: (startDate, endDate) =>
    request(`/contracts/calendar?start_date=${startDate}&end_date=${endDate}`),
  createContract: (payload) =>
    request("/contracts", { method: "POST", body: JSON.stringify(payload) }),
  approveBooking: (contractId, payload = {}) =>
    request(`/contracts/${contractId}/approve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  rejectBooking: (contractId, payload) =>
    request(`/contracts/${contractId}/reject`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  submitDeposit: (contractId, payload) =>
    request(`/contracts/${contractId}/submit-deposit`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  confirmDeposit: (contractId, payload = {}) =>
    request(`/contracts/${contractId}/confirm-deposit`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  confirmHandover: (contractId, payload) =>
    request(`/contracts/${contractId}/handover`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  previewExtension: (contractId, payload) =>
    request(`/contracts/${contractId}/extensions/preview`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  requestExtension: (contractId, payload) =>
    request(`/contracts/${contractId}/extensions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resolveExtension: (contractId, extensionId, payload) =>
    request(`/contracts/${contractId}/extensions/${extensionId}/resolve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  submitContractReview: (contractId, payload) =>
    request(`/contracts/${contractId}/reviews`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  previewCancellation: (contractId, cancelledBy = "CUSTOMER") =>
    request(`/contracts/${contractId}/cancel-preview?cancelled_by=${encodeURIComponent(cancelledBy)}`),
  cancelContract: (contractId, payload) =>
    request(`/contracts/${contractId}/cancel`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resolveNegotiation: (contractId, payload) =>
    request(`/contracts/${contractId}/resolve-negotiation`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  previewReturn: (contractId, payload) =>
    request(`/contracts/${contractId}/preview-return`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  returnVehicle: (contractId, payload) =>
    request(`/contracts/${contractId}/return`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getContractStateLogs: (contractId) => request(`/contracts/${contractId}/state-logs`),
  getContractMessages: (contractId) => request(`/contracts/${contractId}/messages`),
  getMessagesSummary: () => request("/contracts/messages-summary"),
  sendContractMessage: (contractId, payload) =>
    request(`/contracts/${contractId}/messages`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getVehiclePaymentInfo: (vehicleId) => request(`/vehicles/${vehicleId}/payment-info`),
  getVehicleCalendar: (vehicleId, startDate, endDate) =>
    request(`/vehicles/${vehicleId}/calendar?start_date=${startDate}&end_date=${endDate}`),
  upsertVehicleCalendar: (vehicleId, payload) =>
    request(`/vehicles/${vehicleId}/calendar`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  upsertVehicleCalendarBulk: (vehicleId, payload) =>
    request(`/vehicles/${vehicleId}/calendar/bulk`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getVehicleSchedule: (vehicleId) => request(`/vehicles/${vehicleId}/schedule`),
  getVehicleWaitlist: (vehicleId) => request(`/vehicles/${vehicleId}/waitlist`),
  joinVehicleWaitlist: (vehicleId, payload) =>
    request(`/vehicles/${vehicleId}/waitlist`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getNotifications: (role, recipientId) => {
    const qs = new URLSearchParams({ role });
    if (recipientId !== undefined && recipientId !== null) {
      qs.set("recipient_id", String(recipientId));
    }
    return request(`/notifications?${qs.toString()}`);
  },
  markNotificationRead: (id) =>
    request(`/notifications/${id}/read`, { method: "POST" }),
  markAllNotificationsRead: (role, recipientId) => {
    const qs = new URLSearchParams({ role });
    if (recipientId !== undefined && recipientId !== null) {
      qs.set("recipient_id", String(recipientId));
    }
    return request(`/notifications/read-all?${qs.toString()}`, { method: "POST" });
  },
  getDirectUnreadCount: () => request("/direct-messages/unread-count"),
  getAdminDirectThreads: () => request("/direct-messages/threads"),
  getMyDirectThread: () => request("/direct-messages/my-thread"),
  getAdminUserDirectThread: (userId) => request(`/direct-messages/thread/${userId}`),
  sendDirectMessage: (payload) =>
    request("/direct-messages/send", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
