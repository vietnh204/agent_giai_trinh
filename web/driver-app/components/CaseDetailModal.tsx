"use client";

import React, { useEffect, useState } from "react";
import { formatDateTime, formatDuration } from "@/lib/types";
import CaseHistory, { type CaseHistoryData } from "@/components/CaseHistory";

interface LatLon {
  lat: number;
  lon: number;
}

interface CaseDetail extends CaseHistoryData {
  case: { case_id: string; trip_id: string; occurred_at: string; flagged_at: string; flag_source: string; flag_reason: string; gps_availability: string; case_version?: number; violation_type?: string | null };
  trip: { started_at?: string; ended_at?: string; planned_dropoff?: LatLon; recorded_dropoff?: LatLon };
  events: { event_id: string; type: string; occurred_at: string; source: string; verification: string }[];
  explanation: { version?: number; text?: string; submitted_at?: string; evidence_ids?: string[] };
  policies: { clause_id: string; policy_id: string; version?: string; title: string; text: string }[];
  gps_points: { lat: string; lon: string; recorded_at: string }[];
}

interface CaseDetailModalProps {
  caseId: string | null;
  statusBadge: { label: string; className: string };
  status: string;
  evidenceNeeded: string[];
  onClose: () => void;
  onAskAi: (caseId: string) => void;
  onStartAppeal: (caseId: string) => void;
}

export const FLAG_SOURCE: Record<string, string> = {
  gps_anomaly_detector: "Phát hiện GPS bất thường",
  demo_rule_engine: "Bộ quy tắc tự động",
  evidence_reviewer: "Chuyên viên rà soát chứng từ",
  dispatch_desk: "Bộ phận điều phối",
};

