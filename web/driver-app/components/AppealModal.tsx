"use client";

import React, { useState, useEffect } from "react";

interface AppealModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmitSuccess: (explanationId: string) => void;
  caseId: string;
}

interface EvidenceItem {
  evidence_id: string;
  storage_ref: string;
  mime_type: string;
  size_bytes: number;
}

const REASONS = [
  { id: "tunnel", label: "Mất sóng GPS", hint: "Khu vực che chắn, hầm, mất tín hiệu định vị" },
  { id: "destination", label: "Khách yêu cầu đổi điểm trả", hint: "Có trao đổi hoặc tin nhắn đồng thuận từ khách" },
  { id: "breakdown", label: "Xe hỏng đột xuất / Cứu hộ", hint: "Có hóa đơn gara hoặc xác nhận điều phối" },
  { id: "other", label: "Yếu tố ngoại cảnh khác", hint: "Ngập đường, tắc đường bất khả kháng" },
];

const formatSize = (bytes: number) =>
  bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;

export default function AppealModal({
  isOpen,
  onClose,
  onSubmitSuccess,
  caseId,
}: AppealModalProps) {
  const [tripId, setTripId] = useState("");
  const [caseReason, setCaseReason] = useState("");
  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);
  const [reason, setReason] = useState("tunnel");
  const [explanation, setExplanation] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Only load when opened; assess=false so the modal never waits on the AI.
  useEffect(() => {
    if (!isOpen || !caseId) return;
    setError(null);
    setTripId("");
    setCaseReason("");
    setEvidence([]);
    fetch(`/api/cases/${caseId}?assess=false`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!data) return;
        setTripId(data.trip?.trip_id || data.case?.trip_id || "");
        setCaseReason(data.case?.flag_reason || "");
        setEvidence(Array.isArray(data.evidence) ? data.evidence : []);
        if (data.explanation?.text) setExplanation(data.explanation.text);
      })
      .catch(() => setError("Không tải được chi tiết hồ sơ."));
  }, [isOpen, caseId]);

  if (!isOpen) return null;

  const handleUpload = async (files: FileList | null) => {
    if (!files?.length) return;
    setIsUploading(true);
    setError(null);
    for (const file of Array.from(files)) {
      const body = new FormData();
      body.append("file", file);
      try {
        const res = await fetch(`/api/cases/${caseId}/evidence`, { method: "POST", body });
        const data = await res.json().catch(() => null);
        if (!res.ok) {
          setError(`${file.name}: ${typeof data?.detail === "string" ? data.detail : "Tải lên thất bại."}`);
          continue;
        }
        setEvidence((prev) => [...prev, data]);
      } catch {
        setError("Không kết nối được máy chủ, tệp chưa được tải lên.");
      }
    }
    setIsUploading(false);
  };

  const handleSubmit = async () => {
    setIsSubmitting(true);
    setError(null);
    try {
      const res = await fetch(`/api/cases/${caseId}/appeal`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          explanation,
          reason_type: reason,
          evidence_ids: evidence.map((e) => e.evidence_id),
        }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        setError(typeof data?.detail === "string" ? data.detail : "Gửi hồ sơ thất bại.");
        return;
      }
      onSubmitSuccess(data?.explanation_id || "");
    } catch {
      setError("Không kết nối được máy chủ, hồ sơ chưa được gửi.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs z-[60] flex items-center justify-center p-3 sm:p-5 overflow-y-auto">
      <div className="bg-white rounded-2xl max-w-2xl w-full p-5 sm:p-6 shadow-2xl border border-slate-200 space-y-4 my-auto max-h-[calc(100dvh-6rem)] md:max-h-[95vh] overflow-y-auto">
        {/* Modal Header */}
        <div className="flex items-center justify-between pb-3 border-b border-slate-100">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-teal-50 text-[#00696e] flex items-center justify-center font-bold">
              <span className="material-symbols-outlined text-[22px]">edit_document</span>
            </div>
            <div>
              <h3 className="font-extrabold text-slate-900 text-base sm:text-lg">Nộp Hồ Sơ Giải Trình Vi Phạm</h3>
              <div className="flex items-center gap-2 mt-0.5">
                <span className="text-xs text-slate-500">
                  Mã hồ sơ: <strong className="text-teal-800">#{caseId}</strong>
                </span>
                {tripId && <span className="text-xs text-slate-400">• Chuyến #{tripId}</span>}
              </div>
              {caseReason && <p className="text-xs text-slate-500 mt-0.5">{caseReason}</p>}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng"
            className="text-slate-400 hover:text-slate-700 p-1.5 rounded-xl hover:bg-slate-100 transition-colors"
          >
            <span className="material-symbols-outlined text-[22px]">close</span>
          </button>
        </div>

        {/* Form Body */}
        <div className="space-y-4 text-xs sm:text-sm">
          {/* 1. Reason Selection */}
          <fieldset className="space-y-1.5">
            <legend className="font-bold text-slate-800 block">
              1. Lý do giải trình chính <span className="text-red-500">*</span>
            </legend>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {REASONS.map((r) => (
                <label
                  key={r.id}
                  className={`flex items-start gap-2.5 p-3 rounded-xl border cursor-pointer transition-all ${
                    reason === r.id ? "border-teal-300 bg-teal-50/60" : "border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  <input
                    type="radio"
                    name="appeal_reason"
                    value={r.id}
                    checked={reason === r.id}
                    onChange={() => setReason(r.id)}
                    className="mt-0.5 text-[#00696e] focus:ring-[#00696e]"
                  />
                  <div>
                    <span className="font-bold text-slate-900 block text-xs sm:text-sm">{r.label}</span>
                    <span className="text-[11px] text-slate-500 block leading-tight">{r.hint}</span>
                  </div>
                </label>
              ))}
            </div>
          </fieldset>

          {/* 2. Detailed Explanation */}
          <div className="space-y-1.5">
            <label htmlFor="appeal-explanation" className="font-bold text-slate-800">
              2. Nội dung giải trình chi tiết <span className="text-red-500">*</span>
            </label>
            <textarea
              id="appeal-explanation"
              rows={4}
              maxLength={1000}
              value={explanation}
              onChange={(e) => setExplanation(e.target.value)}
              className="w-full text-xs sm:text-sm rounded-xl border-slate-300 focus:border-[#00696e] focus:ring-[#00696e] p-3 leading-relaxed border"
              placeholder="Mô tả cụ thể hoàn cảnh xảy ra sự việc và bằng chứng bạn có"
            />
            <div className="flex items-center justify-end text-[11px] text-slate-400">
              <span>{explanation.length} / 1000 ký tự</span>
            </div>
          </div>

          {/* 3. Evidence on file for this case */}
          <div className="space-y-2">
            <span className="font-bold text-slate-800 block">3. Bằng chứng đính kèm (ảnh / PDF, tối đa 10 MB mỗi tệp)</span>
            <label className="flex items-center justify-center gap-2 p-3 rounded-xl border-2 border-dashed border-slate-300 text-[#00696e] font-semibold text-xs cursor-pointer hover:bg-teal-50/50">
              <span className="material-symbols-outlined text-[18px]">upload_file</span>
              <span>{isUploading ? "Đang tải lên..." : "Chọn ảnh hoặc tệp để tải lên"}</span>
              <input
                type="file"
                multiple
                accept="image/png,image/jpeg,image/webp,application/pdf"
                disabled={isUploading}
                className="hidden"
                onChange={(e) => {
                  handleUpload(e.target.files);
                  e.target.value = "";
                }}
              />
            </label>
            {evidence.length === 0 ? (
              <p className="text-xs text-slate-500">Hồ sơ chưa có bằng chứng đính kèm.</p>
            ) : (
              <ul className="space-y-2">
                {evidence.map((ev) => (
                  <li
                    key={ev.evidence_id}
                    className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center gap-2.5 text-xs"
                  >
                    <span className="material-symbols-outlined text-teal-600">
                      {ev.mime_type.startsWith("image/") ? "image" : "description"}
                    </span>
                    <span className="font-medium text-slate-800 truncate">{ev.storage_ref}</span>
                    <span className="text-slate-400 shrink-0">({formatSize(ev.size_bytes)})</span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {error && (
            <p role="alert" className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-800 text-xs font-semibold">
              {error}
            </p>
          )}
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
          <button
            type="button"
            onClick={handleSubmit}
            disabled={isSubmitting || explanation.trim().length < 10}
            className="w-full sm:w-auto px-5 py-2.5 text-xs font-bold text-white bg-[#00696e] hover:bg-[#004f53] rounded-xl shadow-sm transition-all flex items-center justify-center gap-1.5 disabled:opacity-50"
          >
            <span>{isSubmitting ? "Đang gửi..." : "Gửi hồ sơ ngay"}</span>
            <span className="material-symbols-outlined text-[16px]">send</span>
          </button>
        </div>
      </div>
    </div>
  );
}
