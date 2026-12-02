import { useState } from "react";
import { AlertTriangle, Camera, CheckCircle2, Trash2, Upload, X } from "lucide-react";
import { api } from "../api/client";
import {
  INCIDENT_STATUS_META,
  INCIDENT_TYPE_META,
  ROLE_LABEL_VI,
  SEVERITY_META,
  formatDateTime,
  formatMoneyInput,
  formatVND,
  parseMoneyInput,
} from "../utils/format";

export default function IncidentReportModal({
  contract,
  reporterRole,
  reporterName,
  onClose,
  onSuccess,
}) {
  const [form, setForm] = useState({
    incident_type: "ACCIDENT",
    severity: "MEDIUM",
    description: "",
    claimed_amount: 0,
  });
  const [evidenceUrls, setEvidenceUrls] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleUploadEvidence = async (file) => {
    if (!file) return;
    setUploading(true);
    setError("");
    try {
      const { url } = await api.uploadVehicleMedia(file);
      setEvidenceUrls((prev) => [...prev, url]);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (form.description.trim().length < 5) {
      setError("Vui lòng mô tả rõ sự việc hoặc nội dung khiếu nại (ít nhất 5 ký tự).");
      return;
    }
    setSubmitting(true);
    try {
      await api.createIncident({
        contract_id: contract.id,
        incident_type: form.incident_type,
        severity: form.severity,
        description: form.description.trim(),
        evidence_urls: evidenceUrls,
        claimed_amount: Number(form.claimed_amount) || 0,
        reporter_role: reporterRole,
        reporter_name: reporterName,
      });
      onSuccess?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const existingIncidents = contract.incidents || [];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 p-4">
      <div className="max-h-[92vh] w-full max-w-xl overflow-y-auto rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl bg-rose-50 p-2 text-rose-600">
              <AlertTriangle className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Báo cáo Sự cố & Gửi Khiếu nại Chuyến đi
              </h3>
              <p className="text-xs text-slate-500">
                Đơn {contract.contract_code} • {contract.vehicle?.brand} {contract.vehicle?.model} ({contract.vehicle?.license_plate})
              </p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-4 p-6">
          {existingIncidents.length > 0 && (
            <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs">
              <div className="font-bold text-slate-800">
                Hồ sơ sự cố đã ghi nhận trên chuyến này ({existingIncidents.length}):
              </div>
              {existingIncidents.map((inc) => {
                const stMeta = INCIDENT_STATUS_META[inc.status] || INCIDENT_STATUS_META.OPEN;
                const sevMeta = SEVERITY_META[inc.severity] || SEVERITY_META.MEDIUM;
                return (
                  <div key={inc.id} className="rounded-xl border border-slate-200/80 bg-white p-3 space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-slate-900">
                        {INCIDENT_TYPE_META[inc.incident_type] || "Sự cố phát sinh"}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${sevMeta.cls}`}>
                          {sevMeta.label}
                        </span>
                        <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${stMeta.cls}`}>
                          {stMeta.label}
                        </span>
                      </div>
                    </div>
                    <p className="text-slate-600">{inc.description}</p>
                    <div className="text-[11px] text-slate-500">
                      Người gửi: <strong>{inc.reporter_name}</strong> ({ROLE_LABEL_VI[inc.reporter_role] || "Thành viên"}) •{" "}
                      {formatDateTime(inc.created_at)}
                      {inc.claimed_amount > 0 && (
                        <> • Đề xuất bồi hoàn: <strong>{formatVND(inc.claimed_amount)}</strong></>
                      )}
                    </div>
                    {inc.admin_resolution_note && (
                      <div className="mt-1.5 rounded-lg border border-emerald-200 bg-emerald-50 p-2 text-emerald-900">
                        <div className="flex items-center gap-1 font-bold">
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                          Quyết định phân xử từ Ban quản trị:
                        </div>
                        <p className="mt-0.5">{inc.admin_resolution_note}</p>
                        {inc.resolved_compensation_amount > 0 && (
                          <p className="mt-0.5 font-bold">
                            Mức bồi hoàn / khấu trừ chốt: {formatVND(inc.resolved_compensation_amount)}
                          </p>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-semibold text-red-700">
                {error}
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">Loại sự việc *</label>
                <select
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  value={form.incident_type}
                  onChange={(e) => setForm({ ...form, incident_type: e.target.value })}
                >
                  {Object.entries(INCIDENT_TYPE_META).map(([val, label]) => (
                    <option key={val} value={val}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">Mức độ ảnh hưởng</label>
                <select
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  value={form.severity}
                  onChange={(e) => setForm({ ...form, severity: e.target.value })}
                >
                  <option value="LOW">Mức nhẹ (trao đổi ghi nhận)</option>
                  <option value="MEDIUM">Trung bình (cần hỗ trợ xử lý)</option>
                  <option value="HIGH">Nghiêm trọng (cần phân xử gấp)</option>
                </select>
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">
                Số tiền yêu cầu bồi thường / hoàn trả dự kiến (VNĐ, không bắt buộc)
              </label>
              <input
                type="text"
                inputMode="numeric"
                placeholder="0"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold text-[#00236f]"
                value={formatMoneyInput(form.claimed_amount)}
                onChange={(e) =>
                  setForm({ ...form, claimed_amount: parseMoneyInput(e.target.value) })
                }
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">
                Mô tả chi tiết sự việc *
              </label>
              <textarea
                rows={3}
                required
                placeholder="Ghi rõ thời gian, tình huống phát sinh hoặc nội dung cần Ban quản trị phân xử..."
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-[#00236f] focus:outline-none"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs font-semibold text-slate-600">
                <span className="flex items-center gap-1.5">
                  <Camera className="h-4 w-4 text-[#00236f]" /> Ảnh minh chứng hiện trường / hóa đơn ({evidenceUrls.length})
                </span>
                {uploading && <span className="text-blue-600">Đang tải ảnh...</span>}
              </div>
              <div className="flex flex-wrap gap-2">
                {evidenceUrls.map((url, idx) => (
                  <div key={idx} className="relative">
                    <img src={url} alt={`Minh chứng ${idx + 1}`} className="h-16 w-20 rounded-xl border object-cover" />
                    <button
                      type="button"
                      onClick={() => setEvidenceUrls((prev) => prev.filter((_, i) => i !== idx))}
                      className="absolute right-1 top-1 rounded-full bg-red-600 p-0.5 text-white"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                ))}
                <label className="flex h-16 w-20 cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50 text-[10px] text-slate-500 hover:bg-slate-100">
                  <Upload className="mb-0.5 h-3.5 w-3.5" /> Thêm ảnh
                  <input
                    type="file"
                    accept="image/*"
                    className="hidden"
                    onChange={(e) => handleUploadEvidence(e.target.files?.[0])}
                  />
                </label>
              </div>
            </div>

            <div className="flex justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50"
              >
                Đóng
              </button>
              <button
                type="submit"
                disabled={submitting || uploading}
                className="rounded-xl bg-rose-600 px-5 py-2 text-sm font-bold text-white hover:bg-rose-700 disabled:opacity-50"
              >
                {submitting ? "Đang gửi..." : "Gửi báo cáo lên Ban quản trị"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
