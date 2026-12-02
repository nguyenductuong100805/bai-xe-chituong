import { useCallback, useEffect, useState } from "react";
import { Bell, CheckCheck } from "lucide-react";
import { api } from "../api/client";
import { formatDateTime } from "../utils/format";

export default function NotificationBell({
  role,
  recipientId,
  externalInbox = null,
  onInboxLoaded,
}) {
  const [open, setOpen] = useState(false);
  const [inbox, setInbox] = useState(
    () => externalInbox || { unread_count: 0, items: [] }
  );

  useEffect(() => {
    if (externalInbox && Array.isArray(externalInbox.items)) {
      setInbox(externalInbox);
      onInboxLoaded?.(externalInbox.items);
    }
  }, [externalInbox, onInboxLoaded]);

  const loadInbox = useCallback(async () => {
    if (!role) return;
    if ((role === "CUSTOMER" || role === "DRIVER") && !recipientId) return;
    try {
      const data = await api.getNotifications(role, recipientId);
      if (data && Array.isArray(data.items)) {
        setInbox(data);
        onInboxLoaded?.(data.items);
      }
    } catch {
      // Giữ nguyên danh sách thông báo đang hiển thị
    }
  }, [role, recipientId, onInboxLoaded]);

  useEffect(() => {
    if (externalInbox !== null) return undefined;
    loadInbox();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") {
        loadInbox();
      }
    }, 15000);
    return () => clearInterval(timer);
  }, [externalInbox, loadInbox]);

  const handleToggle = async () => {
    const next = !open;
    setOpen(next);
    if (next) {
      await loadInbox();
      if (inbox.unread_count > 0) {
        setInbox((prev) => ({
          unread_count: 0,
          items: prev.items.map((it) => ({ ...it, is_read: true })),
        }));
        api.markAllNotificationsRead(role, recipientId).catch(() => {});
      }
    }
  };

  const handleMarkRead = async (item) => {
    if (item.is_read) return;
    setInbox((prev) => ({
      unread_count: Math.max(0, prev.unread_count - 1),
      items: prev.items.map((it) => (it.id === item.id ? { ...it, is_read: true } : it)),
    }));
    await api.markNotificationRead(item.id).catch(() => {});
  };

  const handleMarkAllRead = async () => {
    setInbox((prev) => ({
      unread_count: 0,
      items: prev.items.map((it) => ({ ...it, is_read: true })),
    }));
    await api.markAllNotificationsRead(role, recipientId).catch(() => {});
  };

  return (
    <div className="relative">
      <button
        type="button"
        onClick={handleToggle}
        title="Thông báo của bạn"
        className="relative rounded-xl border border-slate-200 bg-white p-2 text-slate-700 hover:bg-slate-50"
      >
        <Bell className="h-4 w-4" />
        {inbox.unread_count > 0 && (
          <span className="absolute -right-1.5 -top-1.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white">
            {inbox.unread_count > 99 ? "99+" : inbox.unread_count}
          </span>
        )}
      </button>

      {open && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => setOpen(false)} />
          <div className="absolute right-0 z-50 mt-2 w-80 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl sm:w-96">
            <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50 px-4 py-3">
              <span className="text-xs font-bold text-[#131b2e]">
                Thông báo của bạn ({inbox.unread_count} mới)
              </span>
              {inbox.items.length > 0 && (
                <button
                  type="button"
                  onClick={handleMarkAllRead}
                  className="flex items-center gap-1 text-[11px] font-semibold text-[#00236f] hover:underline"
                >
                  <CheckCheck className="h-3.5 w-3.5" /> Đã xem hết
                </button>
              )}
            </div>

            <div className="max-h-96 divide-y divide-slate-100 overflow-y-auto">
              {inbox.items.length === 0 ? (
                <div className="p-6 text-center text-xs text-slate-400">
                  Chưa có thông báo mới nào.
                </div>
              ) : (
                inbox.items.map((item) => (
                  <div
                    key={item.id}
                    onClick={() => handleMarkRead(item)}
                    className={`cursor-pointer px-4 py-3 text-xs transition hover:bg-slate-50 ${
                      item.is_read ? "bg-white text-slate-600" : "bg-[#f2f3ff]/70 text-slate-900"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="font-bold text-[#00236f]">{item.title}</span>
                      {!item.is_read && (
                        <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-rose-500" />
                      )}
                    </div>
                    <p className="mt-1 leading-relaxed">{item.message}</p>
                    <div className="mt-1 text-[10px] text-slate-400">
                      {formatDateTime(item.created_at)}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
