"use client";

import React, { useState } from "react";

interface ViolationsViewProps {
  onOpenAppealModal: (caseId: string) => void;
  onAskAi: (caseId: string) => void;
}

export default function ViolationsView({
  onOpenAppealModal,
  onAskAi,
}: ViolationsViewProps) {
  const [filter, setFilter] = useState<string>("all");
  const [searchTerm, setSearchTerm] = useState<string>("");

  return (
    <div className="space-y-5">
      {/* Title & Action */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-extrabold text-slate-900 tracking-tight flex items-center gap-2">
            <span className="material-symbols-outlined text-[#00696e]">gavel</span>
            Danh Sách Sự Cố &amp; Vi Phạm Cần Xử Lý
          </h2>
          <p className="text-xs text-slate-500">
            Xem xét và giải trình kịp thời để bảo vệ quyền lợi và điểm tin cậy tài xế
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onOpenAppealModal("VIO-2026-001")}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#00696e] hover:bg-[#004f53] text-white text-xs font-bold shadow-sm transition-all"
          >
            <span className="material-symbols-outlined text-[18px]">edit_document</span>
            <span>Nộp giải trình mới</span>
          </button>
        </div>
      </div>

      {/* Filters Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3 bg-white rounded-xl border border-slate-200 shadow-xs">
        <div className="flex items-center gap-1.5 overflow-x-auto text-xs font-semibold">
          {[
            { id: "all", label: "Tất cả (2)" },
            { id: "action", label: "Cần giải trình (1)" },
            { id: "review", label: "Đang xét duyệt (1)" },
            { id: "done", label: "Đã giải quyết" },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setFilter(item.id)}
              className={`px-3 py-1.5 rounded-lg whitespace-nowrap transition-all ${
                filter === item.id
                  ? "bg-[#59c1c7] text-[#004d50] font-bold shadow-xs"
                  : "text-slate-600 hover:text-slate-900 hover:bg-slate-100"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="relative">
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Tìm kiếm mã chuyến, mã vi phạm..."
            className="w-full sm:w-64 pl-8 pr-3 py-1.5 text-xs rounded-lg border border-slate-200 focus:border-[#00696e] focus:ring-[#00696e]"
          />
          <span className="material-symbols-outlined text-[16px] text-slate-400 absolute left-2.5 top-2">
            search
          </span>
        </div>
      </div>

      {/* Violation Cards */}
      <div className="space-y-4">
        {/* Card 1: VIO-2026-001 */}
        {(filter === "all" || filter === "action") && (
          <div className="bg-white border-2 border-amber-300 rounded-2xl p-5 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2.5">
                <span className="w-9 h-9 rounded-xl bg-amber-100 text-amber-800 flex items-center justify-center font-bold text-sm">
                  <span className="material-symbols-outlined text-[20px]">warning</span>
                </span>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-extrabold text-slate-900 text-base">
                      Mã hồ sơ: #VIO-2026-001
                    </span>
                    <span className="px-2 py-0.5 rounded-full text-xs font-bold bg-amber-100 text-amber-800 border border-amber-200">
                      Yêu cầu giải trình
                    </span>
                  </div>
                  <span className="text-xs text-slate-500">
                    Chuyến xe: #BK-99120 • 14:23, 05/11/2026
                  </span>
                </div>
              </div>
              <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-50 text-amber-800 font-bold text-xs border border-amber-200 self-start sm:self-auto">
                <span className="material-symbols-outlined text-[15px]">schedule</span>
                <span>Hạn chót: Còn 37 giờ 45 phút</span>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs sm:text-sm">
              <div className="space-y-1">
                <span className="text-slate-400 text-xs block">Lý do nghi vấn hệ thống</span>
                <p className="font-bold text-slate-800">Trôi định vị GPS tầng hầm (12% SNR)</p>
                <p className="text-xs text-slate-500">
                  Khoảng ngắt kết nối kéo dài 11 phút tại Hầm B2 Vincom Center Đồng Khởi.
                </p>
              </div>
              <div className="space-y-1">
                <span className="text-slate-400 text-xs block">Tuyến hành trình ghi nhận</span>
                <p className="font-semibold text-slate-800">Vincom Đồng Khởi → KĐT Sala, Q2</p>
                <p className="text-xs text-slate-500">
                  Xe dừng tại điểm đón hầm B2 đón khách hẹn trước.
                </p>
              </div>
              <div className="space-y-1">
                <span className="text-slate-400 text-xs block">Tác động tài khoản</span>
                <p className="font-bold text-emerald-700 flex items-center gap-1">
                  <span className="material-symbols-outlined text-[16px]">shield</span>
                  Chưa trừ điểm • Đang bảo toàn thưởng
                </p>
                <p className="text-xs text-slate-500">
                  Cung cấp vé bãi xe hoặc dashcam để được miễn trừ 100%.
                </p>
              </div>
            </div>

            {/* AI Insight Box with logo_chat.png background */}
            <div className="p-3.5 bg-[#dff5f6]/70 rounded-xl border border-[#b8e8eb] flex items-start gap-3">
              <div className="w-8 h-8 rounded-lg chatbot-avatar-bg p-0.5 shrink-0 flex items-center justify-center">
                <img
                  src="/logo_chat.png"
                  alt="AI Manucian"
                  className="w-full h-full object-contain rounded-md"
                />
              </div>
              <div className="flex-1 text-xs">
                <span className="font-bold text-[#004d50] block">AI Manucian phân tích:</span>
                <p className="text-slate-700 mt-0.5">
                  Trường hợp này thuộc diện miễn trừ trực tiếp theo <strong>Mục 4.2 Quy chế GSM</strong> (suy hao tín hiệu kết cấu bê tông hầm). Bạn chỉ cần chụp ảnh cuống vé xe hầm B2 là hồ sơ sẽ được duyệt tự động.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
              <span className="text-xs text-slate-500">
                Chứng cứ đề xuất: <strong>Cuống vé gửi xe</strong> hoặc <strong>Clip Camera hành trình</strong>
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => onAskAi("VIO-2026-001")}
                  className="px-3.5 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold transition-all flex items-center gap-1.5"
                >
                  <span className="material-symbols-outlined text-[16px] text-teal-700">smart_toy</span>
                  <span>Nhờ AI soạn mẫu</span>
                </button>
                <button
                  type="button"
                  onClick={() => onOpenAppealModal("VIO-2026-001")}
                  className="px-4 py-2 rounded-xl bg-[#00696e] hover:bg-[#004f53] text-white text-xs font-bold shadow-sm transition-all flex items-center gap-1.5"
                >
                  <span>Gửi hồ sơ giải trình</span>
                  <span className="material-symbols-outlined text-[16px]">arrow_forward</span>
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Card 2: VIO-2026-002 */}
        {(filter === "all" || filter === "review") && (
          <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2.5">
                <span className="w-9 h-9 rounded-xl bg-sky-100 text-sky-800 flex items-center justify-center font-bold text-sm">
                  <span className="material-symbols-outlined text-[20px]">hourglass_top</span>
                </span>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-extrabold text-slate-900 text-base">
                      Mã hồ sơ: #VIO-2026-002
                    </span>
                    <span className="px-2 py-0.5 rounded-full text-xs font-bold bg-sky-100 text-sky-800 border border-sky-200">
                      Đang thẩm định
                    </span>
                  </div>
                  <span className="text-xs text-slate-500">
                    Chuyến xe: #BK-98840 • 10:15, 04/11/2026
                  </span>
                </div>
              </div>
              <span className="text-xs font-semibold text-slate-500">
                Đã nộp giải trình lúc 11:30 ngày 04/11/2026
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs sm:text-sm">
              <div className="space-y-1">
                <span className="text-slate-400 text-xs block">Lý do nghi vấn</span>
                <p className="font-bold text-slate-800">Lệch lộ trình đề xuất (Tránh ngập)</p>
              </div>
              <div className="space-y-1">
                <span className="text-slate-400 text-xs block">Minh chứng đã gửi</span>
                <p className="font-semibold text-slate-800">Ảnh ngập nước đường Nguyễn Hữu Cảnh</p>
              </div>
              <div className="space-y-1">
                <span className="text-slate-400 text-xs block">Tiến độ thẩm duyệt</span>
                <p className="font-bold text-sky-700">Chuyên viên GSM đang rà soát dữ liệu triều cường</p>
              </div>
            </div>

            <div className="flex items-center justify-between pt-2 text-xs">
              <span className="text-slate-500">Cam kết phản hồi trong 24 giờ làm việc</span>
              <button
                type="button"
                onClick={() => onAskAi("VIO-2026-002")}
                className="text-teal-700 font-bold hover:underline flex items-center gap-1"
              >
                <span>Hỏi AI về hồ sơ này</span>
                <span className="material-symbols-outlined text-[15px]">chevron_right</span>
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
