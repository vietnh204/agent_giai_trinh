"use client";

import React, { useState, useEffect } from "react";
import { formatDate } from "@/lib/types";
import CaseDetailModal from "@/components/CaseDetailModal";

interface ViolationsViewProps {
  onOpenAppealModal: (caseId: string) => void;
  onAskAi: (caseId: string) => void;
}

interface CaseItem {
  case_id: string;
  trip_id: string;
  driver_ref: string;
  flag_reason: string;
  flag_source: string;
  gps_availability: string;
  occurred_at: string;
  flagged_at: string;
  status: string;
  evidence_needed?: string[];
  ai_pre_check?: {
    verdict: string;
    policy: string;
    summary: string;
    recommended_action?: string;
  };
}

export default function ViolationsView({
  onOpenAppealModal,
  onAskAi,
}: ViolationsViewProps) {
  const [filter, setFilter] = useState<string>("all");
  const [searchTerm, setSearchTerm] = useState<string>("");
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const [loadError, setLoadError] = useState<string | null>(null);
  const [detailCase, setDetailCase] = useState<CaseItem | null>(null);

  // The backend scopes /api/cases to the logged-in driver.
  useEffect(() => {
    async function loadCases() {
      setIsLoading(true);
      try {
        const res = await fetch("/api/cases?limit=100");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        setCases(Array.isArray(data.cases) ? data.cases : []);
      } catch (err) {
        console.error("Failed to load cases:", err);
        setLoadError("Không tải được danh sách hồ sơ. Vui lòng thử lại.");
      } finally {
        setIsLoading(false);
      }
    }
    loadCases();
  }, []);

  const getViolationTitle = (c: CaseItem) =>
    (c.flag_reason || "Hồ sơ bị gắn cờ").replace(/\s*\(giả lập\)/gi, "").trim();

  const getStatusBadge = (c: CaseItem) => {
    if (c.status === "NEEDS_MORE_INFORMATION") {
      return {
        label: "Cần bổ sung chứng từ",
        className: "bg-amber-100 text-amber-900 border-amber-300",
      };
    }
    if (c.status === "AWAITING_EXPLANATION" || c.status === "PENDING_REVIEW") {
      return {
        label: "Yêu cầu giải trình",
        className: "bg-amber-50 text-amber-800 border-amber-200",
      };
    }
    if (c.status === "SUBMITTED" || c.status === "ANALYZING") {
      return {
        label: "Đang xét duyệt",
        className: "bg-sky-50 text-sky-800 border-sky-200",
      };
    }
    return {
      label: "Đã giải quyết",
      className: "bg-slate-50 text-slate-700 border-slate-200",
    };
  };

  const filteredCases = cases.filter((c) => {
    if (
      filter === "action" &&
      c.status !== "AWAITING_EXPLANATION" &&
      c.status !== "NEEDS_MORE_INFORMATION" &&
      c.status !== "PENDING_REVIEW"
    )
      return false;
    if (filter === "review" && c.status !== "SUBMITTED" && c.status !== "ANALYZING") return false;
    if (filter === "done" && c.status !== "REVIEW_COMPLETED") return false;

    if (searchTerm) {
      const lower = searchTerm.toLowerCase();
      const title = getViolationTitle(c).toLowerCase();
      return (
        c.case_id.toLowerCase().includes(lower) ||
        c.trip_id.toLowerCase().includes(lower) ||
        c.flag_reason.toLowerCase().includes(lower) ||
        title.includes(lower)
      );
    }
    return true;
  });

  return (
    <div className="space-y-5">
      {/* Title & Action */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-extrabold text-slate-900 tracking-tight flex items-center gap-2">
            <span className="material-symbols-outlined text-[#00696e]">gavel</span>
            Danh Sách Sự Cố &amp; Vi Phạm
          </h2>
          <p className="text-xs text-slate-500">
            Các hồ sơ bị gắn cờ trên chuyến đi của bạn
          </p>
        </div>
      </div>

      {/* Filters Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3 bg-white rounded-xl border border-slate-200 shadow-xs">
        <div className="flex items-center gap-1.5 overflow-x-auto text-xs font-semibold">
          {[
            { id: "all", label: `Tất cả (${cases.length})` },
            { id: "action", label: "Cần giải trình" },
            { id: "review", label: "Đang xét duyệt" },
            { id: "done", label: "Đã giải quyết" },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setFilter(item.id)}
              className={`px-3 py-1.5 rounded-lg whitespace-nowrap transition-all ${
                filter === item.id
                  ? "bg-[#59c1c7] text-[#004d50] font-bold shadow-xs"
                  : "text-slate-600 hover:text-slate-900 hover:bg-slate-100"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="relative">
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Tìm kiếm mã chuyến, mã vi phạm..."
            className="w-full sm:w-64 pl-8 pr-3 py-1.5 text-xs rounded-lg border border-slate-200 focus:border-[#00696e] focus:ring-[#00696e]"
          />
          <span className="material-symbols-outlined text-[16px] text-slate-400 absolute left-2.5 top-2">
            search
          </span>
        </div>
      </div>

      {/* Loading state */}
      {isLoading && (
        <div className="py-12 flex flex-col items-center justify-center gap-3 bg-white rounded-2xl border border-slate-200">
          <div className="w-8 h-8 border-3 border-teal-600 border-t-transparent rounded-full animate-spin"></div>
          <p className="text-xs text-slate-500 font-medium">Đang tải hồ sơ...</p>
        </div>
      )}

      {loadError && (
        <p role="alert" className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-800 text-xs font-semibold">
          {loadError}
        </p>
      )}

      {/* Empty State */}
      {!isLoading && !loadError && filteredCases.length === 0 && (
        <div className="py-12 flex flex-col items-center justify-center gap-2 bg-white rounded-2xl border border-slate-200 text-center px-4">
          <span className="material-symbols-outlined text-[36px] text-slate-300">search_off</span>
          <p className="font-bold text-slate-700 text-sm">Không tìm thấy hồ sơ phù hợp bộ lọc</p>
          <p className="text-xs text-slate-400">Vui lòng thử chọn trạng thái khác hoặc xóa từ khóa tìm kiếm</p>
        </div>
      )}

      {/* Violation Cards (Compact Alert Cards - 2 Rows) */}
      <div className="space-y-3">
        {filteredCases.map((c) => {
          const statusBadge = getStatusBadge(c);
          return (
            <div
              key={c.case_id}
              className="bg-white border border-amber-200 hover:border-amber-300 rounded-xl p-3.5 sm:p-4 shadow-xs hover:shadow-sm transition-all flex flex-col gap-3"
            >
              {/* DÒNG 1 (Header - Thông tin vi phạm) */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="material-symbols-outlined text-amber-500 text-[20px] shrink-0 font-medium">
                    warning
                  </span>
                  <h3 className="font-bold text-slate-900 text-sm sm:text-base leading-snug">
                    {getViolationTitle(c)}
                  </h3>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${statusBadge.className}`}
                  >
                    {statusBadge.label}
                  </span>
                </div>
                <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-50 text-amber-800 font-bold text-xs border border-amber-200 shrink-0 self-start sm:self-auto">
                  <span className="material-symbols-outlined text-[14px]">flag</span>
                  <span>Gắn cờ: {formatDate(c.flagged_at)}</span>
                </div>
              </div>

              {/* DÒNG 2 (Action Buttons - Ngay bên dưới dòng 1) */}
              <div className="flex items-center justify-end pt-0.5">
                <button
                  type="button"
                  onClick={() => setDetailCase(c)}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-gray-700 text-xs font-bold shadow-xs transition-all cursor-pointer"
                >
                  <span>Xem chi tiết</span>
                  <span className="material-symbols-outlined text-[16px]">arrow_forward</span>
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {detailCase && (
        <CaseDetailModal
          caseId={detailCase.case_id}
          statusBadge={getStatusBadge(detailCase)}
          status={detailCase.status}
          evidenceNeeded={detailCase.evidence_needed ?? []}
          onClose={() => setDetailCase(null)}
          onAskAi={(id) => {
            setDetailCase(null);
            onAskAi(id);
          }}
          onStartAppeal={(id) => {
            setDetailCase(null);
            onOpenAppealModal(id);
          }}
        />
      )}
    </div>
  );
}
