import { useCallback, useEffect, useState } from "react";
import { Bell, CheckCheck } from "lucide-react";
import { api } from "../api/client";
import { formatDateTime } from "../utils/format";

export default function NotificationBell({ role, recipientId }) {
  const [open, setOpen] = useState(false);
  const [inbox, setInbox] = useState({ unread_count: 0, items: [] });

  const loadInbox = useCallback(async () => {
    if (!role) return;
    if ((role === "CUSTOMER" || role === "DRIVER") && !recipientId) return;
    try {
      const data = await api.getNotifications(role, recipientId);
      setInbox(data);
    } catch {
      // ignore transient errors
    }
  }, [role, recipientId]);

  useEffect(() => {
    loadInbox();
    const timer = setInterval(loadInbox, 8000);
    return () => clearInterval(timer);
  }, [loadInbox]);

  const handleToggle = () => {
    const next = !open;
    setOpen(next);
    if (next) loadInbox();
  };

  const handleMarkRead = async (item) => {
    if (item.is_read) return;
    await api.markNotificationRead(item.id).catch(() => {});
    loadInbox();
  };

  const handleMarkAllRead = async () => {
    await api.markAllNotificationsRead(role, recipientId).catch(() => {});
    loadInbox();
  };

  return (
    <div className="relative">
      <button
        type="button"
        onClick={handleToggle}
        title="Thông báo hệ thống"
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
          <div className="absolute right-0 z-50 mt-2 w-80 sm:w-96 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50 px-4 py-3">
              <span className="text-xs font-bold text-[#131b2e]">
                Thông báo của bạn ({inbox.unread_count} chưa đọc)
              </span>
              {inbox.unread_count > 0 && (
                <button
                  type="button"
                  onClick={handleMarkAllRead}
                  className="flex items-center gap-1 text-[11px] font-semibold text-[#00236f] hover:underline"
                >
                  <CheckCheck className="h-3.5 w-3.5" /> Đọc tất cả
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
