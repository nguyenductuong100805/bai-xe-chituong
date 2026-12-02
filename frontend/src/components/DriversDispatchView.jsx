import { useEffect, useState } from "react";
import { CheckCircle2, Clock, Navigation, ShieldCheck, Star, Users } from "lucide-react";
import { api } from "../api/client";
import { LICENSE_STATUS_META, formatDate, formatVND } from "../utils/format";

export default function DriversDispatchView({ vehicles, contracts, onCheckoutContract }) {
  const [drivers, setDrivers] = useState([]);
  const [customers, setCustomers] = useState([]);

  const loadDirectory = () => {
    api.getDrivers().then(setDrivers).catch(() => {});
    api.getCustomers().then(setCustomers).catch(() => {});
  };

  useEffect(() => {
    loadDirectory();
  }, []);

  const handleReviewCustomerLicense = async (c, approve) => {
    let rejectReason = null;
    if (!approve) {
      rejectReason = window.prompt(
        `Nhập lý do từ chối GPLX của khách ${c.full_name} (tối thiểu 3 ký tự):`
      );
      if (!rejectReason || rejectReason.trim().length < 3) return;
    }
    try {
      await api.reviewCustomerLicense(c.id, {
        approve,
        license_class: c.license_class || "B",
        reject_reason: rejectReason,
      });
      loadDirectory();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const driverVehicles = vehicles.filter((v) => v.rental_type === "WITH_DRIVER");
  const activeDriverContracts = contracts.filter(
    (c) => c.rental_type === "WITH_DRIVER" && c.status === "ACTIVE"
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Phân hệ điều vận chuyên trách & Đội ngũ nhân sự
          </p>
          <h2 className="mt-1 text-2xl font-bold tracking-tight text-[#131b2e]">
            Điều phối & Quản lý Tài xế
          </h2>
          <p className="text-sm text-[#444651]">
            Theo dõi lịch trình xe có tài xế theo thời gian thực, trạng thái ca làm việc và hiệu suất phục vụ.
          </p>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Tổng xe có tài xế</span>
            <Users className="h-4 w-4 text-[#00236f]" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-[#131b2e]">
            {driverVehicles.length}
          </div>
          <p className="mt-1 text-xs text-emerald-600">100% đã xác thực bằng lái & hồ sơ</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Đang trong chuyến</span>
            <Navigation className="h-4 w-4 text-amber-500" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-[#131b2e]">
            {activeDriverContracts.length}
          </div>
          <p className="mt-1 text-xs text-slate-500">Đang phục vụ khách hàng</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Sẵn sàng nhận cuốc</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-emerald-700">
            {driverVehicles.filter((v) => v.status === "AVAILABLE").length}
          </div>
          <p className="mt-1 text-xs text-slate-500">Đang trực tại bãi & trạm trung chuyển</p>
        </div>

        <div className="rounded-2xl bg-gradient-to-br from-[#00236f] to-[#1e3a8a] p-4 text-white shadow-sm">
          <div className="flex items-center justify-between text-xs font-semibold text-[#90a8ff]">
            <span>Hài lòng dịch vụ</span>
            <Star className="h-4 w-4 fill-amber-400 text-amber-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold">4.92 / 5.0</div>
          <p className="mt-1 text-xs text-[#dce1ff]">98% phản hồi khách hài lòng 5 sao</p>
        </div>
      </div>

      {/* Bảng Điều phối & Quy chuẩn an toàn */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs lg:col-span-2">
          <h3 className="flex items-center gap-2 text-base font-bold text-[#131b2e]">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
            Bảng Điều phối Chuyến xe Trực tiếp
          </h3>
          <p className="text-xs text-slate-500">
            Các hợp đồng thuê xe kèm tài xế đang hoạt động trên hệ thống
          </p>

          <div className="mt-4 space-y-3">
            {activeDriverContracts.length === 0 ? (
              <div className="rounded-xl bg-slate-50 p-6 text-center text-xs text-slate-500">
                Hiện không có chuyến xe có tài xế nào đang chạy.
              </div>
            ) : (
              activeDriverContracts.map((c) => (
                <div
                  key={c.id}
                  className="rounded-xl border border-slate-200/80 bg-[#f2f3ff]/50 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-bold text-emerald-800">
                      <Clock className="h-3 w-3" /> Đang thực hiện &bull; {c.contract_code}
                    </span>
                    <button
                      onClick={() => onCheckoutContract(c)}
                      className="rounded-lg bg-[#00236f] px-3 py-1 text-xs font-semibold text-white hover:bg-[#1e3a8a]"
                    >
                      Kết thúc chuyến & Thanh toán
                    </button>
                  </div>
                  <div className="mt-2 text-sm font-bold text-[#131b2e]">
                    {c.delivery_address || "Phục vụ theo lịch trình hợp đồng"}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-3 text-xs text-slate-600">
                    <span>
                      Xe: <strong>{c.vehicle?.brand} {c.vehicle?.model} ({c.vehicle?.license_plate})</strong>
                    </span>
                    <span>• Tài xế: <strong>{c.vehicle?.driver_name || "Điều phối"}</strong></span>
                    <span>• Khách: <strong>{c.customer?.full_name}</strong></span>
                  </div>
                  <div className="mt-2 text-[11px] text-slate-500">
                    Thời gian: {formatDate(c.start_date)} → {formatDate(c.expected_end_date)} &bull; Phụ phí tài xế:{" "}
                    {formatVND(c.driver_fee)}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <h3 className="flex items-center gap-2 text-base font-bold text-[#131b2e]">
            <ShieldCheck className="h-5 w-5 text-[#00236f]" /> Quy chuẩn An toàn & Nhật ký
          </h3>
          <div className="mt-4 space-y-3 text-xs">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-3.5">
              <div className="font-bold text-emerald-800">Kiểm tra trước xuất bến</div>
              <p className="mt-1 text-slate-600">
                100% tài xế kiểm tra giấy phép lái xe, nồng độ cồn và tình trạng kỹ thuật xe trước khi nhận chìa khóa.
              </p>
            </div>
            <div className="rounded-xl border border-blue-200 bg-blue-50/60 p-3.5">
              <div className="font-bold text-[#00236f]">Giới hạn giờ lái liên tục</div>
              <p className="mt-1 text-slate-600">
                Tuân thủ quy định tối đa 4 giờ lái liên tục, tự động cảnh báo nghỉ ngơi hoặc đổi tài xế chặng dài.
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Danh bạ tài xế thật từ CSDL */}
      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs">
        <div className="border-b border-slate-100 px-5 py-4">
          <h3 className="text-base font-bold text-[#131b2e]">
            Danh bạ & Hồ sơ Tài xế ({drivers.length})
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Họ tên tài xế</th>
                <th className="px-4 py-3">Ngày sinh / SĐT / Email</th>
                <th className="px-4 py-3">CCCD / Địa chỉ</th>
                <th className="px-4 py-3">Hạng bằng lái</th>
                <th className="px-4 py-3">Ảnh bằng lái</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {drivers.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-xs text-slate-400">
                    Chưa có tài xế nào đăng ký trên hệ thống.
                  </td>
                </tr>
              ) : (
                drivers.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-semibold text-slate-900">{d.full_name}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      <div>SĐT: <strong>{d.phone}</strong></div>
                      <div>NS: {d.date_of_birth || "—"} &bull; {d.email || "—"}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      <div>CCCD: {d.id_card}</div>
                      <div>{d.address || "—"}</div>
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded-lg bg-[#acedff] px-2.5 py-1 text-xs font-bold text-[#004e5c]">
                        Hạng {d.license_class}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      {d.license_image_url ? (
                        <img
                          src={d.license_image_url}
                          alt={`Bằng lái ${d.full_name}`}
                          className="h-12 w-20 rounded-lg border object-cover"
                        />
                      ) : (
                        <span className="text-xs text-slate-400">Chưa tải ảnh</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Danh bạ khách hàng & Kiểm duyệt GPLX thật từ CSDL */}
      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div>
            <h3 className="text-base font-bold text-[#131b2e]">
              Danh bạ Khách hàng & Duyệt xác thực GPLX ({customers.length})
            </h3>
            <p className="text-xs text-slate-500">
              Admin kiểm tra ảnh GPLX và hạng bằng theo Luật TTATGTĐB 2024 trước khi mở quyền đặt xe Tự lái cho khách.
            </p>
          </div>
          <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-800">
            Chờ duyệt GPLX: {customers.filter((c) => c.license_status === "PENDING").length}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Họ tên</th>
                <th className="px-4 py-3">Liên hệ</th>
                <th className="px-4 py-3">Hồ sơ GPLX (Luật 2024)</th>
                <th className="px-4 py-3">Ảnh GPLX</th>
                <th className="px-4 py-3">Trạng thái GPLX</th>
                <th className="px-4 py-3 text-right">Duyệt GPLX</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {customers.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-xs text-slate-400">
                    Chưa có khách hàng nào trên hệ thống.
                  </td>
                </tr>
              ) : (
                customers.map((c) => {
                  const lMeta =
                    LICENSE_STATUS_META[c.license_status || "UNSUBMITTED"] ||
                    LICENSE_STATUS_META.UNSUBMITTED;
                  return (
                    <tr key={c.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <div className="font-semibold text-slate-900">{c.full_name}</div>
                        <div className="text-[11px] text-amber-600">{c.rating_as_renter || 5.0} ★</div>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        <div>SĐT: <strong>{c.phone}</strong></div>
                        <div>CCCD: {c.id_card}</div>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-700">
                        <div>Số GPLX: <strong>{c.driver_license || "—"}</strong></div>
                        <div>Hạng: <strong>{c.license_class || "—"}</strong></div>
                        {c.license_reject_reason && (
                          <div className="text-[11px] text-rose-600">Lý do từ chối: {c.license_reject_reason}</div>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex gap-1.5">
                          {c.license_front_url ? (
                            <a href={c.license_front_url} target="_blank" rel="noreferrer">
                              <img
                                src={c.license_front_url}
                                alt="Mặt trước GPLX"
                                className="h-11 w-16 rounded border object-cover"
                              />
                            </a>
                          ) : (
                            <span className="text-xs text-slate-400">Chưa gửi ảnh</span>
                          )}
                          {c.license_back_url && (
                            <a href={c.license_back_url} target="_blank" rel="noreferrer">
                              <img
                                src={c.license_back_url}
                                alt="Mặt sau GPLX"
                                className="h-11 w-16 rounded border object-cover"
                              />
                            </a>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${lMeta.cls}`}>
                          {lMeta.label}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex gap-1.5">
                          {c.license_status !== "VERIFIED" && (
                            <button
                              onClick={() => handleReviewCustomerLicense(c, true)}
                              className="rounded-lg bg-emerald-600 px-2.5 py-1.5 text-xs font-bold text-white hover:bg-emerald-700"
                            >
                              Xác thực
                            </button>
                          )}
                          {c.license_status !== "REJECTED" && (
                            <button
                              onClick={() => handleReviewCustomerLicense(c, false)}
                              className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs font-bold text-rose-700 hover:bg-rose-100"
                            >
                              Từ chối
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
