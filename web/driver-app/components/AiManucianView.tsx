"use client";

import React, { useState, useRef, useEffect } from "react";

interface AiManucianViewProps {
  onOpenAppealModal: (caseId: string) => void;
  onAutoFillAppeal: (text: string) => void;
  initialQuery?: string;
}

interface Message {
  id: string;
  sender: "ai" | "user";
  text: string;
  isHtml?: boolean;
}

export default function AiManucianView({
  onOpenAppealModal,
  onAutoFillAppeal,
  initialQuery,
}: AiManucianViewProps) {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: "1",
      sender: "ai",
      isHtml: true,
      text: `
        <p>Chào Bác tài <strong>Nguyễn Văn Minh</strong>! Tôi là <strong>Trợ lý AI Manucian</strong> — trợ lý chuyên trách quy chế vận hành và giải trình khiếu nại GSM của anh.</p>
        <p class="mt-1.5">Tôi đã nạp dữ liệu chuyến <strong>#BK-99120</strong> (14:23 ngày 05/11/2026). Dữ liệu hộp đen ghi nhận tín hiệu GPS suy hao 12% SNR khi xe xuống hầm B2 Vincom Center Đồng Khởi.</p>
        <p class="mt-1.5">Theo <strong>Mục 4.2 Quy chế Định vị Công nghệ GSM &amp; Nghị định 100/2019</strong>, trường hợp này thuộc diện <strong>MIỄN TRỪ 100%</strong> khi có tài liệu minh chứng hợp lệ.</p>
      `,
    },
    {
      id: "2",
      sender: "user",
      text: "Tôi có giữ cuống vé giấy lúc đón khách ở hầm B2 và video camera hành trình, Manucian soạn giúp tôi lý do giải trình ngắn gọn chuẩn nhất nhé!",
    },
    {
      id: "3",
      sender: "ai",
      isHtml: true,
      text: `
        <p>Dạ được ngay Bác tài! Cuống vé bãi xe kết hợp video camera hành trình là <strong>minh chứng có giá trị bảo vệ cao nhất</strong>.</p>
        <div class="mt-2 p-3 rounded-xl bg-white border border-slate-200 space-y-1.5 text-xs">
          <div class="flex items-center justify-between font-bold text-slate-500">
            <span>BẢN GIẢI TRÌNH MẪU ĐƯỢC MANUCIAN TỐI ƯU:</span>
          </div>
          <p class="text-slate-800 font-medium italic">"Tôi đang thực hiện chuyến xe #BK-99120 đón khách hẹn tại tầng hầm B2 Vincom Center Đồng Khởi. Do kết cấu bê tông tầng hầm kín gây suy hao sóng định vị GPS (cường độ chỉ 12%), phương tiện không sai lộ trình. Kèm theo đây là cuống vé gửi xe khớp khung giờ 14:22 và trích xuất clip camera hành trình xác thực."</p>
        </div>
      `,
    },
  ]);

  const [inputText, setInputText] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isTyping]);

  useEffect(() => {
    if (initialQuery) {
      handleSend(initialQuery);
    }
  }, [initialQuery]);

  const handleSend = async (queryText: string) => {
    const q = queryText.trim();
    if (!q) return;

    const userMsgId = Date.now().toString();
    setMessages((prev) => [...prev, { id: userMsgId, sender: "user", text: q }]);
    setInputText("");
    setIsTyping(true);

    let answer = "";
    try {
      const res = await fetch("/chatbot/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: q,
          case_id: "VIO-2026-001",
          driver_ref: "DRV-8829",
        }),
      });
      if (res.ok) {
        const data = await res.json();
        answer = data.answer;
      }
    } catch (e) {
      // Backend not running / fallback
    }

    setTimeout(() => {
      setIsTyping(false);
      if (!answer) {
        answer = generateSmartAiResponse(q);
      }
      setMessages((prev) => [
        ...prev,
        {
          id: (Date.now() + 1).toString(),
          sender: "ai",
          isHtml: true,
          text: answer,
        },
      ]);
    }, 700);
  };

  const generateSmartAiResponse = (q: string): string => {
    const lower = q.toLowerCase();
    if (lower.includes("mục 4.2") || lower.includes("quy chế") || lower.includes("sóng") || lower.includes("hầm")) {
      return `
        <p>Dạ thưa Bác tài, căn cứ <strong>Mục 4.2 Quy chế Định vị Công nghệ GSM &amp; Nghị định 100/2019/NĐ-CP</strong>:</p>
        <ul class="list-disc pl-4 space-y-1 mt-1.5 text-slate-700">
          <li><strong>Điều kiện miễn trừ:</strong> Khi di chuyển vào tầng hầm trung tâm thương mại hoặc chung cư kín, suy hao tín hiệu GPS dưới 15% SNR được coi là sự cố vật lý khách quan.</li>
          <li><strong>Yêu cầu chứng từ:</strong> Cuống vé bãi xe có dấu mốc thời gian hoặc video ghi hình từ camera hành trình trước xe.</li>
          <li><strong>Quyền lợi bảo toàn:</strong> Tài khoản không bị trừ điểm tin cậy và 100% thưởng chuyến đi được giữ nguyên.</li>
        </ul>
      `;
    } else if (lower.includes("thưởng") || lower.includes("tiền") || lower.includes("tạm giữ")) {
      return `
        <p>Bác tài hoàn toàn an tâm nhé! Theo chính sách bảo vệ đối tác Kim Cương GSM:</p>
        <p class="mt-1">Toàn bộ <strong>tiền thưởng 4.200.000 đ trong kỳ</strong> của anh <strong>KHÔNG BỊ TẠM GIỮ</strong> trong thời gian hồ sơ đang được giải trình. Sau khi Hội đồng thẩm duyệt chấp thuận, mọi quyền lợi vẫn duy trì bình thường.</p>
      `;
    } else if (lower.includes("hạn") || lower.includes("thời gian") || lower.includes("khi nào")) {
      return `
        <p>Hồ sơ <strong>#VIO-2026-001</strong> có thời hạn giải trình là <strong>48 giờ</strong> kể từ thời điểm phát sinh sự cố.</p>
        <p class="mt-1">Thời hạn chót để anh nộp giải trình là <strong>23:59 ngày 25/02/2026 (Hiện còn 37 giờ 45 phút)</strong>. Anh nên nộp sớm kèm cuống vé xe để hệ thống duyệt ngay trong ca trực nhé!</p>
      `;
    } else {
      return `
        <p>AI Manucian đã ghi nhận câu hỏi của Bác tài. Với trường hợp chuyến <strong>#BK-99120</strong>, anh chỉ cần đính kèm ảnh chụp cuống vé tầng hầm B2 và video camera hành trình.</p>
        <p class="mt-1">Bác tài có thể bấm nút <strong>"Mở mẫu giải trình"</strong> ở góc trên để nộp hồ sơ được tự động điền sẵn nhé!</p>
      `;
    }
  };

  const handleApplyDraft = () => {
    const draft = `Tôi đang thực hiện chuyến xe #BK-99120 đón khách hẹn tại tầng hầm B2 Vincom Center Đồng Khởi. Do kết cấu bê tông tầng hầm kín gây suy hao sóng định vị GPS (cường độ chỉ 12%), phương tiện không sai lộ trình. Kèm theo đây là cuống vé gửi xe khớp khung giờ 14:22 và trích xuất clip camera hành trình xác thực.`;
    onAutoFillAppeal(draft);
    onOpenAppealModal("VIO-2026-001");
  };

  const handleClear = () => {
    setMessages([
      {
        id: "new-1",
        sender: "ai",
        isHtml: true,
        text: `Chào Bác tài! Hội thoại đã được làm mới. Tôi sẵn sàng giải đáp bất kỳ câu hỏi nào về quy chế hoặc hỗ trợ soạn thảo giải trình hồ sơ vi phạm.`,
      },
    ]);
  };

  return (
    <div className="bg-white border border-slate-200 rounded-2xl shadow-sm flex flex-col h-[calc(100vh-8.5rem)] overflow-hidden">
      {/* Chat Header with logo_chat.png has background */}
      <div className="px-4 py-3 border-b border-slate-200 bg-slate-50/70 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-xl chatbot-avatar-bg p-1 shrink-0 flex items-center justify-center shadow-sm">
            <img
              src="/logo_chat.png"
              alt="Trợ lý AI Manucian"
              className="w-full h-full object-contain rounded-lg"
            />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h3 className="font-bold text-slate-900 text-sm sm:text-base truncate">
                Trợ lý AI Manucian
              </h3>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-100 text-teal-800 border border-teal-200">
                Chuyên gia GSM
              </span>
            </div>
            <div className="flex items-center gap-1.5 text-xs text-slate-500">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
              <span>Trực tuyến 24/7 • Sẵn sàng hỗ trợ quy chế &amp; soạn đơn</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={handleClear}
            className="p-2 rounded-lg text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-colors"
            title="Làm mới hội thoại"
          >
            <span className="material-symbols-outlined text-[20px]">refresh</span>
          </button>
          <button
            type="button"
            onClick={handleApplyDraft}
            className="hidden sm:inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#00696e] text-white font-bold text-xs hover:bg-[#004f53] transition-all"
          >
            <span className="material-symbols-outlined text-[16px]">edit_document</span>
            <span>Mở mẫu giải trình</span>
          </button>
        </div>
      </div>

      {/* Linked Case Context Bar */}
      <div className="bg-teal-50/70 border-b border-teal-100 px-4 py-2 flex items-center justify-between text-xs text-teal-900">
        <div className="flex items-center gap-2 truncate">
          <span className="material-symbols-outlined text-[16px] text-teal-700 shrink-0">folder_open</span>
          <span className="truncate">
            Đang liên kết hồ sơ: <strong>#VIO-2026-001 (Trôi định vị GPS Hầm B2 Vincom)</strong>
          </span>
        </div>
        <span className="text-teal-700 font-bold shrink-0">Ưu tiên line 1</span>
      </div>

      {/* Messages Stream */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex items-start gap-3 ${
              msg.sender === "user" ? "justify-end" : "justify-start"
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
              className={`max-w-[85%] sm:max-w-2xl text-xs sm:text-sm leading-relaxed p-4 rounded-2xl ${
                msg.sender === "user"
                  ? "bg-[#00696e] text-white rounded-tr-sm shadow-xs"
                  : "bg-slate-100/80 text-slate-800 rounded-tl-sm space-y-2"
              }`}
            >
              {msg.isHtml ? (
                <div dangerouslySetInnerHTML={{ __html: msg.text }} />
              ) : (
                <p>{msg.text}</p>
              )}
            </div>
          </div>
        ))}

        {isTyping && (
          <div className="flex items-start gap-3">
            <div className="w-8 h-8 rounded-full chatbot-avatar-bg p-0.5 shrink-0 flex items-center justify-center shadow-xs">
              <img
                src="/logo_chat.png"
                alt="AI Manucian"
                className="w-full h-full object-contain rounded-full"
              />
            </div>
            <div className="bg-slate-100/80 rounded-2xl rounded-tl-sm p-3.5 text-slate-500 text-xs flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-teal-600 animate-bounce"></span>
              <span className="w-2 h-2 rounded-full bg-teal-600 animate-bounce" style={{ animationDelay: "0.15s" }}></span>
              <span className="w-2 h-2 rounded-full bg-teal-600 animate-bounce" style={{ animationDelay: "0.3s" }}></span>
              <span>AI Manucian đang tra cứu quy chế GSM...</span>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Quick Chips */}
      <div className="px-4 py-2 border-t border-slate-100 bg-white flex items-center gap-2 overflow-x-auto select-none">
        {[
          "Quy chế miễn trừ Mục 4.2 đối với mất sóng tầng hầm quy định thế nào?",
          "Cách chụp cuống vé xe và dashcam để AI nhận diện nhanh nhất?",
          "Tiền thưởng của tôi có bị tạm giữ trong lúc chờ giải trình không?",
          "Hạn chót giải trình hồ sơ #VIO-2026-001 là khi nào?",
        ].map((chipText, idx) => {
          const shortLabel = [
            "📄 Quy chế miễn trừ Mục 4.2?",
            "📸 Cách chụp vé xe hợp lệ?",
            "💰 Quy định bảo toàn tiền thưởng?",
            "⏳ Hạn chót giải trình?",
          ][idx];
          return (
            <button
              key={idx}
              type="button"
              onClick={() => handleSend(chipText)}
              className="whitespace-nowrap px-3 py-1.5 rounded-full bg-slate-100 hover:bg-teal-50 hover:text-teal-800 text-slate-700 text-xs font-semibold border border-slate-200 transition-colors flex items-center gap-1"
            >
              {shortLabel}
            </button>
          );
        })}
      </div>

      {/* Input Form */}
      <div className="p-3 border-t border-slate-200 bg-white">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend(inputText);
          }}
          className="flex items-center gap-2"
        >
          <button
            type="button"
            onClick={handleApplyDraft}
            className="p-2 rounded-xl text-slate-500 hover:bg-slate-100 hover:text-slate-900 transition-colors shrink-0"
            title="Áp dụng mẫu giải trình"
          >
            <span className="material-symbols-outlined text-[22px]">attach_file</span>
          </button>
          <input
            type="text"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            placeholder="Hỏi AI Manucian về quy chế hoặc soạn thảo giải trình..."
            className="flex-1 text-xs sm:text-sm py-2 px-3.5 rounded-xl border border-slate-200 focus:border-[#00696e] focus:ring-1 focus:ring-[#00696e] bg-slate-50/60 focus:bg-white transition-all"
          />
          <button
            type="submit"
            className="p-2.5 rounded-xl bg-[#00696e] hover:bg-[#004f53] text-white flex items-center justify-center transition-all shadow-xs shrink-0"
            title="Gửi câu hỏi"
          >
            <span className="material-symbols-outlined text-[20px]">arrow_upward</span>
          </button>
        </form>
      </div>
    </div>
  );
}
