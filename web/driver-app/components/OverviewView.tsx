"use client";

import React, { useState } from "react";
import { formatDate, type DailyActivity, type Overview } from "@/lib/types";

interface OverviewViewProps {
  overview: Overview | null;
  onNavigateTab?: (tab: string) => void;
}

type Metric = "trips" | "hours" | "cases";

const METRICS: Record<Metric, { label: string; unit: string }> = {
  trips: { label: "Số chuyến", unit: "chuyến" },
  hours: { label: "Giờ hoạt động", unit: "giờ" },
  cases: { label: "Hồ sơ bị gắn cờ", unit: "hồ sơ" },
};

// SVG plot area inside viewBox 0 0 760 210: x 60..720, y 20 (max) .. 190 (zero).
const X0 = 60;
const X1 = 720;
const Y_TOP = 20;
const Y_ZERO = 190;
const GRID_YS = [20, 62.5, 105, 147.5]; // 4 evenly spaced gridlines → ticks at max, 3/4, 1/2, 1/4

function buildChart(daily: DailyActivity[], metric: Metric) {
  const rawMax = Math.max(1, ...daily.map((d) => d[metric]));
  // counts round up to a multiple of 4 so every tick is a whole number; hours keep decimals
  const max = metric === "hours" ? rawMax : Math.max(4, Math.ceil(rawMax / 4) * 4);
  const points = daily.map((d, i) => ({
    cx: daily.length === 1 ? (X0 + X1) / 2 : X0 + (i * (X1 - X0)) / (daily.length - 1),
    cy: Y_ZERO - (d[metric] / max) * (Y_ZERO - Y_TOP),
    title: d.date.split("-").reverse().join("/"), // date-only string: avoid Date() shifting it across time zones
    val: `${d[metric]} ${METRICS[metric].unit}`,
  }));
  const linePath = points.map((p, i) => `${i ? "L" : "M"} ${p.cx} ${p.cy}`).join(" ");
  const areaPath = points.length
    ? `${linePath} L ${points[points.length - 1].cx} ${Y_ZERO} L ${points[0].cx} ${Y_ZERO} Z`
    : "";
  const yLabels = GRID_YS.map((y) => {
    const v = (max * (Y_ZERO - y)) / (Y_ZERO - Y_TOP);
    return Number.isInteger(v) ? String(v) : v.toFixed(1);
  });
  return { points, linePath, areaPath, yLabels };
}

