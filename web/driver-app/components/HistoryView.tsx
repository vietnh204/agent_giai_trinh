"use client";

import React from "react";

export default function HistoryView() {
  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-extrabold text-slate-900 tracking-tight flex items-center gap-2">
            <span className="material-symbols-outlined text-[#00696e]">fact_check</span>
            Lịch Sử Giải Trình &amp; Bảo Vệ Quyền Lợi
          </h2>
          <p className="text-xs text-slate-500">
            Theo dõi toàn bộ các hồ sơ đã nộp và quyết định phê duyệt từ Hội đồng Thẩm duyệt GSM
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="px-3 py-1.5 rounded-xl bg-emerald-100 text-emerald-800 font-bold text-xs flex items-center gap-1.5 border border-emerald-200">
            <span className="material-symbols-outlined text-[16px]">verified</span>
            14/14 Hồ sơ được chấp thuận (100%)
          </span>
        </div>
      </div>

      <div className="space-y-4">
        {/* Case 1: VIO-2026-089 */}
        <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2 border-b border-slate-100">
            <div className="flex items-center gap-3">
              <span className="w-9 h-9 rounded-full bg-emerald-100 text-emerald-700 flex items-center justify-center font-bold">
                <span className="material-symbols-outlined text-[20px]">check_circle</span>
              </span>
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-bold text-slate-900 text-sm sm:text-base">
                    Hồ sơ: #VIO-2026-089
                  </span>
                  <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-emerald-100 text-emerald-800">
                    Chấp thuận miễn phạt 100%
                  </span>
                </div>
                <span className="text-xs text-slate-500">
                  Sự cố: Lệch lộ trình khách hẹn • Chuyến #BK-81190 • 28/10/2026
                </span>
              </div>
            </div>
            <span className="text-xs font-semibold text-slate-400">Phê duyệt: 29/10/2026</span>
          </div>

          {/* Stepper */}
          <div className="py-2">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-600 relative">
              <div className="flex items-center gap-1.5 text-emerald-700">
                <span className="w-5 h-5 rounded-full bg-emerald-600 text-white flex items-center justify-center text-[10px] font-bold">
                  ✓
                </span>
                <span>Gửi hồ sơ</span>
              </div>
              <div className="flex-1 h-0.5 bg-emerald-400 mx-2"></div>
              <div className="flex items-center gap-1.5 text-emerald-700">
                <span className="w-5 h-5 rounded-full bg-emerald-600 text-white flex items-center justify-center text-[10px] font-bold">
                  ✓
                </span>
                <span>AI Đối soát</span>
              </div>
              <div className="flex-1 h-0.5 bg-emerald-400 mx-2"></div>
              <div className="flex items-center gap-1.5 text-emerald-700">
                <span className="w-5 h-5 rounded-full bg-emerald-600 text-white flex items-center justify-center text-[10px] font-bold">
                  ✓
                </span>
                <span>Chuyên viên duyệt</span>
              </div>
              <div className="flex-1 h-0.5 bg-emerald-400 mx-2"></div>
              <div className="flex items-center gap-1.5 text-emerald-700">
                <span className="w-5 h-5 rounded-full bg-emerald-600 text-white flex items-center justify-center text-[10px] font-bold">
                  ✓
                </span>
                <span>Bảo toàn thưởng</span>
              </div>
            </div>
          </div>

          <div className="p-3 bg-slate-50 rounded-xl text-xs space-y-1">
            <span className="font-bold text-slate-800">Quyết định của Hội đồng:</span>
            <p className="text-slate-600">
              Xác thực khách hàng yêu cầu đổi điểm trả qua tin nhắn ứng dụng. Áp dụng Điều 6.1 Quy chế phục vụ hành khách GSM. Bảo toàn toàn bộ điểm tin cậy và thưởng chuyến đi.
            </p>
          </div>
        </div>

        {/* Case 2: VIO-2026-064 */}
        <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2 border-b border-slate-100">
            <div className="flex items-center gap-3">
              <span className="w-9 h-9 rounded-full bg-emerald-100 text-emerald-700 flex items-center justify-center font-bold">
                <span className="material-symbols-outlined text-[20px]">check_circle</span>
              </span>
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-bold text-slate-900 text-sm sm:text-base">
                    Hồ sơ: #VIO-2026-064
                  </span>
                  <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-emerald-100 text-emerald-800">
                    Chấp thuận miễn phạt 100%
                  </span>
                </div>
                <span className="text-xs text-slate-500">
                  Sự cố: Đón trễ 9 phút do ngập triều cường • Chuyến #BK-74921 • 15/10/2026
                </span>
              </div>
            </div>
            <span className="text-xs font-semibold text-slate-400">Phê duyệt: 16/10/2026</span>
          </div>

          <div className="p-3 bg-slate-50 rounded-xl text-xs space-y-1">
            <span className="font-bold text-slate-800">Căn cứ miễn trừ:</span>
            <p className="text-slate-600">
              Hình ảnh đường ngập được xác thực qua telematics cảm biến ngập xe VF5. Bảo toàn 100% quyền lợi.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
