"use client";

import React from "react";
import type { SessionUser } from "@/lib/types";

interface HeaderProps {
  user: SessionUser;
  actionCount: number;
  onNavigateTab: (tab: string) => void;
  onLogout: () => void;
}

export default function Header({ user, actionCount, onNavigateTab, onLogout }: HeaderProps) {
  return (
    <header className="fixed top-0 left-0 right-0 h-16 bg-white/95 backdrop-blur-md border-b border-slate-200 z-50 px-4 lg:px-6 flex items-center justify-between shadow-[0_1px_6px_rgba(0,0,0,0.03)]">
      {/* Left: GSM Brand Logo & Title (Không còn nút menu hamburger trên mobile) */}
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => onNavigateTab("tong-quan")}
          className="flex items-center gap-2.5 group text-left"
        >
          <div className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
            <img
              src="/logo_app.png"
              alt="GSM Driver App"
              className="w-full h-full object-contain"
            />
          </div>
          <div className="flex flex-col">
            <div className="flex items-center gap-1.5">
              <span className="text-[18px] sm:text-[20px] font-extrabold tracking-tight text-[#00696e]">GSM</span>
              <span className="text-[18px] sm:text-[20px] font-bold tracking-tight text-slate-800">Driver App</span>
            </div>
          </div>
        </button>

        <span className="hidden xl:inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#dff5f6] text-[#004d50] font-bold text-xs border border-[#b8e8eb] ml-2">
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
          Cổng Hỗ Trợ &amp; Giải Trình
        </span>
      </div>

      {/* Right Controls: Hotline, Notification & Driver Info */}
      <div className="flex items-center gap-2.5 sm:gap-4">
        <div className="hidden lg:flex items-center gap-2 bg-[#f0fdf4] border border-[#bbf7d0] px-3 py-1 rounded-full text-[#166534] text-xs font-semibold">
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
          <span>Hệ thống tiếp nhận 24/7</span>
        </div>

        <a
          href="tel:19006868"
          className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-slate-50 border border-slate-200 hover:border-teal-300 text-slate-700 hover:text-[#00696e] text-xs font-bold transition-all"
          title="Gọi tổng đài hỗ trợ 24/7"
        >
          <span className="material-symbols-outlined text-[16px] text-teal-600">call</span>
          <span>1900 6868</span>
        </a>

        <button
          type="button"
          aria-label={`Thông báo vi phạm: ${actionCount} hồ sơ cần giải trình`}
          onClick={() => onNavigateTab("danh-sach-vi-pham")}
          className="relative p-2 rounded-xl text-slate-600 hover:bg-slate-100 hover:text-slate-900 transition-colors"
        >
          <span className="material-symbols-outlined text-[22px]">notifications</span>
          {actionCount > 0 && (
            <span className="absolute top-1.5 right-1.5 w-4 h-4 rounded-full bg-amber-500 text-white text-[10px] font-bold flex items-center justify-center">
              {actionCount}
            </span>
          )}
        </button>

        <div className="flex items-center gap-2.5 pl-2 py-1 pr-1 bg-slate-50 border border-slate-200 rounded-full shadow-xs">
          <span className="w-8 h-8 rounded-full bg-teal-50 text-[#00696e] border border-slate-200 flex items-center justify-center">
            <span className="material-symbols-outlined text-[20px]">person</span>
          </span>
          <div className="hidden sm:flex flex-col text-left text-xs leading-tight">
            <span className="font-bold text-slate-800">{user.display_name}</span>
            <span className="text-teal-700 font-semibold text-[11px]">ID: {user.user_ref}</span>
          </div>
          <button
            type="button"
            onClick={onLogout}
            title="Đăng xuất"
            aria-label="Đăng xuất"
            className="p-1.5 rounded-full text-slate-500 hover:bg-slate-200 hover:text-slate-900"
          >
            <span className="material-symbols-outlined text-[18px]">logout</span>
          </button>
        </div>
      </div>
    </header>
  );
}
