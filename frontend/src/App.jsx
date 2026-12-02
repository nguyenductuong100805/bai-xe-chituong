import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CalendarDays,
  Car,
  Compass,
  FileText,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  MessageSquare,
  Search,
  Users,
  X,
} from "lucide-react";
import { api } from "./api/client";
import AdminIncidentsView from "./components/AdminIncidentsView";
import AuthPage from "./components/AuthPage";
import CalendarBoard from "./components/CalendarBoard";
import ContractsWorkspaceView from "./components/ContractsWorkspaceView";
import CustomerPortalView from "./components/CustomerPortalView";
import DashboardView from "./components/DashboardView";
import DirectAdminChatView from "./components/DirectAdminChatView";
import DriverPortalView from "./components/DriverPortalView";
import DriversDispatchView from "./components/DriversDispatchView";
import FleetManagementView from "./components/FleetManagementView";
import MessagesInboxView from "./components/MessagesInboxView";
import MiotoExplore from "./components/MiotoExplore";
import NotificationBell from "./components/NotificationBell";
import ReturnCheckoutModal from "./components/ReturnCheckoutModal";
import VehicleDetailModal from "./components/VehicleDetailModal";

const AUTH_STORAGE_KEY = "nhaxechituong_auth";
const ADMIN_AUTH_STORAGE_KEY = "nhaxechituong_admin_auth";

const cleanPath = window.location.pathname.replace(/\/+$/, "");
const IS_ADMIN_ROUTE =
  cleanPath === "/admin" ||
  cleanPath === "/admin.html" ||
  window.location.hash === "#/admin";

const NAV_ITEMS = [
  { id: "DASHBOARD", label: "Tổng quan vận hành", icon: LayoutDashboard },
  { id: "FLEET", label: "Quản lý Đội xe", icon: Car },
  { id: "CONTRACTS", label: "Đơn đặt xe & Hợp đồng", icon: FileText },
  { id: "INCIDENTS", label: "Sự cố & Khiếu nại", icon: AlertTriangle },
  { id: "MESSAGES", label: "Hộp thư trao đổi", icon: MessageSquare },
  { id: "DRIVERS", label: "Tài khoản & Duyệt bằng lái", icon: Users },
  { id: "CALENDAR", label: "Lịch đặt xe trực quan", icon: CalendarDays },
  { id: "EXPLORE", label: "Danh mục xe đang mở", icon: Compass },
];

