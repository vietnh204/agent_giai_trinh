"use client";

import React from "react";
import { formatDateTime } from "@/lib/types";
import { cleanReason, STATUS_PILL, submittedMs, type ReviewerCase } from "@/lib/reviewer";

interface Props {
  cases: ReviewerCase[];
  names: Record<string, string>;
  loading: boolean;
  onOpenQueue: (tab: string) => void;
  onOpenCase: (caseId: string) => void;
}

export default function ReviewerDashboard({ cases, names, loading, onOpenQueue, onOpenCase }: Props) {
  const count = (status: string) => cases.filter((c) => c.status === status).length;
  const completed = cases.filter((c) => c.status === "REVIEW_COMPLETED");
  // A reviewer's own call beats the pre-computed AI verdict.
  const valid = completed.filter((c) => (c.reviewer_decision ? c.reviewer_decision.decision === "APPROVE" : c.ai_pre_check?.verdict === "SUPPORTED"));
  const decidedByReviewers = cases.filter((c) => c.reviewer_decision).length;

  const kpis = [
    { label: "Chờ thẩm định", value: count("SUBMITTED"), icon: "pending_actions", note: "Tài xế đã nộp, chưa ai duyệt", tab: "pending", tone: "text-primary" },
    { label: "Đang thẩm định", value: count("ANALYZING"), icon: "timelapse", note: "Đang trong quá trình xét duyệt", tab: "reviewing", tone: "text-primary" },
    { label: "Chờ bổ sung", value: count("NEEDS_MORE_INFORMATION"), icon: "contact_support", note: "Đã yêu cầu tài xế bổ sung", tab: "more-info", tone: "text-orange-700" },
    {
      label: "Tỷ lệ giải trình hợp lệ",
      value: completed.length ? `${Math.round((valid.length / completed.length) * 100)}%` : "—",
      icon: "balance",
      note: `${valid.length}/${completed.length} hồ sơ đã kết luận · ${decidedByReviewers} do chuyên viên chốt`,
      tab: "done",
      tone: "text-primary",
    },
  ];

  const queue = cases
    .filter((c) => c.status === "SUBMITTED" || c.status === "ANALYZING")
    .sort((a, b) => submittedMs(b) - submittedMs(a))
    .slice(0, 5);

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2.5">
        <span className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-surface-container-high text-primary">
          <span className="material-symbols-outlined text-[20px]">space_dashboard</span>
        </span>
        <div>
          <h1 className="text-xl font-extrabold text-on-surface tracking-tight leading-none">Tổng quan vận hành thẩm định</h1>
          <p className="text-xs text-slate-600 mt-1">Theo dõi hồ sơ cần xử lý. AI chỉ soạn nháp, chuyên viên là người quyết định.</p>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        {kpis.map((k) => (
          <button
            key={k.label}
            type="button"
            onClick={() => onOpenQueue(k.tab)}
            className="text-left rounded-xl bg-white border border-slate-200 p-4 shadow-sm hover:shadow-md transition-all flex flex-col gap-2"
          >
            <div className="flex items-start justify-between">
              <span className="text-[11px] uppercase tracking-wider font-semibold text-slate-600">{k.label}</span>
              <span className="w-9 h-9 rounded-xl bg-surface-container flex items-center justify-center text-primary">
                <span className="material-symbols-outlined text-[20px]">{k.icon}</span>
              </span>
            </div>
            <span className={`text-4xl font-bold tracking-tight ${k.tone}`}>{loading ? "…" : k.value}</span>
            <span className="text-xs text-slate-600">{k.note}</span>
          </button>
        ))}
      </div>

      <div className="rounded-xl bg-white border border-slate-200 shadow-sm overflow-hidden">
        <div className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h2 className="font-bold text-on-surface flex items-center gap-2">
            <span className="w-2.5 h-2.5 rounded-full bg-primary"></span>Hồ sơ mới gửi gần nhất
          </h2>
          <button type="button" onClick={() => onOpenQueue("all")} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface-container hover:bg-surface-container-high text-xs font-bold text-on-surface">
            Xem toàn bộ ({cases.length} hồ sơ)
            <span className="material-symbols-outlined text-[16px]">arrow_forward</span>
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead>
              <tr className="bg-surface-container-low text-slate-700 text-[11px] uppercase tracking-wider">
                <th className="py-3 px-4 font-semibold">Hồ sơ / Chuyến</th>
                <th className="py-3 px-4 font-semibold">Tài xế</th>
                <th className="py-3 px-4 font-semibold">Nhóm vi phạm</th>
                <th className="py-3 px-4 font-semibold">Gửi lúc</th>
                <th className="py-3 px-4 font-semibold">Trạng thái</th>
                <th className="py-3 px-4 font-semibold text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {!loading && queue.length === 0 && (
                <tr><td colSpan={6} className="py-8 text-center text-xs text-slate-600">Không có hồ sơ nào đang chờ thẩm định.</td></tr>
              )}
              {queue.map((c) => {
                const pill = STATUS_PILL[c.status];
                return (
                  <tr key={c.case_id} className="border-t border-slate-100 hover:bg-surface-container-low/60">
                    <td className="py-3 px-4">
                      <div className="font-bold text-primary">{c.case_id}</div>
                      <div className="text-xs text-slate-600 font-mono">{c.trip_id}</div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="font-semibold text-on-surface">{names[c.driver_ref] ?? c.driver_ref}</div>
                      <div className="text-xs text-slate-600 font-mono">{c.driver_ref}</div>
                    </td>
                    <td className="py-3 px-4 font-semibold text-on-surface min-w-[220px]">{cleanReason(c.flag_reason)}</td>
                    <td className="py-3 px-4 text-slate-700 whitespace-nowrap">{c.submitted_at ? formatDateTime(c.submitted_at) : "—"}</td>
                    <td className="py-3 px-4">
                      <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold whitespace-nowrap ${pill.className}`}>
                        <span className={`w-1.5 h-1.5 rounded-full ${pill.dot}`}></span>{pill.label}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button type="button" onClick={() => onOpenCase(c.case_id)} className="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-lg bg-primary hover:bg-on-primary-container text-white text-xs font-bold whitespace-nowrap">
                        Thẩm định <span className="material-symbols-outlined text-[16px]">arrow_forward</span>
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="p-4 bg-surface-container-low flex items-center gap-2 text-xs text-slate-700">
          <span className="material-symbols-outlined text-primary text-[18px]">info</span>
          Cờ nghi vấn chưa phải kết luận vi phạm. Thiếu GPS, thiếu ảnh hoặc ảnh không đọc được không phải bằng chứng gian lận.
        </div>
      </div>
    </div>
  );
}
