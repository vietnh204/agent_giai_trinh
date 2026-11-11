"use client";

import React, { useState } from "react";

interface AppealModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmitSuccess: () => void;
  initialExplanation?: string;
}

export default function AppealModal({
  isOpen,
  onClose,
  onSubmitSuccess,
  initialExplanation = "",
}: AppealModalProps) {
  const [reason, setReason] = useState("tunnel");
  const [explanation, setExplanation] = useState(
    initialExplanation ||
      "Tôi đang thực hiện chuyến xe #BK-99120 đón khách tại tầng hầm B2 Vincom Center Đồng Khởi. Do tầng hầm có kết cấu bê tông dày, sóng GPS bị mất kết nối tạm thời gây ra hiện tượng định vị lệch so với vị trí thực tế trên hành trình."
  );

  if (!isOpen) return null;

  const handleAutoFill = () => {
    setExplanation(
      "Tôi đang thực hiện chuyến xe #BK-99120 đón khách hẹn tại tầng hầm B2 Vincom Center Đồng Khởi. Do kết cấu bê tông tầng hầm kín gây suy hao sóng định vị GPS (cường độ chỉ 12%), phương tiện không sai lộ trình. Kèm theo đây là cuống vé gửi xe khớp khung giờ 14:22 và trích xuất clip camera hành trình xác thực."
    );
  };

  const handleSaveDraft = () => {
    alert("Đã lưu bản nháp giải trình thành công!");
    onClose();
  };

  const handleSubmit = () => {
    onSubmitSuccess();
  };

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs z-50 flex items-center justify-center p-3 sm:p-5 overflow-y-auto">
      <div className="bg-white rounded-2xl max-w-2xl w-full p-5 sm:p-6 shadow-2xl border border-slate-200 space-y-4 my-auto max-h-[95vh] overflow-y-auto">
        {/* Modal Header */}
        <div className="flex items-center justify-between pb-3 border-b border-slate-100">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-teal-50 text-[#00696e] flex items-center justify-center font-bold">
              <span className="material-symbols-outlined text-[22px]">edit_document</span>
            </div>
            <div>
              <h3 className="font-extrabold text-slate-900 text-base sm:text-lg">
                Nộp Hồ Sơ Giải Trình Vi Phạm
              </h3>
              <p className="text-xs text-slate-500">
                Mã vi phạm: <strong className="text-teal-800">#VIO-2026-001</strong> • Chuyến #BK-99120
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-slate-700 p-1.5 rounded-xl hover:bg-slate-100 transition-colors"
          >
            <span className="material-symbols-outlined text-[22px]">close</span>
          </button>
        </div>

        {/* AI Hint */}
        <div className="p-3 bg-[#dff5f6] border border-[#b8e8eb] rounded-xl flex items-center justify-between text-xs text-teal-900">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded-md chatbot-avatar-bg p-0.5 shrink-0 flex items-center justify-center">
              <img
                src="/logo_chat.png"
                alt="AI Manucian"
                className="w-full h-full object-contain rounded-xs"
              />
            </div>
            <span>
              Gợi ý từ AI Manucian: <strong>Áp dụng Mục 4.2 miễn trừ sóng tầng hầm</strong>
            </span>
          </div>
          <button
            type="button"
            onClick={handleAutoFill}
            className="font-bold text-[#00696e] hover:underline whitespace-nowrap"
          >
            Tự động điền
          </button>
        </div>

        {/* Form Body */}
        <div className="space-y-4 text-xs sm:text-sm">
          {/* 1. Reason */}
          <div className="space-y-1.5">
            <label className="font-bold text-slate-800 block">
              1. Lý do giải trình chính <span className="text-red-500">*</span>
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <label
                className={`flex items-start gap-2.5 p-3 rounded-xl border cursor-pointer transition-all ${
                  reason === "tunnel"
                    ? "border-teal-300 bg-teal-50/60"
                    : "border-slate-200 bg-white hover:bg-slate-50"
                }`}
              >
                <input
                  type="radio"
                  name="appeal_reason"
                  value="tunnel"
                  checked={reason === "tunnel"}
                  onChange={() => setReason("tunnel")}
                  className="mt-0.5 text-teal-700 focus:ring-teal-500"
                />
                <div>
                  <span className="font-bold text-slate-900 block text-xs">
                    Mất sóng / nhiễu tín hiệu tầng hầm
                  </span>
                  <span className="text-[11px] text-slate-500">
                    Phù hợp dữ liệu hầm B2 và ngắt kết nối đột ngột
                  </span>
                </div>
              </label>

              <label
                className={`flex items-start gap-2.5 p-3 rounded-xl border cursor-pointer transition-all ${
                  reason === "gps_drift"
                    ? "border-teal-300 bg-teal-50/60"
                    : "border-slate-200 bg-white hover:bg-slate-50"
                }`}
              >
                <input
                  type="radio"
                  name="appeal_reason"
                  value="gps_drift"
                  checked={reason === "gps_drift"}
                  onChange={() => setReason("gps_drift")}
                  className="mt-0.5 text-teal-700 focus:ring-teal-500"
                />
                <div>
                  <span className="font-bold text-slate-900 block text-xs">
                    Lỗi thiết bị định vị (GPS Drift)
                  </span>
                  <span className="text-[11px] text-slate-500">
                    Tọa độ nhảy quãng lớn không tương thích vận tốc
                  </span>
                </div>
              </label>
            </div>
          </div>

          {/* 2. Detailed explanation */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label htmlFor="appeal-detail-text" className="font-bold text-slate-800">
                2. Nội dung giải trình chi tiết <span className="text-red-500">*</span>
              </label>
              <button
                type="button"
                onClick={handleAutoFill}
                className="text-xs font-bold text-teal-700 hover:underline flex items-center gap-1"
              >
                <span className="material-symbols-outlined text-[14px]">auto_fix_high</span> AI Hỗ trợ soạn thảo
              </button>
            </div>
            <textarea
              id="appeal-detail-text"
              rows={4}
              value={explanation}
              onChange={(e) => setExplanation(e.target.value)}
              className="w-full text-xs sm:text-sm rounded-xl border-slate-300 focus:border-[#00696e] focus:ring-[#00696e] p-3 leading-relaxed"
              placeholder="Mô tả cụ thể hoàn cảnh (ví dụ: vào đón khách tầng hầm bê tông, có giữ vé bãi xe...)"
            />
            <div className="flex items-center justify-between text-[11px] text-slate-400">
              <span>Tự động lưu nháp an toàn</span>
              <span>{explanation.length} / 1000 ký tự</span>
            </div>
          </div>

          {/* 3. Attachments */}
          <div className="space-y-2">
            <label className="font-bold text-slate-800 block">
              3. Minh chứng &amp; Tài liệu đính kèm (Vé xe / Dashcam) <span className="text-red-500">*</span>
            </label>
            <div className="border-2 border-dashed border-slate-300 hover:border-teal-400 rounded-xl p-4 text-center cursor-pointer hover:bg-slate-50 transition-colors">
              <span className="material-symbols-outlined text-[32px] text-teal-600">cloud_upload</span>
              <div className="text-xs font-bold text-slate-800 mt-1">
                Kéo thả hoặc bấm để chọn ảnh vé xe / video dashcam
              </div>
              <div className="text-[11px] text-slate-400">Hỗ trợ JPG, PNG, MP4 (Tối đa 25MB)</div>
            </div>

            <div className="space-y-2 pt-1">
              <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-3 text-xs">
                <div className="flex items-center gap-2.5 truncate">
                  <span className="material-symbols-outlined text-teal-600">image</span>
                  <span className="font-medium text-slate-800 truncate">
                    Cuong_ve_xe_B2_Vincom_DongKhoi.jpg (2.4 MB)
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-bold text-[10px] shrink-0">
                    AI Đã khớp giờ
                  </span>
                </div>
                <button type="button" className="text-slate-400 hover:text-red-500">
                  <span className="material-symbols-outlined text-[18px]">delete</span>
                </button>
              </div>

              <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-3 text-xs">
                <div className="flex items-center gap-2.5 truncate">
                  <span className="material-symbols-outlined text-teal-600">movie</span>
                  <span className="font-medium text-slate-800 truncate">
                    Dashcam_doan_xuong_ham_B2.mp4 (18.2 MB)
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-slate-200 text-slate-700 font-bold text-[10px] shrink-0">
                    Đã tải lên
                  </span>
                </div>
                <button type="button" className="text-slate-400 hover:text-red-500">
                  <span className="material-symbols-outlined text-[18px]">delete</span>
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Modal Footer */}
        <div className="flex flex-col-reverse sm:flex-row items-center justify-between gap-2.5 pt-3 border-t border-slate-100">
          <button
            type="button"
            onClick={onClose}
            className="w-full sm:w-auto px-4 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-xl transition-colors"
          >
            Hủy bỏ
          </button>
          <div className="flex items-center gap-2 w-full sm:w-auto">
            <button
              type="button"
              onClick={handleSaveDraft}
              className="flex-1 sm:flex-none px-4 py-2.5 text-xs font-bold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-xl transition-colors"
            >
              Lưu bản nháp
            </button>
            <button
              type="button"
              onClick={handleSubmit}
              className="flex-1 sm:flex-none px-5 py-2.5 text-xs font-bold text-white bg-[#00696e] hover:bg-[#004f53] rounded-xl shadow-sm transition-all flex items-center justify-center gap-1.5"
            >
              <span>Gửi hồ sơ ngay</span>
              <span className="material-symbols-outlined text-[16px]">send</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
