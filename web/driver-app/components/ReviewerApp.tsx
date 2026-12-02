"use client";

import React, { useCallback, useEffect, useState } from "react";
import type { SessionUser } from "@/lib/types";
import { QUEUE_TABS, type ReviewerCase } from "@/lib/reviewer";
import ReviewerDashboard from "@/components/ReviewerDashboard";
import ReviewerQueue from "@/components/ReviewerQueue";
import ReviewerCaseDetail from "@/components/ReviewerCaseDetail";
import ReviewerTestCases from "@/components/ReviewerTestCases";
import ReviewerBenchmark from "@/components/ReviewerBenchmark";
import NotificationCenter from "@/components/NotificationCenter";

type View = "tong-quan" | "hang-doi" | "case-test" | "benchmark";

// Trang đang mở nằm trên URL (?view=&tab=&case=) để F5 giữ nguyên trang thay vì quay về trang chủ.
function readPageFromUrl(): { view: View; queueTab: string; openCaseId: string | null } {
  const p = new URLSearchParams(window.location.search);
  return {
    view: (["hang-doi", "case-test", "benchmark"] as const).find((v) => v === p.get("view")) ?? "tong-quan",
    queueTab: p.get("tab") ?? "pending",
    openCaseId: p.get("case"),
  };
}

