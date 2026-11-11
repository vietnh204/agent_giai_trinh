"use client";

import React from "react";
import Image from "next/image";

interface HeaderProps {
  onToggleMobileMenu: () => void;
  onNavigateTab: (tab: string) => void;
}

export default function Header({ onToggleMobileMenu, onNavigateTab }: HeaderProps) {
  return (
    <header className="fixed top-0 left-0 right-0 h-16 bg-white/95 backdrop-blur-md border-b border-slate-200 z-50 px-4 lg:px-6 flex items-center justify-between shadow-[0_1px_6px_rgba(0,0,0,0.03)]">
      {/* Left: Mobile Menu Button & GSM Brand */}
      <div className="flex items-center gap-3">
        <button
          id="mobile-menu-btn"
          type="button"
          aria-label="Mở menu"
          onClick={onToggleMobileMenu}
          className="md:hidden p-2 rounded-xl text-slate-700 hover:bg-slate-100 focus:outline-none transition-colors"
        >
          <span className="material-symbols-outlined text-[24px]">menu</span>
        </button>

        <button
          type="button"
          onClick={() => onNavigateTab("tong-quan")}
          className="flex items-center gap-2.5 group text-left"
        >
          <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-[#00696e] to-[#59c1c7] flex items-center justify-center text-white shadow-sm group-hover:scale-105 transition-transform">
            <span className="material-symbols-outlined text-[22px]">electric_car</span>
          </div>
          <div className="flex flex-col">
            <div className="flex items-center gap-1.5">
              <span className="text-[18px] sm:text-[20px] font-extrabold tracking-tight text-[#00696e]">GSM</span>
              <span className="text-[18px] sm:text-[20px] font-bold tracking-tight text-slate-800">Driver App</span>
            </div>
            <span className="text-[11px] font-semibold text-slate-400 hidden sm:inline -mt-1">
              Xanh SM Taxi &amp; Xanh Car
            </span>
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
          aria-label="Thông báo vi phạm"
          onClick={() => onNavigateTab("danh-sach-vi-pham")}
          className="relative p-2 rounded-xl text-slate-600 hover:bg-slate-100 hover:text-slate-900 transition-colors"
        >
          <span className="material-symbols-outlined text-[22px]">notifications</span>
          <span className="absolute top-1.5 right-1.5 w-4 h-4 rounded-full bg-amber-500 text-white text-[10px] font-bold flex items-center justify-center">
            1
          </span>
        </button>

        <div className="flex items-center gap-2.5 pl-2 py-1 pr-3 bg-slate-50 border border-slate-200 rounded-full shadow-xs">
          <img
            src="https://lh3.googleusercontent.com/aida-public/AB6AXuBi4ow7EvPY0Qd2QoNl6IyEyN7XtpmQC2bLqd3Hps4N8bDUc3Y-gRYzJl4C6kmd7m-PvUtDoTISUnzvkY8rWrWxx8PfVZQr03HZ0An7xcqjGSXWaHeeAPv3kn_EtEA6iSnPk_epKpLLbvrnBZAKPvaA-9L343BIB3NrhbcHRbNYraP1rovaCbdVwiWZNH_4eeEpYYQ0u8DNidH_bZvNULix5TkiRrGdpw4fr3s5foE"
            alt="Nguyễn Văn Minh"
            className="w-8 h-8 rounded-full object-cover border border-slate-200"
          />
          <div className="hidden sm:flex flex-col text-left text-xs leading-tight">
            <span className="font-bold text-slate-800">Nguyễn Văn Minh</span>
            <span className="text-teal-700 font-semibold text-[11px]">ID: DRV-8829</span>
          </div>
        </div>
      </div>
    </header>
  );
}
