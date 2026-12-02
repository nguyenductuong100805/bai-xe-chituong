import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Clock,
  ExternalLink,
  MessageSquare,
  Navigation,
  Search,
  ShieldCheck,
  Star,
  Users,
} from "lucide-react";
import { api } from "../api/client";
import {
  CHAUFFEUR_PACKAGE_LABEL,
  LICENSE_STATUS_META,
  formatDate,
  formatVND,
  formatVehicleName,
} from "../utils/format";

function AccountAvatar({ avatarUrl, name, fallbackBg = "bg-[#00236f]" }) {
  if (avatarUrl) {
    return (
      <img
        src={avatarUrl}
        alt={name || "Avatar"}
        className="h-10 w-10 shrink-0 rounded-full border border-slate-200 object-cover"
      />
    );
  }
  const initials = (name || "TK")
    .trim()
    .split(/\s+/)
    .slice(-2)
    .map((w) => w[0])
    .join("")
    .toUpperCase();
  return (
    <div
      className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-xs font-extrabold text-white ${fallbackBg}`}
    >
      {initials}
    </div>
  );
}

export default function DriversDispatchView({
  vehicles,
  contracts,
  onCheckoutContract,
  onOpenDirectChat,
}) {
  const [drivers, setDrivers] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [signedKycMap, setSignedKycMap] = useState({});
  const [accountKeyword, setAccountKeyword] = useState("");

  const loadDirectory = () => {
    api.getDrivers().then(setDrivers).catch(() => {});
    api.getCustomers().then(setCustomers).catch(() => {});
  };

  useEffect(() => {
    loadDirectory();
  }, []);

  const handleLoadSignedKyc = async (customerId) => {
    try {
      const links = await api.getCustomerKycSignedUrls(customerId);
      setSignedKycMap((prev) => ({ ...prev, [customerId]: links }));
    } catch (err) {
      window.alert(err.message);
    }
  };

  const handleReviewCustomerLicense = async (c, approve) => {
    let rejectReason = null;
    if (!approve) {
      rejectReason = window.prompt(
        `Nhập lý do từ chối bằng lái của khách ${c.full_name} (tối thiểu 3 ký tự):`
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

  const kw = accountKeyword.trim().toLowerCase();
  const filteredDrivers = drivers.filter((d) =>
    !kw
      ? true
      : `${d.full_name} ${d.username || ""} ${d.phone || ""}`.toLowerCase().includes(kw)
  );
  const filteredCustomers = customers.filter((c) =>
    !kw
      ? true
      : `${c.full_name} ${c.username || ""} ${c.phone || ""}`.toLowerCase().includes(kw)
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Bãi Xe Chí Tường &bull; Quản lý tài khoản đối tác, khách thuê & bằng lái
          </p>
          <h2 className="mt-1 text-2xl font-bold tracking-tight text-[#131b2e]">
            Quản lý Tài khoản Tài xế, Khách hàng & Duyệt Bằng lái
          </h2>
          <p className="text-sm text-[#444651]">
            Quản lý tên đăng nhập, ảnh đại diện, hồ sơ đối tác tài xế và phê duyệt bằng lái cho khách thuê tự lái.
          </p>
        </div>

        <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2 shadow-2xs">
          <Search className="h-4 w-4 text-slate-400" />
          <input
            placeholder="Tìm theo username, tên, SĐT..."
            className="w-56 bg-transparent text-xs focus:outline-none"
            value={accountKeyword}
            onChange={(e) => setAccountKeyword(e.target.value)}
          />
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Tài xế đối tác</span>
            <Users className="h-4 w-4 text-[#00236f]" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-[#131b2e]">
            {drivers.length}
          </div>
          <p className="mt-1 text-xs text-emerald-600">{driverVehicles.length} đầu xe có tài xế</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Chuyến tài xế đang chạy</span>
            <Navigation className="h-4 w-4 text-amber-500" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-[#131b2e]">
            {activeDriverContracts.length}
          </div>
          <p className="mt-1 text-xs text-slate-500">Đang phục vụ khách hàng</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Tài khoản khách hàng</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-emerald-700">
            {customers.length}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {customers.filter((c) => c.license_status === "PENDING").length} hồ sơ chờ duyệt bằng lái
          </p>
        </div>

        <div className="rounded-2xl bg-gradient-to-br from-[#00236f] to-[#1e3a8a] p-4 text-white shadow-sm">
          <div className="flex items-center justify-between text-xs font-semibold text-[#90a8ff]">
            <span>Chất lượng phục vụ</span>
            <Star className="h-4 w-4 fill-amber-400 text-amber-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold">4.95 / 5.0</div>
          <p className="mt-1 text-xs text-[#dce1ff]">Bãi Xe Chí Tường uy tín</p>
        </div>
      </div>

      {/* Bảng Điều phối Chuyến có tài xế đang chạy */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs lg:col-span-2">
          <h3 className="flex items-center gap-2 text-base font-bold text-[#131b2e]">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
            Các chuyến xe có tài xế đang di chuyển ({activeDriverContracts.length})
          </h3>
          <div className="mt-4 space-y-3">
            {activeDriverContracts.length === 0 ? (
              <div className="rounded-xl bg-slate-50 p-6 text-center text-xs text-slate-500">
                Hiện không có chuyến xe có tài xế nào đang chạy trên đường.
              </div>
            ) : (
              activeDriverContracts.map((c) => (
                <div
                  key={c.id}
                  className="rounded-xl border border-slate-200/80 bg-[#f2f3ff]/50 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-bold text-emerald-800">
                      <Clock className="h-3 w-3" /> Đang trong chuyến &bull; {c.contract_code}
                    </span>
                    <button
                      onClick={() => onCheckoutContract(c)}
                      className="whitespace-nowrap rounded-lg bg-[#00236f] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#1e3a8a]"
                    >
                      Kết thúc chuyến & Tất toán
                    </button>
                  </div>
                  <div className="mt-2 text-sm font-bold text-[#131b2e]">
                    {c.pickup_location && c.dropoff_location
                      ? `${c.pickup_location} → ${c.dropoff_location}`
                      : c.delivery_address || "Phục vụ theo lịch trình hợp đồng"}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-3 text-xs text-slate-600">
                    <span>
                      Gói: <strong>{CHAUFFEUR_PACKAGE_LABEL[c.chauffeur_package] || "Theo ngày"}</strong>
                    </span>
                    <span>
                      • Xe: <strong>{formatVehicleName(c.vehicle?.brand, c.vehicle?.model)} ({c.vehicle?.license_plate})</strong>
                    </span>
                    <span>• Tài xế: <strong>{c.vehicle?.driver_name || "Điều phối"}</strong></span>
                    <span>• Khách: <strong>{c.customer?.full_name}</strong></span>
                  </div>
                  <div className="mt-1.5 text-[11px] text-slate-500">
                    Lịch: {formatDate(c.start_date)} → {formatDate(c.expected_end_date)} &bull; Phí tài xế:{" "}
                    {formatVND(c.driver_fee)}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <h3 className="flex items-center gap-2 text-base font-bold text-[#131b2e]">
            <ShieldCheck className="h-5 w-5 text-[#00236f]" /> Quy tắc Điều phối An toàn
          </h3>
          <div className="mt-4 space-y-3 text-xs">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-3.5">
              <div className="font-bold text-emerald-800">Chống trùng lịch người lái</div>
              <p className="mt-1 text-slate-600">
                Hệ thống tự động chặn 1 tài xế hoặc 1 khách hàng nhận 2 xe chạy cùng một khung giờ.
              </p>
            </div>
            <div className="rounded-xl border border-blue-200 bg-blue-50/60 p-3.5">
              <div className="font-bold text-[#00236f]">Bảo mật giấy tờ cá nhân</div>
              <p className="mt-1 text-slate-600">
                Ảnh bằng lái được mở qua đường dẫn tạm thời tự động hết hạn sau 5 phút.
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Danh bạ Tài khoản Tài xế / Chủ xe (có Avatar + Username + Họ tên) */}
      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs">
        <div className="border-b border-slate-100 px-5 py-4">
          <h3 className="text-base font-bold text-[#131b2e]">
            Tài khoản Tài xế & Chủ xe Đối tác ({filteredDrivers.length})
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="whitespace-nowrap px-4 py-3">Ảnh & Tài khoản / Tên tài xế</th>
                <th className="whitespace-nowrap px-4 py-3">Liên hệ</th>
                <th className="whitespace-nowrap px-4 py-3">CCCD & Địa chỉ</th>
                <th className="whitespace-nowrap px-4 py-3">Hạng bằng lái</th>
                <th className="whitespace-nowrap px-4 py-3">Ảnh bằng lái</th>
                <th className="whitespace-nowrap px-4 py-3 text-right">Nhắn tin riêng</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredDrivers.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-xs text-slate-400">
                    Chưa có tài khoản tài xế nào khớp tìm kiếm.
                  </td>
                </tr>
              ) : (
                filteredDrivers.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <AccountAvatar avatarUrl={d.avatar_url} name={d.full_name} fallbackBg="bg-[#00236f]" />
                        <div>
                          <div className="font-bold text-slate-900">{d.full_name}</div>
                          <div className="font-mono text-xs font-semibold text-[#00236f]">
                            @{d.username || `taixe_${d.id}`}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-600">
                      <div>SĐT: <strong className="text-slate-900">{d.phone}</strong></div>
                      <div>{d.email || "Chưa cập nhật email"}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      <div>CCCD: {d.id_card}</div>
                      <div className="truncate max-w-[200px]">{d.address || "—"}</div>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <span className="inline-block whitespace-nowrap rounded-full bg-[#acedff] px-2.5 py-1 text-xs font-bold text-[#004e5c]">
                        Hạng {d.license_class}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      {d.license_image_url ? (
                        <a href={d.license_image_url} target="_blank" rel="noreferrer">
                          <img
                            src={d.license_image_url}
                            alt={`Bằng lái ${d.full_name}`}
                            className="h-11 w-18 rounded-lg border object-cover"
                          />
                        </a>
                      ) : (
                        <span className="text-xs text-slate-400">Chưa tải ảnh</span>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right">
                      {d.user_id ? (
                        <button
                          type="button"
                          onClick={() => onOpenDirectChat?.(d.user_id)}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-[#00236f] px-3 py-1.5 text-xs font-bold text-white hover:bg-[#1e3a8a]"
                        >
                          <MessageSquare className="h-3.5 w-3.5" /> Nhắn tin riêng
                        </button>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Danh bạ Tài khoản Khách hàng & Duyệt bằng lái (có Avatar + Username + Họ tên) */}
      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-4">
          <div>
            <h3 className="text-base font-bold text-[#131b2e]">
              Tài khoản Khách hàng & Duyệt xác thực Bằng lái ({filteredCustomers.length})
            </h3>
            <p className="text-xs text-slate-500">
              Kiểm tra ảnh bằng lái qua đường dẫn bảo mật trước khi mở quyền đặt xe tự lái cho khách.
            </p>
          </div>
          <span className="whitespace-nowrap rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-800">
            Chờ duyệt bằng lái: {customers.filter((c) => c.license_status === "PENDING").length}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="whitespace-nowrap px-4 py-3">Ảnh & Tài khoản / Họ tên</th>
                <th className="whitespace-nowrap px-4 py-3">Liên hệ</th>
                <th className="whitespace-nowrap px-4 py-3">Thông tin bằng lái</th>
                <th className="whitespace-nowrap px-4 py-3">Ảnh bằng lái</th>
                <th className="whitespace-nowrap px-4 py-3">Trạng thái</th>
                <th className="whitespace-nowrap px-4 py-3 text-right">Thao tác duyệt</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredCustomers.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-xs text-slate-400">
                    Chưa có khách hàng nào khớp tìm kiếm.
                  </td>
                </tr>
              ) : (
                filteredCustomers.map((c) => {
                  const lMeta =
                    LICENSE_STATUS_META[c.license_status || "UNSUBMITTED"] ||
                    LICENSE_STATUS_META.UNSUBMITTED;
                  return (
                    <tr key={c.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-3">
                          <AccountAvatar avatarUrl={c.avatar_url} name={c.full_name} fallbackBg="bg-emerald-700" />
                          <div>
                            <div className="font-bold text-slate-900">{c.full_name}</div>
                            <div className="flex items-center gap-2 text-xs">
                              <span className="font-mono font-semibold text-emerald-700">
                                @{c.username || `khach_${c.id}`}
                              </span>
                              <span className="font-semibold text-amber-600">{c.rating_as_renter || 5.0} ★</span>
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-600">
                        <div>SĐT: <strong className="text-slate-900">{c.phone}</strong></div>
                        <div>CCCD: {c.id_card}</div>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-700">
                        <div>Số GPLX: <strong>{c.driver_license || "—"}</strong></div>
                        <div>Hạng: <strong>{c.license_class || "—"}</strong></div>
                        {c.license_reject_reason && (
                          <div className="text-[11px] text-rose-600">Lý do: {c.license_reject_reason}</div>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        {signedKycMap[c.id] ? (
                          <div className="flex items-center gap-2 text-xs">
                            {signedKycMap[c.id].license_front_url && (
                              <a
                                href={signedKycMap[c.id].license_front_url}
                                target="_blank"
                                rel="noreferrer"
                                title="Nhấn để phóng to mặt trước"
                              >
                                <img
                                  src={signedKycMap[c.id].license_front_url}
                                  alt="Mặt trước GPLX"
                                  className="h-11 w-16 rounded-lg border bg-white object-cover shadow-2xs"
                                />
                              </a>
                            )}
                            {signedKycMap[c.id].license_back_url && (
                              <a
                                href={signedKycMap[c.id].license_back_url}
                                target="_blank"
                                rel="noreferrer"
                                title="Nhấn để phóng to mặt sau"
                              >
                                <img
                                  src={signedKycMap[c.id].license_back_url}
                                  alt="Mặt sau GPLX"
                                  className="h-11 w-16 rounded-lg border bg-white object-cover shadow-2xs"
                                />
                              </a>
                            )}
                          </div>
                        ) : c.license_front_url || c.driver_license ? (
                          <button
                            type="button"
                            onClick={() => handleLoadSignedKyc(c.id)}
                            className="whitespace-nowrap rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1 text-xs font-semibold text-sky-800 hover:bg-sky-100"
                          >
                            Xem ảnh bảo mật
                          </button>
                        ) : (
                          <span className="text-xs text-slate-400">Chưa gửi ảnh</span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <span className={`inline-block whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${lMeta.cls}`}>
                          {lMeta.label}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {c.user_id && (
                            <button
                              type="button"
                              onClick={() => onOpenDirectChat?.(c.user_id)}
                              className="inline-flex items-center gap-1 rounded-lg border border-[#00236f] bg-[#f2f3ff] px-2.5 py-1.5 text-xs font-bold text-[#00236f] hover:bg-[#e2e7ff]"
                            >
                              <MessageSquare className="h-3.5 w-3.5" /> Nhắn riêng
                            </button>
                          )}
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
