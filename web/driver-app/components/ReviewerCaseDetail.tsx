"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { formatDateTime } from "@/lib/types";
import {
  cleanReason,
  DECISION_LABEL,
  initials,
  OUTCOME_LABEL,
  STATUS_PILL,
  type DecisionCode,
  type ReviewerDecision,
} from "@/lib/reviewer";
import CaseHistory, { type CaseHistoryData } from "@/components/CaseHistory";
import { distanceKm, EVENT_TYPE, GPS_STATUS, hasDropoff, RouteSketch, VERIFICATION } from "@/components/CaseDetailModal";
import { isGpsPingFact, toFactCard, toGpsLog, type FactCard, type GpsLog, type ScanFact, type Tone } from "@/lib/factFormat";

interface LatLon { lat: number; lon: number }

interface RuleEvidenceItem {
  table: string;
  label: string;
  count: number;
  summary: string;
  lines: string[];
  records?: Record<string, unknown>[];
}

interface RuleEvidence {
  items: RuleEvidenceItem[];
  empty_tables: { table: string; label: string }[];
}

interface Detail extends CaseHistoryData {
  case: { case_id: string; trip_id: string; driver_ref: string; occurred_at: string; flagged_at: string; flag_source: string; flag_reason: string; gps_availability: string; case_version?: number; status: string; violation_type?: string | null };
  trip: { started_at?: string; ended_at?: string; planned_dropoff?: LatLon; recorded_dropoff?: LatLon };
  events: { event_id: string; type: string; occurred_at: string; source: string; verification: string }[];
  explanation: { version?: number; text?: string; submitted_at?: string; evidence_ids?: string[] };
  policies: { clause_id: string; policy_id: string; title: string; text: string }[];
  rule_evidence?: RuleEvidence | null;
  gps_points: { lat: string; lon: string }[];
  evidence: { evidence_id: string; mime_type: string; size_bytes: number; sha256: string; claimed_captured_at?: string | null; uploaded_at?: string; exists?: boolean }[];
  reviewer_decision: ReviewerDecision | null;
}

interface Ref { text: string; source_refs?: string[] }
interface Assessment {
  assessment?: string;
  facts?: ScanFact[];
  notes?: Ref[];
  unverified_claims?: Ref[];
  conflicts?: { text: string; claim_ref?: string; evidence_refs?: string[] }[];
  missing_information?: string[];
  draft?: string;
  policy_refs?: { policy_id: string; version: string; clause_id: string; source_ref: string }[];
  recommended_action?: string;
  mode?: string;
}

interface Props {
  caseId: string;
  reviewerName: string;
  names: Record<string, string>;
  onBack: () => void;
  onDecided: () => void;
}

const OPTIONS: { code: DecisionCode; icon: string; active: string; button: string; hint?: string }[] = [
  { code: "APPROVE", icon: "check_circle", active: "bg-emerald-50 border-emerald-300 ring-2 ring-emerald-500", button: "bg-teal-600 hover:bg-teal-700" },
  { code: "REQUEST_MORE_INFO", icon: "help", active: "bg-amber-50 border-amber-300 ring-2 ring-amber-500", button: "bg-amber-600 hover:bg-amber-700" },
  {
    code: "CONFIRM_VIOLATION",
    icon: "cancel",
    active: "bg-rose-50 border-rose-300 ring-2 ring-rose-500",
    button: "bg-rose-600 hover:bg-rose-700",
  },
];

const ACTION_LABEL: Record<string, string> = {
  REQUEST_MORE_INFORMATION: "Đề nghị yêu cầu bổ sung thông tin",
  HUMAN_REVIEW: "Cần chuyên viên thẩm định",
};

const QUICK_REPLIES = [
  "Chứng từ và dữ liệu hệ thống khớp với nội dung giải trình, chấp nhận giải trình.",
  "Vui lòng bổ sung chứng từ rõ nét, thể hiện biển số xe và mốc thời gian liên quan.",
  "Dữ liệu hệ thống xác minh không khớp với nội dung giải trình của tài xế.",
];

const evidenceUrl = (caseId: string, evidenceId: string) => `/api/cases/${caseId}/evidence/${evidenceId}/file`;
const sizeLabel = (b: number) => (b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);

// Ảnh bằng chứng: hiện vòng load khi đang tải, thông báo + thử lại khi lỗi. Phải nằm trong thẻ `relative`.
function EvidenceImage({ src, alt, className }: { src: string; alt: string; className: string }) {
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const retry = () => {
    setState("loading");
    setAttempt((n) => n + 1);
  };
  return (
    <>
      {state !== "ok" && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-slate-900/80 text-white">
          {state === "loading" ? (
            <>
              <div className="w-7 h-7 border-4 border-teal-400 border-t-transparent rounded-full animate-spin" role="status" aria-label="Đang tải ảnh"></div>
              <p className="text-[11px] font-medium">Đang tải ảnh...</p>
            </>
          ) : (
            <>
              <span className="material-symbols-outlined text-[28px] text-amber-300">broken_image</span>
              <p className="text-[11px] font-medium">Không tải được ảnh</p>
              <button type="button" onClick={(e) => { e.stopPropagation(); retry(); }} className="px-2.5 py-1 rounded-md bg-white/15 hover:bg-white/25 text-[11px] font-bold">Thử lại</button>
            </>
          )}
        </div>
      )}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        key={attempt}
        src={attempt ? `${src}?retry=${attempt}` : src}
        alt={alt}
        onLoad={() => setState("ok")}
        onError={() => setState("error")}
        className={className}
        style={state === "ok" ? undefined : { opacity: 0 }}
      />
    </>
  );
}

function Section({ icon, title, right, children }: { icon: string; title: string; right?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-surface-container">
        <h2 className="flex items-center gap-2 font-bold text-on-surface">
          <span className="material-symbols-outlined text-primary text-[20px]">{icon}</span>{title}
        </h2>
        {right}
      </div>
      {children}
    </section>
  );
}

