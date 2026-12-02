import { useState } from "react";
import { Camera, CheckCircle2, Trash2, Upload, X } from "lucide-react";
import { api } from "../api/client";
import { formatVehicleName } from "../utils/format";

export default function HandoverConfirmModal({
  contract,
  actorRole, // "CUSTOMER" | "DRIVER" | "ADMIN"
  onClose,
  onSuccess,
}) {
  const isSelfDrive = contract.rental_type === "SELF_DRIVE";
  const [form, setForm] = useState({
    handover_odometer: contract.handover_odometer || contract.vehicle?.current_odometer || 0,
    handover_fuel_percent: contract.handover_fuel_percent || 100,
    handover_notes: contract.handover_notes || "Xe nguyên vẹn, đầy đủ giấy tờ",
  });
  const [photos, setPhotos] = useState(contract.handover_photos || []);
  const [uploading, setUploading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleUploadPhoto = async (file) => {
    if (!file) return;
    setUploading(true);
    setError("");
    try {
      const { url } = await api.uploadVehicleMedia(file);
      setPhotos((prev) => [...prev, url]);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (photos.length === 0) {
      setError("Vui lòng tải lên ít nhất 1 ảnh xác minh tình trạng xe lúc nhận.");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      await api.confirmHandover(contract.id, {
        actor_role: actorRole,
        handover_odometer: Number(form.handover_odometer),
        handover_fuel_percent: Number(form.handover_fuel_percent),
        handover_notes: form.handover_notes,
        handover_photos: photos,
      });
      onSuccess();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
      <div className="max-h-[92vh] w-full max-w-xl overflow-y-auto rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b px-6 py-4">
          <div>
            <h3 className="text-base font-bold text-[#131b2e]">
              Xác nhận Nhận xe Tại chỗ ({isSelfDrive ? "Tự lái" : "Có tài xế"})
            </h3>
            <p className="text-xs text-slate-500">
              {contract.contract_code} &bull; {formatVehicleName(contract.vehicle?.brand, contract.vehicle?.model)} ({contract.vehicle?.license_plate})
            </p>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-6 text-sm">
          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-red-700">
              {error}
            </div>
          )}

          <div className="rounded-xl bg-[#f2f3ff] p-3 text-xs text-slate-700">
            <div>
              • Xác nhận của Khách hàng:{" "}
              <strong>{contract.customer_handover_confirmed ? "Đã xác nhận ✓" : "Chưa xác nhận"}</strong>
            </div>
            <div>
              • Xác nhận của Chủ xe / Tài xế:{" "}
              <strong>{contract.owner_handover_confirmed ? "Đã xác nhận ✓" : "Chưa xác nhận"}</strong>
            </div>
            <p className="mt-1 text-[11px] text-[#00236f]">
              Khi cả 2 bên cùng xác nhận (hoặc Admin chốt), đồng hồ tính giờ thuê xe sẽ bắt đầu chạy ngay!
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">
                Số ODO lúc nhận (km)
              </label>
              <input
                type="number"
                min="0"
                required
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                value={form.handover_odometer}
                onChange={(e) => setForm({ ...form, handover_odometer: e.target.value })}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">
                Mức nhiên liệu / Pin (%)
              </label>
              <input
                type="number"
                min="0"
                max="100"
                required
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                value={form.handover_fuel_percent}
                onChange={(e) => setForm({ ...form, handover_fuel_percent: e.target.value })}
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">
              Khai báo tình trạng xe tại chỗ (thân vỏ, nội thất, điểm đón...)
            </label>
            <textarea
              rows={2}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              value={form.handover_notes}
              onChange={(e) => setForm({ ...form, handover_notes: e.target.value })}
            />
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between text-xs font-semibold text-slate-700">
              <span className="flex items-center gap-1.5">
                <Camera className="h-4 w-4 text-[#00236f]" /> Ảnh xác minh lúc nhận xe * ({photos.length})
              </span>
              {uploading && <span className="text-blue-600">Đang tải...</span>}
            </div>

            <div className="flex flex-wrap gap-2">
              {photos.map((url, idx) => (
                <div key={idx} className="relative">
                  <img src={url} alt={`Nhận xe ${idx + 1}`} className="h-20 w-24 rounded-xl border object-cover" />
                  <button
                    type="button"
                    onClick={() => setPhotos((prev) => prev.filter((_, i) => i !== idx))}
                    className="absolute right-1 top-1 rounded-full bg-red-600 p-1 text-white"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))}
              <label className="flex h-20 w-24 cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50 text-[11px] text-slate-500 hover:bg-slate-100">
                <Upload className="mb-1 h-4 w-4" /> Thêm ảnh
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => handleUploadPhoto(e.target.files?.[0])}
                />
              </label>
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600"
            >
              Đóng
            </button>
            <button
              type="submit"
              disabled={submitting || uploading}
              className="flex items-center gap-1.5 rounded-xl bg-[#00236f] px-5 py-2 text-xs font-bold text-white hover:bg-[#1e3a8a] disabled:opacity-50"
            >
              <CheckCircle2 className="h-4 w-4" />
              {submitting ? "Đang xác nhận..." : "Xác nhận nhận xe tại chỗ"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
