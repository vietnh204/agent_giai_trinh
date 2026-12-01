"use client";

import React from "react";

interface SidebarProps {
  activeTab: string;
  onSelectTab: (tab: string) => void;
  actionCount: number;
  historyBadge: string;
}

export default function Sidebar({ activeTab, onSelectTab, actionCount, historyBadge }: SidebarProps) {
  return (
    <aside
      id="app-sidebar"
      className="hidden md:flex fixed left-0 top-16 bottom-0 w-72 bg-white border-r border-slate-200 z-40 flex-col justify-between py-5 px-3 [&_button>div]:whitespace-nowrap [&_button>span:last-child]:shrink-0"
    >
      <div className="space-y-4">
        {/* Section Heading */}
        <div className="px-3 text-[11px] font-bold text-slate-400 uppercase tracking-wider flex items-center justify-between">
          <span>Thanh Điều Hướng</span>
          <span className="text-[10px] font-semibold text-teal-700 bg-teal-50 px-2 py-0.5 rounded-full border border-teal-200">
            GSM Driver
          </span>
        </div>

        {/* 4 Requested Navigation Items */}
        <nav className="space-y-1.5" id="sidebar-nav">
          {/* 1. Tổng quan */}
          <button
            type="button"
            onClick={() => onSelectTab("tong-quan")}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-all ${
              activeTab === "tong-quan"
                ? "bg-[#59c1c7] text-[#004d50] shadow-sm font-bold"
                : "text-slate-600 hover:text-slate-900 hover:bg-slate-100 font-medium"
            }`}
          >
            <span className="material-symbols-outlined text-[20px]">dashboard</span>
            <span className="flex-1 text-left">Tổng quan</span>
          </button>

          {/* 2. Danh sách vi phạm */}
          <button
            type="button"
            onClick={() => onSelectTab("danh-sach-vi-pham")}
            className={`w-full flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-all ${
              activeTab === "danh-sach-vi-pham"
                ? "bg-[#59c1c7] text-[#004d50] shadow-sm font-bold"
                : "text-slate-600 hover:text-slate-900 hover:bg-slate-100 font-medium"
            }`}
          >
            <div className="flex items-center gap-3">
              <span className="material-symbols-outlined text-[20px]">gavel</span>
              <span>Danh sách vi phạm</span>
            </div>
            {actionCount > 0 && (
              <span className="px-2 py-0.5 text-xs font-bold rounded-full bg-amber-100 text-amber-800 border border-amber-200">
                {actionCount}
              </span>
            )}
          </button>

          {/* 3. Lịch sử giải trình */}
          <button
            type="button"
            onClick={() => onSelectTab("lich-su-giai-trinh")}
            className={`w-full flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-all ${
              activeTab === "lich-su-giai-trinh"
                ? "bg-[#59c1c7] text-[#004d50] shadow-sm font-bold"
                : "text-slate-600 hover:text-slate-900 hover:bg-slate-100 font-medium"
            }`}
          >
            <div className="flex items-center gap-3">
              <span className="material-symbols-outlined text-[20px]">fact_check</span>
              <span>Lịch sử giải trình</span>
            </div>
            {historyBadge && (
              <span
                title="Hồ sơ được chấp thuận / đã thẩm định"
                className="px-2 py-0.5 text-[11px] font-bold rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200"
              >
                {historyBadge}
              </span>
            )}
          </button>

          {/* 4. Trợ lý AI Manucian (Icon chatbot logo_chat.png không background) */}
          <button
            type="button"
            onClick={() => onSelectTab("tro-ly-ai-manucian")}
            className={`w-full flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-all group ${
              activeTab === "tro-ly-ai-manucian"
                ? "bg-[#59c1c7] text-[#004d50] shadow-sm font-bold"
                : "text-slate-600 hover:text-slate-900 hover:bg-slate-100 font-medium"
            }`}
          >
            <div className="flex items-center gap-3">
              <div className="w-7 h-7 flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
                <img
                  src="/logo_chat.png"
                  alt="AI Manucian"
                  className="w-full h-full object-contain"
                />
              </div>
              <span className="font-bold text-slate-800">Trợ lý AI Manucian</span>
            </div>
            <span className="px-2 py-0.5 text-[10px] font-extrabold uppercase rounded-full bg-gradient-to-r from-teal-500 to-cyan-500 text-white shadow-xs">
              AI
            </span>
          </button>
        </nav>
      </div>

      {/* Sidebar Footer */}
      <div className="pt-4 border-t border-slate-100 space-y-3 px-1">
        <div className="px-2 flex items-center justify-between text-[11px] text-slate-400">
          <span>GSM Driver • v2026.2</span>
        </div>
      </div>
    </aside>
  );
}
