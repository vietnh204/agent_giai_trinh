"use client";

import React from "react";
import Image from "next/image";

interface SidebarProps {
  activeTab: string;
  onSelectTab: (tab: string) => void;
  isOpenOnMobile: boolean;
  onCloseMobile: () => void;
}

export default function Sidebar({
  activeTab,
  onSelectTab,
  isOpenOnMobile,
  onCloseMobile,
}: SidebarProps) {
  return (
    <>
      {/* Mobile Backdrop */}
      {isOpenOnMobile && (
        <div
          className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs z-30 md:hidden transition-opacity"
          onClick={onCloseMobile}
        />
      )}

      {/* Sidebar Container */}
      <aside
        id="app-sidebar"
        className={`fixed left-0 top-16 bottom-0 w-64 bg-white border-r border-slate-200 z-40 transition-transform duration-300 ease-in-out flex flex-col justify-between py-5 px-3 ${
          isOpenOnMobile ? "translate-x-0" : "-translate-x-full md:translate-x-0"
        }`}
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
              onClick={() => {
                onSelectTab("tong-quan");
                onCloseMobile();
              }}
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
              onClick={() => {
                onSelectTab("danh-sach-vi-pham");
                onCloseMobile();
              }}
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
              <span className="px-2 py-0.5 text-xs font-bold rounded-full bg-amber-100 text-amber-800 border border-amber-200">
                1
              </span>
            </button>

            {/* 3. Lịch sử giải trình */}
            <button
              type="button"
              onClick={() => {
                onSelectTab("lich-su-giai-trinh");
                onCloseMobile();
              }}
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
              <span className="px-2 py-0.5 text-[11px] font-bold rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200">
                14/14
              </span>
            </button>

            {/* 4. Trợ lý AI Manucian (Icon chatbot logo_chat.png có background) */}
            <button
              type="button"
              onClick={() => {
                onSelectTab("tro-ly-ai-manucian");
                onCloseMobile();
              }}
              className={`w-full flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-all group ${
                activeTab === "tro-ly-ai-manucian"
                  ? "bg-[#59c1c7] text-[#004d50] shadow-sm font-bold"
                  : "text-slate-600 hover:text-slate-900 hover:bg-slate-100 font-medium"
              }`}
            >
              <div className="flex items-center gap-3">
                {/* Chatbot icon with custom gradient background */}
                <div className="w-7 h-7 rounded-lg chatbot-avatar-bg p-0.5 flex items-center justify-center shrink-0 shadow-xs group-hover:scale-105 transition-transform">
                  <img
                    src="/logo_chat.png"
                    alt="AI Manucian"
                    className="w-full h-full object-contain rounded-md"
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
          <div className="p-3 bg-gradient-to-br from-teal-50/70 to-cyan-50/40 rounded-xl border border-teal-200/60">
            <div className="flex items-center justify-between mb-1">
              <span className="text-[11px] font-bold text-teal-800 flex items-center gap-1">
                <span className="material-symbols-outlined text-[14px]">bolt</span>
                VinFast VF5 Plus
              </span>
              <span className="text-[10px] font-mono font-bold bg-white px-1.5 py-0.5 rounded text-slate-700 border border-slate-200">
                51K-889.20
              </span>
            </div>
            <p className="text-[11px] text-slate-600 leading-tight">
              Đối tác Xanh SM Kim Cương • Đang trực tuyến
            </p>
          </div>

          <div className="px-2 flex items-center justify-between text-[11px] text-slate-400">
            <span>GSM Driver • v2026.2</span>
            <span className="flex items-center gap-1 text-emerald-600 font-semibold">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span> An toàn
            </span>
          </div>
        </div>
      </aside>
    </>
  );
}
