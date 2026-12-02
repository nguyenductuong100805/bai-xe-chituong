import { useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Fuel,
  Gauge,
  MapPin,
  MessageSquarePlus,
  Settings2,
  ShieldCheck,
  Star,
  Truck,
  Users,
  X,
} from "lucide-react";
import { api } from "../api/client";
import {
  RENTAL_TYPE_LABEL,
  ROLE_LABEL_VI,
  STATUS_META,
  formatDateTime,
  formatVND,
  formatVehicleName,
} from "../utils/format";
import { formatProvinceLabel } from "../utils/provinces";

export default function VehicleDetailModal({
  vehicleId,
  currentUser,
  onClose,
  onBook,
}) {
  const [detail, setDetail] = useState(null);
  const [activeImgIdx, setActiveImgIdx] = useState(0);
  const [schedule, setSchedule] = useState([]);
  const [waitlist, setWaitlist] = useState([]);
  const [waitForm, setWaitForm] = useState({
    customer_name: currentUser?.full_name || "",
    customer_phone: currentUser?.customer?.phone || currentUser?.driver?.phone || "",
    desired_start_datetime: "",
    desired_end_datetime: "",
    note: "",
  });
  const [waitMsg, setWaitMsg] = useState("");
  const [loading, setLoading] = useState(true);
  const [reviewForm, setReviewForm] = useState({
    rating: 5,
    comment: "",
  });
  const [reviewError, setReviewError] = useState("");
  const [submittingReview, setSubmittingReview] = useState(false);

  const loadDetail = async () => {
    setLoading(true);
    try {
      const [data, sched, wl] = await Promise.all([
        api.getVehicleDetail(vehicleId),
        api.getVehicleSchedule(vehicleId).catch(() => []),
        api.getVehicleWaitlist(vehicleId).catch(() => []),
      ]);
      setDetail(data);
      setSchedule(sched);
      setWaitlist(wl);
      setActiveImgIdx(0);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDetail();
  }, [vehicleId]);

  const allPhotos = useMemo(() => {
    if (!detail) return [];
    const merged = [detail.image_url, ...(detail.gallery_images || [])].filter(Boolean);
    const seen = new Set();
    const unique = [];
    for (const url of merged) {
      if (!seen.has(url)) {
        seen.add(url);
        unique.push(url);
      }
    }
    return unique.length > 0
      ? unique
      : ["https://images.unsplash.com/photo-1549317661-bd32c8ce0db2?auto=format&fit=crop&w=900&q=80"];
  }, [detail]);

  const handleJoinWaitlist = async (e) => {
    e.preventDefault();
    setWaitMsg("");
    try {
      await api.joinVehicleWaitlist(vehicleId, {
        ...waitForm,
        customer_id: currentUser?.customer?.id || null,
      });
      setWaitMsg(
        "Đã đăng ký vào Hàng chờ thành công! Hệ thống sẽ thông báo ngay khi xe trống lịch."
      );
      setWaitForm((prev) => ({
        ...prev,
        desired_start_datetime: "",
        desired_end_datetime: "",
        note: "",
      }));
      loadDetail();
    } catch (err) {
      setWaitMsg(err.message);
    }
  };

  const handleAddReview = async (e) => {
    e.preventDefault();
    setReviewError("");
    if (!currentUser) {
      setReviewError("Vui lòng đăng nhập tài khoản trước khi gửi nhận xét.");
      return;
    }
    setSubmittingReview(true);
    try {
      await api.addVehicleReview(vehicleId, {
        author_name: currentUser.full_name || currentUser.username,
        author_username: currentUser.username,
        author_avatar_url:
          currentUser.avatar_url ||
          currentUser.customer?.avatar_url ||
          currentUser.driver?.avatar_url ||
          null,
        rating: reviewForm.rating,
        comment: reviewForm.comment,
      });
      setReviewForm({ rating: 5, comment: "" });
      await loadDetail();
    } catch (err) {
      setReviewError(err.message);
    } finally {
      setSubmittingReview(false);
    }
  };

  if (loading || !detail) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
        <div className="rounded-2xl bg-white px-8 py-6 text-sm font-medium text-slate-600">
          Đang tải chi tiết xe...
        </div>
      </div>
    );
  }

  const meta = STATUS_META[detail.status] || STATUS_META.AVAILABLE;
  const isAdminViewer = currentUser?.role === "ADMIN" || !onBook;
  const featureList = (detail.features || "")
    .split(",")
    .map((f) => f.trim())
    .filter(Boolean);
  const currentHeroImg = allPhotos[activeImgIdx] || allPhotos[0];
  const userAvatar =
    currentUser?.avatar_url ||
    currentUser?.customer?.avatar_url ||
    currentUser?.driver?.avatar_url ||
    null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
      <div className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-2xl bg-white shadow-2xl">
        {/* Header */}
        <div className="sticky top-0 z-10 flex items-center justify-between border-b bg-white px-6 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <h3 className="text-xl font-extrabold text-slate-900">
                {formatVehicleName(detail.brand, detail.model, detail.year)}
              </h3>
              <span className={`whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold ${meta.badge}`}>
                {meta.label}
              </span>
              <span className="whitespace-nowrap rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                {RENTAL_TYPE_LABEL[detail.rental_type]}
              </span>
            </div>
            <p className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-500">
              <span className="flex items-center gap-1 font-semibold text-amber-500">
                <Star className="h-3.5 w-3.5 fill-amber-400" /> {detail.rating}
              </span>
              <span>• {detail.trips_count} chuyến</span>
              <span className="flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5" /> {detail.location_district}, {formatProvinceLabel(detail.location_city)}
              </span>
              <span className="font-mono font-semibold text-[#00236f]">{detail.license_plate}</span>
            </p>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="grid grid-cols-1 gap-6 p-6 lg:grid-cols-3">
          {/* Cột trái: Bộ ảnh tương tác + Video + Thông số + Đánh giá */}
          <div className="space-y-6 lg:col-span-2">
            {/* Ảnh chính + Nút chuyển trái/phải */}
            <div className="relative overflow-hidden rounded-2xl bg-slate-100">
              <img
                src={currentHeroImg}
                alt={formatVehicleName(detail.brand, detail.model)}
                className="h-72 w-full object-cover transition-all duration-200"
              />
              {allPhotos.length > 1 && (
                <>
                  <button
                    type="button"
                    onClick={() =>
                      setActiveImgIdx((prev) => (prev - 1 + allPhotos.length) % allPhotos.length)
                    }
                    className="absolute left-3 top-1/2 -translate-y-1/2 rounded-full bg-slate-900/60 p-2 text-white hover:bg-slate-900/85"
                    title="Ảnh trước"
                  >
                    <ChevronLeft className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveImgIdx((prev) => (prev + 1) % allPhotos.length)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full bg-slate-900/60 p-2 text-white hover:bg-slate-900/85"
                    title="Ảnh tiếp theo"
                  >
                    <ChevronRight className="h-4 w-4" />
                  </button>
                  <span className="absolute bottom-3 right-3 rounded-full bg-slate-900/70 px-2.5 py-0.5 text-[11px] font-bold text-white">
                    Ảnh {activeImgIdx + 1} / {allPhotos.length}
                  </span>
                </>
              )}
            </div>

            {/* Dải ảnh nhỏ: bấm vào ảnh nào đổi ngay sang ảnh đó */}
            {(detail.gallery_images?.length > 0 || allPhotos.length > 1) && (
              <div>
                <h4 className="mb-2 text-sm font-bold text-slate-900">
                  Bộ ảnh thực tế xe ({allPhotos.length} ảnh — nhấn vào từng ảnh để phóng to ở khung trên)
                </h4>
                <div className="grid grid-cols-5 gap-2">
                  {allPhotos.map((imgUrl, idx) => {
                    const isSelected = idx === activeImgIdx;
                    return (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => setActiveImgIdx(idx)}
                        className={`overflow-hidden rounded-xl border-2 transition ${
                          isSelected
                            ? "border-emerald-600 ring-2 ring-emerald-200"
                            : "border-slate-200 opacity-75 hover:opacity-100"
                        }`}
                      >
                        <img
                          src={imgUrl}
                          alt={`Ảnh xe ${idx + 1}`}
                          className="h-16 w-full object-cover"
                        />
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {detail.walkaround_video_url && (
              <div>
                <h4 className="mb-2 text-sm font-bold text-slate-900">
                  Video quay thực tế xung quanh xe
                </h4>
                <video
                  controls
                  src={detail.walkaround_video_url}
                  className="max-h-64 w-full rounded-xl border bg-black"
                />
              </div>
            )}

            {/* Đặc điểm kỹ thuật */}
            <div>
              <h4 className="mb-3 text-sm font-bold text-slate-900">Thông số phương tiện</h4>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-xl bg-slate-50 p-3">
                  <Settings2 className="h-4 w-4 text-emerald-600" />
                  <p className="mt-1 text-[11px] text-slate-500">Hộp số</p>
                  <p className="text-xs font-bold text-slate-800">{detail.transmission}</p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  <Users className="h-4 w-4 text-emerald-600" />
                  <p className="mt-1 text-[11px] text-slate-500">Số chỗ ngồi</p>
                  <p className="text-xs font-bold text-slate-800">{detail.seats} chỗ</p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  <Fuel className="h-4 w-4 text-emerald-600" />
                  <p className="mt-1 text-[11px] text-slate-500">Nhiên liệu</p>
                  <p className="text-xs font-bold text-slate-800">{detail.fuel_type}</p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  <Gauge className="h-4 w-4 text-emerald-600" />
                  <p className="mt-1 text-[11px] text-slate-500">Mức tiêu hao</p>
                  <p className="text-xs font-bold text-slate-800">{detail.fuel_consumption}</p>
                </div>
              </div>
            </div>

            {/* Tiện nghi */}
            <div>
              <h4 className="mb-2.5 text-sm font-bold text-slate-900">Tiện nghi trang bị trên xe</h4>
              <div className="flex flex-wrap gap-2">
                {featureList.map((f) => (
                  <span
                    key={f}
                    className="inline-flex items-center gap-1 whitespace-nowrap rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> {f}
                  </span>
                ))}
              </div>
            </div>

            {/* Chỉ số uy tín Chủ xe */}
            {detail.owner_metrics && (
              <div className="rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4">
                <h4 className="mb-2.5 flex items-center gap-2 text-sm font-bold text-emerald-900">
                  {detail.driver_avatar_url ? (
                    <img
                      src={detail.driver_avatar_url}
                      alt={detail.owner_name || detail.driver_name}
                      className="h-7 w-7 rounded-full border border-emerald-300 object-cover"
                    />
                  ) : (
                    <Star className="h-4 w-4 fill-amber-400 text-amber-500" />
                  )}
                  Uy tín Chủ xe ({detail.owner_name || detail.driver_name || "Đối tác Bãi Xe Chí Tường"})
                </h4>
                <div className="grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-3">
                  <div className="rounded-xl bg-white p-2.5">
                    <div className="text-slate-500">Điểm đánh giá</div>
                    <div className="mt-0.5 text-sm font-extrabold text-amber-600">
                      {detail.owner_metrics.avg_rating} ★ ({detail.owner_metrics.total_reviews} nhận xét)
                    </div>
                  </div>
                  <div className="rounded-xl bg-white p-2.5">
                    <div className="text-slate-500">Số chuyến hoàn thành</div>
                    <div className="mt-0.5 text-sm font-extrabold text-slate-900">
                      {detail.owner_metrics.completed_trips} chuyến
                    </div>
                  </div>
                  <div className="rounded-xl bg-white p-2.5">
                    <div className="text-slate-500">Tỷ lệ phản hồi</div>
                    <div className="mt-0.5 text-sm font-extrabold text-emerald-700">
                      {detail.owner_metrics.response_rate}% (~{detail.owner_metrics.avg_response_minutes} phút)
                    </div>
                  </div>
                  <div className="rounded-xl bg-white p-2.5">
                    <div className="text-slate-500">Tỷ lệ đồng ý</div>
                    <div className="mt-0.5 text-sm font-extrabold text-[#00236f]">
                      {detail.owner_metrics.acceptance_rate}%
                    </div>
                  </div>
                  <div className="rounded-xl bg-white p-2.5">
                    <div className="text-slate-500">Tỷ lệ hủy chuyến</div>
                    <div className="mt-0.5 text-sm font-extrabold text-slate-900">
                      {detail.owner_metrics.cancellation_rate}%
                    </div>
                  </div>
                  <div className="rounded-xl bg-white p-2.5">
                    <div className="text-slate-500">Quy trình đặt xe</div>
                    <div className="mt-0.5 text-sm font-extrabold text-emerald-700">
                      Chốt lịch trước • Cọc sau
                    </div>
                  </div>
                </div>
              </div>
            )}

            <div className="rounded-2xl border border-slate-200 bg-slate-50/60 p-4">
              <h4 className="mb-2 text-sm font-bold text-slate-900">
                Thông tin chủ xe & định mức chuyến đi
              </h4>
              <div className="grid grid-cols-1 gap-2 text-xs text-slate-600 sm:grid-cols-2">
                <div>
                  • Giới hạn quãng đường:{" "}
                  <strong className="text-slate-900">{detail.daily_km_limit} km/ngày</strong>
                </div>
                <div>
                  • Phí vượt giới hạn:{" "}
                  <strong className="text-slate-900">{formatVND(detail.extra_km_fee)}/km</strong>
                </div>
                <div>
                  • Phí trả xe trễ giờ:{" "}
                  <strong className="text-slate-900">{formatVND(detail.late_hour_fee)}/giờ</strong>
                </div>
                <div>
                  • Giao xe tận nơi:{" "}
                  <strong className="text-slate-900">
                    {detail.delivery_available
                      ? `Miễn phí ${detail.delivery_free_km}km đầu, sau đó ${formatVND(detail.delivery_fee_per_km)}/km`
                      : "Nhận xe trực tiếp tại bãi"}
                  </strong>
                </div>
                {(detail.owner_name || detail.driver_name) && (
                  <div>
                    • Chủ xe / Tài xế:{" "}
                    <strong className="text-slate-900">
                      {detail.owner_name || detail.driver_name}{" "}
                      {detail.driver_phone ? `(${detail.driver_phone})` : ""}
                    </strong>
                  </div>
                )}
                {detail.vehicle_address && (
                  <div>
                    • Vị trí bãi đậu:{" "}
                    <strong className="text-slate-900">{detail.vehicle_address}</strong>
                  </div>
                )}
              </div>
              {detail.notes && (
                <p className="mt-2 border-t border-slate-200/70 pt-2 text-xs text-slate-600">
                  <strong>Ghi chú của chủ xe:</strong> {detail.notes}
                </p>
              )}
            </div>

            {/* Nội quy Bãi Xe Chí Tường */}
            <div className="rounded-2xl border border-blue-200 bg-[#f2f3ff]/70 p-4">
              <h4 className="mb-2 text-sm font-bold text-[#00236f]">
                Nội quy chung tại Bãi Xe Chí Tường
              </h4>
              <ul className="list-disc space-y-1.5 pl-4 text-xs text-slate-700">
                <li>
                  <strong>Giấy tờ khi nhận xe tự lái:</strong> CCCD gắn chip bản gốc + Bằng lái xe đã xác thực hợp lệ.
                </li>
                <li>
                  <strong>Thuê xe có tài xế:</strong> Miễn thế chấp tài sản và không yêu cầu bằng lái xe của khách.
                </li>
                <li>
                  <strong>Đặt cọc giữ lịch:</strong> <strong>30%</strong> tổng giá trị đơn khi đặt xe; phần còn lại thanh toán khi nhận xe.
                </li>
                <li>
                  <strong>Nhiên liệu khi trả xe:</strong> Hoàn trả đúng mức nhiên liệu lúc nhận (thiếu phụ thu 150.000 ₫ / 10% bình).
                </li>
              </ul>
            </div>

            {/* Nhận xét từ tài khoản thật */}
            <div>
              <h4 className="mb-3 text-sm font-bold text-slate-900">
                Nhận xét từ khách hàng ({detail.reviews?.length || 0})
              </h4>
              <div className="space-y-3">
                {detail.reviews?.map((r) => (
                  <div key={r.id} className="rounded-xl border border-slate-100 bg-slate-50 p-3.5 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        {r.author_avatar_url ? (
                          <img
                            src={r.author_avatar_url}
                            alt={r.author_name}
                            className="h-8 w-8 rounded-full border object-cover"
                          />
                        ) : (
                          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#00236f] text-[11px] font-bold text-white">
                            {(r.author_name || "KH").slice(0, 2).toUpperCase()}
                          </div>
                        )}
                        <div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-bold text-slate-900">{r.author_name}</span>
                            {r.author_username && (
                              <span className="font-mono text-[11px] text-slate-500">
                                @{r.author_username}
                              </span>
                            )}
                            <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-600">
                              {ROLE_LABEL_VI[r.reviewer_role] || "Khách thuê"}
                            </span>
                          </div>
                          <div className="text-[10px] text-slate-400">
                            {formatDateTime(r.created_at)}
                          </div>
                        </div>
                      </div>
                      <span className="flex shrink-0 items-center gap-0.5 font-bold text-amber-500">
                        <Star className="h-3.5 w-3.5 fill-amber-400" /> {r.rating}.0
                      </span>
                    </div>
                    <p className="mt-2 text-slate-700">{r.comment}</p>
                  </div>
                ))}
              </div>

              {!isAdminViewer && (
                <form onSubmit={handleAddReview} className="mt-4 space-y-2.5 rounded-xl border border-slate-200 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                      <MessageSquarePlus className="h-4 w-4 text-emerald-600" /> Để lại nhận xét của bạn
                    </p>
                    {currentUser && (
                      <div className="flex items-center gap-2 rounded-full bg-slate-100 px-2.5 py-1 text-[11px]">
                        {userAvatar ? (
                          <img src={userAvatar} alt={currentUser.username} className="h-4 w-4 rounded-full object-cover" />
                        ) : null}
                        <span className="font-bold text-[#00236f]">
                          {currentUser.full_name} (@{currentUser.username})
                        </span>
                      </div>
                    )}
                  </div>

                  {reviewError && (
                    <div className="rounded-lg bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-700">
                      {reviewError}
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2">
                    <select
                      className="rounded-lg border border-slate-200 px-2.5 py-2 text-xs font-semibold"
                      value={reviewForm.rating}
                      onChange={(e) => setReviewForm({ ...reviewForm, rating: Number(e.target.value) })}
                    >
                      <option value={5}>5 ★ Tuyệt vời</option>
                      <option value={4}>4 ★ Rất hài lòng</option>
                      <option value={3}>3 ★ Bình thường</option>
                      <option value={2}>2 ★ Chưa tốt</option>
                      <option value={1}>1 ★ Kém</option>
                    </select>
                    <input
                      required
                      minLength={3}
                      placeholder="Chia sẻ cảm nhận thực tế của bạn về chiếc xe này..."
                      className="min-w-[200px] flex-1 rounded-lg border border-slate-200 px-3 py-2 text-xs focus:border-[#00236f] focus:outline-none"
                      value={reviewForm.comment}
                      onChange={(e) => setReviewForm({ ...reviewForm, comment: e.target.value })}
                    />
                    <button
                      type="submit"
                      disabled={submittingReview}
                      className="whitespace-nowrap rounded-lg bg-[#00236f] px-4 py-2 text-xs font-bold text-white hover:bg-[#1e3a8a] disabled:opacity-50"
                    >
                      {submittingReview ? "Đang gửi..." : "Gửi nhận xét"}
                    </button>
                  </div>
                </form>
              )}
            </div>
          </div>

          {/* Cột phải: Bảng giá & Lịch bận thực tế */}
          <div className="space-y-4">
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/40 p-5">
              <div className="text-xs font-semibold uppercase tracking-wide text-emerald-700">
                {RENTAL_TYPE_LABEL[detail.rental_type]}
              </div>
              <div className="mt-1 flex items-baseline gap-1">
                <span className="text-2xl font-extrabold text-slate-900">
                  {formatVND(detail.daily_rate)}
                </span>
                <span className="text-xs text-slate-500">/ ngày</span>
              </div>
              <div className="mt-1 text-xs text-slate-600">
                Gói tháng: <strong className="text-slate-900">{formatVND(detail.monthly_rate)}</strong>
              </div>

              <div className="mt-4 space-y-2 border-t border-emerald-200/70 pt-3 text-xs text-slate-700">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600" />
                  <span>Bảo hiểm chuyến đi: {formatVND(detail.insurance_daily_fee)}/ngày</span>
                </div>
                {(detail.no_collateral || detail.rental_type === "WITH_DRIVER") && (
                  <div className="flex items-center gap-2 font-semibold text-emerald-700">
                    <CheckCircle2 className="h-4 w-4 shrink-0" /> Miễn thế chấp tài sản
                  </div>
                )}
                {detail.delivery_available && (
                  <div className="flex items-center gap-2">
                    <Truck className="h-4 w-4 shrink-0 text-emerald-600" />
                    <span>Giao xe tận nơi (Miễn phí {detail.delivery_free_km}km đầu)</span>
                  </div>
                )}
              </div>

              {isAdminViewer ? (
                <div className="mt-5 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-center text-xs font-semibold text-slate-600">
                  Chế độ xem của Quản trị viên
                </div>
              ) : (
                <button
                  disabled={detail.status === "MAINTENANCE"}
                  onClick={() => onBook(detail)}
                  className="mt-5 w-full rounded-xl bg-emerald-600 py-3 text-sm font-bold text-white shadow-sm hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                >
                  {detail.status === "MAINTENANCE"
                    ? "Xe đang bảo dưỡng"
                    : schedule.length > 0
                    ? "CHỌN NGÀY TRỐNG ĐỂ ĐẶT XE"
                    : "CHỌN THUÊ XE NÀY"}
                </button>
              )}
            </div>

            {/* Hiển thị lịch đã kín rõ ngày giờ & Hàng chờ */}
            {schedule.length > 0 && (
              <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4 text-xs">
                <div className="font-bold text-amber-900">
                  Các khoảng ngày xe đã kín lịch ({schedule.length}):
                </div>
                <div className="mt-2 space-y-1.5 text-amber-800">
                  {schedule.map((s) => (
                    <div key={s.contract_id} className="rounded-lg border border-amber-200/70 bg-white p-2">
                      <div className="font-semibold text-slate-900">
                        {formatDateTime(s.start_datetime)} → {formatDateTime(s.expected_end_datetime)}
                      </div>
                      <div className="mt-0.5 text-[11px] font-semibold text-rose-700">
                        {s.status === "ACTIVE" ? "● Đang phục vụ chuyến đi" : "● Đã khóa lịch giữ chỗ"}
                      </div>
                    </div>
                  ))}
                </div>

                {isAdminViewer ? (
                  <div className="mt-3 border-t border-amber-200 pt-2.5 text-[11px] font-semibold text-slate-700">
                    Số khách đang đăng ký nhận thông báo hàng chờ: <strong>{waitlist.length} người</strong>
                  </div>
                ) : (
                  <form onSubmit={handleJoinWaitlist} className="mt-3 space-y-2 border-t border-amber-200 pt-3">
                    <div className="font-bold text-slate-800">
                      Đăng ký Hàng chờ nếu bạn cần khung giờ trên ({waitlist.length} người chờ):
                    </div>
                    {waitMsg && (
                      <div className="rounded bg-emerald-100 p-2 text-[11px] font-semibold text-emerald-800">
                        {waitMsg}
                      </div>
                    )}
                    <input
                      required
                      placeholder="Họ tên của bạn *"
                      className="w-full rounded-lg border border-amber-200 bg-white px-2.5 py-1.5"
                      value={waitForm.customer_name}
                      onChange={(e) => setWaitForm({ ...waitForm, customer_name: e.target.value })}
                    />
                    <input
                      required
                      placeholder="Số điện thoại liên hệ *"
                      className="w-full rounded-lg border border-amber-200 bg-white px-2.5 py-1.5"
                      value={waitForm.customer_phone}
                      onChange={(e) => setWaitForm({ ...waitForm, customer_phone: e.target.value })}
                    />
                    <input
                      type="datetime-local"
                      required
                      className="w-full rounded-lg border border-amber-200 bg-white px-2.5 py-1.5"
                      value={waitForm.desired_start_datetime}
                      onChange={(e) =>
                        setWaitForm({ ...waitForm, desired_start_datetime: e.target.value })
                      }
                    />
                    <input
                      type="datetime-local"
                      required
                      className="w-full rounded-lg border border-amber-200 bg-white px-2.5 py-1.5"
                      value={waitForm.desired_end_datetime}
                      onChange={(e) =>
                        setWaitForm({ ...waitForm, desired_end_datetime: e.target.value })
                      }
                    />
                    <button
                      type="submit"
                      className="w-full rounded-lg bg-amber-600 py-2 font-bold text-white hover:bg-amber-700"
                    >
                      Đăng ký nhận thông báo khi trống lịch
                    </button>
                  </form>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
