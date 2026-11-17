"use client";

import React, { useState, useRef, useEffect } from "react";

interface AiManucianViewProps {
  caseId: string;
  userRef: string;
  onOpenAppealModal: (caseId: string) => void;
  onSelectCase: (caseId: string) => void;
  initialQuery?: string;
}

interface Message {
  id: string;
  sender: "ai" | "user";
  text: string;
  isHtml?: boolean;
}

const GREETING: Message = {
  id: "1",
  sender: "ai",
  isHtml: true,
  text: `
    <p>Chào Bác tài! Tôi là <strong>Trợ lý AI Manucian</strong> — chuyên tra cứu quy chế và hỗ trợ soạn giải trình cho các hồ sơ bị gắn cờ.</p>
    <p class="mt-1.5">Bác tài có thể hỏi về quy định xử lý hoặc nhờ hướng dẫn chuẩn bị bằng chứng cho hồ sơ của mình.</p>
  `,
};

const PROCESSING = ["AWAITING_EXPLANATION", "NEEDS_MORE_INFORMATION", "PENDING_REVIEW"];

export default function AiManucianView({
  caseId,
  userRef,
  onOpenAppealModal,
  onSelectCase,
  initialQuery,
}: AiManucianViewProps) {
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pending, setPending] = useState<{ case_id: string; flag_reason: string; status: string }[] | null>(null);
  const [pendingError, setPendingError] = useState(false);

  // Khung chat cố định: khóa cuộn trang, chỉ danh sách tin nhắn được cuộn.
  useEffect(() => {
    const html = document.documentElement;
    const prev = [document.body.style.overflow, html.style.overflow];
    document.body.style.overflow = "hidden";
    html.style.overflow = "hidden";
    // Trình duyệt vẫn tự cuộn trang khi focus ô nhập/đổi nội dung; đưa về đầu trang để khung không bị đẩy lên.
    const pin = () => { if (window.scrollY) window.scrollTo(0, 0); };
    window.addEventListener("scroll", pin);
    pin();
    return () => {
      window.removeEventListener("scroll", pin);
      [document.body.style.overflow, html.style.overflow] = prev;
    };
  }, []);

  const openPicker = () => {
    setPickerOpen(true);
    setPendingError(false);
    fetch("/api/cases?limit=100")
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((d) => setPending((d.cases ?? []).filter((c: { status: string }) => PROCESSING.includes(c.status))))
      .catch(() => setPendingError(true));
  };

  // Chưa chọn vi phạm: nút chuyển thành "Chọn vi phạm".
  const onFormClick = () => (caseId ? onOpenAppealModal(caseId) : openPicker());
  const [messages, setMessages] = useState<Message[]>([GREETING]);

  const [inputText, setInputText] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [rateLimitError, setRateLimitError] = useState<string | null>(null);
  // Mỗi vi phạm là một phiên chat riêng (được backend lưu theo session_id), nên id cố định theo tài xế + hồ sơ.
  const sessionId = `sess_${userRef}_${caseId || "general"}`;
  const [historyReadyFor, setHistoryReadyFor] = useState("");
  const [quickChips, setQuickChips] = useState<string[]>([]);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const scrollBoxRef = useRef<HTMLDivElement>(null);

  // Chỉ cuộn hộp tin nhắn; scrollIntoView sẽ cuộn cả trang làm khung chat nhảy vị trí.
  useEffect(() => {
    const box = scrollBoxRef.current;
    box?.scrollTo({ top: box.scrollHeight, behavior: "smooth" });
  }, [messages, isTyping, isLoading]);

  // Load dynamic suggestion chips from API
  // Đổi vi phạm: về lại lời chào rồi nạp lịch sử đã lưu của phiên đó.
  useEffect(() => {
    let cancelled = false;
    setMessages([GREETING]);
    hasHistoryRef.current = false;
    setRateLimitError(null);
    fetch(`/api/chat/sessions/${sessionId}/history`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (cancelled || !d?.messages?.length) return;
        hasHistoryRef.current = true;
        const restored: Message[] = d.messages
          .filter((m: { role: string }) => m.role === "user" || m.role === "assistant")
          .map((m: { role: string; content: string }, i: number) => ({
            id: `h${i}`,
            sender: m.role === "user" ? "user" : "ai",
            text: m.content,
          }));
        setMessages([GREETING, ...restored]);
      })
      .catch(() => {})
      .finally(() => { if (!cancelled) setHistoryReadyFor(sessionId); });
    return () => { cancelled = true; };
  }, [sessionId]);

  useEffect(() => {
    async function loadSuggestions() {
      try {
        const res = await fetch("/api/chat/suggestions");
        if (res.ok) {
          const data = await res.json();
          if (Array.isArray(data.frequent_questions) && data.frequent_questions.length > 0) {
            setQuickChips(data.frequent_questions);
          }
        }
      } catch {
        // No chips when the backend is offline
      }
    }
    loadSuggestions();
  }, []);

  // Strict Mode runs mount effects twice; a ref (kept across that re-run) makes the auto-send fire once.
  const sentInitialQueryRef = useRef<string | null>(null);
  const hasHistoryRef = useRef(false);
  useEffect(() => {
    if (initialQuery && historyReadyFor === sessionId && sentInitialQueryRef.current !== initialQuery) {
      sentInitialQueryRef.current = initialQuery;
      // Chỉ tự gửi câu mở đầu ở lần hỏi đầu tiên; phiên đã có lịch sử thì giữ nguyên.
      if (!hasHistoryRef.current) handleSend(initialQuery);
    }
  }, [initialQuery, historyReadyFor, sessionId]);

  const handleSend = async (queryText: string) => {
    if (isLoading) return;
    const q = queryText.trim();
    if (!q) return;

    setRateLimitError(null);
    const userMsgId = Date.now().toString();
    setMessages((prev) => [...prev, { id: userMsgId, sender: "user", text: q }]);
    setInputText("");
    setIsTyping(true);
    setIsLoading(true);

    const botMsgId = (Date.now() + 1).toString();
    let accumulatedText = "";
    let streamSucceeded = false;
    let rateLimited = false;

    try {
      // Same-origin Next route: forwards the session cookie so the backend knows which driver is asking.
      const response = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: q,
          session_id: sessionId,
          case_id: caseId || undefined,
        }),
      });

      // Handle HTTP 429 Too Many Requests
      if (response.status === 429) {
        rateLimited = true;
        let errMessage = "Đã vượt quá giới hạn 15 yêu cầu trong 1 phút. Vui lòng đợi một lát trước khi gửi tiếp.";
        try {
          const errData = await response.json();
          if (errData && errData.detail) {
            errMessage = typeof errData.detail === "string" ? errData.detail : JSON.stringify(errData.detail);
          }
        } catch {
          // Keep default error message
        }
        setIsTyping(false);
        setIsLoading(false);
        setRateLimitError(errMessage);
        setMessages((prev) => [
          ...prev,
          {
            id: botMsgId,
            sender: "ai",
            text: `⚠️ **Cảnh báo giới hạn tần suất (HTTP 429):** ${errMessage}`,
            isHtml: false,
          },
        ]);
        return;
      }

      if (response.ok && response.body) {
        const reader = response.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";

        // Add initial placeholder for streaming response
        setMessages((prev) => [
          ...prev,
          {
            id: botMsgId,
            sender: "ai",
            text: "",
            isHtml: false,
          },
        ]);
        setIsTyping(false);

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";

          for (const line of lines) {
            const trimmed = line.trim();
            if (!trimmed.startsWith("data:")) continue;
            const dataStr = trimmed.slice(5).trim();
            if (dataStr === "[DONE]") continue;

            try {
              const payload = JSON.parse(dataStr);
              if (payload.type === "token") {
                accumulatedText += payload.token;
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === botMsgId
                      ? {
                          ...m,
                          text: accumulatedText,
                        }
                      : m
                  )
                );
              } else if (payload.type === "error") {
                accumulatedText = `⚠️ ${payload.error || "Trợ lý AI đang gặp sự cố, vui lòng thử lại sau."}`;
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === botMsgId
                      ? {
                          ...m,
                          text: accumulatedText,
                        }
                      : m
                  )
                );
                streamSucceeded = true;
                break;
              } else if (payload.type === "done") {
                const resp = payload.response;
                if (resp) {
                  if (resp.suggested_actions && resp.suggested_actions.length > 0) {
                    setQuickChips(resp.suggested_actions);
                  }
                }
              }
            } catch {
              // Ignore non-json lines
            }
          }
        }

        if (accumulatedText.length > 0) {
          streamSucceeded = true;
          setMessages((prev) =>
            prev.map((m) =>
              m.id === botMsgId
                ? {
                    ...m,
                    text: accumulatedText,
                  }
                : m
            )
          );
        }
      }
    } catch (err) {
      console.error("Chat stream failed:", err);
    }

    if (rateLimited) {
      setIsTyping(false);
      setIsLoading(false);
      return;
    }

    setIsTyping(false);
    setIsLoading(false);
    if (!streamSucceeded) {
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== botMsgId),
        {
          id: botMsgId,
          sender: "ai",
          text: "⚠️ Không kết nối được Trợ lý AI. Vui lòng kiểm tra kết nối và thử lại.",
        },
      ]);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-xs flex flex-col h-[calc(100dvh-9rem)] md:h-[calc(100dvh-7.5rem)] overflow-hidden overscroll-none">
      {/* Header Chat */}
      <div className="p-3.5 sm:p-4 border-b border-slate-200 bg-slate-50/70 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 sm:w-10 sm:h-10 rounded-xl chatbot-avatar-bg p-1 flex items-center justify-center shrink-0 shadow-sm">
            <img
              src="/logo_chat.png"
              alt="AI Manucian"
              className="w-full h-full object-contain"
            />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-extrabold text-slate-900 text-sm sm:text-base leading-tight">
                Trợ lý AI Manucian
              </h2>
              {isLoading ? (
                <span className="flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800 border border-amber-200">
                  <span className="w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse"></span>
                  Đang trích xuất tài liệu chính sách...
                </span>
              ) : (
                <span className="flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 border border-emerald-200">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
                  RAG Trực tuyến
                </span>
              )}
            </div>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {caseId ? `Đang trao đổi về hồ sơ #${caseId}` : "Hệ tri thức quy chế GSM • Đối soát telematics hộp đen • Soạn thảo giải trình"}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {caseId && (
            <button
              type="button"
              onClick={openPicker}
              className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-xl bg-white hover:bg-slate-50 text-slate-700 font-bold text-xs border border-slate-200 transition-colors"
            >
              <span className="material-symbols-outlined text-[16px]">swap_horiz</span>
              <span className="hidden sm:inline">Chọn vi phạm khác</span>
            </button>
          )}
          <button
            type="button"
            onClick={onFormClick}
            className="disabled:opacity-50 hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-teal-50 hover:bg-teal-100 text-[#00696e] font-bold text-xs border border-teal-200 transition-colors"
          >
            <span className="material-symbols-outlined text-[16px]">{caseId ? "edit_document" : "list_alt"}</span>
            <span>{caseId ? "Mở biểu mẫu giải trình" : "Chọn vi phạm"}</span>
          </button>
        </div>
      </div>

      {/* Message List */}
      <div ref={scrollBoxRef} className="flex-1 overflow-y-auto overscroll-contain p-3 sm:p-5 space-y-4 bg-slate-50/40">
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex items-start gap-2.5 sm:gap-3 ${
              msg.sender === "user" ? "flex-row-reverse" : ""
            }`}
          >
            {msg.sender === "ai" && (
              <div className="w-8 h-8 rounded-full chatbot-avatar-bg p-0.5 shrink-0 flex items-center justify-center shadow-xs">
                <img
                  src="/logo_chat.png"
                  alt="AI Manucian"
                  className="w-full h-full object-contain rounded-full"
                />
              </div>
            )}
            <div
              className={`max-w-[88%] sm:max-w-2xl text-xs sm:text-sm leading-relaxed p-4 rounded-2xl ${
                msg.sender === "user"
                  ? "bg-[#00696e] text-white rounded-tr-sm shadow-xs"
                  : "bg-white border border-slate-200/80 text-slate-800 rounded-tl-sm space-y-2.5 shadow-xs"
              }`}
            >
              {msg.isHtml ? (
                <div dangerouslySetInnerHTML={{ __html: msg.text }} />
              ) : (
                <p className="whitespace-pre-wrap">
                  {msg.sender === "ai"
                    ? msg.text.split(/(\*\*[^*\n]+\*\*)/).map((part, i) =>
                        part.startsWith("**") && part.endsWith("**") && part.length > 4 ? <strong key={i}>{part.slice(2, -2)}</strong> : part
                      )
                    : msg.text}
                </p>
              )}
            </div>
          </div>
        ))}

        {rateLimitError && (
          <div className="p-3 rounded-xl bg-amber-50 border border-amber-300 text-amber-900 text-xs flex items-center justify-between gap-2 shadow-xs">
            <div className="flex items-center gap-2">
              <span className="material-symbols-outlined text-amber-600 text-[18px]">warning</span>
              <span>{rateLimitError}</span>
            </div>
            <button
              type="button"
              onClick={() => setRateLimitError(null)}
              className="text-amber-700 hover:text-amber-900 font-bold px-1"
            >
              ✕
            </button>
          </div>
        )}

        {isTyping && (
          <div className="flex items-start gap-3">
            <div className="w-8 h-8 rounded-full chatbot-avatar-bg p-0.5 shrink-0 flex items-center justify-center shadow-xs">
              <img
                src="/logo_chat.png"
                alt="AI Manucian"
                className="w-full h-full object-contain rounded-full"
              />
            </div>
            <div className="bg-white border border-slate-200 rounded-2xl rounded-tl-sm p-3.5 text-slate-500 text-xs flex items-center gap-2 shadow-xs">
              <span className="w-2 h-2 rounded-full bg-teal-600 animate-bounce"></span>
              <span
                className="w-2 h-2 rounded-full bg-teal-600 animate-bounce"
                style={{ animationDelay: "0.15s" }}
              ></span>
              <span
                className="w-2 h-2 rounded-full bg-teal-600 animate-bounce"
                style={{ animationDelay: "0.3s" }}
              ></span>
              <span>AI Manucian đang trích xuất tài liệu chính sách...</span>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Quick Chips */}
      <div className="px-3 sm:px-4 py-2 border-t border-slate-100 bg-white flex items-center gap-2 overflow-x-auto select-none">
        <span className="text-[11px] font-bold text-slate-400 shrink-0 flex items-center gap-1">
          <span className="material-symbols-outlined text-[14px]">tips_and_updates</span>
          Gợi ý:
        </span>
        {quickChips.map((chipText, idx) => (
          <button
            key={idx}
            type="button"
            disabled={isLoading}
            onClick={() => {
              if (isLoading) return;
              handleSend(chipText);
            }}
            className={`whitespace-nowrap px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors flex items-center gap-1 shrink-0 ${
              isLoading
                ? "opacity-50 cursor-not-allowed bg-slate-100 text-slate-400 border-slate-200"
                : "bg-slate-100 hover:bg-teal-50 hover:text-teal-800 text-slate-700 border-slate-200 cursor-pointer"
            }`}
          >
            <span>{chipText}</span>
          </button>
        ))}
      </div>

      {/* Input Form */}
      <div className="p-3 border-t border-slate-200 bg-white">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (isLoading) return;
            handleSend(inputText);
          }}
          className="flex items-center gap-2"
        >
          <button
            type="button"
            disabled={isLoading}
            onClick={onFormClick}
            className={`p-2 rounded-xl transition-colors shrink-0 ${
              isLoading ? "text-slate-300 cursor-not-allowed" : "text-slate-500 hover:bg-slate-100 hover:text-slate-900 cursor-pointer"
            }`}
            title={caseId ? "Mở biểu mẫu giải trình" : "Chọn vi phạm"}
          >
            <span className="material-symbols-outlined text-[22px]">attach_file</span>
          </button>
          <input
            type="text"
            value={inputText}
            disabled={isLoading}
            onChange={(e) => setInputText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                if (isLoading) {
                  e.preventDefault();
                  return;
                }
              }
            }}
            placeholder={
              isLoading
                ? "AI Manucian đang trích xuất tài liệu chính sách..."
                : "Hỏi AI Manucian về quy chế hoặc soạn thảo giải trình..."
            }
            className={`flex-1 text-xs sm:text-sm py-2.5 px-3.5 rounded-xl border border-slate-200 transition-all ${
              isLoading
                ? "bg-slate-100 text-slate-400 cursor-not-allowed opacity-75"
                : "focus:border-[#00696e] focus:ring-1 focus:ring-[#00696e] bg-slate-50/60 focus:bg-white"
            }`}
          />
          <button
            type="submit"
            disabled={isLoading || !inputText.trim()}
            className={`p-2.5 rounded-xl text-white flex items-center justify-center transition-all shadow-xs shrink-0 ${
              isLoading || !inputText.trim()
                ? "bg-[#00696e] opacity-50 cursor-not-allowed"
                : "bg-[#00696e] hover:bg-[#004f53] cursor-pointer"
            }`}
            title="Gửi câu hỏi"
          >
            <span className="material-symbols-outlined text-[20px]">arrow_upward</span>
          </button>
        </form>
      </div>

      {pickerOpen && (
        <div className="fixed inset-0 z-[60] bg-black/60 flex items-center justify-center p-4" onClick={() => setPickerOpen(false)}>
          <div role="dialog" aria-modal="true" aria-label="Chọn vi phạm" onClick={(e) => e.stopPropagation()} className="w-full max-w-md max-h-[80vh] bg-white rounded-2xl shadow-2xl flex flex-col overflow-hidden">
            <div className="p-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="font-extrabold text-slate-900">Chọn vi phạm cần giải trình</h3>
              <button type="button" aria-label="Đóng" onClick={() => setPickerOpen(false)} className="material-symbols-outlined text-slate-500">close</button>
            </div>
            <div className="p-3 overflow-y-auto space-y-2">
              {pendingError && <p role="alert" className="text-sm text-red-700">Không tải được danh sách vi phạm.</p>}
              {!pending && !pendingError && <p className="text-sm text-slate-600">Đang tải...</p>}
              {pending?.length === 0 && <p className="text-sm text-slate-600">Không có vi phạm nào đang chờ xử lý.</p>}
              {pending?.map((c) => (
                <button
                  key={c.case_id}
                  type="button"
                  onClick={() => { onSelectCase(c.case_id); setPickerOpen(false); }}
                  className="w-full text-left p-3 rounded-xl border border-slate-200 hover:border-teal-400 hover:bg-teal-50"
                >
                  <p className="font-mono text-xs text-slate-600">#{c.case_id}</p>
                  <p className="text-sm font-semibold text-slate-900">{(c.flag_reason || "Hồ sơ bị gắn cờ").replace(/\s*\(giả lập\)/gi, "").trim()}</p>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
