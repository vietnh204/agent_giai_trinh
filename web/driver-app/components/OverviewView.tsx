"use client";

import React, { useState } from "react";

interface OverviewViewProps {
  onOpenAppealModal: (caseId: string) => void;
  onAskAi: (caseId: string) => void;
}

type Period = "today" | "7days" | "month" | "all";
type Metric = "trips" | "accept" | "income" | "hours";

export default function OverviewView({ onOpenAppealModal, onAskAi }: OverviewViewProps) {
  const [period, setPeriod] = useState<Period>("month");
  const [metric, setMetric] = useState<Metric>("trips");
  const [tooltip, setTooltip] = useState<{ title: string; val: string; x: number; y: number } | null>(null);

  const kpiData = {
    today: {
      trips: "42",
      tripsTrend: "↑ +4 chuyến so với hôm qua",
      accept: "91.2%",
      acceptTrend: "↑ +1.5% (Vượt tiêu chuẩn ≥80%)",
      complete: "100%",
      completeTrend: "0 chuyến hủy hôm nay",
      trust: "98",
      trustTrend: "Bảo vệ quyền lợi tối đa (Line 1)",
    },
    "7days": {
      trips: "318",
      tripsTrend: "↑ +26 chuyến so với tuần trước",
      accept: "89.4%",
      acceptTrend: "↑ +1.8% (Vượt chuẩn sàn ≥80%)",
      complete: "98.8%",
      completeTrend: "Tỷ lệ hủy chuyến rất thấp (1.2%)",
      trust: "98",
      trustTrend: "Bảo vệ quyền lợi tối đa (Line 1)",
    },
    month: {
      trips: "1,248",
      tripsTrend: "↑ +12.8% so với tháng trước",
      accept: "88.6%",
      acceptTrend: "↑ +2.1% (Vượt chuẩn sàn ≥80%)",
      complete: "98.4%",
      completeTrend: "↑ +0.6% (Tỷ lệ hủy chỉ 1.6%)",
      trust: "98",
      trustTrend: "Bảo vệ quyền lợi tối đa (Line 1)",
    },
    all: {
      trips: "14,820",
      tripsTrend: "Tích lũy trọn vẹn từ 03/2023",
      accept: "89.1%",
      acceptTrend: "Trung bình toàn niên độ",
      complete: "98.6%",
      completeTrend: "Đội ngũ đối tác uy tín cao",
      trust: "98",
      trustTrend: "Bảo vệ quyền lợi tối đa (Line 1)",
    },
  };

  const currentKpi = kpiData[period];

  const chartDatasets = {
    trips: {
      yLabels: ["60", "45", "30", "15"],
      linePath: "M 60 145 Q 165 110, 270 95 T 480 60 T 630 45 T 720 35",
      areaPath: "M 60 145 Q 165 110, 270 95 T 480 60 T 630 45 T 720 35 L 720 190 L 60 190 Z",
      points: [
        { cx: 60, cy: 145, title: "Thứ 2", val: "28 chuyến" },
        { cx: 170, cy: 115, title: "Thứ 3", val: "34 chuyến" },
        { cx: 280, cy: 95, title: "Thứ 4", val: "41 chuyến" },
        { cx: 390, cy: 80, title: "Thứ 5", val: "46 chuyến" },
        { cx: 500, cy: 65, title: "Thứ 6", val: "52 chuyến" },
        { cx: 610, cy: 45, title: "Thứ 7", val: "58 chuyến" },
        { cx: 720, cy: 35, title: "Chủ nhật", val: "62 chuyến" },
      ],
    },
    accept: {
      yLabels: ["100%", "90%", "80%", "70%"],
      linePath: "M 60 85 Q 165 95, 270 75 T 480 50 T 630 60 T 720 45",
      areaPath: "M 60 85 Q 165 95, 270 75 T 480 50 T 630 60 T 720 45 L 720 190 L 60 190 Z",
      points: [
        { cx: 60, cy: 85, title: "Thứ 2", val: "86.5%" },
        { cx: 170, cy: 95, title: "Thứ 3", val: "84.2%" },
        { cx: 280, cy: 75, title: "Thứ 4", val: "88.0%" },
        { cx: 390, cy: 50, title: "Thứ 5", val: "92.5%" },
        { cx: 500, cy: 65, title: "Thứ 6", val: "89.0%" },
        { cx: 610, cy: 60, title: "Thứ 7", val: "90.5%" },
        { cx: 720, cy: 45, title: "Chủ nhật", val: "93.0%" },
      ],
    },
    income: {
      yLabels: ["1.5 tr", "1.1 tr", "800 k", "400 k"],
      linePath: "M 60 140 Q 165 120, 270 100 T 480 70 T 630 40 T 720 30",
      areaPath: "M 60 140 Q 165 120, 270 100 T 480 70 T 630 40 T 720 30 L 720 190 L 60 190 Z",
      points: [
        { cx: 60, cy: 140, title: "Thứ 2", val: "540.000 đ" },
        { cx: 170, cy: 120, title: "Thứ 3", val: "680.000 đ" },
        { cx: 280, cy: 100, title: "Thứ 4", val: "820.000 đ" },
        { cx: 390, cy: 70, title: "Thứ 5", val: "1.050.000 đ" },
        { cx: 500, cy: 55, title: "Thứ 6", val: "1.210.000 đ" },
        { cx: 610, cy: 40, title: "Thứ 7", val: "1.390.000 đ" },
        { cx: 720, cy: 30, title: "Chủ nhật", val: "1.520.000 đ" },
      ],
    },
    hours: {
      yLabels: ["8.0 h", "6.0 h", "4.0 h", "2.0 h"],
      linePath: "M 60 110 Q 165 100, 270 80 T 480 75 T 630 50 T 720 40",
      areaPath: "M 60 110 Q 165 100, 270 80 T 480 75 T 630 50 T 720 40 L 720 190 L 60 190 Z",
      points: [
        { cx: 60, cy: 110, title: "Thứ 2", val: "4.8 giờ" },
        { cx: 170, cy: 100, title: "Thứ 3", val: "5.2 giờ" },
        { cx: 280, cy: 80, title: "Thứ 4", val: "6.0 giờ" },
        { cx: 390, cy: 75, title: "Thứ 5", val: "6.2 giờ" },
        { cx: 500, cy: 65, title: "Thứ 6", val: "6.7 giờ" },
        { cx: 610, cy: 50, title: "Thứ 7", val: "7.4 giờ" },
        { cx: 720, cy: 40, title: "Chủ nhật", val: "7.9 giờ" },
      ],
    },
  };

  const currentChart = chartDatasets[metric];

  return (
    <div className="space-y-6">
      {/* KHU VỰC 1: HỒ SƠ & THÔNG TIN TÀI XẾ GSM */}
      <section className="bg-white border border-slate-200 rounded-2xl p-4 sm:p-6 shadow-sm">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
          <div className="flex items-center gap-4 sm:gap-5">
            <div className="relative shrink-0">
              <img
                src="https://lh3.googleusercontent.com/aida-public/AB6AXuB9V-3LzCHMye7s2PJLsPmjTE7UgGzgAZWhwBf9WW3CGwZlwA_F8u-76k4vIowY9uiFvydd9D0fRDXU1Uk5zq17UHAWqtdJtztvLid_ktRKzRKV8O88Mz7RBv2FXT-TEqP5q_O5r8aRXVRfG2PChnsIZ7gzB3RsfXI1cp1v14wBGTB92uTqEIjCBHbYTnecHeL5700RSK9FXMN9caaptdDumjY2yXMM1EFWtyKDDfU"
                alt="Nguyễn Văn Minh"
                className="w-16 h-16 sm:w-20 sm:h-20 rounded-2xl object-cover border-2 border-slate-100 shadow-sm"
              />
              <span
                className="absolute -bottom-1 -right-1 w-6 h-6 rounded-full bg-emerald-500 border-2 border-white flex items-center justify-center text-white text-[13px] shadow-sm"
                title="Tài khoản đã xác minh"
              >
                <span className="material-symbols-outlined text-[15px]">check</span>
              </span>
            </div>
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl sm:text-2xl font-extrabold text-slate-900 tracking-tight">
                  Nguyễn Văn Minh
                </h1>
                <span className="px-2.5 py-0.5 rounded-md bg-slate-100 text-slate-700 font-bold text-xs border border-slate-200">
                  ID: DRV-8829
                </span>
                <span className="inline-flex items-center gap-1.5 px-3 py-0.5 rounded-full bg-gradient-to-r from-teal-500/10 via-cyan-500/10 to-teal-500/20 text-[#00696e] border border-teal-200/80 text-xs font-bold">
                  <span className="material-symbols-outlined text-[15px] text-[#00696e]">diamond</span>
                  Đối tác Kim Cương GSM
                </span>
              </div>
              <div className="flex items-center gap-3 flex-wrap text-sm">
                <div className="flex items-center text-amber-500 font-bold bg-amber-50 px-2 py-0.5 rounded-md border border-amber-200/60 text-xs">
                  <span className="material-symbols-outlined text-[15px] mr-1" style={{ fontVariationSettings: "'FILL' 1" }}>
                    star
                  </span>
                  <span>4.92 / 5.0</span>
                </div>
                <span className="text-slate-300">•</span>
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 text-xs font-bold border border-emerald-200">
                  <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
                  Tài khoản An Toàn
                </span>
                <span className="text-slate-300 hidden sm:inline">•</span>
                <span className="text-xs text-slate-500 font-medium hidden sm:inline">
                  Gia nhập đội xe từ 03/2023
                </span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 self-start lg:self-center">
            <span className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-teal-50/70 border border-teal-200/70 text-xs font-semibold text-teal-900">
              <span className="material-symbols-outlined text-[18px] text-teal-600">verified_user</span>
              Bảo hiểm TNDS &amp; Quyền lợi Đối tác: Hiệu lực
            </span>
          </div>
        </div>
      </section>

      {/* KHU VỰC 2: CẢNH BÁO VI PHẠM CẦN XỬ LÝ (ACTION BANNER) */}
      <section className="rounded-2xl transition-all duration-300 shadow-sm border p-4 sm:p-5 bg-amber-50 border-amber-200">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start sm:items-center gap-3.5">
            <div className="w-10 h-10 sm:w-11 sm:h-11 rounded-full flex items-center justify-center shrink-0 bg-amber-100 text-amber-700 mt-0.5 sm:mt-0">
              <span className="material-symbols-outlined text-[22px] sm:text-[24px]">warning</span>
            </div>
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-sm sm:text-base font-bold text-slate-900 leading-tight">
                  Bạn có 1 vi phạm cần xử lý giải trình
                </h3>
                <span className="px-2 py-0.5 text-[11px] font-bold rounded bg-amber-200 text-amber-900">
                  #VIO-2026-001
                </span>
              </div>
              <p className="text-xs sm:text-[13px] text-slate-600">
                Nghi vấn trôi tín hiệu GPS chuyến #BK-99120 tại Hầm B2 Vincom
                <span className="text-slate-400 mx-1">•</span>
                Thời hạn: <span className="font-bold text-amber-800">còn 37 giờ 45 phút</span> (Hạn chót: 23:59 ngày 25/02/2026)
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0 pt-2 sm:pt-0 border-t border-amber-200/60 sm:border-0 justify-end">
            <button
              type="button"
              onClick={() => onOpenAppealModal("VIO-2026-001")}
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl text-white font-bold text-xs sm:text-sm shadow-sm hover:shadow transition-all bg-[#00696e] hover:bg-[#004f53] cursor-pointer whitespace-nowrap"
            >
              <span>Giải trình ngay</span>
              <span className="material-symbols-outlined text-[16px] sm:text-[18px]">arrow_forward</span>
            </button>
            <button
              type="button"
              onClick={() => onAskAi("VIO-2026-001")}
              className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-white border border-amber-300 text-amber-900 font-bold text-xs sm:text-sm hover:bg-amber-100/60 transition-all cursor-pointer whitespace-nowrap"
            >
              <span className="material-symbols-outlined text-[16px]">smart_toy</span>
              <span>Hỏi AI Manucian</span>
            </button>
          </div>
        </div>
      </section>

      {/* KHU VỰC 3: NHÓM KPI HIỆU SUẤT VẬN HÀNH */}
      <section className="space-y-3.5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="material-symbols-outlined text-[#00696e] text-[20px]">monitoring</span>
            <h2 className="text-xs font-bold text-slate-600 uppercase tracking-wider">
              Chỉ Số Hiệu Suất Vận Hành
            </h2>
          </div>
          <div className="inline-flex p-1 bg-white border border-slate-200 rounded-xl shadow-xs self-start sm:self-auto text-xs font-semibold">
            {(["today", "7days", "month", "all"] as Period[]).map((p) => {
              const labelMap: Record<Period, string> = {
                today: "Hôm nay",
                "7days": "7 ngày qua",
                month: "Tháng này",
                all: "Tất cả",
              };
              const isActive = period === p;
              return (
                <button
                  key={p}
                  type="button"
                  onClick={() => setPeriod(p)}
                  className={`px-3 py-1.5 rounded-lg transition-all cursor-pointer ${
                    isActive
                      ? "bg-[#59c1c7] text-[#004d50] font-bold shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {labelMap[p]}
                </button>
              );
            })}
          </div>
        </div>

        {/* 4 Thẻ KPI */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="p-4 rounded-xl bg-white border border-slate-200 hover:border-teal-400 hover:shadow-sm transition-all duration-200">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-slate-500">Tổng chuyến hoàn thành</span>
              <span className="w-8 h-8 rounded-lg bg-teal-50 text-[#00696e] flex items-center justify-center">
                <span className="material-symbols-outlined text-[19px]">directions_car</span>
              </span>
            </div>
            <div className="flex items-baseline gap-1.5">
              <span className="text-2xl sm:text-[26px] font-extrabold text-slate-900">
                {currentKpi.trips}
              </span>
              <span className="text-xs font-medium text-slate-500">chuyến</span>
            </div>
            <div className="text-[11px] text-emerald-600 font-semibold mt-2 flex items-center gap-1">
              <span className="material-symbols-outlined text-[14px]">trending_up</span>
              <span>{currentKpi.tripsTrend}</span>
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">Tích lũy an toàn theo kỳ</div>
          </div>

          <div className="p-4 rounded-xl bg-white border border-slate-200 hover:border-teal-400 hover:shadow-sm transition-all duration-200">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-slate-500">Tỷ lệ nhận cuốc</span>
              <span className="w-8 h-8 rounded-lg bg-cyan-50 text-cyan-700 flex items-center justify-center">
                <span className="material-symbols-outlined text-[19px]">radar</span>
              </span>
            </div>
            <div className="flex items-baseline gap-1.5">
              <span className="text-2xl sm:text-[26px] font-extrabold text-slate-900">
                {currentKpi.accept}
              </span>
            </div>
            <div className="text-[11px] text-teal-700 font-semibold mt-2 flex items-center gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-teal-500"></span>
              <span>{currentKpi.acceptTrend}</span>
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">Tiêu chuẩn đối tác chất lượng cao</div>
          </div>

          <div className="p-4 rounded-xl bg-white border border-slate-200 hover:border-teal-400 hover:shadow-sm transition-all duration-200">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-slate-500">Tỷ lệ hoàn thành</span>
              <span className="w-8 h-8 rounded-lg bg-emerald-50 text-emerald-700 flex items-center justify-center">
                <span className="material-symbols-outlined text-[19px]">task_alt</span>
              </span>
            </div>
            <div className="flex items-baseline gap-1.5">
              <span className="text-2xl sm:text-[26px] font-extrabold text-slate-900">
                {currentKpi.complete}
              </span>
            </div>
            <div className="text-[11px] text-emerald-600 font-semibold mt-2 flex items-center gap-1">
              <span className="material-symbols-outlined text-[14px]">arrow_upward</span>
              <span>{currentKpi.completeTrend}</span>
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">Vận hành ổn định, không gián đoạn</div>
          </div>

          <div className="p-4 rounded-xl bg-white border border-slate-200 hover:border-teal-400 hover:shadow-sm transition-all duration-200">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-slate-500">Điểm tin cậy GSM</span>
              <span className="w-8 h-8 rounded-lg bg-indigo-50 text-indigo-700 flex items-center justify-center">
                <span className="material-symbols-outlined text-[19px]">verified_user</span>
              </span>
            </div>
            <div className="flex items-baseline gap-1.5">
              <span className="text-2xl sm:text-[26px] font-extrabold text-slate-900">
                {currentKpi.trust}
              </span>
              <span className="text-sm font-semibold text-slate-400">/100</span>
            </div>
            <div className="text-[11px] text-indigo-700 font-semibold mt-2 flex items-center gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-indigo-500"></span>
              <span>{currentKpi.trustTrend}</span>
            </div>
            <div className="text-[10px] text-slate-400 mt-0.5">Duy trì liên tục trong 6 tháng</div>
          </div>
        </div>
      </section>

      {/* KHU VỰC 4: BIỂU ĐỒ HIỆU SUẤT TRỰC QUAN */}
      <section className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 pb-3 border-b border-slate-100">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-sky-50 text-sky-700 flex items-center justify-center">
              <span className="material-symbols-outlined text-[20px]">show_chart</span>
            </div>
            <div>
              <h3 className="text-sm sm:text-base font-bold text-slate-900">
                Xu Hướng Hiệu Suất Hoạt Động GSM
              </h3>
              <p className="text-xs text-slate-500">Theo dõi tiến trình các chỉ số then chốt qua từng chu kỳ</p>
            </div>
          </div>

          <div className="flex items-center gap-1.5 p-1 bg-slate-100 rounded-xl overflow-x-auto text-xs font-semibold">
            {(["trips", "accept", "income", "hours"] as Metric[]).map((m) => {
              const labelMap: Record<Metric, string> = {
                trips: "Số chuyến",
                accept: "Tỷ lệ nhận cuốc",
                income: "Thu nhập",
                hours: "Thời gian HĐ",
              };
              const isActive = metric === m;
              return (
                <button
                  key={m}
                  type="button"
                  onClick={() => setMetric(m)}
                  className={`px-3 py-1.5 rounded-lg transition-all whitespace-nowrap cursor-pointer ${
                    isActive
                      ? "bg-white text-[#00696e] font-bold shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {labelMap[m]}
                </button>
              );
            })}
          </div>
        </div>

        {/* SVG Chart Container */}
        <div className="relative w-full h-52 sm:h-60 pt-2 select-none">
          <svg className="w-full h-full overflow-visible" preserveAspectRatio="none" viewBox="0 0 760 210">
            <defs>
              <linearGradient id="area-teal-grad" x1="0" x2="0" y1="0" y2="1">
                <stop offset="0%" stopColor="#59c1c7" stopOpacity="0.45" />
                <stop offset="90%" stopColor="#59c1c7" stopOpacity="0.02" />
              </linearGradient>
            </defs>
            <line className="chart-grid-line" x1="45" x2="740" y1="20" y2="20" />
            <line className="chart-grid-line" x1="45" x2="740" y1="65" y2="65" />
            <line className="chart-grid-line" x1="45" x2="740" y1="110" y2="110" />
            <line className="chart-grid-line" x1="45" x2="740" y1="155" y2="155" />
            <line stroke="#e2e8f0" strokeWidth="1.2" x1="45" x2="740" y1="190" y2="190" />

            {currentChart.yLabels.map((lbl, idx) => (
              <text key={idx} fill="#94a3b8" fontSize="10" textAnchor="end" x="38" y={24 + idx * 45}>
                {lbl}
              </text>
            ))}

            <path className="transition-all duration-500 ease-out" d={currentChart.areaPath} fill="url(#area-teal-grad)" />
            <path
              className="transition-all duration-500 ease-out"
              d={currentChart.linePath}
              fill="none"
              stroke="#00696e"
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="3"
            />

            {currentChart.points.map((pt, idx) => (
              <circle
                key={idx}
                cx={pt.cx}
                cy={pt.cy}
                r="5"
                fill="#ffffff"
                stroke="#00696e"
                strokeWidth="2.5"
                className="cursor-pointer hover:r-7 transition-all"
                onMouseEnter={(e) => {
                  const rect = e.currentTarget.getBoundingClientRect();
                  setTooltip({ title: pt.title, val: pt.val, x: rect.left, y: rect.top });
                }}
                onMouseLeave={() => setTooltip(null)}
              />
            ))}
          </svg>

          {/* X Axis Labels */}
          <div className="flex justify-between pl-10 pr-3 pt-1 text-[11px] font-semibold text-slate-500">
            <span>Thứ 2</span>
            <span>Thứ 3</span>
            <span>Thứ 4</span>
            <span>Thứ 5</span>
            <span>Thứ 6</span>
            <span>Thứ 7</span>
            <span>Chủ nhật</span>
          </div>

          {tooltip && (
            <div className="absolute top-2 right-4 bg-slate-900/95 text-white rounded-lg px-2.5 py-1.5 shadow-xl text-xs border border-slate-700 pointer-events-none">
              <div className="text-[10px] text-teal-300 font-medium">{tooltip.title}</div>
              <div className="font-bold text-xs">{tooltip.val}</div>
            </div>
          )}
        </div>
      </section>

      {/* KHU VỰC 5: GRID 2 CỘT */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs flex flex-col justify-between">
          <div className="space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-teal-50 text-[#00696e] flex items-center justify-center">
                  <span className="material-symbols-outlined text-[20px]">electric_car</span>
                </div>
                <h3 className="font-bold text-slate-900 text-base">Phương Tiện EV &amp; Pháp Lý</h3>
              </div>
              <span className="inline-flex items-center gap-1 text-[11px] font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-md">
                <span className="material-symbols-outlined text-[13px]">check_circle</span> Đã duyệt KYC
              </span>
            </div>
            <div className="space-y-3 text-sm">
              <div className="flex items-center justify-between py-1.5 border-b border-slate-50">
                <span className="text-slate-500 font-medium">Dòng xe đăng ký</span>
                <div className="flex items-center gap-2">
                  <span className="font-bold text-slate-800">VinFast VF5 Plus</span>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[11px] font-bold border border-emerald-200">
                    <span className="material-symbols-outlined text-[12px]">bolt</span> EV Điện sạch
                  </span>
                </div>
              </div>
              <div className="flex items-center justify-between py-1.5 border-b border-slate-50">
                <span className="text-slate-500 font-medium">Biển số kiểm soát</span>
                <span className="font-mono font-bold text-slate-900 bg-slate-100 border border-slate-200 px-2.5 py-0.5 rounded text-xs">
                  51K-889.20
                </span>
              </div>
              <div className="flex items-center justify-between py-1.5 border-b border-slate-50">
                <span className="text-slate-500 font-medium">Loại hình dịch vụ</span>
                <span className="font-semibold text-slate-800">Xanh SM Taxi &amp; Xanh Car</span>
              </div>
              <div className="flex items-center justify-between py-1.5">
                <span className="text-slate-500 font-medium">Bảo hiểm TNDS &amp; Hành khách</span>
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md bg-emerald-100 text-emerald-800 font-bold text-xs border border-emerald-200">
                  <span className="material-symbols-outlined text-[14px]">health_and_safety</span> Có hiệu lực (Hạn 12/2026)
                </span>
              </div>
            </div>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs flex flex-col justify-between">
          <div className="space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-teal-50 text-[#00696e] flex items-center justify-center">
                  <span className="material-symbols-outlined text-[20px]">military_tech</span>
                </div>
                <h3 className="font-bold text-slate-900 text-base">Hiệu Suất &amp; Quyền Lợi GSM</h3>
              </div>
              <span className="inline-flex items-center gap-1 text-[11px] font-bold text-teal-800 bg-teal-50 border border-teal-200 px-2 py-0.5 rounded-md">
                Hạng Kim Cương
              </span>
            </div>
            <div className="space-y-2.5 text-sm">
              <div className="flex items-center justify-between py-1.5 border-b border-slate-50">
                <span className="text-slate-500 font-medium">Tỷ lệ giải trình được chấp thuận</span>
                <div className="flex items-center gap-2">
                  <span className="font-extrabold text-emerald-600">100%</span>
                  <span className="text-xs text-emerald-800 font-semibold bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded">
                    14/14 hồ sơ miễn phạt
                  </span>
                </div>
              </div>
              <div className="flex items-center justify-between py-1.5 border-b border-slate-50">
                <span className="text-slate-500 font-medium">Tổng thu nhập trong kỳ</span>
                <span className="font-extrabold text-slate-900 text-base tracking-tight">28.450.000 đ</span>
              </div>
              <div className="flex items-center justify-between py-1.5 border-b border-slate-50">
                <span className="text-slate-500 font-medium">Thưởng được bảo toàn</span>
                <div className="flex items-center gap-2">
                  <span className="font-bold text-emerald-700">4.200.000 đ</span>
                  <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-bold bg-emerald-100 text-emerald-800 border border-emerald-200">
                    Bảo toàn 100%
                  </span>
                </div>
              </div>
              <div className="flex items-center justify-between py-1.5">
                <span className="text-slate-500 font-medium">Hỗ trợ khẩn cấp Line 1</span>
                <span className="font-semibold text-teal-700 text-xs flex items-center gap-1">
                  <span className="material-symbols-outlined text-[15px]">headset_mic</span> Tiếp nhận &amp; xử lý trong 15 phút
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Chân trang */}
      <footer className="bg-white border border-slate-200 rounded-xl px-4 py-3 flex flex-col sm:flex-row items-center justify-between text-xs text-slate-500 gap-2 shadow-xs">
        <div className="flex items-center gap-2">
          <span className="material-symbols-outlined text-[#00696e] text-[18px]">verified_user</span>
          <span>Cam kết bảo vệ đối tác GSM: Mọi hồ sơ khiếu nại được tiếp nhận minh bạch và xem xét đa chiều trong 24 giờ.</span>
        </div>
        <span className="text-slate-400 whitespace-nowrap">Đồng bộ dữ liệu: Vừa xong</span>
      </footer>
    </div>
  );
}
