import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ImagePlus, MessageSquare, Search, Send, ShieldCheck, X } from "lucide-react";
import { api } from "../api/client";
import { ROLE_LABEL_VI } from "../utils/format";

export default function DirectAdminChatView({
  mode = "USER", // USER (Khách hàng / Chủ xe chat với Admin) | ADMIN (Admin chọn người dùng để chat riêng)
  currentUser,
  initialTargetUserId = null,
  onUnreadChanged,
}) {
  const [threads, setThreads] = useState([]);
  const [selectedUserId, setSelectedUserId] = useState(initialTargetUserId || null);
  const [roleFilter, setRoleFilter] = useState("");
  const [keyword, setKeyword] = useState("");

  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [imageUrl, setImageUrl] = useState("");
  const [uploadingImg, setUploadingImg] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  const boxRef = useRef(null);
  const lastCountRef = useRef(0);

  useEffect(() => {
    if (initialTargetUserId) {
      setSelectedUserId(initialTargetUserId);
    }
  }, [initialTargetUserId]);

  const scrollToBottom = useCallback(() => {
    const el = boxRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, []);

  const loadAdminThreads = useCallback(async () => {
    if (mode !== "ADMIN") return;
    try {
      const list = await api.getAdminDirectThreads();
      setThreads(list);
      if (!selectedUserId && list.length > 0) {
        setSelectedUserId(list[0].user_id);
      }
      const totalUnread = list.reduce((acc, item) => acc + (item.unread_count || 0), 0);
      onUnreadChanged?.(totalUnread);
    } catch {
      // Giữ danh sách hiện tại nếu mạng gián đoạn
    }
  }, [mode, selectedUserId, onUnreadChanged]);

  const loadConversation = useCallback(
    async (force = false) => {
      try {
        let list = [];
        if (mode === "ADMIN") {
          if (!selectedUserId) return;
          list = await api.getAdminUserDirectThread(selectedUserId);
          setThreads((prev) =>
            prev.map((t) => (t.user_id === selectedUserId ? { ...t, unread_count: 0 } : t))
          );
        } else {
          list = await api.getMyDirectThread();
          onUnreadChanged?.(0);
        }
        if (!Array.isArray(list)) return;
        setMessages((prev) => {
          if (
            !force &&
            prev.length === list.length &&
            prev[prev.length - 1]?.id === list[list.length - 1]?.id
          ) {
            return prev;
          }
          return list;
        });
      } catch {
        // Giữ nguyên tin nhắn đang hiển thị
      }
    },
    [mode, selectedUserId, onUnreadChanged]
  );

  useEffect(() => {
    if (mode === "ADMIN") {
      loadAdminThreads();
    }
  }, [mode, loadAdminThreads]);

  useEffect(() => {
    lastCountRef.current = 0;
    loadConversation(true);
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") {
        loadConversation(false);
        if (mode === "ADMIN") loadAdminThreads();
      }
    }, 5000);
    return () => clearInterval(timer);
  }, [selectedUserId, mode, loadConversation, loadAdminThreads]);

  useEffect(() => {
    if (messages.length > lastCountRef.current) {
      scrollToBottom();
    }
    lastCountRef.current = messages.length;
  }, [messages, scrollToBottom]);

  const handleUploadAttachment = async (file) => {
    if (!file) return;
    setUploadingImg(true);
    setError("");
    try {
      const { url } = await api.uploadVehicleMedia(file);
      setImageUrl(url);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploadingImg(false);
    }
  };

  const handleSend = async (e) => {
    e.preventDefault();
    const clean = text.trim();
    if ((!clean && !imageUrl) || sending) return;
    if (mode === "ADMIN" && !selectedUserId) return;

    setError("");
    const msgContent = clean || "Đã gửi một hình ảnh đính kèm";
    const tempId = `temp-${Date.now()}`;
    const myRole = mode === "ADMIN" ? "ADMIN" : currentUser?.role || "CUSTOMER";
    const optimistic = {
      id: tempId,
      user_id: mode === "ADMIN" ? selectedUserId : currentUser?.user_id,
      sender_role: myRole,
      sender_name: currentUser?.full_name || currentUser?.username || "Tôi",
      message: msgContent,
      image_url: imageUrl || null,
      is_read: false,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimistic]);
    setText("");
    const sentImg = imageUrl;
    setImageUrl("");
    setSending(true);

    try {
      const saved = await api.sendDirectMessage({
        target_user_id: mode === "ADMIN" ? selectedUserId : null,
        message: msgContent,
        image_url: sentImg || null,
      });
      setMessages((prev) => prev.map((m) => (m.id === tempId ? saved : m)));
      if (mode === "ADMIN") loadAdminThreads();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== tempId));
      setText(clean);
      setImageUrl(sentImg);
      setError(err.message);
    } finally {
      setSending(false);
    }
  };

  const filteredThreads = useMemo(() => {
    return threads.filter((t) => {
      if (roleFilter && t.role !== roleFilter) return false;
      if (keyword.trim()) {
        const kw = keyword.toLowerCase().trim();
        const hay = `${t.full_name} ${t.username} ${t.phone || ""}`.toLowerCase();
        if (!hay.includes(kw)) return false;
      }
      return true;
    });
  }, [threads, roleFilter, keyword]);

  const activeThreadUser = useMemo(() => {
    return threads.find((t) => t.user_id === selectedUserId) || null;
  }, [threads, selectedUserId]);

  if (mode === "USER") {
    return (
      <div className="space-y-4">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <h2 className="flex items-center gap-2 text-lg font-extrabold text-[#131b2e]">
            <ShieldCheck className="h-5 w-5 text-[#00236f]" />
            Tin nhắn trực tiếp với Ban Quản Trị Bãi Xe Chí Tường
          </h2>
          <p className="text-xs text-slate-500">
            Nhận thông báo hỗ trợ riêng từ Admin hoặc gửi câu hỏi, yêu cầu hỗ trợ hồ sơ, xe và thanh toán.
          </p>
        </div>

        <div className="flex h-[540px] min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs">
          <div className="flex shrink-0 items-center gap-3 border-b border-slate-100 px-5 py-3.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#00236f] text-xs font-extrabold text-white">
              AD
            </div>
            <div>
              <div className="text-sm font-bold text-[#131b2e]">Ban Quản Trị Bãi Xe Chí Tường</div>
              <div className="text-[11px] text-emerald-600 font-semibold">● Kênh hỗ trợ trực tiếp 1-1</div>
            </div>
          </div>

          {error && (
            <div className="shrink-0 border-b border-red-200 bg-red-50 px-4 py-2 text-xs font-semibold text-red-700">
              {error}
            </div>
          )}

          <div
            ref={boxRef}
            className="min-h-0 flex-1 space-y-3 overflow-y-auto bg-[#faf8ff] p-4 text-xs"
          >
            {messages.length === 0 ? (
              <div className="py-16 text-center text-slate-400">
                Chưa có tin nhắn nào từ Ban quản trị. Bạn có thể gửi tin nhắn bên dưới nếu cần Admin hỗ trợ trực tiếp!
              </div>
            ) : (
              messages.map((m) => {
                const isMine = m.sender_role !== "ADMIN";
                return (
                  <div key={m.id} className={`flex ${isMine ? "justify-end" : "justify-start"}`}>
                    <div
                      className={`max-w-[80%] rounded-2xl px-4 py-2.5 shadow-2xs ${
                        isMine
                          ? "bg-[#00236f] text-white"
                          : "border border-slate-200 bg-white text-slate-800"
                      }`}
                    >
                      <div className="mb-1 flex items-center gap-2 text-[10px] font-bold opacity-80">
                        <span>{m.sender_role === "ADMIN" ? "Ban quản trị Bãi Xe Chí Tường" : m.sender_name}</span>
                        <span>• {new Date(m.created_at).toLocaleString("vi-VN")}</span>
                      </div>
                      <div className="whitespace-pre-line break-words leading-relaxed">{m.message}</div>
                      {m.image_url && (
                        <a href={m.image_url} target="_blank" rel="noreferrer">
                          <img
                            src={m.image_url}
                            alt="Đính kèm"
                            className="mt-2 max-h-48 rounded-xl border bg-white object-contain"
                          />
                        </a>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {imageUrl && (
            <div className="flex shrink-0 items-center gap-2 border-t border-slate-100 bg-slate-50 px-4 py-2 text-xs">
              <img src={imageUrl} alt="Xem trước" className="h-12 w-12 rounded-lg border object-cover" />
              <span className="text-slate-600">Ảnh đính kèm sẵn sàng gửi</span>
              <button
                type="button"
                onClick={() => setImageUrl("")}
                className="ml-auto rounded p-1 text-slate-400 hover:bg-slate-200"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

          <form onSubmit={handleSend} className="flex shrink-0 items-center gap-2 border-t border-slate-200 bg-white p-3">
            <label
              title="Đính kèm ảnh"
              className="flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-50"
            >
              <ImagePlus className="h-4 w-4" />
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => handleUploadAttachment(e.target.files?.[0])}
              />
            </label>
            <input
              placeholder={uploadingImg ? "Đang tải ảnh..." : "Nhập nội dung nhắn tới Ban quản trị..."}
              className="flex-1 rounded-xl border border-slate-200 px-3.5 py-2.5 text-xs focus:border-[#00236f] focus:outline-none"
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <button
              type="submit"
              disabled={sending || uploadingImg || (!text.trim() && !imageUrl)}
              className="flex items-center gap-1.5 whitespace-nowrap rounded-xl bg-[#00236f] px-4 py-2.5 text-xs font-bold text-white hover:bg-[#1e3a8a] disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" /> Gửi
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="grid min-h-[600px] grid-cols-1 overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs lg:h-[640px] lg:grid-cols-12">
      {/* Cột trái: Danh bạ tất cả Chủ xe & Khách hàng để Admin chọn nhắn riêng */}
      <div className="flex min-h-0 flex-col border-b border-slate-200 lg:col-span-4 lg:border-b-0 lg:border-r">
        <div className="shrink-0 space-y-2.5 border-b border-slate-100 p-3.5">
          <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5">
            <Search className="h-3.5 w-3.5 text-slate-400" />
            <input
              placeholder="Tìm @username, họ tên, SĐT..."
              className="w-full bg-transparent text-xs focus:outline-none"
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
            />
          </div>
          <div className="flex gap-1.5 text-[11px] font-semibold">
            <button
              type="button"
              onClick={() => setRoleFilter("")}
              className={`flex-1 rounded-lg py-1 ${
                roleFilter === "" ? "bg-[#00236f] text-white" : "bg-slate-100 text-slate-600"
              }`}
            >
              Tất cả ({threads.length})
            </button>
            <button
              type="button"
              onClick={() => setRoleFilter("DRIVER")}
              className={`flex-1 rounded-lg py-1 ${
                roleFilter === "DRIVER" ? "bg-[#00236f] text-white" : "bg-slate-100 text-slate-600"
              }`}
            >
              Chủ xe ({threads.filter((t) => t.role === "DRIVER").length})
            </button>
            <button
              type="button"
              onClick={() => setRoleFilter("CUSTOMER")}
              className={`flex-1 rounded-lg py-1 ${
                roleFilter === "CUSTOMER" ? "bg-[#00236f] text-white" : "bg-slate-100 text-slate-600"
              }`}
            >
              Khách hàng ({threads.filter((t) => t.role === "CUSTOMER").length})
            </button>
          </div>
        </div>

        <div className="max-h-64 min-h-0 flex-1 divide-y divide-slate-100 overflow-y-auto lg:max-h-none">
          {filteredThreads.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-400">
              Không tìm thấy người dùng phù hợp.
            </div>
          ) : (
            filteredThreads.map((t) => {
              const active = t.user_id === selectedUserId;
              return (
                <button
                  key={t.user_id}
                  type="button"
                  onClick={() => setSelectedUserId(t.user_id)}
                  className={`flex w-full items-center gap-3 p-3.5 text-left transition ${
                    active ? "border-l-4 border-l-[#00236f] bg-[#f2f3ff]" : "hover:bg-slate-50"
                  }`}
                >
                  {t.avatar_url ? (
                    <img
                      src={t.avatar_url}
                      alt={t.full_name}
                      className="h-10 w-10 shrink-0 rounded-full border object-cover"
                    />
                  ) : (
                    <div
                      className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-xs font-extrabold text-white ${
                        t.role === "DRIVER" ? "bg-[#00236f]" : "bg-emerald-700"
                      }`}
                    >
                      {(t.full_name || t.username || "U").slice(0, 2).toUpperCase()}
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-1">
                      <span className="truncate text-xs font-bold text-slate-900">{t.full_name}</span>
                      {t.unread_count > 0 && (
                        <span className="shrink-0 rounded-full bg-rose-600 px-2 py-0.5 text-[10px] font-bold text-white">
                          {t.unread_count} mới
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 flex items-center gap-1.5 text-[11px]">
                      <span className="font-mono font-semibold text-[#00236f]">@{t.username}</span>
                      <span
                        className={`rounded px-1.5 py-0.2 text-[10px] font-semibold ${
                          t.role === "DRIVER"
                            ? "bg-cyan-100 text-[#004e5c]"
                            : "bg-emerald-100 text-emerald-800"
                        }`}
                      >
                        {t.role === "DRIVER" ? "Chủ xe" : "Khách hàng"}
                      </span>
                    </div>
                    <p className="mt-1 truncate text-[11px] text-slate-500">
                      {t.last_message || "Bấm để gửi tin nhắn riêng"}
                    </p>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>

      {/* Cột phải: Hội thoại 1-1 của Admin với tài khoản đang chọn */}
      <div className="flex h-[520px] min-h-0 flex-col lg:col-span-8 lg:h-full">
        {activeThreadUser ? (
          <>
            <div className="flex shrink-0 items-center justify-between gap-2 border-b border-slate-200 bg-white px-5 py-3.5">
              <div className="flex items-center gap-3">
                {activeThreadUser.avatar_url ? (
                  <img
                    src={activeThreadUser.avatar_url}
                    alt={activeThreadUser.full_name}
                    className="h-9 w-9 rounded-full border object-cover"
                  />
                ) : (
                  <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#00236f] text-xs font-bold text-white">
                    {(activeThreadUser.full_name || "U").charAt(0).toUpperCase()}
                  </div>
                )}
                <div>
                  <div className="flex items-center gap-2 text-sm font-extrabold text-[#131b2e]">
                    <span>{activeThreadUser.full_name}</span>
                    <span className="font-mono text-xs font-semibold text-[#00236f]">
                      @{activeThreadUser.username}
                    </span>
                  </div>
                  <div className="text-xs text-slate-500">
                    {ROLE_LABEL_VI[activeThreadUser.role] || activeThreadUser.role}
                    {activeThreadUser.phone ? ` • SĐT: ${activeThreadUser.phone}` : ""}
                  </div>
                </div>
              </div>
              <span className="hidden items-center gap-1 rounded-full bg-[#f2f3ff] px-3 py-1 text-[11px] font-bold text-[#00236f] sm:inline-flex">
                <MessageSquare className="h-3.5 w-3.5" /> Trò chuyện riêng 1-1
              </span>
            </div>

            {error && (
              <div className="shrink-0 border-b border-red-200 bg-red-50 px-4 py-2 text-xs font-semibold text-red-700">
                {error}
              </div>
            )}

            <div
              ref={boxRef}
              className="min-h-0 flex-1 space-y-3 overflow-y-auto bg-[#faf8ff] p-4 text-xs"
            >
              {messages.length === 0 ? (
                <div className="py-16 text-center text-slate-400">
                  Chưa có tin nhắn nào với {activeThreadUser.full_name}. Nhập nội dung bên dưới để gửi tin nhắn riêng!
                </div>
              ) : (
                messages.map((m) => {
                  const isMine = m.sender_role === "ADMIN";
                  return (
                    <div key={m.id} className={`flex ${isMine ? "justify-end" : "justify-start"}`}>
                      <div
                        className={`max-w-[80%] rounded-2xl px-4 py-2.5 shadow-2xs ${
                          isMine
                            ? "bg-[#00236f] text-white"
                            : "border border-slate-200 bg-white text-slate-800"
                        }`}
                      >
                        <div className="mb-1 flex items-center gap-2 text-[10px] font-bold opacity-80">
                          <span>{isMine ? "Ban quản trị" : m.sender_name}</span>
                          <span>• {new Date(m.created_at).toLocaleString("vi-VN")}</span>
                        </div>
                        <div className="whitespace-pre-line break-words leading-relaxed">{m.message}</div>
                        {m.image_url && (
                          <a href={m.image_url} target="_blank" rel="noreferrer">
                            <img
                              src={m.image_url}
                              alt="Đính kèm"
                              className="mt-2 max-h-48 rounded-xl border bg-white object-contain"
                            />
                          </a>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
            </div>

            {imageUrl && (
              <div className="flex shrink-0 items-center gap-2 border-t border-slate-100 bg-slate-50 px-4 py-2 text-xs">
                <img src={imageUrl} alt="Xem trước" className="h-12 w-12 rounded-lg border object-cover" />
                <span className="text-slate-600">Ảnh đính kèm sẵn sàng gửi</span>
                <button
                  type="button"
                  onClick={() => setImageUrl("")}
                  className="ml-auto rounded p-1 text-slate-400 hover:bg-slate-200"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            )}

            <form onSubmit={handleSend} className="flex shrink-0 items-center gap-2 border-t border-slate-200 bg-white p-3">
              <label
                title="Đính kèm ảnh"
                className="flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-50"
              >
                <ImagePlus className="h-4 w-4" />
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => handleUploadAttachment(e.target.files?.[0])}
                />
              </label>
              <input
                placeholder={`Nhắn tin riêng tới ${activeThreadUser.full_name} (@${activeThreadUser.username})...`}
                className="flex-1 rounded-xl border border-slate-200 px-3.5 py-2.5 text-xs focus:border-[#00236f] focus:outline-none"
                value={text}
                onChange={(e) => setText(e.target.value)}
              />
              <button
                type="submit"
                disabled={sending || uploadingImg || (!text.trim() && !imageUrl)}
                className="flex items-center gap-1.5 whitespace-nowrap rounded-xl bg-[#00236f] px-4 py-2.5 text-xs font-bold text-white hover:bg-[#1e3a8a] disabled:opacity-40"
              >
                <Send className="h-3.5 w-3.5" /> Gửi tin nhắn
              </button>
            </form>
          </>
        ) : (
          <div className="flex flex-1 items-center justify-center text-xs text-slate-400">
            Chọn một tài khoản bên trái để bắt đầu trò chuyện riêng
          </div>
        )}
      </div>
    </div>
  );
}
