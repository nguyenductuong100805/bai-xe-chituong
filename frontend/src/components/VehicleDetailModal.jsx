import { useEffect, useState } from "react";
import {
  CheckCircle2,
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
import { RENTAL_TYPE_LABEL, STATUS_META, formatVND } from "../utils/format";

export default function VehicleDetailModal({ vehicleId, onClose, onBook }) {
  const [detail, setDetail] = useState(null);
  const [schedule, setSchedule] = useState([]);
  const [waitlist, setWaitlist] = useState([]);
  const [waitForm, setWaitForm] = useState({
    customer_name: "",
    customer_phone: "",
    desired_start_datetime: "",
    desired_end_datetime: "",
    note: "",
  });
  const [waitMsg, setWaitMsg] = useState("");
  const [loading, setLoading] = useState(true);
  const [reviewForm, setReviewForm] = useState({
    author_name: "",
    rating: 5,
    comment: "",
  });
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
    } finally {
      setLoading(false);
    }
  };

  const handleJoinWaitlist = async (e) => {
    e.preventDefault();
    setWaitMsg("");
    try {
      await api.joinVehicleWaitlist(vehicleId, waitForm);
      setWaitMsg("Đã đăng ký vào Hàng chờ thành công! Bạn sẽ được ưu tiên khi xe trống hoặc khách trước hủy.");
      setWaitForm({
        customer_name: "",
        customer_phone: "",
        desired_start_datetime: "",
        desired_end_datetime: "",
        note: "",
      });
      loadDetail();
    } catch (err) {
      setWaitMsg(err.message);
    }
  };

  useEffect(() => {
    loadDetail();
  }, [vehicleId]);

  const handleAddReview = async (e) => {
    e.preventDefault();
    setSubmittingReview(true);
    try {
      await api.addVehicleReview(vehicleId, reviewForm);
      setReviewForm({ author_name: "", rating: 5, comment: "" });
      await loadDetail();
    } finally {
      setSubmittingReview(false);
    }
  };

  if (loading || !detail) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
        <div className="rounded-2xl bg-white px-8 py-6 text-sm font-medium text-slate-600">
          Đang tải thông tin xe...
        </div>
      </div>
    );
  }

  const meta = STATUS_META[detail.status];
  const featureList = (detail.features || "").split(",").map((f) => f.trim()).filter(Boolean);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
      <div className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-2xl bg-white shadow-2xl">
        {/* Header */}
        <div className="sticky top-0 z-10 flex items-center justify-between border-b bg-white px-6 py-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h3 className="text-xl font-extrabold text-slate-900">
                {detail.brand} {detail.model} {detail.year}
              </h3>
              <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${meta.badge}`}>
                {meta.label}
              </span>
            </div>
            <p className="mt-0.5 flex items-center gap-3 text-xs text-slate-500">
              <span className="flex items-center gap-1 font-semibold text-amber-500">
                <Star className="h-3.5 w-3.5 fill-amber-400" /> {detail.rating}
              </span>
              <span>• {detail.trips_count} chuyến</span>
              <span className="flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5" /> {detail.location_district}, {detail.location_city}
              </span>
              <span className="font-mono font-semibold text-slate-700">{detail.license_plate}</span>
            </p>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="grid grid-cols-1 gap-6 p-6 lg:grid-cols-3">
          {/* Cột trái: Ảnh + Thông số + Tiện nghi + Đánh giá */}
          <div className="space-y-6 lg:col-span-2">
            <div className="overflow-hidden rounded-2xl bg-slate-100">
              <img
                src={
                  detail.image_url ||
                  "https://images.unsplash.com/photo-1549317661-bd32c8ce0db2?auto=format&fit=crop&w=900&q=80"
                }
                alt={detail.model}
                className="h-64 w-full object-cover"
              />
            </div>

            {detail.gallery_images?.length > 0 && (
              <div>
                <h4 className="mb-2 text-sm font-bold text-slate-900">
                  Bộ ảnh thực tế xe ({detail.gallery_images.length} ảnh)
                </h4>
                <div className="grid grid-cols-5 gap-2">
                  {detail.gallery_images.map((imgUrl, idx) => (
                    <img
                      key={idx}
                      src={imgUrl}
                      alt={`Ảnh ${idx + 1}`}
                      className="h-16 w-full rounded-lg border object-cover"
                    />
                  ))}
                </div>
              </div>
            )}

            {detail.walkaround_video_url && (
              <div>
                <h4 className="mb-2 text-sm font-bold text-slate-900">
                  Video quay xung quanh xe
                </h4>
                <video
                  controls
                  src={detail.walkaround_video_url}
                  className="max-h-64 w-full rounded-xl border bg-black"
                />
              </div>
            )}

            {/* Đặc điểm kỹ thuật chuẩn Mioto */}
            <div>
              <h4 className="mb-3 text-sm font-bold text-slate-900">Đặc điểm xe</h4>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-xl bg-slate-50 p-3">
                  <Settings2 className="h-4 w-4 text-emerald-600" />
                  <p className="mt-1 text-[11px] text-slate-500">Truyền động</p>
                  <p className="text-xs font-bold text-slate-800">{detail.transmission}</p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  <Users className="h-4 w-4 text-emerald-600" />
                  <p className="mt-1 text-[11px] text-slate-500">Số ghế</p>
                  <p className="text-xs font-bold text-slate-800">{detail.seats} chỗ</p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  <Fuel className="h-4 w-4 text-emerald-600" />
                  <p className="mt-1 text-[11px] text-slate-500">Nhiên liệu</p>
                  <p className="text-xs font-bold text-slate-800">{detail.fuel_type}</p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  <Gauge className="h-4 w-4 text-emerald-600" />
                  <p className="mt-1 text-[11px] text-slate-500">Tiêu hao</p>
                  <p className="text-xs font-bold text-slate-800">{detail.fuel_consumption}</p>
                </div>
              </div>
            </div>

            {/* Tiện nghi */}
            <div>
              <h4 className="mb-2.5 text-sm font-bold text-slate-900">Các tiện nghi trên xe</h4>
              <div className="flex flex-wrap gap-2">
                {featureList.map((f) => (
                  <span
                    key={f}
                    className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> {f}
                  </span>
                ))}
              </div>
            </div>

            {/* Chính sách & Phụ phí từ Chủ xe */}
            {detail.owner_metrics && (
              <div className="rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4">
                <h4 className="mb-2.5 flex items-center gap-2 text-sm font-bold text-emerald-900">
                  <Star className="h-4 w-4 fill-amber-400 text-amber-500" />
                  Chỉ số uy tín Chủ xe ({detail.owner_name || detail.driver_name || "Đối tác"})
                </h4>
                <div className="grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-3">
                  <div className="rounded-xl bg-white p-2.5">
                    <div className="text-slate-500">Điểm đánh giá TB</div>
                    <div className="mt-0.5 text-sm font-extrabold text-amber-600">
                      {detail.owner_metrics.avg_rating} ★ ({detail.owner_metrics.total_reviews} đánh giá)
                    </div>
                  </div>
                  <div className="rounded-xl bg-white p-2.5">
                    <div className="text-slate-500">Số chuyến hoàn tất</div>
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
                    <div className="text-slate-500">Tỷ lệ đồng ý cho thuê</div>
                    <div className="mt-0.5 text-sm font-extrabold text-[#00236f]">
                      {detail.owner_metrics.acceptance_rate}%
                    </div>
                  </div>
                  <div className="rounded-xl bg-white p-2.5">
                    <div className="text-slate-500">Tỷ lệ chủ xe hủy chuyến</div>
                    <div className="mt-0.5 text-sm font-extrabold text-slate-900">
                      {detail.owner_metrics.cancellation_rate}%
                    </div>
                  </div>
                  <div className="rounded-xl bg-white p-2.5">
                    <div className="text-slate-500">Chế độ nhận đơn</div>
                    <div className="mt-0.5 text-sm font-extrabold text-emerald-700">
                      {detail.instant_book !== false ? "⚡ Đặt xe nhanh" : "Duyệt thủ công"}
                    </div>
                  </div>
                </div>
              </div>
            )}

            <div className="rounded-2xl border border-slate-200 bg-slate-50/60 p-4">
              <h4 className="mb-2 text-sm font-bold text-slate-900">
                Thông tin & Phụ phí từ Chủ xe cung cấp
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
                  • Phí quá giờ:{" "}
                  <strong className="text-slate-900">{formatVND(detail.late_hour_fee)}/giờ</strong>
                </div>
                <div>
                  • Giao xe tận nơi:{" "}
                  <strong className="text-slate-900">
                    {detail.delivery_available
                      ? `Miễn phí ${detail.delivery_free_km}km đầu, sau đó ${formatVND(detail.delivery_fee_per_km)}/km`
                      : "Không hỗ trợ giao tận nơi (nhận tại bãi)"}
                  </strong>
                </div>
                {detail.owner_name && (
                  <div>
                    • Chủ xe đứng tên:{" "}
                    <strong className="text-slate-900">{detail.owner_name}</strong>
                  </div>
                )}
                {detail.vehicle_address && (
                  <div>
                    • Địa chỉ bãi đậu xe:{" "}
                    <strong className="text-slate-900">{detail.vehicle_address}</strong>
                  </div>
                )}
              </div>
              {detail.notes && (
                <p className="mt-2 border-t border-slate-200/70 pt-2 text-xs text-slate-600">
                  <strong>Lưu ý từ chủ xe:</strong> {detail.notes}
                </p>
              )}
            </div>

            {/* Nội quy chung của Sàn Nhà Xe Chí Tường */}
            <div className="rounded-2xl border border-blue-200 bg-[#f2f3ff]/70 p-4">
              <h4 className="mb-2 text-sm font-bold text-[#00236f]">
                Nội quy chung của sàn Nhà Xe Chí Tường
              </h4>
              <ul className="list-disc space-y-1.5 pl-4 text-xs text-slate-700">
                <li>
                  <strong>Giấy tờ bắt buộc khi nhận xe:</strong> CCCD gắn chip bản gốc + GPLX hạng B1 trở lên (nếu tự lái).
                </li>
                <li>
                  <strong>Đặt cọc giữ chỗ:</strong> <strong>30%</strong> tổng giá trị hợp đồng khi xác nhận đặt xe.
                </li>
                <li>
                  <strong>Thế chấp tài sản:</strong> Tiền mặt 15 triệu hoặc Xe máy kèm cà vẹt gốc (trừ xe có nhãn <em>Miễn thế chấp</em>).
                </li>
                <li>
                  <strong>Phí nhiên liệu thiếu (quy chuẩn sàn):</strong>{" "}
                  <strong>150.000 ₫ / 10% bình</strong> so với mức lúc bàn giao.
                </li>
                <li>
                  <strong>Quy định sử dụng:</strong> Không sử dụng xe vào mục đích phi pháp, không hút thuốc/chở hàng cấm, trả xe đúng giờ & nguyên trạng.
                </li>
              </ul>
            </div>

            {/* Đánh giá khách hàng */}
            <div>
              <h4 className="mb-3 text-sm font-bold text-slate-900">
                Đánh giá từ khách thuê ({detail.reviews?.length || 0})
              </h4>
              <div className="space-y-3">
                {detail.reviews?.map((r) => (
                  <div key={r.id} className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-800">{r.author_name}</span>
                      <span className="flex items-center gap-0.5 font-semibold text-amber-500">
                        <Star className="h-3.5 w-3.5 fill-amber-400" /> {r.rating}.0
                      </span>
                    </div>
                    <p className="mt-1 text-slate-600">{r.comment}</p>
                  </div>
                ))}
              </div>

              <form onSubmit={handleAddReview} className="mt-4 space-y-2 rounded-xl border border-slate-200 p-3">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                  <MessageSquarePlus className="h-4 w-4 text-emerald-600" /> Thêm đánh giá chuyến đi
                </p>
                <div className="grid grid-cols-3 gap-2">
                  <input
                    required
                    placeholder="Tên của bạn"
                    className="col-span-2 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
                    value={reviewForm.author_name}
                    onChange={(e) => setReviewForm({ ...reviewForm, author_name: e.target.value })}
                  />
                  <select
                    className="rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
                    value={reviewForm.rating}
                    onChange={(e) => setReviewForm({ ...reviewForm, rating: Number(e.target.value) })}
                  >
                    <option value={5}>5 ★ Tuyệt vời</option>
                    <option value={4}>4 ★ Rất tốt</option>
                    <option value={3}>3 ★ Bình thường</option>
                  </select>
                </div>
                <div className="flex gap-2">
                  <input
                    required
                    placeholder="Chia sẻ trải nghiệm của bạn..."
                    className="flex-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
                    value={reviewForm.comment}
                    onChange={(e) => setReviewForm({ ...reviewForm, comment: e.target.value })}
                  />
                  <button
                    type="submit"
                    disabled={submittingReview}
                    className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-900"
                  >
                    Gửi
                  </button>
                </div>
              </form>
            </div>
          </div>

          {/* Cột phải: Bảng giá & Chính sách Mioto */}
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
                  <ShieldCheck className="h-4 w-4 text-emerald-600" />
                  <span>Bảo hiểm chuyến đi: {formatVND(detail.insurance_daily_fee)}/ngày</span>
                </div>
                {detail.no_collateral && (
                  <div className="flex items-center gap-2 font-semibold text-emerald-700">
                    <CheckCircle2 className="h-4 w-4" /> Hỗ trợ Miễn thế chấp (CCCD gắn chip)
                  </div>
                )}
                {detail.delivery_available && (
                  <div className="flex items-center gap-2">
                    <Truck className="h-4 w-4 text-emerald-600" />
                    <span>Giao xe tận nơi (Miễn phí {detail.delivery_free_km}km đầu)</span>
                  </div>
                )}
              </div>

              <button
                disabled={detail.status === "MAINTENANCE"}
                onClick={() => onBook(detail)}
                className="mt-5 w-full rounded-xl bg-emerald-600 py-3 text-sm font-bold text-white shadow-sm hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {detail.status === "MAINTENANCE"
                  ? "Xe đang bảo trì"
                  : schedule.length > 0
                  ? "ĐẶT LỊCH NỐI TIẾP"
                  : "CHỌN THUÊ XE NÀY"}
              </button>
            </div>

            {/* Hiển thị lịch đang thuê rõ ngày giờ & Hàng chờ cho khách sau */}
            {schedule.length > 0 && (
              <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4 text-xs">
                <div className="font-bold text-amber-900">
                  Lịch xe đang giữ / đang thuê ({schedule.length}):
                </div>
                <div className="mt-2 space-y-1.5 text-amber-800">
                  {schedule.map((s) => (
                    <div key={s.contract_id} className="rounded-lg bg-white/80 p-2">
                      <div className="font-semibold">
                        {new Date(s.start_datetime).toLocaleString("vi-VN")} →{" "}
                        {new Date(s.expected_end_datetime).toLocaleString("vi-VN")}
                      </div>
                      <div className="text-[11px] opacity-80">
                        {s.status === "ACTIVE" ? "Đang chạy thực tế" : "Đã đặt cọc / Chờ nhận"}
                      </div>
                    </div>
                  ))}
                </div>

                <form onSubmit={handleJoinWaitlist} className="mt-3 space-y-2 border-t border-amber-200 pt-3">
                  <div className="font-bold text-slate-800">
                    Đăng ký Hàng chờ ({waitlist.length} người đang chờ):
                  </div>
                  {waitMsg && (
                    <div className="rounded bg-emerald-100 p-2 text-[11px] font-semibold text-emerald-800">
                      {waitMsg}
                    </div>
                  )}
                  <input
                    required
                    placeholder="Tên của bạn *"
                    className="w-full rounded-lg border border-amber-200 bg-white px-2.5 py-1.5"
                    value={waitForm.customer_name}
                    onChange={(e) => setWaitForm({ ...waitForm, customer_name: e.target.value })}
                  />
                  <input
                    required
                    placeholder="SĐT liên hệ *"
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
                    Vào Hàng Chờ Xe Này
                  </button>
                </form>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
