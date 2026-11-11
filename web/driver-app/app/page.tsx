"use client";

import React, { useState } from "react";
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

export default function Home() {
  const [activeTab, setActiveTab] = useState<string>("tong-quan");
  const [mobileMenuOpen, setMobileMenuOpen] = useState<boolean>(false);
  const [appealModalOpen, setAppealModalOpen] = useState<boolean>(false);
  const [successModalOpen, setSuccessModalOpen] = useState<boolean>(false);
  const [selectedCaseId, setSelectedCaseId] = useState<string>("VIO-2026-001");
  const [draftExplanation, setDraftExplanation] = useState<string>("");
  const [aiInitialQuery, setAiInitialQuery] = useState<string>("");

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

  const handleAutoFillAppeal = (text: string) => {
    setDraftExplanation(text);
  };

  const handleSubmitSuccess = () => {
    setAppealModalOpen(false);
    setSuccessModalOpen(true);
  };

  return (
    <div className="min-h-screen flex flex-col bg-surface text-on-surface antialiased">
      {/* 1. Header trên cùng */}
      <Header
        onToggleMobileMenu={() => setMobileMenuOpen(!mobileMenuOpen)}
        onNavigateTab={(tab) => setActiveTab(tab)}
      />

      {/* 2. Sidebar bên trái */}
      <Sidebar
        activeTab={activeTab}
        onSelectTab={(tab) => setActiveTab(tab)}
        isOpenOnMobile={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      {/* 3. Main Content Container */}
      <div className="md:pl-64 pt-16 min-h-screen pb-20 md:pb-16 flex-1 flex flex-col">
        <main className="w-full max-w-7xl mx-auto p-3 sm:p-5 lg:p-8 space-y-6 flex-1">
          {activeTab === "tong-quan" && (
            <OverviewView
              onOpenAppealModal={handleOpenAppealModal}
              onAskAi={handleAskAi}
            />
          )}

          {activeTab === "danh-sach-vi-pham" && (
            <ViolationsView
              onOpenAppealModal={handleOpenAppealModal}
              onAskAi={handleAskAi}
            />
          )}

          {activeTab === "lich-su-giai-trinh" && <HistoryView />}

          {activeTab === "tro-ly-ai-manucian" && (
            <AiManucianView
              onOpenAppealModal={handleOpenAppealModal}
              onAutoFillAppeal={handleAutoFillAppeal}
              initialQuery={aiInitialQuery}
            />
          )}
        </main>
      </div>

      {/* 4. Bottom Navigation trên Mobile */}
      <MobileBottomNav
        activeTab={activeTab}
        onSelectTab={(tab) => setActiveTab(tab)}
      />

      {/* 5. Nút Chatbot nổi FAB (logo_chat.png có background) */}
      {activeTab !== "tro-ly-ai-manucian" && (
        <FloatingChatbot onClick={() => setActiveTab("tro-ly-ai-manucian")} />
      )}

      {/* 6. Modals */}
      <AppealModal
        isOpen={appealModalOpen}
        onClose={() => setAppealModalOpen(false)}
        onSubmitSuccess={handleSubmitSuccess}
        initialExplanation={draftExplanation}
      />

      <SuccessModal
        isOpen={successModalOpen}
        onClose={() => setSuccessModalOpen(false)}
      />
    </div>
  );
}