export default function App() {
  const storageKey = IS_ADMIN_ROUTE ? ADMIN_AUTH_STORAGE_KEY : AUTH_STORAGE_KEY;
  const [auth, setAuth] = useState(() => {
    try {
      const saved = localStorage.getItem(storageKey);
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });

  const [activeTab, setActiveTab] = useState("DASHBOARD");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [selectedCity, setSelectedCity] = useState("");
  const [topSearch, setTopSearch] = useState("");

  const [dashboard, setDashboard] = useState(null);
  const [vehicles, setVehicles] = useState([]);
  const [contracts, setContracts] = useState([]);
  const [messagesSummary, setMessagesSummary] = useState({});

  const [detailVehicleId, setDetailVehicleId] = useState(null);
  const [checkoutContract, setCheckoutContract] = useState(null);
  const [adminMsgSubTab, setAdminMsgSubTab] = useState("DIRECT"); // DIRECT | CONTRACT
  const [directChatTargetUserId, setDirectChatTargetUserId] = useState(null);
  const [adminDirectUnread, setAdminDirectUnread] = useState(0);

  const handleLoginSuccess = useCallback(
    (authData) => {
      setAuth(authData);
      localStorage.setItem(storageKey, JSON.stringify(authData));
    },
    [storageKey]
  );

  // Luôn đồng bộ hồ sơ & ảnh đại diện mới nhất từ CSDL mỗi khi tải trang (F5)
  useEffect(() => {
    if (!auth?.user_id) return;
    api
      .getProfile(auth.user_id)
      .then((fresh) => {
        if (fresh?.user_id) {
          handleLoginSuccess(fresh);
        }
      })
      .catch(() => {});
  }, [auth?.user_id, handleLoginSuccess]);

  const loadAll = useCallback(async () => {
    if (!auth) return;
    try {
      const isAdmin = auth.role === "ADMIN";
      const [dash, vehs, ctrs, msgSum, directUnread] = await Promise.all([
        isAdmin ? api.getDashboard().catch(() => null) : Promise.resolve(null),
        api.getVehicles(),
        auth.access_token ? api.getContracts().catch(() => []) : Promise.resolve([]),
        auth.access_token ? api.getMessagesSummary().catch(() => ({})) : Promise.resolve({}),
        isAdmin && auth.access_token
          ? api.getDirectUnreadCount().catch(() => ({ unread_count: 0 }))
          : Promise.resolve({ unread_count: 0 }),
      ]);
      if (isAdmin && dash) setDashboard(dash);
      if (isAdmin) setAdminDirectUnread(directUnread?.unread_count || 0);
      setVehicles(vehs);
      setContracts(ctrs);
      setMessagesSummary(msgSum || {});
    } catch {
      // Bỏ qua lỗi mạng tạm thời, giữ nguyên dữ liệu đang hiển thị
    }
  }, [auth]);

  useEffect(() => {
    if (!auth) return;
    loadAll();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") {
        loadAll();
      }
    }, 15000);
    return () => clearInterval(timer);
  }, [auth, loadAll]);

  const handleLogout = () => {
    setAuth(null);
    localStorage.removeItem(storageKey);
  };

  if (!auth || (IS_ADMIN_ROUTE && auth.role !== "ADMIN")) {
    return <AuthPage isAdminRoute={IS_ADMIN_ROUTE} onLoginSuccess={handleLoginSuccess} />;
  }

  if (auth.role === "CUSTOMER") {
    return (
      <CustomerPortalView
        auth={auth}
        vehicles={vehicles}
        contracts={contracts}
        messagesSummary={messagesSummary}
        onRefresh={loadAll}
        onProfileUpdated={handleLoginSuccess}
        onLogout={handleLogout}
      />
    );
  }

  if (auth.role === "DRIVER") {
    return (
      <DriverPortalView
        auth={auth}
        vehicles={vehicles}
        contracts={contracts}
        messagesSummary={messagesSummary}
        onRefresh={loadAll}
        onProfileUpdated={handleLoginSuccess}
        onLogout={handleLogout}
      />
    );
  }

  const filteredVehicles = vehicles.filter((v) => {
    if (selectedCity && v.location_city !== selectedCity) return false;
    if (topSearch) {
      const kw = topSearch.toLowerCase();
      if (!`${v.license_plate} ${v.brand} ${v.model}`.toLowerCase().includes(kw)) {
        return false;
      }
    }
    return true;
  });

  const adminDisplayName = (auth.full_name || "Quản trị viên").replace(
    /Nhà Xe Chí Tường/gi,
    "Bãi Xe Chí Tường"
  );

  const handleAdminAvatarUpload = async (file) => {
    if (!file || !auth?.user_id) return;
    try {
      const uploaded = await api.uploadVehicleMedia(file);
      const fresh = await api.updateAvatar(auth.user_id, uploaded.url);
      handleLoginSuccess(fresh);
      loadAll();
    } catch (err) {
      window.alert(err.message);
    }
  };

  return (
    <div className="flex min-h-screen bg-[#faf8ff] text-[#131b2e]">
      {sidebarOpen && (
        <div
          onClick={() => setSidebarOpen(false)}
          className="fixed inset-0 z-40 bg-slate-900/40 lg:hidden"
        />
      )}

      {/* Thanh điều hướng bên trái (Bãi Xe Chí Tường - Quản trị) */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-slate-200/80 bg-white transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#00236f] text-white shadow-xs">
              <Car className="h-5 w-5" />
            </div>
            <div>
              <span className="text-sm font-extrabold tracking-tight text-[#00236f]">
                Bãi Xe Chí Tường
              </span>
              <p className="text-[11px] text-slate-500">Trung tâm Quản trị</p>
            </div>
          </div>
          <button
            onClick={() => setSidebarOpen(false)}
            className="rounded-lg p-1 text-slate-400 lg:hidden"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="px-4 pt-4">
          <div className="flex items-center gap-2 rounded-xl border border-slate-200/80 bg-[#f2f3ff] px-3 py-2 text-xs font-semibold text-[#131b2e]">
            <MapPin className="h-3.5 w-3.5 shrink-0 text-[#00236f]" />
            <select
              className="w-full bg-transparent focus:outline-none"
              value={selectedCity}
              onChange={(e) => setSelectedCity(e.target.value)}
            >
              <option value="">Toàn bộ chi nhánh</option>
              <option value="TP.HCM">Bãi xe Tân Bình (TP.HCM)</option>
              <option value="Hà Nội">Bãi xe Cầu Giấy (Hà Nội)</option>
              <option value="Đà Nẵng">Bãi xe Hải Châu (Đà Nẵng)</option>
            </select>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  setActiveTab(item.id);
                  setSidebarOpen(false);
                }}
                className={`flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-left text-[13px] font-semibold transition ${
                  isActive
                    ? "bg-[#00236f] text-white shadow-sm"
                    : "text-[#444651] hover:bg-[#f2f3ff] hover:text-[#00236f]"
                }`}
              >
                <span className="flex items-center gap-3 whitespace-nowrap">
                  <Icon className={`h-4 w-4 shrink-0 ${isActive ? "text-white" : "text-slate-400"}`} />
                  {item.label}
                </span>
                {item.id === "INCIDENTS" && dashboard?.open_incidents_count > 0 && (
                  <span className="rounded-full bg-rose-600 px-2 py-0.5 text-[10px] font-bold text-white">
                    {dashboard.open_incidents_count}
                  </span>
                )}
                {item.id === "MESSAGES" && adminDirectUnread > 0 && (
                  <span className="rounded-full bg-rose-600 px-2 py-0.5 text-[10px] font-bold text-white">
                    {adminDirectUnread}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="m-3 space-y-2.5 rounded-2xl bg-[#f2f3ff] p-3.5 text-xs">
          <div className="flex items-center gap-2.5">
            <label
              title="Nhấn vào ảnh để đổi ảnh đại diện Quản trị viên"
              className="relative shrink-0 cursor-pointer"
            >
              {auth.avatar_url ? (
                <img src={auth.avatar_url} alt={auth.username} className="h-10 w-10 rounded-full border border-slate-200 object-cover" />
              ) : (
                <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[#00236f] text-xs font-bold text-white">
                  {(adminDisplayName || auth.username || "AD").slice(0, 2).toUpperCase()}
                </div>
              )}
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => handleAdminAvatarUpload(e.target.files?.[0])}
              />
            </label>
            <div className="min-w-0">
              <div className="truncate font-bold text-[#131b2e]">{adminDisplayName}</div>
              <div className="truncate text-[11px] text-slate-500">@{auth.username} • Bấm ảnh để đổi</div>
            </div>
          </div>
          <button
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-white py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <LogOut className="h-3.5 w-3.5" /> Đăng xuất
          </button>
        </div>
      </aside>

      {/* Vùng nội dung chính */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200/80 bg-white/95 px-4 py-3 backdrop-blur-xs sm:px-6">
          <div className="flex flex-1 items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="rounded-xl border border-slate-200 p-2 text-slate-600 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>

            <div className="flex w-full max-w-xs items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
              <Search className="h-4 w-4 text-slate-400" />
              <input
                placeholder="Tìm biển số, dòng xe..."
                className="w-full bg-transparent text-xs focus:outline-none"
                value={topSearch}
                onChange={(e) => setTopSearch(e.target.value)}
              />
            </div>
          </div>

          <div className="flex items-center gap-3">
            <NotificationBell role="ADMIN" />

            <div className="hidden items-center gap-2.5 border-l border-slate-200 pl-3 sm:flex">
              {auth.avatar_url ? (
                <img src={auth.avatar_url} alt={auth.username} className="h-8 w-8 rounded-full border object-cover" />
              ) : (
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#00236f] text-xs font-bold text-white">
                  AD
                </div>
              )}
              <div className="text-xs">
                <div className="font-bold text-[#131b2e]">@{auth.username}</div>
                <div className="text-[11px] text-slate-500">Quản trị viên</div>
              </div>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          {activeTab === "DASHBOARD" && (
            <DashboardView
              dashboard={dashboard}
              vehicles={filteredVehicles}
              contracts={contracts}
              onRefresh={loadAll}
              onCheckoutContract={(c) => setCheckoutContract(c)}
              onNavigate={setActiveTab}
            />
          )}

          {activeTab === "FLEET" && (
            <FleetManagementView
              vehicles={filteredVehicles}
              onRefresh={loadAll}
              onViewDetail={(id) => setDetailVehicleId(id)}
            />
          )}

          {activeTab === "CONTRACTS" && (
            <ContractsWorkspaceView
              contracts={contracts}
              onRefresh={loadAll}
              onReturnCheckout={(c) => setCheckoutContract(c)}
            />
          )}

          {activeTab === "INCIDENTS" && (
            <AdminIncidentsView onResolved={loadAll} />
          )}

          {activeTab === "MESSAGES" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
                <div>
                  <h2 className="text-lg font-extrabold text-[#131b2e]">
                    Trung tâm Hộp thư & Tin nhắn Hỗ trợ
                  </h2>
                  <p className="text-xs text-slate-500">
                    Nhắn tin riêng 1-1 với bất kỳ Chủ xe / Khách hàng nào hoặc theo dõi trao đổi theo từng hợp đồng.
                  </p>
                </div>
                <div className="inline-flex rounded-xl bg-slate-100 p-1 text-xs font-bold">
                  <button
                    type="button"
                    onClick={() => setAdminMsgSubTab("DIRECT")}
                    className={`rounded-lg px-3.5 py-2 transition ${
                      adminMsgSubTab === "DIRECT"
                        ? "bg-[#00236f] text-white shadow-xs"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    Nhắn tin riêng Người dùng {adminDirectUnread > 0 ? `(${adminDirectUnread} mới)` : ""}
                  </button>
                  <button
                    type="button"
                    onClick={() => setAdminMsgSubTab("CONTRACT")}
                    className={`rounded-lg px-3.5 py-2 transition ${
                      adminMsgSubTab === "CONTRACT"
                        ? "bg-[#00236f] text-white shadow-xs"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    Hội thoại theo Hợp đồng ({contracts.length})
                  </button>
                </div>
              </div>

              {adminMsgSubTab === "DIRECT" ? (
                <DirectAdminChatView
                  mode="ADMIN"
                  currentUser={auth}
                  initialTargetUserId={directChatTargetUserId}
                  onUnreadChanged={(cnt) => setAdminDirectUnread(cnt)}
                />
              ) : (
                <MessagesInboxView
                  contracts={contracts}
                  messagesSummary={messagesSummary}
                  actorRole="ADMIN"
                  actorName={adminDisplayName}
                  onRefresh={loadAll}
                />
              )}
            </div>
          )}

          {activeTab === "DRIVERS" && (
            <DriversDispatchView
              vehicles={filteredVehicles}
              contracts={contracts}
              onCheckoutContract={(c) => setCheckoutContract(c)}
              onOpenDirectChat={(targetUid) => {
                setDirectChatTargetUserId(targetUid);
                setAdminMsgSubTab("DIRECT");
                setActiveTab("MESSAGES");
              }}
            />
          )}

          {activeTab === "CALENDAR" && (
            <CalendarBoard
              vehicles={filteredVehicles}
              contracts={contracts}
              onSelectContract={(c) => {
                if (c.status === "ACTIVE") {
                  setCheckoutContract(c);
                } else {
                  setActiveTab("CONTRACTS");
                }
              }}
            />
          )}

          {activeTab === "EXPLORE" && (
            <MiotoExplore
              vehicles={filteredVehicles}
              contracts={contracts}
              onViewDetail={(id) => setDetailVehicleId(id)}
            />
          )}
        </main>
      </div>

      {detailVehicleId && (
        <VehicleDetailModal
          vehicleId={detailVehicleId}
          currentUser={auth}
          onClose={() => setDetailVehicleId(null)}
        />
      )}

      {checkoutContract && (
        <ReturnCheckoutModal
          contract={checkoutContract}
          onClose={() => setCheckoutContract(null)}
          onSuccess={() => {
            setCheckoutContract(null);
            loadAll();
          }}
        />
      )}
    </div>
  );
}