export default function ReviewerApp({ user, onLogout }: { user: SessionUser; onLogout: () => void }) {
  // Chỉ mount phía client (sau khi đã đăng nhập), nên đọc window ở đây an toàn.
  const [initial] = useState(readPageFromUrl);
  const [view, setView] = useState<View>(initial.view);
  const [queueTab, setQueueTab] = useState(initial.queueTab);
  const [openCaseId, setOpenCaseId] = useState<string | null>(initial.openCaseId);
  const [cases, setCases] = useState<ReviewerCase[]>([]);
  const [names, setNames] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setLoadError(null);
    fetch("/api/cases?limit=500")
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((d) => setCases(Array.isArray(d.cases) ? d.cases : []))
      .catch(() => setLoadError("Không tải được danh sách hồ sơ. Vui lòng thử lại."))
      .finally(() => setLoading(false));
  }, []);

  // Đang mở hồ sơ thì không cần danh sách: trang chi tiết tự gọi API của hồ sơ.
  useEffect(() => {
    if (!openCaseId) load();
  }, [load, openCaseId]);

  useEffect(() => {
    fetch("/api/users")
      .then((r) => (r.ok ? r.json() : []))
      .then((users: { user_ref: string; display_name: string }[]) =>
        setNames(Object.fromEntries(users.map((u) => [u.user_ref, u.display_name])))
      )
      .catch(() => {});
  }, []);

  useEffect(() => {
    const p = new URLSearchParams();
    if (openCaseId) p.set("case", openCaseId);
    else {
      p.set("view", view);
      if (view === "hang-doi") p.set("tab", queueTab);
    }
    window.history.replaceState(null, "", `?${p}`);
  }, [view, queueTab, openCaseId]);

  const openQueue = (tab: string) => { setQueueTab(tab); setView("hang-doi"); setOpenCaseId(null); };
  const waiting = cases.filter((c) => c.status === "SUBMITTED").length;

  const nav: { id: View; label: string; icon: string; badge?: number }[] = [
    { id: "tong-quan", label: "Tổng quan", icon: "dashboard" },
    { id: "hang-doi", label: "Hàng đợi thẩm định", icon: "assignment_late", badge: waiting },
    { id: "case-test", label: "Tạo case test", icon: "science" },
    { id: "benchmark", label: "Đánh giá mô hình", icon: "monitoring" },
  ];

  return (
    <div className="min-h-screen bg-surface text-on-surface antialiased">
      <header className="fixed top-0 left-0 right-0 h-16 bg-white/95 backdrop-blur-md border-b border-slate-200 z-50 px-4 lg:px-6 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <img src="/logo_app.png" alt="GSM" className="w-10 h-10 object-contain" />
          <div className="leading-tight">
            <span className="text-[18px] font-extrabold tracking-tight text-[#00696e]">GSM</span>{" "}
            <span className="text-[18px] font-bold tracking-tight text-slate-800">Reviewer</span>
            <p className="text-[11px] text-slate-600">Cổng thẩm định giải trình tài xế</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <span className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-secondary-container text-on-secondary-container text-xs font-semibold">
            <span className="w-2 h-2 rounded-full bg-primary animate-pulse"></span>Hệ thống: Trực tuyến
          </span>
          <NotificationCenter userRef={user.user_ref} onOpenCase={setOpenCaseId} onNew={load} />
          <div className="flex items-center gap-2.5 pl-2 py-1 pr-1 bg-slate-50 border border-slate-200 rounded-full">
            <span className="w-8 h-8 rounded-full bg-teal-50 text-[#00696e] border border-slate-200 flex items-center justify-center">
              <span className="material-symbols-outlined text-[20px]">person</span>
            </span>
            <div className="hidden sm:flex flex-col text-xs leading-tight">
              <span className="font-bold text-slate-800">{user.display_name}</span>
              <span className="text-teal-700 font-semibold text-[11px]">Chuyên viên thẩm định</span>
            </div>
            <button type="button" onClick={onLogout} title="Đăng xuất" aria-label="Đăng xuất" className="p-1.5 rounded-full text-slate-600 hover:bg-slate-200">
              <span className="material-symbols-outlined text-[18px]">logout</span>
            </button>
          </div>
        </div>
      </header>

      <aside className="hidden md:flex fixed left-0 top-16 bottom-0 w-72 bg-white border-r border-slate-200 z-40 flex-col py-5 px-3">
        <p className="px-3 pb-2 text-[11px] font-bold text-slate-600 uppercase tracking-wider">Bảng điều khiển</p>
        <nav className="space-y-1.5">
          {nav.map((n) => {
            const active = view === n.id;
            return (
              <button
                key={n.id}
                type="button"
                aria-current={active ? "page" : undefined}
                onClick={() => (n.id === "hang-doi" ? openQueue(queueTab) : (setView(n.id), setOpenCaseId(null)))}
                className={`w-full flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl text-sm transition-all ${active ? "bg-[#59c1c7] text-[#004d50] font-bold shadow-sm" : "text-slate-700 hover:bg-slate-100 font-medium"}`}
              >
                <span className="flex items-center gap-3 whitespace-nowrap"><span className="material-symbols-outlined text-[20px]">{n.icon}</span>{n.label}</span>
                {!!n.badge && <span className="shrink-0 px-2 py-0.5 text-xs font-bold rounded-full bg-amber-100 text-amber-800 border border-amber-200">{n.badge}</span>}
              </button>
            );
          })}
        </nav>
      </aside>

      <nav className="md:hidden fixed bottom-0 left-0 right-0 z-40 bg-white border-t border-slate-200 flex">
        {nav.map((n) => (
          <button key={n.id} type="button" onClick={() => (n.id === "hang-doi" ? openQueue(queueTab) : (setView(n.id), setOpenCaseId(null)))} className={`flex-1 min-w-0 px-1 py-2.5 flex flex-col items-center text-center leading-tight text-[11px] ${view === n.id ? "text-primary font-bold" : "text-slate-600"}`}>
            <span className="material-symbols-outlined text-[22px]">{n.icon}</span>{n.label}
          </button>
        ))}
      </nav>

      <div className="md:pl-72 pt-16 pb-20 md:pb-8">
        <main className="w-full max-w-7xl mx-auto p-3 sm:p-5 lg:p-8 space-y-4">
          {loadError && <p role="alert" className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-800 text-sm font-semibold">{loadError} <button type="button" onClick={load} className="underline font-bold">Thử lại</button></p>}

          {openCaseId ? (
            <ReviewerCaseDetail key={openCaseId} caseId={openCaseId} reviewerName={user.display_name} names={names} onBack={() => setOpenCaseId(null)} onDecided={load} />
          ) : view === "tong-quan" ? (
            <ReviewerDashboard cases={cases} names={names} loading={loading} onOpenQueue={openQueue} onOpenCase={setOpenCaseId} />
          ) : view === "case-test" ? (
            <ReviewerTestCases onCreated={load} />
          ) : view === "benchmark" ? (
            <ReviewerBenchmark />
          ) : (
            <>
              <div>
                <h1 className="text-xl font-extrabold tracking-tight">Hàng đợi thẩm định</h1>
                <p className="text-xs text-slate-600">
                  {QUEUE_TABS.find((t) => t.id === queueTab)?.label ?? "Tất cả hồ sơ"} · Chọn một hồ sơ để đối soát và ra kết luận
                </p>
              </div>
              <ReviewerQueue cases={cases} names={names} initialTab={queueTab} refreshing={loading} onRefresh={load} onOpenCase={setOpenCaseId} />
            </>
          )}
        </main>
      </div>
    </div>
  );
}
