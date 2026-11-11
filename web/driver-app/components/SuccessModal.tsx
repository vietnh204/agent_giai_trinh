"use client";

import React from "react";

interface SuccessModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export default function SuccessModal({ isOpen, onClose }: SuccessModalProps) {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-md w-full p-6 text-center space-y-4 border border-slate-200 shadow-2xl">
        <div className="w-16 h-16 rounded-full bg-emerald-100 text-emerald-700 flex items-center justify-center mx-auto">
          <span className="material-symbols-outlined text-[36px]">check_circle</span>
        </div>
        <div className="space-y-1">
          <h3 className="text-lg font-extrabold text-slate-900">
            Gửi Hồ Sơ Giải Trình Thành Công!
          </h3>
          <p className="text-xs text-slate-500">
            Mã tiếp nhận: <strong className="text-teal-800">REC-2026-99120</strong>
          </p>
        </div>
        <p className="text-xs text-slate-600 leading-relaxed bg-slate-50 p-3 rounded-xl border border-slate-100">
          Hồ sơ đã được gửi đến Hội đồng Thẩm duyệt GSM. Với minh chứng vé xe và video dashcam, cam kết phản hồi trong <strong>24 giờ làm việc</strong>. Quyền lợi và tiền thưởng của bạn được bảo toàn 100%.
        </p>
        <div className="pt-2">
          <button
            type="button"
            onClick={onClose}
            className="w-full py-2.5 rounded-xl bg-[#00696e] hover:bg-[#004f53] text-white font-bold text-xs shadow-sm transition-all"
          >
            Xác nhận &amp; Về màn hình chính
          </button>
        </div>
      </div>
    </div>
  );
}
