"use client";

import React from "react";

interface MobileBottomNavProps {
  activeTab: string;
  onSelectTab: (tab: string) => void;
}

export default function MobileBottomNav({
  activeTab,
  onSelectTab,
}: MobileBottomNavProps) {
  return (
    <nav className="md:hidden fixed bottom-0 left-0 right-0 z-40 bg-white/95 backdrop-blur-md border-t border-slate-200 shadow-[0_-2px_10px_rgba(0,0,0,0.05)] pb-safe">
      <div className="grid grid-cols-4 items-center h-16 px-1">
        {/* 1. Tổng quan */}
        <button
          type="button"
          onClick={() => onSelectTab("tong-quan")}
          className={`flex flex-col items-center justify-center gap-1 transition-colors ${
            activeTab === "tong-quan"
              ? "text-[#00696e] font-bold"
              : "text-slate-500 font-medium"
          }`}
        >
          <span className="material-symbols-outlined text-[22px]">dashboard</span>
          <span className="text-[11px] leading-none">Tổng quan</span>
        </button>

        {/* 2. Danh sách vi phạm */}
        <button
          type="button"
          onClick={() => onSelectTab("danh-sach-vi-pham")}
          className={`relative flex flex-col items-center justify-center gap-1 transition-colors ${
            activeTab === "danh-sach-vi-pham"
              ? "text-[#00696e] font-bold"
              : "text-slate-500 font-medium"
          }`}
        >
          <div className="relative">
            <span className="material-symbols-outlined text-[22px]">gavel</span>
            <span className="absolute -top-1 -right-2 px-1 min-w-[14px] h-[14px] rounded-full bg-amber-500 text-white text-[9px] font-bold flex items-center justify-center leading-none">
              1
            </span>
          </div>
          <span className="text-[11px] leading-none">Vi phạm</span>
        </button>

        {/* 3. Lịch sử giải trình */}
        <button
          type="button"
          onClick={() => onSelectTab("lich-su-giai-trinh")}
          className={`flex flex-col items-center justify-center gap-1 transition-colors ${
            activeTab === "lich-su-giai-trinh"
              ? "text-[#00696e] font-bold"
              : "text-slate-500 font-medium"
          }`}
        >
          <span className="material-symbols-outlined text-[22px]">fact_check</span>
          <span className="text-[11px] leading-none">Lịch sử</span>
        </button>

        {/* 4. Trợ lý AI Manucian (Icon chatbot logo_chat.png có background) */}
        <button
          type="button"
          onClick={() => onSelectTab("tro-ly-ai-manucian")}
          className={`flex flex-col items-center justify-center gap-1 transition-colors ${
            activeTab === "tro-ly-ai-manucian"
              ? "text-[#00696e] font-bold"
              : "text-slate-500 font-medium"
          }`}
        >
          <div className="w-6 h-6 rounded-md chatbot-avatar-bg p-0.5 flex items-center justify-center shadow-xs">
            <img
              src="/logo_chat.png"
              alt="AI Manucian"
              className="w-full h-full object-contain rounded-xs"
            />
          </div>
          <span className="text-[11px] leading-none">Manucian</span>
        </button>
      </div>
    </nav>
  );
}
