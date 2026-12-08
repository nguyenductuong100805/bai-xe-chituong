import { useEffect, useState } from "react";
import { Clock } from "lucide-react";

function formatDuration(ms) {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const days = Math.floor(totalSec / 86400);
  const hours = Math.floor((totalSec % 86400) / 3600);
  const mins = Math.floor((totalSec % 3600) / 60);
  const secs = totalSec % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return days > 0
    ? `${days} ngày ${pad(hours)}:${pad(mins)}:${pad(secs)}`
    : `${pad(hours)}:${pad(mins)}:${pad(secs)}`;
}

export default function LiveRentalTimer({ handoverAt, fallbackStartAt, expectedEndAt }) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const effectiveStart = handoverAt || fallbackStartAt;
  if (!effectiveStart) return null;

  const startMs = new Date(effectiveStart).getTime();
  const elapsedMs = Math.max(0, now - startMs);
  const endMs = expectedEndAt ? new Date(expectedEndAt).getTime() : null;
  const isOverdue = endMs !== null && now > endMs;

  return (
    <div
      className={`inline-flex max-w-full flex-wrap items-center gap-x-2 gap-y-1 rounded-xl border px-3 py-1.5 text-xs font-semibold ${
        isOverdue
          ? "border-rose-200 bg-rose-50 text-rose-700"
          : "border-blue-200 bg-blue-50 text-[#00236f]"
      }`}
    >
      <Clock className="h-3.5 w-3.5 shrink-0 animate-pulse" />
      <span className="whitespace-nowrap">
        Đã chạy: <strong>{formatDuration(elapsedMs)}</strong>
      </span>
      {endMs && (
        <span className="whitespace-nowrap border-l border-current/20 pl-2 text-[11px]">
          {isOverdue
            ? `Quá hạn +${formatDuration(now - endMs)}`
            : `Còn lại: ${formatDuration(endMs - now)}`}
        </span>
      )}
    </div>
  );
}
