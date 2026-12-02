import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Gavel, RefreshCw } from "lucide-react";
import { api } from "../api/client";
import {
  INCIDENT_STATUS_META,
  INCIDENT_TYPE_META,
  ROLE_LABEL_VI,
  SEVERITY_META,
  formatDateTime,
  formatMoneyInput,
  formatVND,
  parseMoneyInput,
} from "../utils/format";

export default function AdminIncidentsView({ onResolved }) {
  const [incidents, setIncidents] = useState([]);
  const [filterStatus, setFilterStatus] = useState("");
  const [selectedId, setSelectedId] = useState(null);
  const [resolutionForm, setResolutionForm] = useState({
    status: "RESOLVED",
    admin_resolution_note: "",
    resolved_compensation_amount: 0,
  });
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");

  const loadIncidents = useCallback(async () => {
    try {
      const list = await api.getIncidents(filterStatus ? { status: filterStatus } : {});
      setIncidents(list);
      if (list.length > 0 && !selectedId) {
        setSelectedId(list[0].id);
      }
    } catch (err) {
      setError(err.message);
    }
  }, [filterStatus, selectedId]);

  useEffect(() => {
    loadIncidents();
  }, [loadIncidents]);

  const activeIncident = incidents.find((i) => i.id === selectedId) || incidents[0] || null;

  useEffect(() => {
    if (activeIncident) {
      setResolutionForm({
        status:
          activeIncident.status === "OPEN" ? "RESOLVED" : activeIncident.status,
        admin_resolution_note: activeIncident.admin_resolution_note || "",
        resolved_compensation_amount:
          activeIncident.resolved_compensation_amount || activeIncident.claimed_amount || 0,
      });
    }
  }, [activeIncident?.id]);

  const handleAdjudicate = async (e) => {
    e.preventDefault();
    if (!activeIncident) return;
    setError("");
    setFeedback("");
    if (resolutionForm.admin_resolution_note.trim().length < 3) {
      setError("Vui lòng ghi rõ quyết định xử lý của Ban quản trị (ít nhất 3 ký tự).");
      return;
    }
    setSaving(true);
    try {
      await api.resolveIncident(activeIncident.id, {
        status: resolutionForm.status,
        admin_resolution_note: resolutionForm.admin_resolution_note.trim(),
        resolved_compensation_amount: Number(resolutionForm.resolved_compensation_amount) || 0,
      });
      setFeedback("Đã lưu quyết định phân xử và gửi thông báo tới cả Khách thuê lẫn Chủ xe!");
      await loadIncidents();
      onResolved?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Trung tâm tiếp nhận sự cố & bảo vệ quyền lợi hai bên
          </p>
          <h2 className="mt-1 text-2xl font-bold tracking-tight text-[#131b2e]">
            Xử lý Sự cố & Phân xử Khiếu nại
          </h2>
          <p className="text-sm text-[#444651]">
            Xem xét bằng chứng hình ảnh từ Khách thuê và Chủ xe, đưa ra quyết định phân xử cuối cùng minh bạch.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold"
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
          >
            <option value="">Tất cả hồ sơ ({incidents.length})</option>
            <option value="OPEN">Mới gửi báo cáo</option>
            <option value="UNDER_REVIEW">Đang xác minh</option>
            <option value="RESOLVED">Đã có quyết định phân xử</option>
            <option value="CLOSED">Đã đóng hồ sơ</option>
          </select>
          <button
            type="button"
            onClick={loadIncidents}
            className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Làm mới
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-semibold text-red-700">
          {error}
        </div>
      )}
      {feedback && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" /> {feedback}
        </div>
      )}

      {incidents.length === 0 ? (
        <div className="rounded-2xl border border-slate-200/80 bg-white p-10 text-center text-sm text-slate-500">
          Hiện chưa có hồ sơ sự cố hoặc khiếu nại nào cần xử lý.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Cột danh sách sự cố */}
          <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs lg:col-span-7">
            <div className="border-b border-slate-100 px-5 py-3.5 text-sm font-bold text-[#131b2e]">
              Danh sách hồ sơ sự cố ({incidents.length})
            </div>
            <div className="divide-y divide-slate-100">
              {incidents.map((inc) => {
                const stMeta = INCIDENT_STATUS_META[inc.status] || INCIDENT_STATUS_META.OPEN;
                const sevMeta = SEVERITY_META[inc.severity] || SEVERITY_META.MEDIUM;
                const isSelected = activeIncident?.id === inc.id;
                return (
                  <button
                    key={inc.id}
                    type="button"
                    onClick={() => {
                      setSelectedId(inc.id);
                      setFeedback("");
                    }}
                    className={`w-full p-4 text-left transition ${
                      isSelected ? "bg-[#eaedff]/70" : "hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold text-[#00236f]">
                          {inc.contract_code || `Đơn #${inc.contract_id}`}
                        </span>
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${sevMeta.cls}`}>
                          {sevMeta.label}
                        </span>
                      </div>
                      <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${stMeta.cls}`}>
                        {stMeta.label}
                      </span>
                    </div>
                    <div className="mt-1 text-sm font-bold text-slate-900">
                      {INCIDENT_TYPE_META[inc.incident_type] || "Vấn đề phát sinh"} — {inc.vehicle_name || ""}{" "}
                      {inc.vehicle_plate ? `(${inc.vehicle_plate})` : ""}
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs text-slate-600">{inc.description}</p>
                    <div className="mt-1.5 flex flex-wrap justify-between gap-2 text-[11px] text-slate-500">
                      <span>
                        Người báo cáo: <strong>{inc.reporter_name}</strong> ({ROLE_LABEL_VI[inc.reporter_role] || "Thành viên"})
                      </span>
                      <span>{formatDateTime(inc.created_at)}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Cột phân xử của Admin */}
          <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs lg:col-span-5">
            {activeIncident && (
              <div className="space-y-4">
                <div className="flex items-start justify-between gap-2 border-b border-slate-100 pb-3">
                  <div>
                    <div className="text-[11px] font-bold uppercase text-slate-400">
                      Hồ sơ #{activeIncident.id} • {activeIncident.contract_code}
                    </div>
                    <h3 className="mt-0.5 text-base font-extrabold text-[#131b2e]">
                      {INCIDENT_TYPE_META[activeIncident.incident_type] || "Sự cố phát sinh"}
                    </h3>
                  </div>
                  <AlertTriangle className="h-5 w-5 text-rose-500" />
                </div>

                <div className="space-y-2 rounded-xl bg-slate-50 p-3.5 text-xs">
                  <div>
                    <span className="text-slate-500">Người gửi báo cáo:</span>{" "}
                    <strong className="text-slate-900">
                      {activeIncident.reporter_name} ({ROLE_LABEL_VI[activeIncident.reporter_role] || "Thành viên"})
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Phương tiện:</span>{" "}
                    <strong className="text-slate-900">
                      {activeIncident.vehicle_name} ({activeIncident.vehicle_plate})
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Mức bồi hoàn đề xuất:</span>{" "}
                    <strong className="text-rose-700">{formatVND(activeIncident.claimed_amount)}</strong>
                  </div>
                  <div className="border-t border-slate-200 pt-2 text-slate-700">
                    <div className="font-semibold text-slate-900">Nội dung trình bày:</div>
                    <p className="mt-1 whitespace-pre-line leading-relaxed">{activeIncident.description}</p>
                  </div>
                </div>

                {activeIncident.evidence_urls?.length > 0 && (
                  <div>
                    <div className="mb-1.5 text-xs font-bold text-slate-700">
                      Ảnh minh chứng đính kèm ({activeIncident.evidence_urls.length}):
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      {activeIncident.evidence_urls.map((url, idx) => (
                        <a key={idx} href={url} target="_blank" rel="noreferrer">
                          <img
                            src={url}
                            alt={`Bằng chứng ${idx + 1}`}
                            className="h-20 w-full rounded-xl border object-cover"
                          />
                        </a>
                      ))}
                    </div>
                  </div>
                )}

                <form onSubmit={handleAdjudicate} className="space-y-3 border-t border-slate-200 pt-4">
                  <div className="flex items-center gap-1.5 text-sm font-bold text-[#00236f]">
                    <Gavel className="h-4 w-4" /> Ghi quyết định phân xử của Ban quản trị
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-600">
                      Trạng thái xử lý
                    </label>
                    <select
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold"
                      value={resolutionForm.status}
                      onChange={(e) =>
                        setResolutionForm({ ...resolutionForm, status: e.target.value })
                      }
                    >
                      <option value="UNDER_REVIEW">Đang xác minh thêm với hai bên</option>
                      <option value="RESOLVED">Đã có quyết định phân xử chính thức</option>
                      <option value="CLOSED">Đóng hồ sơ (đã hoàn tất xử lý)</option>
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-600">
                      Số tiền bồi hoàn / khấu trừ chốt cuối cùng (VNĐ)
                    </label>
                    <input
                      type="text"
                      inputMode="numeric"
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-bold text-[#00236f]"
                      value={formatMoneyInput(resolutionForm.resolved_compensation_amount)}
                      onChange={(e) =>
                        setResolutionForm({
                          ...resolutionForm,
                          resolved_compensation_amount: parseMoneyInput(e.target.value),
                        })
                      }
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-600">
                      Nội dung kết luận & hướng dẫn thực hiện *
                    </label>
                    <textarea
                      rows={3}
                      required
                      placeholder="Ghi rõ phương án giải quyết, trách nhiệm mỗi bên để thông báo tới Khách thuê và Chủ xe..."
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs focus:border-[#00236f] focus:outline-none"
                      value={resolutionForm.admin_resolution_note}
                      onChange={(e) =>
                        setResolutionForm({
                          ...resolutionForm,
                          admin_resolution_note: e.target.value,
                        })
                      }
                    />
                  </div>

                  <button
                    type="submit"
                    disabled={saving}
                    className="w-full rounded-xl bg-[#00236f] py-2.5 text-xs font-bold text-white shadow-xs hover:bg-[#1e3a8a] disabled:opacity-50"
                  >
                    {saving ? "Đang lưu quyết định..." : "Lưu kết luận & Thông báo cho hai bên"}
                  </button>
                </form>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
