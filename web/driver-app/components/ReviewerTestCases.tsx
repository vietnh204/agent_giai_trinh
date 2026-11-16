"use client";

import React, { useEffect, useState } from "react";
import { FLAG_SOURCE } from "./CaseDetailModal";

interface Driver { user_ref: string; display_name: string; role: string }
interface Spec { flag_reason: string; flag_source: string }

const blank = (): Spec => ({ flag_reason: "", flag_source: "dispatch_desk" });

export default function ReviewerTestCases({ onCreated }: { onCreated: () => void }) {
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [driverRef, setDriverRef] = useState("");
  const [specs, setSpecs] = useState<Spec[]>([blank()]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    fetch("/api/users")
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((u: Driver[]) => {
        const d = u.filter((x) => x.role === "DRIVER");
        setDrivers(d);
        setDriverRef((cur) => cur || d[0]?.user_ref || "");
      })
      .catch(() => setMsg({ ok: false, text: "Không tải được danh sách tài xế. Bạn có thể gõ mã tài xế (vd DEMO_D001) vào ô bên dưới." }));
  }, []);

  const setSpec = (i: number, patch: Partial<Spec>) => setSpecs((s) => s.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  const ready = driverRef.trim() && specs.every((s) => s.flag_reason.trim());

  const create = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await fetch("/api/test-cases", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ driver_ref: driverRef.trim(), cases: specs }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Tạo case test thất bại.");
      setMsg({ ok: true, text: `Đã tạo ${d.created.length} case: ${d.created.join(", ")}. Tài xế có thể vào nộp giải trình.` });
      setSpecs([blank()]);
      onCreated();
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : "Tạo case test thất bại." });
    } finally {
      setBusy(false);
    }
  };

  const field = "mt-1 w-full px-3 rounded-xl bg-surface-container-low text-sm font-normal";

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-extrabold tracking-tight">Tạo case test</h1>
        <p className="text-xs text-slate-600">Nhập nội dung vi phạm giả lập cho tài xế để nộp giải trình. Mọi case mới dùng chung tọa độ (lộ trình, GPS, sự kiện) của case mẫu DEMO_C001.</p>
      </div>
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-4 sm:p-6 space-y-4">
        <label className="block text-xs font-semibold text-slate-700">
          Tài xế (chọn hoặc gõ mã)
          <input list="tc-drivers" value={driverRef} onChange={(e) => setDriverRef(e.target.value)} placeholder="DEMO_D001" className={`${field} h-9`} />
          <datalist id="tc-drivers">
            {drivers.map((d) => <option key={d.user_ref} value={d.user_ref}>{d.display_name}</option>)}
          </datalist>
        </label>

        {specs.map((s, i) => (
          <div key={i} className="rounded-xl border border-slate-200 p-3 space-y-2">
            <div className="flex items-center justify-between text-xs font-bold text-slate-700">
              Case {i + 1}
              {specs.length > 1 && (
                <button type="button" onClick={() => setSpecs((x) => x.filter((_, j) => j !== i))} className="text-red-600 font-semibold">Xóa</button>
              )}
            </div>
            <label className="block text-xs font-semibold text-slate-700">
              Nội dung / lý do gắn cờ
              <textarea rows={2} maxLength={500} value={s.flag_reason} onChange={(e) => setSpec(i, { flag_reason: e.target.value })} placeholder="Vd: Lệch tuyến đường so với lộ trình đăng ký" className={`${field} py-2`} />
            </label>
            <label className="block text-xs font-semibold text-slate-700">
              Nguồn gắn cờ
              <select value={s.flag_source} onChange={(e) => setSpec(i, { flag_source: e.target.value })} className={`${field} h-9`}>
                {Object.entries(FLAG_SOURCE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
          </div>
        ))}

        <div className="flex gap-3">
          {specs.length < 10 && (
            <button type="button" onClick={() => setSpecs((x) => [...x, blank()])} className="h-9 px-4 rounded-xl border border-slate-300 text-sm font-semibold">+ Thêm case</button>
          )}
          <button type="button" onClick={create} disabled={busy || !ready} className="h-9 px-5 rounded-xl bg-primary hover:bg-on-primary-container text-white text-sm font-bold disabled:opacity-50">
            {busy ? "Đang tạo..." : `Tạo ${specs.length} case test`}
          </button>
        </div>
      </div>
      {msg && <p role="status" className={`p-3 rounded-xl text-sm font-semibold ${msg.ok ? "bg-emerald-50 border border-emerald-200 text-emerald-800" : "bg-red-50 border border-red-200 text-red-800"}`}>{msg.text}</p>}
    </div>
  );
}
