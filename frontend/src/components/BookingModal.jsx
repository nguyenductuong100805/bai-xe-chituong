import { useEffect, useState } from "react";
import {
  Car,
  Clock,
  FileText,
  MapPin,
  Moon,
  QrCode,
  ShieldCheck,
  Tag,
  Truck,
  Upload,
  User,
  X,
  Zap,
} from "lucide-react";
import { api } from "../api/client";
import { CHAUFFEUR_PACKAGE_OPTIONS, formatDate, formatDateTime, formatVND, formatVehicleName } from "../utils/format";

const UNFINISHED_CONTRACT_STATUSES = new Set([
  "REQUESTED",
  "AWAITING_DEPOSIT",
  "DEPOSIT_SUBMITTED",
  "CONFIRMED",
  "PENDING_HANDOVER",
  "NEGOTIATING_CANCEL",
  "ACTIVE",
]);

export default function BookingModal({
  vehicle,
  initialDate,
  defaultCustomer,
  existingCustomerContracts = [],
  isCustomerMode = false,
  onClose,
  onSuccess,
}) {
  const todayStr = initialDate || new Date().toISOString().slice(0, 10);
  const isInstantBook = vehicle.instant_book !== false;

  const [promos, setPromos] = useState([]);
  const [driverPayment, setDriverPayment] = useState(null);
  const [busySlots, setBusySlots] = useState([]);
  const [uploadingProof, setUploadingProof] = useState(false);
  const [quote, setQuote] = useState(null);
  const [quoteError, setQuoteError] = useState("");
  const [loadingQuote, setLoadingQuote] = useState(false);

  const [form, setForm] = useState({
    customer_name: defaultCustomer?.full_name || "",
    customer_phone: defaultCustomer?.phone || "",
    customer_id_card: defaultCustomer?.id_card || "",
    customer_driver_license: defaultCustomer?.driver_license || "",
    rental_type: vehicle.rental_type,
    pricing_mode: "DAILY",
    chauffeur_package: vehicle.rental_type === "WITH_DRIVER" ? "CITY_DAILY" : "NONE",
    pickup_location: "",
    dropoff_location: "",
    estimated_trip_km: 120,
    overnight_nights: 0,
    start_date: todayStr,
    expected_end_date: todayStr,
    start_time: "08:00",
    end_time: "20:00",
    include_insurance: true,
    delivery_address: "",
    delivery_distance_km: 0,
    promo_code: "",
    collateral_type:
      vehicle.rental_type === "WITH_DRIVER" || vehicle.no_collateral ? "NONE" : "MONEY",
    deposit_proof_image_url: "",
    handover_odometer: vehicle.current_odometer,
    handover_fuel_percent: 100,
    handover_notes: "Xe sạch sẽ, đầy đủ giấy tờ",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.getPromos().then(setPromos).catch(() => {});
    api.getVehiclePaymentInfo(vehicle.id).then(setDriverPayment).catch(() => {});
    api.getVehicleSchedule(vehicle.id).then(setBusySlots).catch(() => {});
  }, [vehicle.id]);

  // Kiểm tra ngay trên giao diện xem khoảng ngày giờ khách chọn có đè lên lịch xe đã được đặt hay không
  const overlappingBusySlot = busySlots.find((slot) => {
    const pickStart = new Date(`${form.start_date}T${form.start_time || "08:00"}:00`);
    const pickEnd = new Date(`${form.expected_end_date}T${form.end_time || "20:00"}:00`);
    const slotStart = new Date(slot.start_datetime);
    const slotEnd = new Date(slot.expected_end_datetime);
    if (Number.isNaN(pickStart.getTime()) || Number.isNaN(pickEnd.getTime())) return false;
    return pickStart < slotEnd && pickEnd > slotStart;
  });

  // Với dịch vụ Có tài xế: mỗi tài khoản chỉ được giữ 1 đơn Có tài xế cho đến khi hoàn thành đơn hiện tại
  // (Riêng Tự lái khách được đặt bao nhiêu xe tùy nhu cầu)
  const unfinishedChauffeurContract =
    isCustomerMode && form.rental_type === "WITH_DRIVER"
      ? existingCustomerContracts.find(
          (c) => c.rental_type === "WITH_DRIVER" && UNFINISHED_CONTRACT_STATUSES.has(c.status)
        ) || null
      : null;

  // Gọi bộ tính giá thống nhất trên hệ thống
  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      setLoadingQuote(true);
      try {
        const res = await api.getQuote({
          vehicle_id: vehicle.id,
          rental_type: form.rental_type,
          pricing_mode: form.pricing_mode,
          chauffeur_package:
            form.rental_type === "WITH_DRIVER" ? form.chauffeur_package : "NONE",
          pickup_location: form.pickup_location || null,
          dropoff_location: form.dropoff_location || null,
          estimated_trip_km:
            form.rental_type === "WITH_DRIVER" && form.chauffeur_package === "INTERCITY_KM"
              ? Number(form.estimated_trip_km) || 0
              : 0,
          overnight_nights:
            form.rental_type === "WITH_DRIVER" ? Number(form.overnight_nights) || 0 : 0,
          start_date: form.start_date,
          expected_end_date: form.expected_end_date,
          start_time: form.start_time,
          end_time: form.end_time,
          include_insurance: form.include_insurance,
          delivery_distance_km: Number(form.delivery_distance_km) || 0,
          promo_code: form.promo_code.trim() || null,
        });
        if (active) {
          setQuote(res);
          setQuoteError("");
        }
      } catch (err) {
        if (active) {
          setQuoteError(err.message);
        }
      } finally {
        if (active) setLoadingQuote(false);
      }
    }, 220);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [
    vehicle.id,
    form.rental_type,
    form.pricing_mode,
    form.chauffeur_package,
    form.estimated_trip_km,
    form.overnight_nights,
    form.start_date,
    form.expected_end_date,
    form.start_time,
    form.end_time,
    form.include_insurance,
    form.delivery_distance_km,
    form.promo_code,
  ]);

  const handleUploadDepositProof = async (file) => {
    if (!file) return;
    setUploadingProof(true);
    setError("");
    try {
      const { url } = await api.uploadVehicleMedia(file);
      setForm((prev) => ({ ...prev, deposit_proof_image_url: url }));
    } catch (err) {
      setError(err.message);
    } finally {
      setUploadingProof(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (form.customer_phone.trim().length < 8) {
      setError("Vui lòng nhập số điện thoại hợp lệ (tối thiểu 8 chữ số).");
      return;
    }
    if (form.customer_id_card.trim().length < 6) {
      setError("Vui lòng nhập số CCCD / Căn cước hợp lệ (tối thiểu 6 ký tự).");
      return;
    }
    if (isCustomerMode && form.rental_type === "WITH_DRIVER") {
      if (!form.pickup_location.trim() || !form.dropoff_location.trim()) {
        setError("Vui lòng nhập đầy đủ Điểm đón khách và Điểm đến cho chuyến đi có tài xế.");
        return;
      }
    }

    setSubmitting(true);
    try {
      await api.createContract({
        vehicle_id: vehicle.id,
        ...form,
        chauffeur_package:
          form.rental_type === "WITH_DRIVER" ? form.chauffeur_package : "NONE",
        estimated_trip_km:
          form.rental_type === "WITH_DRIVER" ? Number(form.estimated_trip_km) || 0 : 0,
        overnight_nights:
          form.rental_type === "WITH_DRIVER" ? Number(form.overnight_nights) || 0 : 0,
        collateral_type:
          form.rental_type === "WITH_DRIVER" ? "NONE" : form.collateral_type,
        promo_code: form.promo_code.trim() || null,
        delivery_distance_km: Number(form.delivery_distance_km) || 0,
        deposit_amount: quote?.deposit_amount || 0,
        auto_handover: !isCustomerMode,
        handover_odometer: isCustomerMode
          ? vehicle.current_odometer
          : Number(form.handover_odometer),
        handover_fuel_percent: isCustomerMode ? 100 : Number(form.handover_fuel_percent),
        handover_notes: isCustomerMode
          ? "Khách hàng đặt xe trực tuyến"
          : form.handover_notes,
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
              <FileText className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-lg font-bold text-slate-900">
                  {isCustomerMode ? "Đặt Xe & Báo Giá Tự Động" : "Lập Hợp Đồng & Giao Xe Tại Bãi"}
                </h3>
                {isCustomerMode && (
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                      isInstantBook
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-purple-100 text-purple-800"
                    }`}
                  >
                    {isInstantBook ? (
                      <>
                        <Zap className="h-3 w-3" /> Đặt xe nhanh
                      </>
                    ) : (
                      <>
                        <Clock className="h-3 w-3" /> Chờ chủ xe duyệt
                      </>
                    )}
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500">
                {formatVehicleName(vehicle.brand, vehicle.model)} — {vehicle.license_plate} ({vehicle.location_district})
              </p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-5 p-6">
          {(error || quoteError || overlappingBusySlot || unfinishedChauffeurContract) && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-red-700">
              {unfinishedChauffeurContract
                ? `Tài khoản của bạn đang có đơn xe Có tài xế ${unfinishedChauffeurContract.contract_code} (${formatDate(unfinishedChauffeurContract.start_date)} → ${formatDate(unfinishedChauffeurContract.expected_end_date)}) chưa hoàn thành. Với dịch vụ Có tài xế, bạn chỉ được đặt 1 xe cho tới khi xong đơn hiện tại (riêng xe Tự lái bạn có thể đặt nhiều xe tùy ý).`
                : overlappingBusySlot
                ? `Khung thời gian bạn chọn bị trùng với lịch xe đã đặt (${formatDateTime(overlappingBusySlot.start_datetime)} → ${formatDateTime(overlappingBusySlot.expected_end_datetime)}). Vui lòng chọn ngày trống khác!`
                : error || quoteError}
            </div>
          )}

          {busySlots.length > 0 && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/80 p-3.5 text-xs text-amber-900">
              <div className="font-bold">Lưu ý — Các khoảng ngày xe đã kín lịch (đã khóa đặt trùng):</div>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {busySlots.map((s) => (
                  <span
                    key={s.contract_id}
                    className="rounded-lg border border-amber-300 bg-white px-2.5 py-1 font-semibold text-rose-700"
                  >
                    Kín lịch: {formatDateTime(s.start_datetime)} → {formatDateTime(s.expected_end_datetime)}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Thông tin khách hàng */}
          <div>
            <h4 className="mb-2.5 flex items-center gap-1.5 text-sm font-semibold text-slate-700">
              <User className="h-4 w-4 text-slate-500" /> Thông tin người thuê xe
            </h4>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">Họ và tên *</label>
                <input
                  required
                  placeholder="Họ và tên khách hàng"
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
                  value={form.customer_name}
                  onChange={(e) => setForm({ ...form, customer_name: e.target.value })}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">Số điện thoại *</label>
                <input
                  required
                  placeholder="Số điện thoại liên hệ"
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
                  value={form.customer_phone}
                  onChange={(e) => setForm({ ...form, customer_phone: e.target.value })}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">Số CCCD / Căn cước *</label>
                <input
                  required
                  placeholder="Số CCCD gắn chip"
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
                  value={form.customer_id_card}
                  onChange={(e) => setForm({ ...form, customer_id_card: e.target.value })}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">
                  Số bằng lái xe {form.rental_type === "WITH_DRIVER" ? "(Không cần khi có tài xế)" : "(Bắt buộc khi tự lái)"}
                </label>
                <input
                  placeholder={form.rental_type === "WITH_DRIVER" ? "Không yêu cầu bằng lái" : "Số Giấy phép lái xe"}
                  disabled={form.rental_type === "WITH_DRIVER"}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none disabled:bg-slate-100"
                  value={form.customer_driver_license}
                  onChange={(e) => setForm({ ...form, customer_driver_license: e.target.value })}
                />
              </div>
            </div>
          </div>

          {/* Chi tiết thuê & gói dịch vụ */}
          <div>
            <h4 className="mb-2.5 flex items-center gap-1.5 text-sm font-semibold text-slate-700">
              <Car className="h-4 w-4 text-slate-500" /> Hình thức thuê & Lịch trình
            </h4>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">Hình thức thuê</label>
                <select
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  value={form.rental_type}
                  onChange={(e) => {
                    const nextType = e.target.value;
                    setForm({
                      ...form,
                      rental_type: nextType,
                      chauffeur_package:
                        nextType === "WITH_DRIVER"
                          ? form.chauffeur_package === "NONE"
                            ? "CITY_DAILY"
                            : form.chauffeur_package
                          : "NONE",
                      collateral_type:
                        nextType === "WITH_DRIVER" || vehicle.no_collateral ? "NONE" : "MONEY",
                    });
                  }}
                >
                  <option value="SELF_DRIVE">Tự lái</option>
                  <option value="WITH_DRIVER">Có tài xế đưa đón (Miễn thế chấp)</option>
                </select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">
                  {form.rental_type === "WITH_DRIVER" ? "Gói dịch vụ có tài xế" : "Gói tính giá"}
                </label>
                {form.rental_type === "WITH_DRIVER" ? (
                  <select
                    className="w-full rounded-xl border border-emerald-300 bg-emerald-50/40 px-3 py-2 text-sm font-semibold text-slate-900"
                    value={form.chauffeur_package}
                    onChange={(e) => setForm({ ...form, chauffeur_package: e.target.value })}
                  >
                    {CHAUFFEUR_PACKAGE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                ) : (
                  <select
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={form.pricing_mode}
                    onChange={(e) => setForm({ ...form, pricing_mode: e.target.value })}
                  >
                    <option value="DAILY">Theo ngày ({formatVND(vehicle.daily_rate)}/ngày thường)</option>
                    <option value="MONTHLY">Theo tháng ({formatVND(vehicle.monthly_rate)}/tháng)</option>
                  </select>
                )}
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">Ngày & giờ bắt đầu</label>
                <div className="flex gap-2">
                  <input
                    type="date"
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={form.start_date}
                    onChange={(e) => setForm({ ...form, start_date: e.target.value })}
                  />
                  <input
                    type="time"
                    required
                    className="w-28 rounded-xl border border-slate-200 px-2.5 py-2 text-sm"
                    value={form.start_time}
                    onChange={(e) => setForm({ ...form, start_time: e.target.value })}
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">Ngày & giờ kết thúc dự kiến</label>
                <div className="flex gap-2">
                  <input
                    type="date"
                    required
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    value={form.expected_end_date}
                    onChange={(e) => setForm({ ...form, expected_end_date: e.target.value })}
                  />
                  <input
                    type="time"
                    required
                    className="w-28 rounded-xl border border-slate-200 px-2.5 py-2 text-sm"
                    value={form.end_time}
                    onChange={(e) => setForm({ ...form, end_time: e.target.value })}
                  />
                </div>
              </div>
            </div>

            {/* Lộ trình Điểm đón - Điểm đến & Lưu trú qua đêm cho dịch vụ Có tài xế */}
            {form.rental_type === "WITH_DRIVER" && (
              <div className="mt-3 space-y-3 rounded-2xl border border-cyan-200 bg-cyan-50/40 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-bold text-[#004e5c]">
                  <span className="flex items-center gap-1.5">
                    <MapPin className="h-4 w-4 text-[#00687a]" />
                    Điểm đón – Điểm đến & Phụ phí lưu trú tài xế
                  </span>
                  <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-bold text-emerald-800">
                    Không cần bằng lái • Không thế chấp tài sản
                  </span>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-600">
                      Điểm đón khách {isCustomerMode ? "*" : ""}
                    </label>
                    <input
                      required={isCustomerMode}
                      placeholder="VD: 120 Nguyễn Huệ, Quận 1 hoặc Sân bay Tân Sơn Nhất"
                      className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                      value={form.pickup_location}
                      onChange={(e) => setForm({ ...form, pickup_location: e.target.value })}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-600">
                      Điểm đến / Hành trình chính {isCustomerMode ? "*" : ""}
                    </label>
                    <input
                      required={isCustomerMode}
                      placeholder="VD: TP. Vũng Tàu / Đà Lạt / Khu công nghiệp VSIP"
                      className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                      value={form.dropoff_location}
                      onChange={(e) => setForm({ ...form, dropoff_location: e.target.value })}
                    />
                  </div>
                  {form.chauffeur_package === "INTERCITY_KM" && (
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-600">
                        Tổng quãng đường lộ trình dự kiến (km) *
                      </label>
                      <input
                        type="number"
                        min="10"
                        required
                        className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                        value={form.estimated_trip_km}
                        onChange={(e) => setForm({ ...form, estimated_trip_km: e.target.value })}
                      />
                    </div>
                  )}
                  <div>
                    <label className="mb-1 flex items-center gap-1 text-xs font-medium text-slate-600">
                      <Moon className="h-3.5 w-3.5 text-indigo-600" />
                      Số đêm tài xế nghỉ lại qua đêm ({formatVND(vehicle.driver_overnight_fee || 350000)}/đêm)
                    </label>
                    <input
                      type="number"
                      min="0"
                      max="30"
                      className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                      value={form.overnight_nights}
                      onChange={(e) => setForm({ ...form, overnight_nights: e.target.value })}
                    />
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Giao xe tận nơi & Bảo hiểm & Thế chấp */}
          <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
            <label className="flex cursor-pointer items-center gap-2 text-sm font-medium text-slate-800">
              <input
                type="checkbox"
                className="h-4 w-4 accent-emerald-600"
                checked={form.include_insurance}
                onChange={(e) => setForm({ ...form, include_insurance: e.target.checked })}
              />
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              Bảo hiểm chuyến đi ({formatVND(vehicle.insurance_daily_fee || 95000)}/ngày)
            </label>

            {vehicle.delivery_available && form.rental_type === "SELF_DRIVE" && (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                <div className="sm:col-span-2">
                  <label className="mb-1 flex items-center gap-1 text-xs font-medium text-slate-500">
                    <Truck className="h-3.5 w-3.5" /> Địa chỉ giao xe tận nơi (miễn phí {vehicle.delivery_free_km}km đầu)
                  </label>
                  <input
                    placeholder="VD: Sân bay Tân Sơn Nhất, Quận Tân Bình"
                    className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                    value={form.delivery_address}
                    onChange={(e) => setForm({ ...form, delivery_address: e.target.value })}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-500">Khoảng cách (km)</label>
                  <input
                    type="number"
                    min="0"
                    className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                    value={form.delivery_distance_km}
                    onChange={(e) => setForm({ ...form, delivery_distance_km: e.target.value })}
                  />
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">Thế chấp khi nhận xe</label>
                {form.rental_type === "WITH_DRIVER" ? (
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-bold text-emerald-800">
                    Miễn thế chấp tài sản (Chuyến có tài xế)
                  </div>
                ) : (
                  <select
                    className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                    value={form.collateral_type}
                    onChange={(e) => setForm({ ...form, collateral_type: e.target.value })}
                  >
                    {vehicle.no_collateral && <option value="NONE">Miễn thế chấp</option>}
                    <option value="MONEY">Tiền mặt (15 triệu)</option>
                    <option value="MOTORBIKE">Xe máy + Giấy đăng ký xe gốc</option>
                  </select>
                )}
              </div>
              <div>
                <label className="mb-1 flex items-center gap-1 text-xs font-medium text-slate-500">
                  <Tag className="h-3.5 w-3.5" /> Mã giảm giá ({promos.map((p) => p.code).join(", ") || "CHITUONG10"})
                </label>
                <input
                  placeholder="Nhập mã khuyến mãi..."
                  className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm uppercase"
                  value={form.promo_code}
                  onChange={(e) => setForm({ ...form, promo_code: e.target.value })}
                />
              </div>
            </div>
          </div>

          {/* Biên bản giao xe (chỉ hiển thị cho Quản trị viên giao trực tiếp tại bãi) */}
          {!isCustomerMode && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">Số km đồng hồ lúc giao</label>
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
                <label className="mb-1 block text-xs font-medium text-slate-500">Mức nhiên liệu (%)</label>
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
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-500">Ghi chú tình trạng xe</label>
                <input
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  value={form.handover_notes}
                  onChange={(e) => setForm({ ...form, handover_notes: e.target.value })}
                />
              </div>
            </div>
          )}

          {/* Bảng chi tiết báo giá */}
          <div className="space-y-1.5 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
            <div className="mb-1 flex items-center justify-between text-xs font-bold uppercase tracking-wider text-slate-500">
              <span>Chi tiết chi phí chuyến đi</span>
              {loadingQuote && <span className="text-blue-600">Đang cập nhật giá...</span>}
            </div>

            {quote ? (
              <>
                {quote.daily_items?.length > 0 && (
                  <div className="mb-2 flex flex-wrap gap-1.5">
                    {quote.daily_items.map((d) => (
                      <span
                        key={d.date}
                        className={`rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                          d.day_type === "HOLIDAY"
                            ? "border-rose-200 bg-rose-50 text-rose-700"
                            : d.day_type === "WEEKEND"
                            ? "border-amber-200 bg-amber-50 text-amber-800"
                            : d.day_type === "CUSTOM"
                            ? "border-indigo-200 bg-indigo-50 text-indigo-800"
                            : "border-slate-200 bg-white text-slate-600"
                        }`}
                      >
                        {d.date.slice(5)}: {formatVND(d.rate)}{" "}
                        {d.day_type === "WEEKEND"
                          ? "(Cuối tuần)"
                          : d.day_type === "HOLIDAY"
                          ? "(Ngày lễ)"
                          : d.day_type === "CUSTOM"
                          ? "(Giá riêng)"
                          : ""}
                      </span>
                    ))}
                  </div>
                )}

                {quote.breakdown_lines.map((line) => {
                  if (line.kind === "SUMMARY") {
                    const isTotal = line.code === "TOTAL_AMOUNT";
                    const isDeposit = line.code === "DEPOSIT_AMOUNT";
                    const isNoCollateral = line.code === "NO_COLLATERAL_CHAUFFEUR";
                    if (isNoCollateral) {
                      return (
                        <div key={line.code} className="pt-1 text-xs font-semibold text-emerald-700">
                          ✓ {line.label}
                        </div>
                      );
                    }
                    return (
                      <div
                        key={line.code}
                        className={`flex justify-between ${
                          isTotal
                            ? "mt-2 border-t border-slate-200 pt-2 text-base font-bold text-slate-900"
                            : isDeposit
                            ? "font-bold text-emerald-700"
                            : "text-xs text-slate-600"
                        }`}
                      >
                        <span>{line.label}:</span>
                        <span>{formatVND(line.amount)}</span>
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
                })}
              </>
            ) : (
              <div className="text-xs text-slate-500">Đang tính chi phí dự kiến...</div>
            )}
          </div>

          {/* Hướng dẫn thanh toán cọc hoặc chờ duyệt */}
          {isCustomerMode && !isInstantBook && (
            <div className="rounded-2xl border border-purple-200 bg-purple-50/60 p-4 text-xs text-purple-900">
              <div className="font-bold">Xe áp dụng chế độ Chủ xe duyệt yêu cầu:</div>
              <p className="mt-1 leading-relaxed">
                Bạn <strong>chưa cần chuyển tiền cọc ngay</strong>. Sau khi gửi yêu cầu, chủ xe sẽ phản hồi; khi chủ xe đồng ý, hệ thống sẽ mở bước <strong>Chuyển tiền cọc</strong> để giữ lịch chính thức.
              </p>
            </div>
          )}

          {isCustomerMode && isInstantBook && (
            <div className="space-y-3 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4 text-xs">
              <div className="flex items-center gap-2 font-bold text-emerald-900">
                <QrCode className="h-4 w-4 text-emerald-700" />
                Thanh toán cọc giữ lịch ({formatVND(quote?.deposit_amount || 0)}) — Có thể nộp ngay hoặc trong thời hạn giữ chỗ
              </div>

              {driverPayment && (driverPayment.bank_account_number || driverPayment.payment_qr_url) ? (
                <div className="flex flex-wrap items-center gap-4 rounded-xl bg-white p-3">
                  {driverPayment.payment_qr_url && (
                    <img
                      src={driverPayment.payment_qr_url}
                      alt="Mã QR nhận cọc"
                      className="h-28 w-28 rounded-lg border object-contain"
                    />
                  )}
                  <div className="space-y-1 text-slate-700">
                    <div>Ngân hàng: <strong>{driverPayment.bank_name || "Chưa cập nhật"}</strong></div>
                    <div>
                      Số tài khoản:{" "}
                      <strong className="font-mono text-sm text-[#00236f]">
                        {driverPayment.bank_account_number || "—"}
                      </strong>
                    </div>
                    <div>
                      Chủ tài khoản: <strong>{driverPayment.bank_account_name || driverPayment.full_name}</strong>
                    </div>
                    <div className="text-[11px] text-slate-500">Nội dung chuyển khoản: DAT COC {vehicle.license_plate}</div>
                  </div>
                </div>
              ) : (
                <p className="text-slate-600">
                  Bạn có thể tải ảnh biên lai chuyển khoản cọc ngay bên dưới hoặc đặt giữ chỗ trước rồi nộp biên lai trong mục <strong>Hợp đồng của tôi</strong>.
                </p>
              )}

              <div>
                <label className="mb-1 flex items-center gap-1.5 font-semibold text-slate-700">
                  <Upload className="h-3.5 w-3.5" /> Ảnh biên lai chuyển khoản cọc (Tùy chọn tải ngay hoặc tải sau)
                  {uploadingProof && <span className="text-blue-600">(Đang tải...)</span>}
                </label>
                <input
                  type="file"
                  accept="image/*"
                  onChange={(e) => handleUploadDepositProof(e.target.files?.[0])}
                  className="w-full rounded-xl border border-dashed border-emerald-300 bg-white p-2 text-xs"
                />
                {form.deposit_proof_image_url && (
                  <img
                    src={form.deposit_proof_image_url}
                    alt="Biên lai cọc"
                    className="mt-2 h-28 rounded-xl border object-cover"
                  />
                )}
              </div>
            </div>
          )}

          {/* Quy định bảo mật & chính sách hủy */}
          {isCustomerMode && (
            <div className="rounded-xl border border-blue-200 bg-[#f2f3ff]/80 p-3.5 text-xs text-slate-700">
              <div className="font-bold text-[#00236f]">Chính sách hoàn cọc & Bảo mật thông tin:</div>
              <p className="mt-1 leading-relaxed">
                • Hủy trong <strong>1 giờ đầu</strong> sau khi đặt: hoàn <strong>100%</strong> tiền cọc. • Hủy trước giờ nhận xe từ <strong>2 ngày trở lên</strong>: hoàn <strong>70%</strong> tiền cọc. • Hủy sát giờ: mất cọc hoặc gửi đề xuất thương lượng với chủ xe. • Số điện thoại hai bên và địa chỉ bãi xe chi tiết sẽ hiển thị ngay khi đơn được <strong>xác nhận tiền cọc</strong>.
              </p>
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
              disabled={
                submitting ||
                !!quoteError ||
                !!overlappingBusySlot ||
                !!unfinishedChauffeurContract
              }
              className="rounded-xl bg-emerald-600 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {submitting
                ? "Đang xử lý..."
                : !isCustomerMode
                ? "Xác nhận lập hợp đồng & Giao xe"
                : !isInstantBook
                ? "Gửi yêu cầu thuê xe"
                : form.deposit_proof_image_url
                ? "Đặt xe & Gửi biên lai cọc"
                : "Đặt giữ chỗ ngay"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
