"use client";

import React from "react";

interface MobileBottomNavProps {
  activeTab: string;
  onSelectTab: (tab: string) => void;
  actionCount: number;
}

export default function MobileBottomNav({
  activeTab,
  onSelectTab,
  actionCount,
}: MobileBottomNavProps) {
  return (
    <nav className="md:hidden fixed bottom-0 left-0 right-0 z-50 bg-white/95 backdrop-blur-lg border-t border-slate-200/90 shadow-[0_-4px_16px_rgba(0,0,0,0.06)] pb-safe">
      <div className="grid grid-cols-4 items-center h-16 px-2">
        {/* 1. Tổng quan */}
        <button
          type="button"
          onClick={() => onSelectTab("tong-quan")}
          className={`flex flex-col items-center justify-center h-full gap-1 transition-all py-1 rounded-xl ${
            activeTab === "tong-quan"
              ? "text-[#00696e] font-bold"
              : "text-slate-500 hover:text-slate-800 font-medium"
          }`}
        >
          <div
            className={`w-8 h-8 flex items-center justify-center rounded-xl transition-all ${
              activeTab === "tong-quan" ? "bg-teal-50" : ""
            }`}
          >
            <span
              className={`material-symbols-outlined text-[24px] leading-none ${
                activeTab === "tong-quan" ? "text-[#00696e]" : ""
              }`}
            >
              dashboard
            </span>
          </div>
          <span className="text-[11px] leading-tight text-center truncate max-w-full">
            Tổng quan
          </span>
        </button>

        {/* 2. Danh sách vi phạm */}
        <button
          type="button"
          onClick={() => onSelectTab("danh-sach-vi-pham")}
          className={`relative flex flex-col items-center justify-center h-full gap-1 transition-all py-1 rounded-xl ${
            activeTab === "danh-sach-vi-pham"
              ? "text-[#00696e] font-bold"
              : "text-slate-500 hover:text-slate-800 font-medium"
          }`}
        >
          <div
            className={`relative w-8 h-8 flex items-center justify-center rounded-xl transition-all ${
              activeTab === "danh-sach-vi-pham" ? "bg-teal-50" : ""
            }`}
          >
            <span
              className={`material-symbols-outlined text-[24px] leading-none ${
                activeTab === "danh-sach-vi-pham" ? "text-[#00696e]" : ""
              }`}
            >
              gavel
            </span>
            {actionCount > 0 && (
              <span className="absolute -top-0.5 -right-0.5 px-1 min-w-[15px] h-[15px] rounded-full bg-amber-500 text-white text-[9px] font-bold flex items-center justify-center leading-none border border-white">
                {actionCount}
              </span>
            )}
          </div>
          <span className="text-[11px] leading-tight text-center truncate max-w-full">
            DS Vi phạm
          </span>
        </button>

        {/* 3. Lịch sử giải trình */}
        <button
          type="button"
          onClick={() => onSelectTab("lich-su-giai-trinh")}
          className={`flex flex-col items-center justify-center h-full gap-1 transition-all py-1 rounded-xl ${
            activeTab === "lich-su-giai-trinh"
              ? "text-[#00696e] font-bold"
              : "text-slate-500 hover:text-slate-800 font-medium"
          }`}
        >
          <div
            className={`w-8 h-8 flex items-center justify-center rounded-xl transition-all ${
              activeTab === "lich-su-giai-trinh" ? "bg-teal-50" : ""
            }`}
          >
            <span
              className={`material-symbols-outlined text-[24px] leading-none ${
                activeTab === "lich-su-giai-trinh" ? "text-[#00696e]" : ""
              }`}
            >
              fact_check
            </span>
          </div>
          <span className="text-[11px] leading-tight text-center truncate max-w-full">
            Lịch sử
          </span>
        </button>

        {/* 4. Trợ lý AI Manucian (Icon logo_chat.png không background, căn chỉnh đồng đều) */}
        <button
          type="button"
          onClick={() => onSelectTab("tro-ly-ai-manucian")}
          className={`flex flex-col items-center justify-center h-full gap-1 transition-all py-1 rounded-xl ${
            activeTab === "tro-ly-ai-manucian"
              ? "text-[#00696e] font-bold"
              : "text-slate-500 hover:text-slate-800 font-medium"
          }`}
        >
          <div
            className={`w-8 h-8 flex items-center justify-center rounded-xl transition-all ${
              activeTab === "tro-ly-ai-manucian" ? "bg-teal-50" : ""
            }`}
          >
            <img
              src="/logo_chat.png"
              alt="AI Manucian"
              className="w-6 h-6 object-contain"
            />
          </div>
          <span className="text-[11px] leading-tight text-center truncate max-w-full">
            AI Manucian
          </span>
        </button>
      </div>
    </nav>
  );
}