function RefList({ items, tone }: { items?: Ref[]; tone: string }) {
  if (!items?.length) return <p className="text-xs text-slate-600">Không có mục nào.</p>;
  return (
    <ul className="space-y-1.5">
      {items.map((f, i) => (
        <li key={i} className="text-xs leading-relaxed">
          <span className={tone}>{f.text}</span>
          {f.source_refs?.length ? <span className="block font-mono text-[11px] text-slate-600">[{f.source_refs.join(", ")}]</span> : null}
        </li>
      ))}
    </ul>
  );
}

// --- FACTS: dựng lại văn bản thô của judge/baseline thành dạng dễ đọc cho chuyên viên ---

const cleanOcr = (s: string) => s.replace(/\*\*/g, "").replace(/\\_/g, "_").trim();

// Bảng LaTeX `\begin{tabular}` do OCR (parse/vlm) trả về → các hàng ô; hỗ trợ \thead và \multicolumn.
function parseTabular(src: string) {
  const body = src.replace(/^[\s\S]*?\\begin\{tabular\}\{[^}]*\}/, "").replace(/\\end\{tabular\}[\s\S]*$/, "");
  return body.split("\\\\").map((row) => row.trim()).filter(Boolean).map((row) =>
    row.split("&").map((cell) => {
      const multi = cell.match(/\\multicolumn\{(\d+)\}\{[^}]*\}\{([\s\S]*)\}\s*$/);
      const raw = multi ? multi[2] : cell;
      const head = /\\thead\{/.test(raw);
      return { text: cleanOcr(raw.replace(/\\thead\{([^}]*)\}/g, "$1")), span: multi ? Number(multi[1]) : 1, head };
    }),
  );
}

