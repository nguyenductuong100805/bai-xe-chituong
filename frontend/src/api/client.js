const API_BASE = "/api";
const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL;
const SUPABASE_KEY = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;
const SUPABASE_BUCKET = "vehicle-media";

const FIELD_LABELS_VI = {
  username: "Tên đăng nhập",
  password: "Mật khẩu",
  full_name: "Họ và tên",
  phone: "Số điện thoại",
  customer_phone: "Số điện thoại",
  id_card: "Số CCCD / CMND",
  customer_id_card: "Số CCCD / CMND",
  driver_license: "Số GPLX",
  license_plate: "Biển số xe",
  reason: "Lý do",
  comment: "Nhận xét",
  message: "Nội dung tin nhắn",
};

function formatApiErrorDetail(detail, status) {
  if (!detail) return `Lỗi HTTP ${status}`;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        const rawField = Array.isArray(item?.loc) ? item.loc[item.loc.length - 1] : "";
        const fieldVi = FIELD_LABELS_VI[rawField] || rawField;
        let msg = item?.msg || "Dữ liệu không hợp lệ";
        const minMatch = msg.match(/at least (\d+) character/i);
        if (minMatch) {
          msg = `phải có ít nhất ${minMatch[1]} ký tự`;
        } else if (/field required/i.test(msg)) {
          msg = "không được để trống";
        } else if (/greater than/i.test(msg)) {
          msg = "giá trị phải lớn hơn mức tối thiểu";
        }
        return fieldVi ? `${fieldVi}: ${msg}` : msg;
      })
      .join(" • ");
  }
  if (typeof detail === "object") {
    return detail.message || detail.error || JSON.stringify(detail);
  }
  return String(detail);
}

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const text = await res.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { detail: res.status === 413 ? "File vượt quá giới hạn 4.5MB của Vercel Serverless." : text };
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
  getCustomers: () => request("/auth/customers"),
  getDrivers: () => request("/auth/drivers"),
  askChatbot: (message, history = []) =>
    request("/chat", {
      method: "POST",
      body: JSON.stringify({ message, history }),
    }),
  getDashboard: () => request("/contracts/dashboard"),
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
      if (!uploadRes.ok) {
        const errBody = await uploadRes.json().catch(() => ({}));
        throw new Error(
          errBody.message || errBody.error || "Upload lên Supabase Storage thất bại (kiểm tra bucket 'vehicle-media')."
        );
      }
      return {
        url: `${SUPABASE_URL}/storage/v1/object/public/${SUPABASE_BUCKET}/${objectPath}`,
      };
    }

    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = async () => {
        try {
          const res = await request("/vehicles/upload-media", {
            method: "POST",
            body: JSON.stringify({
              filename: file.name,
              content_base64: reader.result,
            }),
          });
          resolve(res);
        } catch (err) {
          reject(err);
        }
      };
      reader.onerror = () => reject(new Error("Không thể đọc file tải lên"));
      reader.readAsDataURL(file);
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
};
