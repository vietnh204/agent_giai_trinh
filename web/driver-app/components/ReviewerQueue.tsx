"use client";

import React, { useEffect, useMemo, useState } from "react";
import { formatDateTime } from "@/lib/types";
import { cleanReason, DECISION_LABEL, QUEUE_TABS, STATUS_PILL, submittedMs, type ReviewerCase } from "@/lib/reviewer";
import { FLAG_SOURCE } from "@/components/CaseDetailModal";

interface Props {
  cases: ReviewerCase[];
  names: Record<string, string>;
  initialTab: string;
  refreshing: boolean;
  onRefresh: () => void;
  onOpenCase: (caseId: string) => void;
}

const PAGE_SIZE = 10;

export default function ReviewerQueue({ cases, names, initialTab, refreshing, onRefresh, onOpenCase }: Props) {
  const [tab, setTab] = useState(initialTab);
  const [search, setSearch] = useState("");
  const [reason, setReason] = useState("all");
  const [range, setRange] = useState("all");
  const [page, setPage] = useState(0);

  useEffect(() => setTab(initialTab), [initialTab]);
  useEffect(() => setPage(0), [tab, search, reason, range]);

  const reasons = useMemo(() => Array.from(new Set(cases.map((c) => cleanReason(c.flag_reason)))).sort(), [cases]);
  const tabCount = (id: string) =>
    id === "all" ? cases.length : cases.filter((c) => (QUEUE_TABS.find((t) => t.id === id)?.statuses as readonly string[]).includes(c.status)).length;

  const since = range === "all" ? 0 : Date.now() - Number(range) * 86400000;
  const rows = cases
    .filter((c) => {
      const t = QUEUE_TABS.find((x) => x.id === tab);
      if (t && !(t.statuses as readonly string[]).includes(c.status)) return false;
      if (reason !== "all" && cleanReason(c.flag_reason) !== reason) return false;
      if (since && submittedMs(c) < since) return false;
      const q = search.trim().toLowerCase();
      return !q || [c.case_id, c.trip_id, c.driver_ref, names[c.driver_ref] ?? ""].some((v) => v.toLowerCase().includes(q));
    })
    .sort((a, b) => submittedMs(b) - submittedMs(a)); // phiếu mới gửi lên đầu
  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const shown = rows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  const tabs = [{ id: "all", label: "Tất cả", icon: "" }, ...QUEUE_TABS];

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="px-4 sm:px-6 pt-3 bg-surface-container-low/40">
        <div className="flex items-center gap-2 overflow-x-auto border-b border-surface-container" role="tablist">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={`relative flex items-center gap-2 px-4 py-2.5 rounded-t-xl text-sm whitespace-nowrap transition-all ${
                tab === t.id ? "bg-white text-primary font-bold" : "text-slate-700 hover:text-on-surface"
              }`}
            >
              {t.icon && <span className="material-symbols-outlined text-[17px]">{t.icon}</span>}
              <span>{t.label}</span>
              <span className={`px-2 rounded-full text-xs font-semibold ${tab === t.id ? "bg-primary text-white" : "bg-surface-container text-slate-700"}`}>{tabCount(t.id)}</span>
              {tab === t.id && <span className="absolute bottom-0 left-0 right-0 h-0.5 bg-primary"></span>}
            </button>
          ))}
        </div>
      </div>

      <div className="px-4 sm:px-6 py-3 flex flex-col lg:flex-row gap-3 lg:items-center justify-between">
        <div className="relative flex-1 min-w-[240px]">
          <span className="material-symbols-outlined absolute left-3 top-1/2 -translate-y-1/2 text-slate-500 text-[18px]">search</span>
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Tìm theo mã hồ sơ, mã chuyến, tên hoặc mã tài xế..."
            className="w-full pl-9 pr-3 h-9 rounded-xl bg-surface-container-low text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={range}
            onChange={(e) => setRange(e.target.value)}
            aria-label="Lọc theo thời gian gửi phiếu"
            className="h-9 px-3 rounded-xl bg-surface-container-low text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
          >
            <option value="all">Mọi thời gian</option>
            <option value="1">24 giờ qua</option>
            <option value="7">7 ngày qua</option>
            <option value="30">30 ngày qua</option>
          </select>
          <select
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            aria-label="Lọc theo nhóm vi phạm"
            className="h-9 px-3 rounded-xl bg-surface-container-low text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 max-w-[260px]"
          >
            <option value="all">Tất cả nhóm vi phạm</option>
            {reasons.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
          <button type="button" onClick={onRefresh} title="Làm mới danh sách" aria-label="Làm mới danh sách" className="w-9 h-9 rounded-xl bg-surface-container-low hover:bg-surface-container text-slate-700 flex items-center justify-center">
            <span className={`material-symbols-outlined text-[18px] ${refreshing ? "animate-spin" : ""}`}>refresh</span>
          </button>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[1000px] text-left text-sm">
          <thead>
            <tr className="bg-surface-container-low text-slate-700 text-[11px] uppercase tracking-wider border-b border-surface-container">
              <th className="py-3 px-4 sm:px-6 font-semibold">Hồ sơ / Chuyến</th>
              <th className="py-3 px-4 font-semibold">Tài xế</th>
              <th className="py-3 px-4 font-semibold">Nhóm vi phạm</th>
              <th className="py-3 px-4 font-semibold">Thời gian gửi phiếu</th>
              <th className="py-3 px-4 font-semibold">Trạng thái</th>
              <th className="py-3 px-4 font-semibold">Agent quét</th>
              <th className="py-3 px-4 sm:px-6 font-semibold text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody>
            {shown.length === 0 && (
              <tr><td colSpan={7} className="py-12 text-center text-sm text-slate-600">Không có hồ sơ phù hợp bộ lọc.</td></tr>
            )}
            {shown.map((c) => {
              const pill = STATUS_PILL[c.status] ?? STATUS_PILL.PENDING_REVIEW;
              const canReview = c.status === "SUBMITTED" || c.status === "ANALYZING";
              return (
                <tr key={c.case_id} className="border-b border-slate-100 hover:bg-surface-container-low/60">
                  <td className="py-3.5 px-4 sm:px-6">
                    <div className="font-bold text-primary">{c.case_id}</div>
                    <div className="text-xs text-slate-600 font-mono">{c.trip_id}</div>
                  </td>
                  <td className="py-3.5 px-4">
                    <div className="font-semibold text-on-surface">{names[c.driver_ref] ?? c.driver_ref}</div>
                    <div className="text-xs text-slate-600 font-mono">{c.driver_ref}</div>
                  </td>
                  <td className="py-3.5 px-4 min-w-[240px] max-w-xs">
                    <div className="font-semibold text-on-surface">{cleanReason(c.flag_reason)}</div>
                    <div className="text-xs text-slate-600">{FLAG_SOURCE[c.flag_source] ?? c.flag_source}</div>
                  </td>
                  <td className="py-3.5 px-4 text-slate-700 whitespace-nowrap">{c.submitted_at ? formatDateTime(c.submitted_at) : "Chưa gửi"}</td>
                  <td className="py-3.5 px-4">
                    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold whitespace-nowrap ${pill.className}`}>
                      <span className={`w-1.5 h-1.5 rounded-full ${pill.dot}`}></span>{pill.label}
                    </span>
                    {/* Quyết định cũ hơn lần gửi giải trình gần nhất thì đã lỗi thời (tài xế vừa bổ sung) */}
                    {c.reviewer_decision && !(c.reviewer_decision.decided_at && submittedMs(c) > new Date(c.reviewer_decision.decided_at).getTime()) && <div className="text-xs text-slate-600 mt-1">{DECISION_LABEL[c.reviewer_decision.decision]}</div>}
                  </td>
                  <td className="py-3.5 px-4">
                    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold whitespace-nowrap ${c.ai_scanned ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-700"}`}>
                      <span className={`w-1.5 h-1.5 rounded-full ${c.ai_scanned ? "bg-emerald-500" : "bg-slate-400"}`}></span>{c.ai_scanned ? "Đã quét" : "Chưa quét"}
                    </span>
                  </td>
                  <td className="py-3.5 px-4 sm:px-6 text-right">
                    <button
                      type="button"
                      onClick={() => onOpenCase(c.case_id)}
                      className={`inline-flex items-center gap-1 whitespace-nowrap px-3.5 py-1.5 rounded-xl text-xs font-bold ${canReview ? "bg-primary hover:bg-on-primary-container text-white" : "bg-surface-container hover:bg-surface-container-high text-on-surface"}`}
                    >
                      {canReview ? "Thẩm định" : "Xem hồ sơ"} <span className="material-symbols-outlined text-[15px]">arrow_forward</span>
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="px-4 sm:px-6 py-3 bg-surface-container-low/40 flex flex-col sm:flex-row items-center justify-between gap-2 text-xs text-slate-700">
        <span>
          Hiển thị <b>{rows.length ? page * PAGE_SIZE + 1 : 0} - {Math.min((page + 1) * PAGE_SIZE, rows.length)}</b> trong tổng số <b>{rows.length}</b> hồ sơ
        </span>
        <div className="flex items-center gap-1.5">
          <button type="button" aria-label="Trang trước" disabled={page === 0} onClick={() => setPage(page - 1)} className="p-1.5 rounded-xl hover:bg-surface-container disabled:opacity-40 disabled:pointer-events-none">
            <span className="material-symbols-outlined text-[20px]">chevron_left</span>
          </button>
          <span className="font-semibold">Trang {page + 1}/{pages}</span>
          <button type="button" aria-label="Trang sau" disabled={page >= pages - 1} onClick={() => setPage(page + 1)} className="p-1.5 rounded-xl hover:bg-surface-container disabled:opacity-40 disabled:pointer-events-none">
            <span className="material-symbols-outlined text-[20px]">chevron_right</span>
          </button>
        </div>
      </div>
    </div>
  );
}