export default function OverviewView({ overview, onNavigateTab }: OverviewViewProps) {
  const [metric, setMetric] = useState<Metric>("trips");
  const [tooltip, setTooltip] = useState<{ title: string; val: string } | null>(null);

  if (!overview) {
    return (
      <div className="py-12 flex flex-col items-center justify-center gap-3 bg-white rounded-2xl border border-slate-200">
        <div className="w-8 h-8 border-3 border-teal-600 border-t-transparent rounded-full animate-spin"></div>
        <p className="text-xs text-slate-500 font-medium">Đang tải dữ liệu tổng quan...</p>
      </div>
    );
  }

  const { driver, kpi, daily, top_pending_case: pendingCase } = overview;
  const chart = buildChart(daily, metric);

  const kpiCards = [
    { label: "Tổng chuyến hoàn thành", value: String(kpi.total_trips), unit: "chuyến", icon: "directions_car" },
    { label: "Tổng giờ hoạt động", value: String(kpi.total_hours), unit: "giờ", icon: "schedule" },
    {
      label: "Hồ sơ cần giải trình",
      value: String(kpi.action_count),
      unit: `/ ${kpi.total_cases} hồ sơ`,
      icon: "gavel",
    },
    {
      label: "Tỷ lệ giải trình được chấp thuận",
      value: kpi.approved_rate ?? "—",
      unit: `${kpi.approved_count}/${kpi.completed_count} hồ sơ`,
      icon: "verified_user",
    },
  ];

  return (
    <div className="space-y-6">
      {/* Hồ sơ tài xế */}
      <section className="bg-white border border-slate-200 rounded-2xl p-4 sm:p-6 shadow-sm">
        <div className="flex items-center gap-4 sm:gap-5">
          <span className="w-16 h-16 sm:w-20 sm:h-20 rounded-2xl bg-teal-50 text-[#00696e] border-2 border-slate-100 flex items-center justify-center shrink-0">
            <span className="material-symbols-outlined text-[40px]">person</span>
          </span>
          <div className="space-y-1.5">
            <h1 className="text-xl sm:text-2xl font-extrabold text-slate-900 tracking-tight">{driver.display_name}</h1>
            <span className="px-2.5 py-0.5 rounded-md bg-slate-100 text-slate-700 font-bold text-xs border border-slate-200">
              ID: {driver.user_ref}
            </span>
          </div>
        </div>
      </section>

      {/* Cảnh báo vi phạm cần xử lý */}
      {pendingCase && (
        <section className="rounded-2xl shadow-sm border p-4 sm:p-5 bg-amber-50 border-amber-200">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex items-start sm:items-center gap-3.5">
              <div className="w-10 h-10 sm:w-11 sm:h-11 rounded-full flex items-center justify-center shrink-0 bg-amber-100 text-amber-700 mt-0.5 sm:mt-0">
                <span className="material-symbols-outlined text-[22px] sm:text-[24px]">warning</span>
              </div>
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm sm:text-base font-bold text-slate-900 leading-tight">
                    Bạn có {kpi.action_count} vi phạm cần xử lý giải trình
                  </h3>
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => onNavigateTab?.("danh-sach-vi-pham")}
              className="self-end sm:self-auto inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl text-white font-bold text-xs sm:text-sm shadow-sm bg-[#00696e] hover:bg-[#004f53] whitespace-nowrap"
            >
              <span>Xem chi tiết</span>
              <span className="material-symbols-outlined text-[16px] sm:text-[18px]">arrow_forward</span>
            </button>
          </div>
        </section>
      )}

      {/* KPI */}
      <section className="space-y-3.5">
        <div className="flex items-center gap-2">
          <span className="material-symbols-outlined text-[#00696e] text-[20px]">monitoring</span>
          <h2 className="text-xs font-bold text-slate-600 uppercase tracking-wider">Chỉ số hoạt động</h2>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {kpiCards.map((card) => (
            <div key={card.label} className="p-4 rounded-xl bg-white border border-slate-200">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold text-slate-500">{card.label}</span>
                <span className="w-8 h-8 rounded-lg bg-teal-50 text-[#00696e] flex items-center justify-center">
                  <span className="material-symbols-outlined text-[19px]">{card.icon}</span>
                </span>
              </div>
              <div className="flex items-baseline gap-1.5">
                <span className="text-2xl sm:text-[26px] font-extrabold text-slate-900">{card.value}</span>
                <span className="text-xs font-medium text-slate-500">{card.unit}</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Biểu đồ theo ngày */}
      <section className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 pb-3 border-b border-slate-100">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-sky-50 text-sky-700 flex items-center justify-center">
              <span className="material-symbols-outlined text-[20px]">show_chart</span>
            </div>
            <div>
              <h3 className="text-sm sm:text-base font-bold text-slate-900">Hoạt động theo ngày</h3>
              <p className="text-xs text-slate-500">Từ dữ liệu chuyến đi và hồ sơ của bạn</p>
            </div>
          </div>
          <div className="flex items-center gap-1.5 p-1 bg-slate-100 rounded-xl overflow-x-auto text-xs font-semibold">
            {(Object.keys(METRICS) as Metric[]).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setMetric(m)}
                className={`px-3 py-1.5 rounded-lg whitespace-nowrap ${
                  metric === m ? "bg-white text-[#00696e] font-bold shadow-xs" : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {METRICS[m].label}
              </button>
            ))}
          </div>
        </div>

        {daily.length === 0 ? (
          <p className="py-10 text-center text-xs text-slate-500">Chưa có dữ liệu hoạt động.</p>
        ) : (
          <div className="relative w-full pt-2 select-none">
            <div className="relative h-52 sm:h-60">
            {/* y labels are HTML: SVG text would shrink with the stretched viewBox on phones */}
            {chart.yLabels.map((lbl, idx) => (
              <span
                key={idx}
                style={{ top: `${(GRID_YS[idx] / 210) * 100}%`, width: `${(38 / 760) * 100}%` }}
                className="absolute left-0 -translate-y-1/2 text-right text-[11px] text-slate-500 whitespace-nowrap"
              >
                {lbl}
              </span>
            ))}
            <svg className="w-full h-full overflow-visible" preserveAspectRatio="none" viewBox="0 0 760 210">
              <defs>
                <linearGradient id="area-teal-grad" x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0%" stopColor="#59c1c7" stopOpacity="0.45" />
                  <stop offset="90%" stopColor="#59c1c7" stopOpacity="0.02" />
                </linearGradient>
              </defs>
              {GRID_YS.map((y) => (
                <line key={y} className="chart-grid-line" x1="45" x2="740" y1={y} y2={y} />
              ))}
              <line stroke="#e2e8f0" strokeWidth="1.2" x1="45" x2="740" y1={Y_ZERO} y2={Y_ZERO} />
              <path d={chart.areaPath} fill="url(#area-teal-grad)" />
              <path d={chart.linePath} fill="none" stroke="#00696e" strokeLinecap="round" strokeLinejoin="round" strokeWidth="3" />
              {chart.points.map((pt) => (
                <circle
                  key={pt.title}
                  cx={pt.cx}
                  cy={pt.cy}
                  r="5"
                  fill="#ffffff"
                  stroke="#00696e"
                  strokeWidth="2.5"
                  className="cursor-pointer"
                  onMouseEnter={() => setTooltip({ title: pt.title, val: pt.val })}
                  onMouseLeave={() => setTooltip(null)}
                >
                  <title>{`${pt.title}: ${pt.val}`}</title>
                </circle>
              ))}
            </svg>
            </div>
            {/* labels sit at the same x% as their points; on phones every 2nd one is hidden to avoid overflow */}
            <div className="relative h-5 mt-1 text-[11px] font-semibold text-slate-500">
              {chart.points.map((pt, i) => (
                <span
                  key={pt.title}
                  style={{ left: `${(pt.cx / 760) * 100}%` }}
                  className={`absolute -translate-x-1/2 whitespace-nowrap ${i % 2 ? "hidden sm:block" : ""}`}
                >
                  {pt.title.slice(0, 5)}
                </span>
              ))}
            </div>
            {tooltip && (
              <div className="absolute top-2 right-4 bg-slate-900/95 text-white rounded-lg px-2.5 py-1.5 shadow-xl text-xs pointer-events-none">
                <div className="text-[10px] text-teal-300 font-medium">{tooltip.title}</div>
                <div className="font-bold text-xs">{tooltip.val}</div>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
