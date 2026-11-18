"use client";

import React from "react";
import { closeScreen, hasNativeBridge } from "../lib/bridge";

interface SuccessModalProps {
  isOpen: boolean;
  receiptId: string;
  onClose: () => void;
}

export default function SuccessModal({ isOpen, receiptId, onClose }: SuccessModalProps) {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs z-[60] flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-md w-full p-6 text-center space-y-4 border border-slate-200 shadow-2xl">
        <div className="w-16 h-16 rounded-full bg-emerald-100 text-emerald-700 flex items-center justify-center mx-auto">
          <span className="material-symbols-outlined text-[36px]">check_circle</span>
        </div>
        <div className="space-y-1">
          <h3 className="text-lg font-extrabold text-slate-900">
            Gửi Hồ Sơ Giải Trình Thành Công!
          </h3>
          {receiptId && (
            <p className="text-xs text-slate-500">
              Mã tiếp nhận: <strong className="text-teal-800">{receiptId}</strong>
            </p>
          )}
        </div>
        <p className="text-xs text-slate-600 leading-relaxed bg-slate-50 p-3 rounded-xl border border-slate-100">
          Hồ sơ đã được gửi và AI đã thẩm định sơ bộ. Chuyên viên kiểm định sẽ xem xét và phản hồi kết quả.
        </p>
        <div className="pt-2">
          <button
            type="button"
            onClick={() => {
              onClose();
              if (hasNativeBridge()) closeScreen(); // trong WebView: đóng màn hình, app native quay về
            }}
            className="w-full py-2.5 rounded-xl bg-[#00696e] hover:bg-[#004f53] text-white font-bold text-xs shadow-sm transition-all"
          >
            Xác nhận &amp; Về màn hình chính
          </button>
        </div>
      </div>
    </div>
  );
}
