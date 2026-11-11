"use client";

import React from "react";

interface FloatingChatbotProps {
  onClick: () => void;
}

export default function FloatingChatbot({ onClick }: FloatingChatbotProps) {
  return (
    <div className="fixed bottom-20 md:bottom-6 right-4 sm:right-6 z-40">
      <button
        type="button"
        onClick={onClick}
        className="group relative flex items-center gap-2.5 pl-2 pr-4 py-2 rounded-full text-white font-bold text-xs sm:text-sm bg-gradient-to-r from-[#00696e] to-[#004f53] hover:from-[#004f53] hover:to-[#00696e] shadow-gsm-elevated hover:shadow-gsm-glow transition-all duration-300 border border-white/20 hover:scale-105 active:scale-95"
        title="Mở Trợ lý AI Manucian"
      >
        {/* Icon chatbot logo_chat.png có background viền tròn nổi bật */}
        <div className="w-9 h-9 sm:w-10 sm:h-10 rounded-full chatbot-avatar-bg p-1 flex items-center justify-center shrink-0 shadow-sm border border-white/30">
          <img
            src="/logo_chat.png"
            alt="Trợ lý AI Manucian"
            className="w-full h-full object-contain rounded-full"
          />
        </div>
        <div className="flex flex-col text-left">
          <span className="text-[12px] sm:text-[13px] font-bold text-white tracking-tight leading-tight">
            Trợ lý AI Manucian
          </span>
          <span className="text-[10px] text-teal-200 font-medium leading-none">
            Hỗ trợ giải trình 24/7
          </span>
        </div>
        <span className="w-2.5 h-2.5 rounded-full bg-emerald-400 border-2 border-white animate-pulse"></span>
      </button>
    </div>
  );
}
