"use client";

import React, { useCallback, useEffect, useState } from "react";
import Header from "@/components/Header";
import Sidebar from "@/components/Sidebar";
import MobileBottomNav from "@/components/MobileBottomNav";
import OverviewView from "@/components/OverviewView";
import ViolationsView from "@/components/ViolationsView";
import HistoryView from "@/components/HistoryView";
import AiManucianView from "@/components/AiManucianView";
import AppealModal from "@/components/AppealModal";
import SuccessModal from "@/components/SuccessModal";
import FloatingChatbot from "@/components/FloatingChatbot";
import LoginView from "@/components/LoginView";
import ReviewerApp from "@/components/ReviewerApp";
import { getHostContext, hasNativeBridge, notifySubmissionCompleted } from "@/lib/bridge";
import type { Overview, SessionUser } from "@/lib/types";

export default function Home() {
  const [user, setUser] = useState<SessionUser | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [activeTab, setActiveTab] = useState<string>("tong-quan");
  const [appealModalOpen, setAppealModalOpen] = useState<boolean>(false);
  const [successModalOpen, setSuccessModalOpen] = useState<boolean>(false);
  const [selectedCaseId, setSelectedCaseId] = useState<string>("");
  const [aiInitialQuery, setAiInitialQuery] = useState<string>("");
  const [receiptId, setReceiptId] = useState<string>("");
  const [casesVersion, setCasesVersion] = useState<number>(0); // tăng sau mỗi lần nộp giải trình để danh sách hồ sơ tải lại

  useEffect(() => {
    fetch("/api/auth/me")
      .then((r) => (r.ok ? r.json() : null))
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setAuthChecked(true));
  }, []);

  const loadOverview = useCallback(() => {
    fetch("/api/overview")
      .then((r) => (r.ok ? r.json() : null))
      .then((data: Overview | null) => {
        setOverview(data);
      })
      .catch(() => setOverview(null));
  }, []);

  useEffect(() => {
    if (user?.role === "DRIVER") loadOverview();
  }, [user, loadOverview]);

  useEffect(() => {
    if (!user || user.role !== "DRIVER" || !hasNativeBridge()) return;
    getHostContext().then((ctx) => {
      if (ctx?.case_id) {
        setSelectedCaseId(ctx.case_id);
        setActiveTab("danh-sach-vi-pham");
      }
    });
  }, [user]);

  const handleLogout = async () => {
    await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    setUser(null);
    setOverview(null);
    setSelectedCaseId("");
  };

  if (!authChecked) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-surface" role="status" aria-label="Đang kiểm tra đăng nhập">
        <div className="w-8 h-8 border-4 border-teal-600 border-t-transparent rounded-full animate-spin"></div>
      </div>
    );
  }
  if (!user) return <LoginView onLoggedIn={setUser} />;
  if (user.role !== "DRIVER") return <ReviewerApp user={user} onLogout={handleLogout} />;

  const handleOpenAppealModal = (caseId: string) => {
    setSelectedCaseId(caseId);
    setAppealModalOpen(true);
  };

  const handleAskAi = (caseId: string) => {
    setSelectedCaseId(caseId);
    setAiInitialQuery(
      `Hồ sơ #${caseId}: Nhờ AI Manucian hướng dẫn cách chuẩn bị bằng chứng và soạn bản giải trình chuẩn nhất.`
    );
    setActiveTab("tro-ly-ai-manucian");
  };

  const handleSubmitSuccess = (explanationId: string) => {
    setReceiptId(explanationId);
    setAppealModalOpen(false);
    setSuccessModalOpen(true);
    if (selectedCaseId && explanationId) {
      void notifySubmissionCompleted(selectedCaseId, explanationId, 1);
    }
    setCasesVersion((n) => n + 1);
    loadOverview();
  };

  const actionCount = overview?.kpi.action_count ?? 0;
  const historyBadge = overview ? `${overview.kpi.approved_count}/${overview.kpi.completed_count}` : "";

  return (
    <div className="min-h-screen flex flex-col bg-surface text-on-surface antialiased">
      <Header
        user={user}
        actionCount={actionCount}
        onNavigateTab={(tab) => setActiveTab(tab)}
        onLogout={handleLogout}
        onNewNotification={() => {
          setCasesVersion((n) => n + 1); // trạng thái hồ sơ vừa đổi: tải lại danh sách và số liệu
          loadOverview();
        }}
      />

      <Sidebar
        activeTab={activeTab}
        onSelectTab={(tab) => setActiveTab(tab)}
        actionCount={actionCount}
        historyBadge={historyBadge}
      />

      <div className="md:pl-72 pt-16 min-h-screen pb-24 md:pb-16 flex-1 flex flex-col">
        <main className="w-full max-w-7xl mx-auto p-3 sm:p-5 lg:p-8 space-y-6 flex-1">
          {activeTab === "tong-quan" && (
            <OverviewView overview={overview} onNavigateTab={(tab) => setActiveTab(tab)} />
          )}

          {activeTab === "danh-sach-vi-pham" && (
            <ViolationsView onOpenAppealModal={handleOpenAppealModal} onAskAi={handleAskAi} reloadKey={casesVersion} />
          )}

          {activeTab === "lich-su-giai-trinh" && <HistoryView />}

          {activeTab === "tro-ly-ai-manucian" && (
            <AiManucianView
              caseId={selectedCaseId}
              userRef={user.user_ref}
              onOpenAppealModal={handleOpenAppealModal}
              onSelectCase={setSelectedCaseId}
              initialQuery={aiInitialQuery}
            />
          )}
        </main>
      </div>

      <MobileBottomNav
        activeTab={activeTab}
        onSelectTab={(tab) => setActiveTab(tab)}
        actionCount={actionCount}
      />

      {activeTab !== "tro-ly-ai-manucian" && (
        <div className="hidden md:block">
          <FloatingChatbot onClick={() => setActiveTab("tro-ly-ai-manucian")} />
        </div>
      )}

      <AppealModal
        isOpen={appealModalOpen}
        onClose={() => setAppealModalOpen(false)}
        onSubmitSuccess={handleSubmitSuccess}
        caseId={selectedCaseId}
      />

      <SuccessModal isOpen={successModalOpen} receiptId={receiptId} onClose={() => setSuccessModalOpen(false)} />
    </div>
  );
}