function OcrTable({ src }: { src: string }) {
  const rows = parseTabular(src);
  return (
    <table className="w-full text-[11px] border border-slate-200 rounded overflow-hidden">
      <tbody>
        {rows.map((cells, r) => (
          <tr key={r} className="even:bg-slate-50">
            {cells.map((c, i) => {
              const Cell = c.head ? "th" : "td";
              const numeric = !c.head && i > 0 && /^[\d.,\s]+$/.test(c.text);
              return (
                <Cell key={i} colSpan={c.span} className={`px-2 py-1 border-b border-slate-100 ${c.head ? "bg-slate-100 font-bold text-slate-800 text-left" : i === 0 ? "font-semibold text-slate-700" : "text-slate-800"} ${numeric ? "text-right tabular-nums" : ""}`}>
                  {c.text}
                </Cell>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function RefChips({ refs }: { refs?: string[] }) {
  if (!refs?.length) return null;
  return (
    <span className="flex flex-wrap gap-1 mt-1">
      {refs.map((r) => <span key={r} className="px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200 font-mono text-[10px] text-slate-600">{r}</span>)}
    </span>
  );
}

// Kết quả lưu trước khi backend có `notes`: câu diễn giải này còn nằm trong facts → chuyển sang khu Lưu ý.
const LEGACY_NOTE: Record<string, string> = {
  "Planned and recorded drop-off differ; this alone does not establish fraud.":
    "Điểm trả thực tế khác điểm trả kế hoạch — riêng điều này không chứng minh gian lận.",
};

const TONE: Record<Tone, string> = {
  verified: VERIFICATION.SYSTEM_VERIFIED.className,
  asserted: VERIFICATION.DRIVER_ASSERTED.className,
  neutral: VERIFICATION.UNVERIFIED.className,
};

// Fact quét từ bảng: nhãn trái / giá trị phải; ref nguồn thu nhỏ ở chân thẻ, bấm để xem bản ghi gốc.
function ScanFactCard({ fact, card }: { fact: ScanFact; card: FactCard }) {
  const found = fact.data_status === "FOUND";
  return (
    <li className={`min-w-0 rounded-lg border p-2.5 space-y-1.5 text-xs ${found ? "border-slate-200 bg-white" : "border-dashed border-slate-300 bg-slate-50"}`}>
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{card.table}</p>
          <p className="font-bold text-slate-900">{card.title}</p>
          {card.headline && <p className={found ? "font-medium text-slate-800 tabular-nums" : "italic text-slate-600"}>{card.headline}</p>}
        </div>
        {card.badge && <span className={`shrink-0 px-2 py-0.5 rounded-full border text-[11px] font-semibold ${TONE[card.badge.tone]}`}>{card.badge.label}</span>}
      </div>
      {card.rows.length > 0 && (
        <dl className="grid grid-cols-[minmax(6rem,40%)_minmax(0,1fr)] gap-x-3 gap-y-1">
          {card.rows.map((r, i) => (
            <React.Fragment key={i}>
              <dt className="text-slate-600">{r.label}</dt>
              <dd className="min-w-0 text-slate-900 tabular-nums">{r.value}</dd>
            </React.Fragment>
          ))}
        </dl>
      )}
      {!!fact.source_refs?.length && (
        <details>
          <summary className="cursor-pointer list-none font-mono text-[10px] text-slate-500 hover:text-slate-700" title="Xem bản ghi gốc">
            {fact.source_refs.join(" · ")}
          </summary>
          <pre className="mt-1 p-2 rounded bg-slate-50 border border-slate-200 font-mono text-[10px] text-slate-700 whitespace-pre-wrap">
            {JSON.stringify(fact.fields ?? { data_status: fact.data_status, text: fact.text }, null, 1)}
          </pre>
        </details>
      )}
    </li>
  );
}

function NoteList({ items }: { items: Ref[] }) {
  return (
    <ul className="space-y-1">
      {items.map((n, i) => (
        <li key={i} className="text-xs italic leading-relaxed text-slate-700">
          {n.text}
          {!!n.source_refs?.length && <span className="block not-italic font-mono text-[10px] text-slate-500">{n.source_refs.join(" · ")}</span>}
        </li>
      ))}
    </ul>
  );
}

function FactItem({ fact }: { fact: ScanFact }) {
  const card = toFactCard(fact);
  if (card) return <ScanFactCard fact={fact} card={card} />;
  const text = fact.text.trim();
  const ocr = text.match(/^OCR evidence \(([^)]*)\):\s*([\s\S]*)$/);
  if (ocr) {
    // Các trường nối bằng ", " nhưng giá trị cũng có dấu phẩy (số tiền, tọa độ) → chỉ tách trước "key=".
    const fields = ocr[2].split(/,\s(?=[a-z_]+=)/).map((f) => {
      const eq = f.indexOf("=");
      return eq < 0 ? { key: "", value: f } : { key: f.slice(0, eq), value: f.slice(eq + 1) };
    });
    return (
      <li className="rounded-lg border border-sky-200 bg-sky-50/40 p-2.5 space-y-1.5">
        <p className="flex items-center gap-1.5 text-xs font-bold text-sky-900">
          <span className="material-symbols-outlined text-[16px]">document_scanner</span>Nội dung chứng từ (OCR)
          <span className="font-mono font-normal text-[10px] text-slate-600">{ocr[1]}</span>
        </p>
        {fields.map((f, i) =>
          f.value.includes("\\begin{tabular}") ? (
            <OcrTable key={i} src={f.value} />
          ) : (
            <p key={i} className="text-xs text-slate-800 leading-relaxed">
              {f.key && f.key !== "text" ? <span className="font-semibold">{f.key}: </span> : null}
              {cleanOcr(f.value).split(/\s*\|\s*/).join(" · ")}
            </p>
          ),
        )}
        <RefChips refs={fact.source_refs} />
      </li>
    );
  }
  const code = text.replace(/^Sự kiện hệ thống:\s*/, "");
  if (/^[A-Z][A-Z_]+$/.test(code)) {
    return (
      <li className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg border border-slate-100 px-2.5 py-1.5 text-xs">
        <span className="material-symbols-outlined text-[16px] text-emerald-600">verified</span>
        <span className="font-bold text-slate-800" title={code}>{EVENT_TYPE[code] ?? code}</span>
        <span className={`ml-auto px-2 py-0.5 rounded-full border font-semibold ${VERIFICATION.SYSTEM_VERIFIED.className}`}>{VERIFICATION.SYSTEM_VERIFIED.label}</span>
        <span className="basis-full"><RefChips refs={fact.source_refs} /></span>
      </li>
    );
  }
  const depot = text.match(/^System-verified depot visit at (.+)\.$/);
  if (depot) {
    return (
      <li className="rounded-lg border border-slate-100 px-2.5 py-1.5 text-xs text-slate-800 leading-relaxed">
        {`Hệ thống xác minh đã ghé kho ${depot[1]}.`}
        <RefChips refs={fact.source_refs} />
      </li>
    );
  }
  // Ẩn các dòng văn bản thô (không có cấu trúc bảng/OCR/sự kiện) vì không được thiết kế cho UI và thường trùng lặp với thẻ dữ liệu.
  return null;
}

// Các điểm GPS gộp thành một bảng theo thời gian (thay vì mỗi ping một thẻ): dễ so tốc độ giữa các mốc; dòng có cờ bất thường tô vàng.
function GpsLogCard({ log }: { log: GpsLog }) {
  return (
    <li className="min-w-0 rounded-lg border border-slate-200 bg-white p-2.5 space-y-2 text-xs">
      <div>
        <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">Điểm GPS</p>
        <p className="font-bold text-slate-900">Nhật ký GPS &amp; tốc độ</p>
        <p className="font-medium text-slate-800 tabular-nums">{log.summary}</p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left tabular-nums">
          <thead>
            <tr className="text-[11px] text-slate-600 border-b border-slate-200">
              <th className="py-1 pr-3 font-semibold">Thời điểm</th>
              <th className="py-1 pr-3 font-semibold">Lat, Long</th>
              <th className="py-1 pr-3 font-semibold">Tốc độ</th>
              <th className="py-1 font-semibold min-w-[12rem]">Ghi chú</th>
            </tr>
          </thead>
          <tbody>
            {log.rows.map((r, i) => (
              <tr key={i} className={`border-b border-slate-100 last:border-0 ${r.flags.length ? "bg-amber-50" : ""}`}>
                <td className="py-1 pr-3 font-mono text-slate-700 whitespace-nowrap">{r.time}</td>
                <td className="py-1 pr-3 font-mono text-slate-700 whitespace-nowrap">{r.pos}</td>
                <td className="py-1 pr-3 font-semibold text-slate-900 whitespace-nowrap">{r.speed === null ? "—" : r.speed === 0 ? "Đứng yên" : `${r.speed} km/h`}</td>
                <td className="py-1 text-amber-900 min-w-[12rem]">{r.flags.join(" · ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!!log.refs.length && (
        <details>
          <summary className="cursor-pointer list-none font-mono text-[10px] text-slate-500 hover:text-slate-700">Nguồn: {log.refs.length} bản ghi · bấm để xem</summary>
          <p className="mt-1 font-mono text-[10px] text-slate-600 break-all">{log.refs.join(" · ")}</p>
        </details>
      )}
    </li>
  );
}

function FactList({ items }: { items?: ScanFact[] }) {
  if (!items?.length) return <p className="text-xs text-slate-600">Không có mục nào.</p>;
  const gps = toGpsLog(items);
  return (
    <ul className="space-y-1.5">
      {gps && <GpsLogCard log={gps} />}
      {items.filter((f) => !isGpsPingFact(f)).map((f, i) => <FactItem key={i} fact={f} />)}
    </ul>
  );
}

export default function ReviewerCaseDetail({ caseId, reviewerName, names, onBack, onDecided }: Props) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [ai, setAi] = useState<Assessment | null>(null);
  const [aiError, setAiError] = useState(false);
  const [decision, setDecision] = useState<DecisionCode | null>(null);
  const [comment, setComment] = useState("");
  const [items, setItems] = useState(""); // mỗi dòng một mục cần tài xế bổ sung (chỉ với REQUEST_MORE_INFO)
  const [dueDate, setDueDate] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [preview, setPreview] = useState<Detail["evidence"][number] | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    setDetail(null);
    setError(null);
    fetch(`/api/cases/${caseId}?assess=false`)
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then(setDetail)
      .catch(() => setError("Không tải được hồ sơ. Vui lòng thử lại."));
  }, [caseId, reload]);

  // AI đối soát chạy nền từ lúc tài xế gửi giải trình: thường đã có sẵn kết quả, nếu chưa thì hỏi lại mỗi 2 giây.
  const aliveRef = useRef(true);
  const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const loadAi = useCallback((retry = false) => {
    if (pollRef.current) clearTimeout(pollRef.current);
    setAi(null);
    setAiError(false);
    const poll = (retryNow: boolean) =>
      fetch(`/api/cases/${caseId}/assess${retryNow ? "?retry=true" : ""}`, { method: "POST" })
        .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
        .then((d) => {
          if (!aliveRef.current) return;
          if (d.status === "RUNNING") pollRef.current = setTimeout(() => poll(false), 2000);
          else if (d.status === "SUCCEEDED") setAi(d.assessment ?? {});
          else setAiError(true);
        })
        .catch(() => aliveRef.current && setAiError(true));
    poll(retry);
  }, [caseId]);
  useEffect(() => {
    aliveRef.current = true;
    loadAi();
    return () => {
      aliveRef.current = false;
      if (pollRef.current) clearTimeout(pollRef.current);
    };
  }, [loadAi]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { setPreview(null); setConfirming(false); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const submit = async () => {
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await fetch(`/api/cases/${caseId}/decision`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          decision,
          comment,
          ...(decision === "REQUEST_MORE_INFO" && {
            requested_items: items.split("\n").map((s) => s.trim()).filter(Boolean),
            due_at: dueDate ? new Date(`${dueDate}T23:59:59`).toISOString() : null,
          }),
        }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        setSubmitError(typeof data?.detail === "string" ? data.detail : "Không lưu được kết luận. Ý kiến cần tối thiểu 10 ký tự.");
        return;
      }
      setConfirming(false);
      setDecision(null);
      setComment("");
      setItems("");
      setDueDate("");
      setToast("Đã ghi nhận kết luận thẩm định.");
      setTimeout(() => setToast(null), 4000);
      setReload((n) => n + 1);
      onDecided();
    } catch {
      setSubmitError("Không kết nối được máy chủ, kết luận chưa được lưu.");
    } finally {
      setSubmitting(false);
    }
  };

  if (error) {
    return (
      <div className="space-y-3">
        <button type="button" onClick={onBack} className="text-sm font-bold text-primary">← Quay lại hàng đợi</button>
        <p role="alert" className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-800 text-sm font-semibold">{error}</p>
      </div>
    );
  }
  if (!detail) {
    return (
      <div className="py-24 flex flex-col items-center gap-3">
        <div className="w-8 h-8 border-4 border-teal-600 border-t-transparent rounded-full animate-spin"></div>
        <p className="text-xs text-slate-600 font-medium">Đang tải hồ sơ...</p>
      </div>
    );
  }

  const c = detail.case;
  const trip = detail.trip;
  const trail: LatLon[] = detail.gps_points.map((p) => ({ lat: Number(p.lat), lon: Number(p.lon) }));
  const dropoff = hasDropoff(c.violation_type);
  const deviation = dropoff && trip.planned_dropoff && trip.recorded_dropoff ? distanceKm(trip.planned_dropoff, trip.recorded_dropoff) : null;
  const gps = GPS_STATUS[c.gps_availability] ?? GPS_STATUS.MISSING;
  const pill = STATUS_PILL[c.status] ?? STATUS_PILL.PENDING_REVIEW;
  const driverName = names[c.driver_ref] ?? c.driver_ref;
  const ruleEvidence = detail.rule_evidence;
  const ruleItems = (ruleEvidence?.items ?? []).filter((item) => item.table !== "map_context");
  const emptyTables = (ruleEvidence?.empty_tables ?? []).filter((t) => t.table !== "map_context");
  const outcome = OUTCOME_LABEL[ai?.assessment ?? ""];
  // Bảng không có bản ghi (NO_EVENT / SOURCE_ERROR / NOT_COLLECTED) không hiện ở FACTS: đã được liệt kê ở mục MISSING.
  const EMPTY_STATUS = ["NO_EVENT", "SOURCE_ERROR", "NOT_COLLECTED"];
  const facts = ai?.facts?.filter((f) =>
    !LEGACY_NOTE[f.text.trim()] && !EMPTY_STATUS.includes(f.data_status ?? "") && f.source_table !== "map_context");
  const notes: Ref[] = [
    ...(ai?.notes ?? []),
    ...(ai?.facts ?? []).filter((f) => LEGACY_NOTE[f.text.trim()]).map((f) => ({ ...f, text: LEGACY_NOTE[f.text.trim()] })),
  ];
  const chosen = OPTIONS.find((o) => o.code === decision);
  const canSubmit = !!decision && comment.trim().length >= 10;
  const prior = detail.reviewer_decision;

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-3 border-b border-surface-container-high">
        <div className="space-y-2 min-w-0">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <button type="button" onClick={onBack} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface-container-low hover:bg-surface-container hover:text-primary text-xs font-bold shadow-sm">
              <span className="material-symbols-outlined text-[18px]">arrow_back</span>Quay lại hàng đợi
            </button>
            <span className="text-slate-500">/</span>
            <span className="font-semibold font-mono text-on-surface">Hồ sơ {c.case_id}</span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-lg font-extrabold text-on-surface">{cleanReason(c.flag_reason)}</h1>
            <span className="px-2.5 py-0.5 rounded-md bg-surface-container-high font-mono font-semibold text-xs">Chuyến {c.trip_id}</span>
            <span className="px-2.5 py-0.5 rounded-md bg-surface-container text-slate-700 text-xs">Hồ sơ v{c.case_version ?? 1}</span>
          </div>
        </div>
        <span className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-sm font-semibold self-start lg:self-center ${pill.className}`}>
          <span className={`w-2 h-2 rounded-full ${pill.dot}`}></span>{pill.label}
        </span>
      </div>

      {prior && (
        <div role="status" className="rounded-xl bg-emerald-50 border border-emerald-200 p-3 text-sm text-emerald-900">
          <p className="font-bold">
            Đã kết luận: {DECISION_LABEL[prior.decision]} · {prior.reviewer_ref} · {formatDateTime(prior.decided_at ?? undefined)}
          </p>
          <p className="mt-0.5">{prior.comment}</p>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* LEFT */}
        <div className="lg:col-span-7 flex flex-col gap-4">
          <Section icon="account_box" title="Thông tin hồ sơ & tài xế">
            <div className="flex items-center gap-3.5 pb-3 border-b border-surface-container">
              <div className="w-12 h-12 rounded-full bg-primary flex items-center justify-center text-white font-bold">{initials(driverName)}</div>
              <div>
                <p className="font-bold text-on-surface">{driverName}</p>
                <p className="text-xs font-mono text-slate-600">{c.driver_ref}</p>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-surface-container-low"><p className="text-[11px] uppercase tracking-wider text-slate-600">Thời điểm phát sinh</p><p className="font-semibold text-on-surface mt-0.5">{formatDateTime(c.occurred_at)}</p><p className="text-slate-600">Gắn cờ: {formatDateTime(c.flagged_at)}</p></div>
              <div className="p-3 rounded-xl bg-surface-container-low"><p className="text-[11px] uppercase tracking-wider text-slate-600">Dữ liệu GPS</p><p className="mt-0.5"><span className={`px-2 py-0.5 rounded-full border font-bold ${gps.className}`}>{gps.label}</span></p><p className="text-slate-600 mt-0.5">{trail.length} điểm ghi nhận</p></div>
            </div>
          </Section>

          <Section icon="warning" title="Nội dung vi phạm ghi nhận">
            <p className="text-lg font-bold text-on-surface">{cleanReason(c.flag_reason)}</p>
            <div className="space-y-2">
              {ruleItems.length > 0 ? (
                <div className="space-y-1.5">
                  {ruleItems.map((item) => {
                    const defaultOpen =
                      item.table !== "map_context" &&
                      item.table !== "driver_gps_ping" &&
                      item.lines.length > 1 &&
                      item.lines.length <= 12;
                    return (
                      <details key={item.table} open={defaultOpen} className="rounded-lg bg-surface-container-low px-3 py-2 text-xs">
                        <summary className="cursor-pointer flex flex-wrap items-baseline gap-2">
                          <span className="px-2 py-0.5 rounded bg-primary-container/30 text-on-primary-container font-bold shrink-0">
                            {item.label}{item.count > 1 ? ` · ${item.count}` : ""}
                          </span>
                          <span className="font-semibold text-on-surface leading-relaxed">{item.summary}</span>
                        </summary>
                        {item.lines.length > 0 && (
                          <ul className="mt-2 pt-2 border-t border-slate-200/70 space-y-1 text-slate-700">
                            {item.lines.map((line, idx) => (
                              <li key={idx} className="flex items-start gap-2 leading-relaxed">
                                <span className="mt-1.5 w-1.5 h-1.5 shrink-0 rounded-full bg-primary/70"></span>
                                <span>{line}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </details>
                    );
                  })}
                </div>
              ) : emptyTables.length === 0 ? (
                <p className="text-xs text-slate-600">Chưa có dữ liệu đối chiếu rule base cho hồ sơ này.</p>
              ) : null}

              {emptyTables.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px] text-slate-600">
                  <span>Không có bản ghi trong khung giờ:</span>
                  {emptyTables.map((t) => (
                    <span key={t.table} className="px-2 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-slate-700">
                      {t.label}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </Section>

          <Section icon="route" title="Dữ liệu đối soát & sơ đồ lộ trình">
            <div className="relative rounded-lg overflow-hidden border border-slate-200">
              <RouteSketch trail={trail} planned={dropoff ? trip.planned_dropoff : undefined} recorded={dropoff ? trip.recorded_dropoff : undefined} />
              {deviation !== null && (
                <span className="absolute left-2 bottom-2 px-2 py-1 rounded-lg bg-white/90 border border-slate-200 text-xs font-bold text-slate-700">
                  Lệch điểm trả: {deviation < 1 ? `${Math.round(deviation * 1000)} m` : `${deviation.toFixed(2)} km`}
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-700">
              {dropoff && <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-teal-600"></span>Điểm trả dự kiến</span>}
              {dropoff && <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-red-500"></span>Điểm trả ghi nhận</span>}
              <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-[#00696e]"></span>Điểm GPS</span>
            </div>
          </Section>

          <Section
            icon="chat"
            title="Nội dung giải trình của tài xế"
            right={detail.explanation.submitted_at && <span className="text-xs text-slate-600">Gửi lúc: <b>{formatDateTime(detail.explanation.submitted_at)}</b> · v{detail.explanation.version ?? 1}</span>}
          >
            {detail.explanation.text ? (
              <p className="text-sm text-on-surface leading-relaxed italic bg-surface-container-low p-3.5 rounded-lg border-l-4 border-primary">&ldquo;{detail.explanation.text}&rdquo;</p>
            ) : (
              <p className="text-xs text-slate-600">Tài xế chưa nộp nội dung giải trình.</p>
            )}
          </Section>

          <CaseHistory analyses={detail.analyses} ticket={detail.ticket} />

          <Section icon="attach_file" title="Tài liệu đính kèm" right={<span className="px-2 py-0.5 rounded-full bg-surface-container text-xs text-slate-700">{detail.evidence.length} tệp</span>}>
            {detail.evidence.length === 0 ? (
              <p className="text-xs text-slate-600">Không có tài liệu đính kèm. Thiếu ảnh không phải là bằng chứng gian lận.</p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {detail.evidence.map((ev) => (
                  <div key={ev.evidence_id} className="rounded-xl bg-surface-container-low border border-slate-200 overflow-hidden flex flex-col">
                    <button type="button" onClick={() => setPreview(ev)} className="relative h-40 bg-slate-900 overflow-hidden group" aria-label={`Xem ${ev.evidence_id}`}>
                      {ev.mime_type === "application/pdf" ? (
                        <div className="absolute inset-0 flex flex-col items-center justify-center gap-1 text-white">
                          <span className="material-symbols-outlined text-[40px] text-red-300">picture_as_pdf</span>
                          <p className="text-[11px] font-medium">Tài liệu PDF · bấm để xem</p>
                        </div>
                      ) : (
                        <EvidenceImage src={evidenceUrl(caseId, ev.evidence_id)} alt={`Bằng chứng ${ev.evidence_id}`} className="w-full h-full object-cover group-hover:scale-105 transition-transform" />
                      )}
                    </button>
                    <div className="p-3 text-xs space-y-0.5">
                      <p className="font-bold text-on-surface font-mono">{ev.evidence_id}</p>
                      <p className="text-slate-600">Chụp: {ev.claimed_captured_at ? formatDateTime(ev.claimed_captured_at) : "không rõ"} · {sizeLabel(ev.size_bytes)}</p>
                      <p className="text-slate-600 font-mono">SHA-256: {ev.sha256.slice(0, 12)}…</p>
                      <div className="flex items-center justify-between pt-2">
                        <button type="button" onClick={() => setPreview(ev)} className="font-bold text-primary flex items-center gap-1"><span className="material-symbols-outlined text-[16px]">fullscreen</span>Xem chi tiết</button>
                        <a href={evidenceUrl(caseId, ev.evidence_id)} download className="flex items-center gap-1 px-2 py-1 rounded bg-surface-container hover:bg-surface-container-high text-slate-700"><span className="material-symbols-outlined text-[15px]">download</span>Tải xuống</a>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Section>
        </div>

        {/* RIGHT */}
        <div className="lg:col-span-5 min-w-0 flex flex-col gap-4 lg:sticky lg:top-20 lg:max-h-[calc(100vh-6rem)] lg:overflow-y-auto overflow-x-hidden [overflow-wrap:anywhere]">
          <section className="rounded-xl p-4 bg-secondary-container/25 border border-primary-container shadow-sm space-y-3">
            <div className="flex items-center justify-between gap-2 pb-2 border-b border-primary-container/40">
              <h3 className="flex items-center gap-2 font-bold text-on-primary-container"><span className="material-symbols-outlined text-primary">smart_toy</span>Đối soát tự động (bản nháp AI)</h3>
            </div>
            {!ai && !aiError && (
              <div className="py-6 flex flex-col items-center gap-2"><div className="w-6 h-6 border-4 border-teal-600 border-t-transparent rounded-full animate-spin"></div><p className="text-xs text-slate-700">AI đang đối soát hồ sơ...</p></div>
            )}
            {aiError && (
              <p role="alert" className="text-xs text-red-800 bg-red-50 border border-red-200 rounded-lg p-2.5">
                Không chạy được đối soát tự động. Bạn vẫn có thể thẩm định thủ công. <button type="button" onClick={() => loadAi(true)} className="font-bold underline">Thử lại</button>
              </p>
            )}
            {ai && (
              <div className="space-y-2.5">
                <div className="bg-white/95 p-3 rounded-lg border border-slate-300 space-y-1.5">
                  <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-800 text-[11px] font-bold">KẾT LUẬN TẠM THỜI</span>
                  {outcome ? (
                    <p className={`inline-block px-2.5 py-1 rounded-lg text-xs font-bold ${outcome.className}`}>{outcome.label}</p>
                  ) : <p className="text-xs text-slate-600">AI chưa đưa ra kết luận.</p>}
                </div>
                {notes.length > 0 && (
                  <div className="p-3 rounded-lg border border-dashed border-slate-300 bg-slate-50/80 space-y-1.5">
                    <span className="px-2 py-0.5 rounded-full bg-slate-200 text-slate-800 text-[11px] font-bold">LƯU Ý · Diễn giải, không phải dữ liệu</span>
                    <NoteList items={notes} />
                  </div>
                )}
                <div className="bg-white/95 p-3 rounded-lg border border-emerald-200 space-y-1.5">
                  <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[11px] font-bold">FACTS · Dữ liệu xác thực</span>
                  <FactList items={facts} />
                </div>
                <div className="bg-white/95 p-3 rounded-lg border border-secondary-container space-y-1.5">
                  <span className="px-2 py-0.5 rounded-full bg-secondary-container text-on-secondary-container text-[11px] font-bold">CLAIMS · Tài xế tự khai (chưa xác minh)</span>
                  <RefList items={ai.unverified_claims} tone="text-slate-800 italic" />
                </div>
                <div className={`rounded-lg border overflow-hidden ${ai.conflicts?.length ? "border-rose-300 bg-rose-50/40" : "border-slate-200 bg-white/95"}`}>
                  <div className={`flex items-center gap-2 px-3 py-2 ${ai.conflicts?.length ? "bg-rose-100 text-rose-900" : "bg-surface-container text-slate-700"}`}>
                    <span className="material-symbols-outlined text-[18px]">{ai.conflicts?.length ? "warning" : "check_circle"}</span>
                    <span className="text-[11px] font-bold flex-1">CONFLICTS · Đối chiếu mâu thuẫn</span>
                    {!!ai.conflicts?.length && <span className="px-1.5 rounded-full bg-rose-600 text-white text-[11px] font-bold">{ai.conflicts.length}</span>}
                  </div>
                  <div className="p-3">
                    {ai.conflicts?.length ? (
                      <ul className="space-y-3">
                        {ai.conflicts.map((x, i) => (
                          <li key={i} className="space-y-1.5">
                            {/* Tách câu để dễ đọc; "1.80km" không bị cắt vì sau dấu chấm không có khoảng trắng */}
                            <ul className="space-y-1">
                              {x.text.split(/(?<=[.!?])\s+(?=\p{Lu})/u).map((s, j) => (
                                <li key={j} className="flex gap-2 text-xs leading-relaxed text-slate-800">
                                  <span className="mt-1.5 w-1.5 h-1.5 shrink-0 rounded-full bg-rose-400"></span><span>{s}</span>
                                </li>
                              ))}
                            </ul>
                            {!!x.evidence_refs?.length && (
                              <div className="flex flex-wrap gap-1 pl-3.5">
                                {x.evidence_refs.map((r) => <span key={r} className="px-1.5 py-0.5 rounded bg-white border border-rose-200 font-mono text-[10px] text-slate-700">{r}</span>)}
                              </div>
                            )}
                          </li>
                        ))}
                      </ul>
                    ) : <p className="text-xs text-slate-600">Không phát hiện mâu thuẫn.</p>}
                  </div>
                </div>
                <div className={`p-3 rounded-lg border space-y-1.5 ${ai.missing_information?.length ? "border-amber-300 bg-amber-50/60" : "border-slate-200 bg-white/95"}`}>
                  <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 text-[11px] font-bold">MISSING · Thông tin còn thiếu</span>
                  {ai.missing_information?.length ? (
                    <ul className="list-disc pl-4 text-xs text-slate-800 space-y-1">{ai.missing_information.map((m, i) => <li key={i}>{m}</li>)}</ul>
                  ) : <p className="text-xs text-slate-600">Không có.</p>}
                </div>
                {!!ai.policy_refs?.length && (
                  <div className="bg-white/95 p-3 rounded-lg border border-slate-200 space-y-1.5">
                    <span className="px-2 py-0.5 rounded-full bg-primary-container/30 text-on-primary-container text-[11px] font-bold">POLICY · Điều khoản trích dẫn</span>
                    <ul className="space-y-1">
                      {ai.policy_refs.map((r) => (
                        <li key={r.source_ref} className="text-xs font-mono text-slate-700">{r.policy_id} v{r.version} · {r.clause_id}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {ai.recommended_action && (
                  <p className="text-xs font-semibold text-on-surface">
                    Gợi ý của AI: {ACTION_LABEL[ai.recommended_action] ?? ai.recommended_action}
                    {ai.mode && <span className="ml-1.5 font-mono font-normal text-slate-600">({ai.mode})</span>}
                  </p>
                )}
                {ai.draft && (
                  <details className="bg-white/95 p-3 rounded-lg border border-slate-200 text-xs">
                    <summary className="cursor-pointer font-bold text-on-surface">Bản nháp nhận định của AI</summary>
                    <p className="mt-1.5 text-slate-800 leading-relaxed">{ai.draft}</p>
                  </details>
                )}
              </div>
            )}
            <p className="p-2.5 rounded-lg bg-amber-50 text-amber-900 border border-amber-200 text-xs flex items-start gap-2">
              <span className="material-symbols-outlined text-[16px] text-amber-700">info</span>
              <span><b>Lưu ý:</b> đây là bản nháp tham khảo, không thay thế quyết định của chuyên viên. Thiếu GPS, thiếu ảnh hoặc ảnh không đọc được không phải bằng chứng gian lận.</span>
            </p>
          </section>

          <section className="bg-white rounded-xl shadow-md border border-slate-200 p-5">
            <div className="flex items-center justify-between pb-2 mb-3 border-b border-surface-container">
              <h3 className="flex items-center gap-2 font-bold text-on-surface"><span className="w-3 h-3 rounded-full bg-primary animate-pulse"></span>Quyết định của chuyên viên</h3>
            </div>
            <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (canSubmit) setConfirming(true); }}>
              <fieldset className="space-y-2">
                <legend className="text-xs font-bold text-on-surface mb-1.5">Chọn phương án quyết định:</legend>
                {OPTIONS.map((o) => (
                  <label key={o.code} className={`flex items-start gap-3 p-3 rounded-xl cursor-pointer border transition-all ${decision === o.code ? o.active : "bg-surface-container-low hover:bg-surface-container border-transparent"}`}>
                    <input type="radio" name="decision" value={o.code} checked={decision === o.code} onChange={() => setDecision(o.code)} className="mt-1 h-4 w-4" />
                    <span>
                      <span className="flex items-center gap-1.5 text-sm font-bold text-on-surface"><span className="material-symbols-outlined text-[18px]">{o.icon}</span>{DECISION_LABEL[o.code]}</span>
                      {o.hint && decision === o.code && <span className="block text-xs text-slate-700 mt-0.5">{o.hint}</span>}
                    </span>
                  </label>
                ))}
              </fieldset>

              {decision === "REQUEST_MORE_INFO" && (
                <div className="space-y-1.5">
                  <label htmlFor="reviewer-items" className="text-xs font-bold text-on-surface">Mục cần tài xế bổ sung (mỗi dòng một mục)</label>
                  <textarea
                    id="reviewer-items"
                    rows={3}
                    value={items}
                    onChange={(e) => setItems(e.target.value)}
                    placeholder={"Ảnh hiện trường\nHóa đơn gara"}
                    className="w-full p-3 rounded-xl text-sm border border-slate-200 focus:outline-none focus:ring-2 focus:ring-primary shadow-sm"
                  />
                  <label htmlFor="reviewer-due" className="text-xs font-bold text-on-surface block">Hạn nộp bổ sung</label>
                  <input id="reviewer-due" type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} className="p-2 rounded-xl text-sm border border-slate-200" />
                </div>
              )}

              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label htmlFor="reviewer-comment" className="text-xs font-bold text-on-surface">Ý kiến thẩm định &amp; phản hồi cho tài xế <span className="text-error">(bắt buộc) *</span></label>
                  <span className="text-xs text-slate-600">{comment.length} ký tự</span>
                </div>
                <textarea
                  id="reviewer-comment"
                  rows={4}
                  value={comment}
                  maxLength={2000}
                  onChange={(e) => setComment(e.target.value)}
                  placeholder="Nhập căn cứ và ý kiến giải quyết hồ sơ (tối thiểu 10 ký tự)..."
                  className="w-full p-3 rounded-xl text-sm border border-slate-200 focus:outline-none focus:ring-2 focus:ring-primary shadow-sm"
                />
                <div className="flex flex-wrap gap-1.5">
                  {QUICK_REPLIES.map((q) => (
                    <button key={q} type="button" onClick={() => setComment(q)} className="px-2.5 py-1 rounded-lg bg-surface-container hover:bg-surface-container-high text-slate-700 text-xs text-left">+ {q.split(",")[0].replace(/\.$/, "")}</button>
                  ))}
                </div>
              </div>

              <p className="p-2.5 rounded-lg bg-surface-container-low text-xs text-slate-700 flex items-center gap-1.5">
                <span className="material-symbols-outlined text-[16px] text-primary">verified_user</span>Ký duyệt: <b>{reviewerName}</b>
              </p>
              <button type="submit" disabled={!canSubmit} className={`w-full py-3 px-6 rounded-xl text-white text-sm font-bold shadow-md transition-all flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed ${chosen?.button ?? "bg-slate-500"}`}>
                <span className="material-symbols-outlined text-[20px]">{chosen?.icon ?? "gavel"}</span>
                {prior ? "Cập nhật kết luận" : "Xác nhận kết luận"}
              </button>
              {!canSubmit && <p className="text-xs text-slate-600 text-center">Chọn phương án và nhập ý kiến (tối thiểu 10 ký tự) để tiếp tục.</p>}
            </form>
          </section>
        </div>
      </div>

      {/* Confirm modal */}
      {confirming && chosen && decision && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4" onClick={() => !submitting && setConfirming(false)}>
          <div role="dialog" aria-modal="true" aria-label="Xác nhận kết luận" onClick={(e) => e.stopPropagation()} className="w-full max-w-lg bg-white rounded-2xl shadow-2xl overflow-hidden">
            <div className="p-5 bg-surface-container-low border-b border-surface-container font-bold text-on-surface">Xác nhận gửi kết quả thẩm định</div>
            <div className="p-5 space-y-3 text-sm">
              <p>Bạn đang kết luận <b>Hồ sơ {c.case_id}</b> (tài xế {driverName}):</p>
              <div className="p-3.5 rounded-xl bg-surface-container-low space-y-2">
                <p className="flex justify-between gap-3"><span className="text-slate-600">Phương án:</span><b>{DECISION_LABEL[decision]}</b></p>
                <p className="flex justify-between gap-3"><span className="text-slate-600">Chuyên viên:</span><b>{reviewerName}</b></p>
                <div className="pt-2 border-t border-surface-container"><p className="text-xs text-slate-600">Phản hồi gửi tài xế:</p><p className="text-xs italic mt-1 whitespace-pre-wrap">{comment.trim()}</p></div>
              </div>
              {submitError && <p role="alert" className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-red-800 text-xs font-semibold">{submitError}</p>}
            </div>
            <div className="p-4 bg-surface-container-low border-t border-surface-container flex justify-end gap-3">
              <button type="button" disabled={submitting} onClick={() => setConfirming(false)} className="px-4 py-2 rounded-xl bg-surface-container hover:bg-surface-container-high text-sm font-semibold">Xem lại / Hủy</button>
              <button type="button" disabled={submitting} onClick={submit} className={`px-5 py-2.5 rounded-xl text-white text-sm font-bold flex items-center gap-1.5 disabled:opacity-60 ${chosen.button}`}>
                <span className="material-symbols-outlined text-[18px]">send</span>{submitting ? "Đang lưu..." : "Xác nhận gửi kết quả"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Evidence preview */}
      {preview && (
        <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-md flex items-center justify-center p-4" onClick={() => setPreview(null)}>
          <div role="dialog" aria-modal="true" aria-label="Xem chứng từ" onClick={(e) => e.stopPropagation()} className="w-full max-w-4xl bg-white rounded-2xl overflow-hidden shadow-2xl flex flex-col">
            <div className="p-4 bg-surface-container-low flex items-center justify-between border-b border-surface-container">
              <div>
                <h3 className="font-bold text-on-surface font-mono">{preview.evidence_id}</h3>
                <p className="text-xs text-slate-600">Chụp: {preview.claimed_captured_at ? formatDateTime(preview.claimed_captured_at) : "không rõ"} · {sizeLabel(preview.size_bytes)} · SHA-256 {preview.sha256.slice(0, 16)}…</p>
              </div>
              <div className="flex items-center gap-2">
                <a href={evidenceUrl(caseId, preview.evidence_id)} download className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-semibold"><span className="material-symbols-outlined text-[16px]">download</span>Tải xuống</a>
                <button type="button" onClick={() => setPreview(null)} aria-label="Đóng" className="w-9 h-9 rounded-full bg-surface-container hover:bg-surface-container-high flex items-center justify-center"><span className="material-symbols-outlined text-[20px]">close</span></button>
              </div>
            </div>
            <div className="relative bg-black flex items-center justify-center min-h-[200px] max-h-[75vh] overflow-auto p-2">
              {preview.mime_type === "application/pdf" ? (
                <iframe key={preview.evidence_id} src={evidenceUrl(caseId, preview.evidence_id)} title={`Bằng chứng ${preview.evidence_id}`} className="w-full h-[70vh] rounded bg-white" />
              ) : (
                <EvidenceImage key={preview.evidence_id} src={evidenceUrl(caseId, preview.evidence_id)} alt={`Bằng chứng ${preview.evidence_id}`} className="max-h-[70vh] max-w-full object-contain rounded" />
              )}
            </div>
          </div>
        </div>
      )}

      {toast && (
        <div role="status" className="fixed bottom-20 md:bottom-6 right-4 md:right-6 z-[60] flex items-center gap-2 px-4 py-3 rounded-xl shadow-xl text-white text-sm font-semibold bg-primary">
          <span className="material-symbols-outlined text-[20px]">check_circle</span>{toast}
        </div>
      )}
    </div>
  );
}
