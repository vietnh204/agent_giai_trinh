"use client";

import React, { useState, useEffect, useRef } from "react";
import { hasNativeBridge, nativePhoto } from "../lib/bridge";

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
  // Lý do xổ xuống theo loại vi phạm của hồ sơ (backend/violation_catalog.json); thiếu thì dùng danh sách chung REASONS.
  const [catalogReasons, setCatalogReasons] = useState<{ id: string; label: string }[]>([]);
  const [explanation, setExplanation] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  // Tệp đang tải hoặc lỗi; giữ File để "Thử lại" không phải chọn lại. Server dedupe theo nội dung nên gửi lại không tạo bản trùng.
  const [uploads, setUploads] = useState<{ key: string; file: File; state: "uploading" | "failed"; msg?: string }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const submitting = useRef(false);
  const isUploading = uploads.some((u) => u.state === "uploading");
  const hasFailed = uploads.some((u) => u.state === "failed");

  // Only load when opened; assess=false so the modal never waits on the AI.
  useEffect(() => {
    if (!isOpen || !caseId) return;
    setError(null);
    setTripId("");
    setCaseReason("");
    setEvidence([]);
    setCatalogReasons([]);
    fetch(`/api/cases/${caseId}?assess=false`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!data) return;
        setTripId(data.trip?.trip_id || data.case?.trip_id || "");
        setCaseReason(data.case?.flag_reason || "");
        const vt = data.case?.violation_type;
        if (vt) {
          fetch("/api/violation-catalog")
            .then((r) => (r.ok ? r.json() : null))
            .then((cat) => {
              const list = cat?.[vt]?.reasons;
              if (Array.isArray(list) && list.length) {
                setCatalogReasons(list);
                setReason(list[0].id);
              }
            })
            .catch(() => {}); // lỗi tải danh mục: giữ danh sách lý do chung
        }
        setEvidence(Array.isArray(data.evidence) ? data.evidence : []);
        if (data.explanation?.text) setExplanation(data.explanation.text);
      })
      .catch(() => setError("Không tải được chi tiết hồ sơ."));
  }, [isOpen, caseId]);

  if (!isOpen) return null;

  const uploadOne = async (key: string, file: File) => {
    setUploads((p) => p.map((u) => (u.key === key ? { ...u, state: "uploading", msg: undefined } : u)));
    const fail = (msg: string) => setUploads((p) => p.map((u) => (u.key === key ? { ...u, state: "failed", msg } : u)));
    const body = new FormData();
    body.append("file", file);
    try {
      const res = await fetch(`/api/cases/${caseId}/evidence`, { method: "POST", body });
      const data = await res.json().catch(() => null);
      if (!res.ok) return fail(typeof data?.detail === "string" ? data.detail : "Tải lên thất bại.");
      setUploads((p) => p.filter((u) => u.key !== key));
      setEvidence((prev) => (prev.some((e) => e.evidence_id === data.evidence_id) ? prev : [...prev, data]));
    } catch {
      fail("Mất kết nối, tệp chưa được tải lên.");
    }
  };

  const addFiles = (files: File[]) => {
    const items = files.map((file) => ({ key: `${Date.now()}-${Math.random()}`, file, state: "uploading" as const }));
    setError(null);
    setUploads((p) => [...p, ...items]);
    items.forEach((i) => uploadOne(i.key, i.file));
  };

  const fromNative = async (action: "takePhoto" | "pickPhoto") => {
    const { file, uploadedEvidence, error: err } = await nativePhoto(action, caseId);
    if (err) setError(err);
    if (uploadedEvidence) {
      setEvidence((prev) =>
        prev.some((e) => e.evidence_id === uploadedEvidence.evidence_id) ? prev : [...prev, uploadedEvidence]
      );
    }
    if (file) addFiles([file]);
  };

  const removeEvidence = async (id: string) => {
    if (!window.confirm("Xóa bằng chứng này khỏi hồ sơ?")) return;
    setError(null);
    try {
      const res = await fetch(`/api/cases/${caseId}/evidence/${id}`, { method: "DELETE" });
      const data = await res.json().catch(() => null);
      if (!res.ok) return setError(typeof data?.detail === "string" ? data.detail : "Xóa bằng chứng thất bại.");
      setEvidence((prev) => prev.filter((e) => e.evidence_id !== id));
    } catch {
      setError("Mất kết nối, bằng chứng chưa được xóa.");
    }
  };

  const handleSubmit = async () => {
    if (submitting.current) return; // chống bấm đúp trước khi state kịp cập nhật
    submitting.current = true;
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
      submitting.current = false;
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
              <h3 className="font-extrabold text-slate-900 text-base sm:text-lg">Nộp hồ sơ giải trình vi phạm</h3>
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
            {catalogReasons.length > 0 ? (
              <select
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl border border-slate-200 bg-white text-xs sm:text-sm font-semibold text-slate-900"
              >
                {catalogReasons.map((r) => (
                  <option key={r.id} value={r.id}>{r.label}</option>
                ))}
              </select>
            ) : (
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
            )}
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
            <div className="grid grid-cols-2 gap-2">
              {[
                { label: "Chụp ảnh", icon: "photo_camera", action: "takePhoto" as const, capture: true },
                { label: "Chọn ảnh / PDF", icon: "upload_file", action: "pickPhoto" as const, capture: false },
              ].map((b) => (
                <label
                  key={b.action}
                  className="flex items-center justify-center gap-2 p-3 rounded-xl border-2 border-dashed border-slate-300 text-[#00696e] font-semibold text-xs cursor-pointer hover:bg-teal-50/50"
                  onClick={(e) => {
                    if (hasNativeBridge()) {
                      e.preventDefault();
                      fromNative(b.action);
                    }
                  }}
                >
                  <span className="material-symbols-outlined text-[18px]">{b.icon}</span>
                  <span>{b.label}</span>
                  <input
                    type="file"
                    multiple={!b.capture}
                    accept={b.capture ? "image/*" : "image/png,image/jpeg,image/webp,application/pdf"}
                    {...(b.capture ? { capture: "environment" as const } : {})}
                    className="hidden"
                    onChange={(e) => {
                      addFiles(Array.from(e.target.files ?? []));
                      e.target.value = "";
                    }}
                  />
                </label>
              ))}
            </div>
            {uploads.map((u) => (
              <div key={u.key} className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 flex items-center gap-2 text-xs">
                <span className="font-medium text-slate-800 truncate flex-1">{u.file.name}</span>
                {u.state === "uploading" ? (
                  <span className="text-slate-500">Đang tải lên...</span>
                ) : (
                  <>
                    <span className="text-red-700 truncate max-w-[40%]">{u.msg}</span>
                    <button type="button" onClick={() => uploadOne(u.key, u.file)} className="font-bold text-[#00696e]">
                      Thử lại
                    </button>
                    <button
                      type="button"
                      onClick={() => setUploads((p) => p.filter((x) => x.key !== u.key))}
                      className="text-slate-500"
                    >
                      Bỏ
                    </button>
                  </>
                )}
              </div>
            ))}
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
                    <button
                      type="button"
                      onClick={() => removeEvidence(ev.evidence_id)}
                      aria-label={`Xóa ${ev.storage_ref}`}
                      title="Xóa bằng chứng đăng nhầm"
                      className="ml-auto shrink-0 p-1 rounded-lg text-red-600 hover:bg-red-50 transition-colors"
                    >
                      <span className="material-symbols-outlined text-[18px]">delete</span>
                    </button>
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
            disabled={isSubmitting || isUploading || hasFailed || explanation.trim().length < 10}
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
