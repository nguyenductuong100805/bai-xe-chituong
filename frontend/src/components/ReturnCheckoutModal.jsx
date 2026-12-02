import { useEffect, useState } from "react";
import { Calculator, Camera, CheckCircle2, Trash2, Upload, X } from "lucide-react";
import { api } from "../api/client";
import { formatDate, formatMoneyInput, formatVND, parseMoneyInput } from "../utils/format";

export default function ReturnCheckoutModal({ contract, onClose, onSuccess }) {
  const [form, setForm] = useState({
    actual_return_date: contract.expected_end_date,
    return_odometer: contract.handover_odometer + 200,
    return_fuel_percent: contract.handover_fuel_percent,
    late_hours: 0,
    cleaning_fee: 0,
    damage_fee: 0,
    need_maintenance: false,
    maintenance_description: "",
    return_notes: "Đã kiểm tra xe khi nhận lại",
  });
  const [preview, setPreview] = useState(null);
  const [returnPhotos, setReturnPhotos] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleUploadReturnPhoto = async (file) => {
    if (!file) return;
    setUploading(true);
    try {
      const { url } = await api.uploadVehicleMedia(file);
      setReturnPhotos((prev) => [...prev, url]);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  useEffect(() => {
    let active = true;
    const loadPreview = async () => {
      try {
        const res = await api.previewReturn(contract.id, {
          ...form,
          return_odometer: Number(form.return_odometer),
          return_fuel_percent: Number(form.return_fuel_percent),
          late_hours: Number(form.late_hours),
          cleaning_fee: Number(form.cleaning_fee),
          damage_fee: Number(form.damage_fee),
        });
        if (active) {
          setPreview(res);
          setError("");
        }
      } catch (err) {
        if (active) setError(err.message);
      }
    };
    loadPreview();
    return () => {
      active = false;
    };
  }, [contract.id, form]);

  const handleCheckout = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api.returnVehicle(contract.id, {
        ...form,
        return_odometer: Number(form.return_odometer),
        return_fuel_percent: Number(form.return_fuel_percent),
        late_hours: Number(form.late_hours),
        cleaning_fee: Number(form.cleaning_fee),
        damage_fee: Number(form.damage_fee),
        return_photos: returnPhotos,
      });
      onSuccess();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-emerald-50 p-2 text-emerald-600">
              <Calculator className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-lg font-bold text-slate-900">
                Nghiệm Thu Trả Xe & Quyết Toán Hợp Đồng
              </h3>
              <p className="text-xs text-slate-500">
                Hợp đồng {contract.contract_code} • {contract.vehicle?.brand}{" "}
                {contract.vehicle?.model} ({contract.vehicle?.license_plate})
              </p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleCheckout} className="space-y-4 p-6">
          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="grid grid-cols-2 gap-3 rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
            <div>
              Khách hàng: <strong className="text-slate-900">{contract.customer?.full_name}</strong>
            </div>
            <div>
              Thời gian dự kiến:{" "}
              <strong className="text-slate-900">
                {formatDate(contract.start_date)} → {formatDate(contract.expected_end_date)}
              </strong>
            </div>
            <div>
              Số km lúc giao: <strong className="text-slate-900">{contract.handover_odometer.toLocaleString()} km</strong>
            </div>
            <div>
              Xăng lúc giao: <strong className="text-slate-900">{contract.handover_fuel_percent}%</strong>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">Ngày trả thực tế</label>
              <input
                type="date"
                required
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                value={form.actual_return_date}
                onChange={(e) => setForm({ ...form, actual_return_date: e.target.value })}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">Số km đồng hồ khi trả</label>
              <input
                type="number"
                min={contract.handover_odometer}
                required
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                value={form.return_odometer}
                onChange={(e) => setForm({ ...form, return_odometer: e.target.value })}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">Mức nhiên liệu khi trả (%)</label>
              <input
                type="number"
                min="0"
                max="100"
                required
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                value={form.return_fuel_percent}
                onChange={(e) => setForm({ ...form, return_fuel_percent: e.target.value })}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">
                Số giờ trễ thêm (vượt ngưỡng tự làm tròn +1 ngày)
              </label>
              <input
                type="number"
                min="0"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                value={form.late_hours}
                onChange={(e) => setForm({ ...form, late_hours: e.target.value })}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">Phí vệ sinh / khử mùi (VNĐ)</label>
              <input
                type="text"
                inputMode="numeric"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold text-[#00236f]"
                value={formatMoneyInput(form.cleaning_fee)}
                onChange={(e) =>
                  setForm({ ...form, cleaning_fee: parseMoneyInput(e.target.value) })
                }
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">Phí bồi thường hư hỏng (VNĐ)</label>
              <input
                type="text"
                inputMode="numeric"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold text-[#00236f]"
                value={formatMoneyInput(form.damage_fee)}
                onChange={(e) =>
                  setForm({ ...form, damage_fee: parseMoneyInput(e.target.value) })
                }
              />
            </div>
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-medium text-slate-500">Ghi chú biên bản trả xe</label>
              <input
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                value={form.return_notes}
                onChange={(e) => setForm({ ...form, return_notes: e.target.value })}
              />
            </div>
          </div>

          {/* Ảnh xác nhận khi trả xe */}
          <div>
            <div className="mb-1.5 flex items-center justify-between text-xs font-semibold text-slate-700">
              <span className="flex items-center gap-1.5">
                <Camera className="h-4 w-4 text-emerald-600" /> Ảnh xác nhận tình trạng xe lúc trả ({returnPhotos.length})
              </span>
              {uploading && <span className="text-blue-600">Đang tải...</span>}
            </div>
            <div className="flex flex-wrap gap-2">
              {returnPhotos.map((url, idx) => (
                <div key={idx} className="relative">
                  <img src={url} alt={`Trả xe ${idx + 1}`} className="h-16 w-20 rounded-xl border object-cover" />
                  <button
                    type="button"
                    onClick={() => setReturnPhotos((prev) => prev.filter((_, i) => i !== idx))}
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
                  onChange={(e) => handleUploadReturnPhoto(e.target.files?.[0])}
                />
              </label>
            </div>
          </div>

          {/* Chuyển trạng thái State Machine sau khi trả */}
          <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3">
            <label className="flex cursor-pointer items-center gap-2 text-sm font-medium text-slate-800">
              <input
                type="checkbox"
                className="h-4 w-4 rounded accent-amber-600"
                checked={form.need_maintenance}
                onChange={(e) => setForm({ ...form, need_maintenance: e.target.checked })}
              />
              Xe cần đưa đi bảo dưỡng / sửa chữa ngay sau chuyến này
            </label>
            {form.need_maintenance && (
              <input
                required
                placeholder="Mô tả hạng mục cần bảo trì..."
                className="mt-2 w-full rounded-lg border border-amber-200 bg-white px-3 py-1.5 text-sm"
                value={form.maintenance_description}
                onChange={(e) => setForm({ ...form, maintenance_description: e.target.value })}
              />
            )}
          </div>

          {/* Bảng breakdown quyết toán trả về từ settlement.py */}
          {preview && (
            <div className="space-y-1.5 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
              <div className="mb-1 text-xs font-bold uppercase tracking-wider text-slate-500">
                Bảng quyết toán chi tiết ({preview.driven_km} / {preview.allowed_km} km định mức)
              </div>

              {preview.breakdown_lines?.length > 0 ? (
                preview.breakdown_lines.map((line) => {
                  if (line.kind === "SUMMARY") {
                    const isFinal = line.code === "FINAL_TOTAL";
                    const isBalance = line.code === "AMOUNT_DUE" || line.code === "REFUND_TO_CUSTOMER";
                    return (
                      <div
                        key={line.code}
                        className={`flex justify-between ${
                          isBalance
                            ? "border-t border-slate-300 pt-2 text-base font-bold text-emerald-700"
                            : isFinal
                            ? "border-t border-slate-200 pt-2 font-semibold text-slate-900"
                            : "text-slate-600"
                        }`}
                      >
                        <span>{line.label}:</span>
                        <span>{line.code === "DEPOSIT_PAID" ? `- ${formatVND(line.amount)}` : formatVND(line.amount)}</span>
                      </div>
                    );
                  }
                  return (
                    <div
                      key={line.code}
                      className={`flex justify-between ${
                        line.kind === "DISCOUNT" ? "font-semibold text-emerald-700" : "text-slate-600"
                      }`}
                    >
                      <span>{line.label}:</span>
                      <span>
                        {line.kind === "DISCOUNT" ? `- ${formatVND(line.amount)}` : formatVND(line.amount)}
                      </span>
                    </div>
                  );
                })
              ) : (
                <div className="flex justify-between font-bold text-emerald-700">
                  <span>
                    {preview.amount_due_on_return < 0
                      ? "Hoàn lại tiền cọc thừa cho khách:"
                      : "Số tiền cần thu khi trả xe:"}
                  </span>
                  <span>{formatVND(Math.abs(preview.amount_due_on_return))}</span>
                </div>
              )}
            </div>
          )}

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
              disabled={submitting || !!error}
              className="flex items-center gap-1.5 rounded-xl bg-emerald-600 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              <CheckCircle2 className="h-4 w-4" />
              {submitting ? "Đang chốt..." : "Xác nhận trả xe & Quyết toán"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
