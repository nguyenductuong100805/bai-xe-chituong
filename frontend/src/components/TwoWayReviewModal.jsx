import { useState } from "react";
import { Star, X } from "lucide-react";
import { api } from "../api/client";

export default function TwoWayReviewModal({
  contract,
  reviewerRole, // "CUSTOMER" | "OWNER"
  authorName,
  onClose,
  onSuccess,
}) {
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const isCustomer = reviewerRole === "CUSTOMER";

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api.submitContractReview(contract.id, {
        reviewer_role: reviewerRole,
        author_name: authorName,
        rating,
        comment,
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
      <div className="w-full max-w-md rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b px-5 py-4">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              {isCustomer ? "Đánh Giá Xe & Chủ Xe" : "Đánh Giá Khách Hàng Thuê Xe"}
            </h3>
            <p className="text-xs text-slate-500">Hợp đồng {contract.contract_code}</p>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-5">
          {error && (
            <div className="rounded-xl bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
              {error}
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-600">
              Mức độ hài lòng (1 – 5 sao)
            </label>
            <div className="flex items-center gap-2">
              {[1, 2, 3, 4, 5].map((n) => (
                <button
                  key={n}
                  type="button"
                  onClick={() => setRating(n)}
                  className="p-1 transition hover:scale-110"
                >
                  <Star
                    className={`h-7 w-7 ${
                      n <= rating ? "fill-amber-400 text-amber-400" : "text-slate-300"
                    }`}
                  />
                </button>
              ))}
              <span className="ml-2 text-xs font-bold text-amber-600">{rating}/5 sao</span>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">
              Nhận xét chi tiết *
            </label>
            <textarea
              required
              minLength={3}
              rows={3}
              placeholder={
                isCustomer
                  ? "Xe sạch đẹp, chủ xe giao đúng giờ, hỗ trợ nhiệt tình..."
                  : "Khách giữ xe sạch sẽ, trả xe đúng giờ hẹn..."
              }
              className="w-full rounded-xl border border-slate-200 p-3 text-sm"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-emerald-600 px-5 py-2 text-xs font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {submitting ? "Đang gửi..." : "Gửi đánh giá"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