export const GPS_STATUS: Record<string, { label: string; className: string }> = {
  AVAILABLE: { label: "Đầy đủ", className: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  PARTIAL: { label: "Thiếu một phần", className: "bg-amber-50 text-amber-800 border-amber-200" },
  MISSING: { label: "Không có dữ liệu", className: "bg-slate-100 text-slate-600 border-slate-200" },
};

export const VERIFICATION: Record<string, { label: string; className: string }> = {
  SYSTEM_VERIFIED: { label: "Hệ thống xác minh", className: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  DRIVER_ASSERTED: { label: "Tài xế tự khai", className: "bg-orange-50 text-orange-800 border-orange-200" },
  UNVERIFIED: { label: "Chưa xác minh", className: "bg-slate-100 text-slate-600 border-slate-200" },
};

export const EVENT_TYPE: Record<string, string> = {
  ACCIDENT_REPORTED: "Báo cáo tai nạn",
  CUSTOMER_DENIED_DESTINATION_CHANGE: "Khách hàng phủ nhận đổi điểm đến",
  CUSTOMER_DESTINATION_CHANGE_CONFIRMED: "Khách hàng xác nhận đổi điểm đến",
  DELIVERY_EXCEPTION_CONFIRMED: "Xác nhận ngoại lệ giao hàng",
  DEPOT_VISIT_CLAIMED: "Tài xế khai ghé kho",
  DEPOT_VISIT_CONFIRMED: "Xác nhận ghé kho",
  DEPOT_VISIT_NOT_DETECTED: "Không ghi nhận ghé kho",
  DEVICE_ISSUE_REPORTED: "Báo lỗi thiết bị",
  DISPATCH_INSTRUCTION: "Chỉ thị điều phối",
  DRIVER_REST_CONFIRMED: "Xác nhận tài xế nghỉ",
  EMERGENCY_DISPATCH_CONFIRMED: "Xác nhận điều phối khẩn cấp",
  FUEL_PURCHASE_CONFIRMED: "Xác nhận đổ nhiên liệu",
  GPS_SIGNAL_LOSS_CONFIRMED: "Xác nhận mất tín hiệu GPS",
  MAINTENANCE_VISIT_CONFIRMED: "Xác nhận vào xưởng bảo trì",
  ROAD_CLOSURE_CONFIRMED: "Xác nhận đường bị cấm/đóng",
  SAFETY_INCIDENT_REPORTED: "Báo cáo sự cố an toàn",
  TRAFFIC_DISRUPTION_CONFIRMED: "Xác nhận sự cố giao thông",
  VEHICLE_BREAKDOWN_CONFIRMED: "Xác nhận xe hỏng",
  WAREHOUSE_OPERATION_CONFIRMED: "Xác nhận thao tác tại kho",
  WEATHER_EVENT_CONFIRMED: "Xác nhận thời tiết xấu",
};

// Chỉ loại vi phạm về đón/trả khách hoặc giao hàng mới có điểm trả dự kiến/ghi nhận; case chưa gán loại (demo lộ trình gốc) vẫn có.
// Giữ đồng bộ với backend/route_violations.py.
const DROPOFF_VIOLATIONS = new Set(["ROUTE_DEVIATION", "FAKE_TRIP", "DELIVERY_FALSE_CONFIRM", "PREMATURE_STATUS"]);
export const hasDropoff = (violationType?: string | null) => !violationType || DROPOFF_VIOLATIONS.has(violationType);

export const distanceKm =(a: LatLon, b: LatLon) => {
  const rad = Math.PI / 180;
  const h =
    Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
};

export function RouteSketch({ trail, planned, recorded }: { trail: LatLon[]; planned?: LatLon; recorded?: LatLon }) {
  const all = [...trail, planned, recorded].filter(Boolean) as LatLon[];
  if (all.length === 0) {
    return <div className="h-56 flex items-center justify-center text-xs text-slate-400">Không có tọa độ để hiển thị</div>;
  }
  const W = 600, H = 240, PAD = 24;
  const lats = all.map((p) => p.lat), lons = all.map((p) => p.lon);
  // Min span keeps a single point from dividing by zero.
  const span = Math.max(Math.max(...lats) - Math.min(...lats), Math.max(...lons) - Math.min(...lons), 0.002);
  const minLat = (Math.max(...lats) + Math.min(...lats)) / 2 - span / 2;
  const minLon = (Math.max(...lons) + Math.min(...lons)) / 2 - span / 2;
  const scale = Math.min(W - 2 * PAD, H - 2 * PAD) / span;
  const offX = (W - span * scale) / 2, offY = (H - span * scale) / 2;
  const xy = (p: LatLon) => [offX + (p.lon - minLon) * scale, H - offY - (p.lat - minLat) * scale] as const;
  const [px, py] = planned ? xy(planned) : [0, 0];
  const [rx, ry] = recorded ? xy(recorded) : [0, 0];

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-56 bg-slate-50" role="img" aria-label="Sơ đồ lộ trình GPS và điểm trả">
      <defs>
        <pattern id="grid" width="30" height="30" patternUnits="userSpaceOnUse">
          <path d="M 30 0 L 0 0 0 30" fill="none" stroke="#e2e8f0" strokeWidth="1" />
        </pattern>
      </defs>
      <rect width={W} height={H} fill="url(#grid)" />
      {trail.length > 1 && (
        <polyline points={trail.map((p) => xy(p).join(",")).join(" ")} fill="none" stroke="#59c1c7" strokeWidth="3" strokeLinejoin="round" />
      )}
      {trail.map((p, i) => {
        const [x, y] = xy(p);
        return <circle key={i} cx={x} cy={y} r="3.5" fill="#00696e" />;
      })}
      {planned && recorded && <line x1={px} y1={py} x2={rx} y2={ry} stroke="#f59e0b" strokeWidth="2" strokeDasharray="5 4" />}
      {planned && <circle cx={px} cy={py} r="8" fill="#0d9488" stroke="white" strokeWidth="3" />}
      {recorded && <circle cx={rx} cy={ry} r="8" fill="#ef4444" stroke="white" strokeWidth="3" />}
    </svg>
  );
}

const ACTION_STATUSES = ["NEEDS_MORE_INFORMATION", "AWAITING_EXPLANATION", "PENDING_REVIEW"];

export default function CaseDetailModal({ caseId, statusBadge, status, evidenceNeeded, onClose, onAskAi, onStartAppeal }: CaseDetailModalProps) {
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!caseId) return;
    setDetail(null);
    setError(null);
    fetch(`/api/cases/${caseId}?assess=false`)
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then(setDetail)
      .catch(() => setError("Không tải được chi tiết hồ sơ. Vui lòng thử lại."));
  }, [caseId]);

  if (!caseId) return null;

  const c = detail?.case;
  const trip = detail?.trip;
  const trail = (detail?.gps_points ?? []).map((p) => ({ lat: Number(p.lat), lon: Number(p.lon) }));
  const dropoff = hasDropoff(c?.violation_type);
  const deviation = dropoff && trip?.planned_dropoff && trip?.recorded_dropoff ? distanceKm(trip.planned_dropoff, trip.recorded_dropoff) : null;
  const gps = GPS_STATUS[c?.gps_availability ?? ""] ?? GPS_STATUS.MISSING;
  const verifiedCount = detail?.events.filter((e) => e.verification === "SYSTEM_VERIFIED").length ?? 0;
  const needsAction = ACTION_STATUSES.includes(status);
  const duration = formatDuration(trip?.started_at, trip?.ended_at);
  // Clauses with identical text (e.g. "bổ sung" revisions) are shown once, with all their ids.
  const policies = Object.values(
    (detail?.policies ?? []).reduce<Record<string, { ids: string[]; title: string; text: string }>>((acc, p) => {
      (acc[p.text] ??= { ids: [], title: p.title, text: p.text }).ids.push(p.clause_id);
      return acc;
    }, {})
  );
  // Only facts present in the data: dropoff deviation, verified events, GPS coverage.
  const anomaly = [
    deviation !== null && deviation >= 0.05
      ? `Điểm trả ghi nhận lệch ${deviation < 1 ? `${Math.round(deviation * 1000)} m` : `${deviation.toFixed(2)} km`} so với điểm trả dự kiến.`
      : deviation !== null
        ? "Điểm trả ghi nhận trùng với điểm trả dự kiến."
        : "",
    `${verifiedCount}/${detail?.events.length ?? 0} sự kiện được hệ thống xác minh.`,
    c?.gps_availability === "MISSING" ? "Không có dữ liệu GPS; điều này không được xem là bằng chứng vi phạm." : "",
  ].filter(Boolean).join(" ");
  const events = [...(detail?.events ?? [])].sort((a, b) => a.occurred_at.localeCompare(b.occurred_at));

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs z-[60] flex items-center justify-center p-3 sm:p-5" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="case-detail-title"
        onClick={(e) => e.stopPropagation()}
        className="bg-white rounded-2xl max-w-3xl w-full shadow-2xl border border-slate-200 max-h-[calc(100dvh-6rem)] md:max-h-[95vh] flex flex-col"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 p-5 border-b border-slate-100">
          <div className="space-y-0.5">
            <h2 id="case-detail-title" className="text-lg font-extrabold text-slate-900">Chi tiết vi phạm &amp; Hồ sơ giải trình</h2>
            <p className="text-xs text-slate-600">
              Chuyến xe: <span className="font-bold text-[#00696e]">#{c?.trip_id ?? "…"}</span> · Mã hồ sơ:{" "}
              <span className="font-bold text-[#00696e]">{caseId}</span>
            </p>
            <p className="text-xs text-slate-600">Gắn cờ lúc: {formatDateTime(c?.flagged_at)}</p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <span className={`px-2.5 py-1 rounded-full text-xs font-semibold border ${statusBadge.className}`}>{statusBadge.label}</span>
            <button type="button" onClick={onClose} aria-label="Đóng" className="p-1 rounded-lg hover:bg-slate-100 text-slate-600">
              <span className="material-symbols-outlined text-[20px]">close</span>
            </button>
          </div>
        </div>

        <div className="p-5 space-y-4 overflow-y-auto">
          {error && <p role="alert" className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-800 text-xs font-semibold">{error}</p>}
          {!detail && !error && (
            <div className="py-12 flex flex-col items-center gap-3">
              <div className="w-8 h-8 border-3 border-teal-600 border-t-transparent rounded-full animate-spin"></div>
              <p className="text-xs text-slate-600 font-medium">Đang tải chi tiết hồ sơ...</p>
            </div>
          )}

          {detail && c && (
            <>
              {needsAction && (
                <section role="status" className="rounded-xl bg-amber-50 border border-amber-300 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="space-y-1 text-sm text-amber-900">
                    <p className="font-extrabold flex items-center gap-1.5">
                      <span className="material-symbols-outlined text-[20px]">assignment_late</span>
                      {status === "NEEDS_MORE_INFORMATION" ? "Cần bổ sung chứng từ" : "Cần nộp giải trình"}
                    </p>
                    {evidenceNeeded.length > 0 && (
                      <div>
                        <p>Còn thiếu:</p>
                        <ul className="list-disc pl-4 font-bold">{evidenceNeeded.map((m, i) => <li key={i}>{m}</li>)}</ul>
                      </div>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => onStartAppeal(caseId)}
                    className="shrink-0 inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-[#00696e] hover:bg-[#004f53] text-white text-xs font-bold"
                  >
                    <span className="material-symbols-outlined text-[16px]">upload_file</span>
                    {status === "NEEDS_MORE_INFORMATION" ? "Bổ sung chứng từ" : "Nộp giải trình"}
                  </button>
                </section>
              )}

              {/* Summary */}
              <section className="rounded-xl border border-slate-200 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap gap-1.5 text-xs font-semibold">
                    <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                      Nguồn gắn cờ: {FLAG_SOURCE[c.flag_source] ?? c.flag_source}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => document.getElementById("case-route-map")?.scrollIntoView({ behavior: "smooth", block: "start" })}
                    className="text-xs text-slate-700 hover:underline"
                  >
                    GPS: <span className={`mx-1 px-2 py-0.5 rounded-full border font-bold ${gps.className}`}>{gps.label}</span>
                    {trail.length} điểm{duration && ` / ${duration}`} · <span className="font-bold text-[#00696e]">Xem bản đồ</span>
                  </button>
                </div>
                <h3 className="text-lg font-extrabold text-slate-900">{c.flag_reason.replace(/\s*\(giả lập\)/gi, "").trim()}</h3>
                <p className="text-sm text-slate-700">{anomaly}</p>
                <div className="grid sm:grid-cols-2 gap-2 text-xs">
                  <div className="rounded-lg bg-slate-50 px-3 py-2">
                    <span className="text-slate-600">Thời điểm xảy ra: </span>
                    <span className="font-bold text-slate-800">{formatDateTime(c.occurred_at)}</span>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-3 py-2">
                    <span className="text-slate-600">Hành trình: </span>
                    <span className="font-bold text-slate-800">
                      {formatDateTime(trip?.started_at)} → {formatDateTime(trip?.ended_at)}
                      {duration && ` (${duration})`}
                    </span>
                  </div>
                </div>
              </section>

              {/* Route & events */}
              <section id="case-route-map" className="rounded-xl border border-slate-200 p-4 space-y-3 scroll-mt-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="text-sm font-extrabold text-slate-900">Dữ liệu đối soát &amp; Sơ đồ lộ trình</h4>
                  <div className="flex items-center gap-3 text-xs text-slate-600">
                    {dropoff && <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-teal-600"></span>Điểm trả dự kiến</span>}
                    {dropoff && <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-red-500"></span>Điểm trả ghi nhận</span>}
                    <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-[#00696e]"></span>Điểm GPS</span>
                  </div>
                </div>
                <div className="relative rounded-lg overflow-hidden border border-slate-200">
                  <RouteSketch trail={trail} planned={dropoff ? trip?.planned_dropoff : undefined} recorded={dropoff ? trip?.recorded_dropoff : undefined} />
                  {deviation !== null && (
                    <span className="absolute left-2 bottom-2 px-2 py-1 rounded-lg bg-white/90 border border-slate-200 text-xs font-bold text-slate-700">
                      Lệch điểm trả: {deviation < 1 ? `${Math.round(deviation * 1000)} m` : `${deviation.toFixed(2)} km`}
                    </span>
                  )}
                </div>
                <div className="grid sm:grid-cols-2 gap-2 text-xs">
                  <div className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                    <span className="text-slate-600">Dữ liệu GPS hành trình</span>
                    <span className={`px-2 py-0.5 rounded-full border font-bold ${gps.className}`}>{trail.length} điểm</span>
                  </div>
                  <div className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                    <span className="text-slate-600">Sự kiện hệ thống xác minh</span>
                    <span className="px-2 py-0.5 rounded-full border font-bold bg-emerald-50 text-emerald-700 border-emerald-200">
                      {verifiedCount}/{events.length}
                    </span>
                  </div>
                </div>
                {events.length > 0 && (
                  <ul className="space-y-1.5">
                    {events.map((e) => {
                      const v = VERIFICATION[e.verification] ?? VERIFICATION.UNVERIFIED;
                      return (
                        <li key={e.event_id} className="flex flex-wrap items-center gap-2 text-xs rounded-lg border border-slate-100 px-3 py-1.5">
                          <span className="font-mono text-slate-600">{formatDateTime(e.occurred_at)}</span>
                          <span className="font-bold text-slate-800" title={e.type}>{EVENT_TYPE[e.type] ?? e.type}</span>
                          <span className="text-slate-600">· {e.source}</span>
                          <span className={`ml-auto px-2 py-0.5 rounded-full border font-semibold ${v.className}`}>{v.label}</span>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </section>

              {/* Submitted explanation */}
              {detail.explanation?.text && (
                <section className="rounded-xl border border-slate-200 p-4 space-y-1 text-xs">
                  <h4 className="font-extrabold text-slate-900 text-sm">
                    Giải trình đã nộp (v{detail.explanation.version ?? 1}) · {formatDateTime(detail.explanation.submitted_at)}
                  </h4>
                  <p className="text-slate-700">{detail.explanation.text}</p>
                  <p className="text-slate-600">
                    Bằng chứng đính kèm: {detail.explanation.evidence_ids?.length ?? 0} tệp · Hồ sơ v{c.case_version ?? 1}
                  </p>
                </section>
              )}

              <CaseHistory analyses={detail.analyses} ticket={detail.ticket} />

              {/* Policies: collapsed by default, one line per clause */}
              {policies.length > 0 && (
                <section className="rounded-xl border border-slate-200 p-4 space-y-1">
                  <h4 className="text-xs font-extrabold uppercase tracking-wide text-slate-700 pb-1">Căn cứ quy chế áp dụng ({policies.length})</h4>
                  {policies.map((p) => (
                    <details key={p.text} className="rounded-lg bg-slate-50 px-3 py-2 text-xs">
                      <summary className="cursor-pointer flex flex-wrap items-center gap-1.5">
                        <span className="px-2 py-0.5 rounded bg-[#59c1c7]/20 text-[#004d50] font-bold">{p.ids.join(" / ")}</span>
                        <span className="text-slate-700 font-semibold">{p.title.replace(/\s*\(bổ sung\)/i, "")}</span>
                      </summary>
                      <p className="mt-1.5 text-slate-700">{p.text}</p>
                    </details>
                  ))}
                </section>
              )}

              {/* Guidance */}
              {!needsAction && evidenceNeeded.length > 0 && (
                <section className="rounded-xl bg-teal-50 border border-teal-200 p-3 text-xs text-teal-900">
                  <span className="font-bold">Hướng dẫn giải trình nhanh: </span>
                  nên chuẩn bị {evidenceNeeded.join(", ")} và ghi rõ mốc thời gian liên quan.
                </section>
              )}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 border-t border-slate-100">
          <p className="flex items-center gap-1.5 text-xs text-slate-600">
            <span className="material-symbols-outlined text-[16px] text-[#00696e]">verified_user</span>
            Cờ nghi vấn chưa phải kết luận vi phạm — mọi quyết định do chuyên viên duyệt.
          </p>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => onAskAi(caseId)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-300 text-slate-700 text-xs font-bold"
            >
              <span className="material-symbols-outlined text-[16px] text-[#00696e]">smart_toy</span>
              Hỏi thêm AI
            </button>
            {!needsAction && (
              <button
                type="button"
                onClick={() => onStartAppeal(caseId)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#00696e] hover:bg-[#004f53] text-white text-xs font-bold"
              >
                <span className="material-symbols-outlined text-[16px]">edit_document</span>
                Xem / nộp giải trình
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
