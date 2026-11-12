"use client";

import React, { useState, useEffect } from "react";
import { formatDate } from "@/lib/types";

interface HistoryItem {
  case_id: string;
  trip_id: string;
  occurred_at: string;
  flagged_at: string;
  flag_reason: string;
  verdict: string;
  verdict_label: string;
  decision: string;
  stepper: Array<{ name: string; completed: boolean }>;
}

export default function HistoryView() {
  const [historyItems, setHistoryItems] = useState<HistoryItem[]>([]);
  const [approvedRate, setApprovedRate] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  useEffect(() => {
    async function loadHistory() {
      setIsLoading(true);
      try {
        const res = await fetch("/api/history?limit=50");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        setHistoryItems(Array.isArray(data.history) ? data.history : []);
        setApprovedRate(data.approved_rate ?? null);
      } catch (err) {
        console.error("Failed to load history:", err);
        setLoadError("Không tải được lịch sử giải trình. Vui lòng thử lại.");
      } finally {
        setIsLoading(false);
      }
    }
    loadHistory();
  }, []);

  const approvedCount = historyItems.filter((i) => i.verdict === "SUPPORTED").length;

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-extrabold text-slate-900 tracking-tight flex items-center gap-2">
            <span className="material-symbols-outlined text-[#00696e]">fact_check</span>
            Lịch Sử Giải Trình
          </h2>
          <p className="text-xs text-slate-500">
            Hồ sơ của bạn đã hoàn tất thẩm định
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="px-3 py-1.5 rounded-xl bg-emerald-100 text-emerald-800 font-bold text-xs flex items-center gap-1.5 border border-emerald-200">
            <span className="material-symbols-outlined text-[16px]">verified</span>
            {approvedCount}/{historyItems.length} hồ sơ chấp thuận{approvedRate ? ` (${approvedRate})` : ""}
          </span>
        </div>
      </div>

      {isLoading && (
        <div className="py-12 flex flex-col items-center justify-center gap-3 bg-white rounded-2xl border border-slate-200">
          <div className="w-8 h-8 border-3 border-teal-600 border-t-transparent rounded-full animate-spin"></div>
          <p className="text-xs text-slate-500 font-medium">Đang tải lịch sử hồ sơ...</p>
        </div>
      )}

      {loadError && (
        <p role="alert" className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-800 text-xs font-semibold">
          {loadError}
        </p>
      )}

      {!isLoading && !loadError && historyItems.length === 0 && (
        <div className="py-12 flex flex-col items-center justify-center gap-2 bg-white rounded-2xl border border-slate-200 text-center px-4">
          <span className="material-symbols-outlined text-[36px] text-slate-300">history_toggle_off</span>
          <p className="font-bold text-slate-700 text-sm">Chưa có hồ sơ giải trình nào trong lịch sử</p>
        </div>
      )}

      <div className="space-y-4">
        {historyItems.map((item) => (
          <div
            key={item.case_id}
            className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3"
          >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2 border-b border-slate-100">
              <div className="flex items-center gap-3">
                <span
                  className={`w-9 h-9 rounded-full flex items-center justify-center font-bold ${
                    item.verdict === "SUPPORTED"
                      ? "bg-emerald-100 text-emerald-700"
                      : item.verdict === "INSUFFICIENT_EVIDENCE"
                      ? "bg-amber-100 text-amber-700"
                      : "bg-red-100 text-red-700"
                  }`}
                >
                  <span className="material-symbols-outlined text-[20px]">
                    {item.verdict === "SUPPORTED"
                      ? "check_circle"
                      : item.verdict === "INSUFFICIENT_EVIDENCE"
                      ? "info"
                      : "cancel"}
                  </span>
                </span>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-slate-900 text-sm sm:text-base">
                      Hồ sơ: #{item.case_id}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded text-[11px] font-bold border ${
                        item.verdict === "SUPPORTED"
                          ? "bg-emerald-100 text-emerald-800 border-emerald-200"
                          : item.verdict === "INSUFFICIENT_EVIDENCE"
                          ? "bg-amber-100 text-amber-800 border-amber-200"
                          : "bg-red-100 text-red-800 border-red-200"
                      }`}
                    >
                      {item.verdict_label}
                    </span>
                  </div>
                  <span className="text-xs text-slate-500">
                    Sự cố: {item.flag_reason} • Chuyến #{item.trip_id}
                  </span>
                </div>
              </div>
              <div className="flex items-center gap-2 text-xs">
                <span className="font-semibold text-slate-400">Gắn cờ: {formatDate(item.flagged_at)}</span>
              </div>
            </div>

            {/* Stepper Workflow */}
            <div className="py-2 overflow-x-auto">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-600 min-w-[500px]">
                {item.stepper.map((step, idx) => (
                  <React.Fragment key={idx}>
                    <div
                      className={`flex items-center gap-1.5 ${
                        step.completed ? "text-emerald-700" : "text-slate-400"
                      }`}
                    >
                      <span
                        className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold ${
                          step.completed ? "bg-emerald-600 text-white" : "bg-slate-200 text-slate-500"
                        }`}
                      >
                        {step.completed ? "✓" : idx + 1}
                      </span>
                      <span>{step.name}</span>
                    </div>
                    {idx < item.stepper.length - 1 && (
                      <div
                        className={`flex-1 h-0.5 mx-2 ${
                          step.completed ? "bg-emerald-400" : "bg-slate-200"
                        }`}
                      ></div>
                    )}
                  </React.Fragment>
                ))}
              </div>
            </div>

            <div className="p-3 bg-slate-50 rounded-xl text-xs space-y-1 border border-slate-100">
              <span className="font-bold text-slate-800">Quyết định của Hội đồng Thẩm duyệt:</span>
              <p className="text-slate-600 leading-relaxed">{item.decision}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
