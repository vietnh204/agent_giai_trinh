# GSM Driver App — Next.js 14 Frontend

Ứng dụng web frontend của **GSM Driver App (Xanh SM)** được xây dựng bằng **Next.js 14 (App Router) + TypeScript + Tailwind CSS**, tuân thủ chuẩn **Driver Appeals Design System** từ Stitch.

---

## 🚀 Cấu Trúc Dự Án

```
web/driver-app/
├── app/
│   ├── globals.css           # Tailwind base, Plus Jakarta Sans, scrollbars, animations
│   ├── layout.tsx            # Root layout, Google Fonts, Material Symbols, viewport
│   └── page.tsx              # Main Page state (active tab, modals, mobile menu)
├── components/
│   ├── Header.tsx            # Header trên cùng với GSM branding, notification, status
│   ├── Sidebar.tsx           # Thanh điều hướng bên trái (Tổng quan, Vi phạm, Lịch sử, AI Manucian)
│   ├── MobileBottomNav.tsx   # Thanh điều hướng cố định dưới đáy mobile
│   ├── OverviewView.tsx      # Tab 1: Tổng quan (Profile, KPI, biểu đồ SVG, thông tin xe EV)
│   ├── ViolationsView.tsx    # Tab 2: Danh sách vi phạm (Lọc động từ synthetic_100, AI insight)
│   ├── HistoryView.tsx       # Tab 3: Lịch sử giải trình (23 hồ sơ duyệt từ synthetic_100, Stepper 4 bước)
│   ├── AiManucianView.tsx    # Tab 4: Trợ lý AI Manucian (Giao diện chat, gợi ý, soạn mẫu)
│   ├── AppealModal.tsx       # Modal nộp giải trình vi phạm
│   ├── SuccessModal.tsx      # Popup xác nhận gửi hồ sơ thành công
│   └── FloatingChatbot.tsx   # Nút nổi Chatbot (FAB) với icon logo_chat.png có background
├── public/
│   ├── logo_chat.png         # Icon Chatbot AI Manucian
│   └── assets/
│       └── logo_chat.png
├── package.json
├── tailwind.config.ts
├── tsconfig.json
└── next.config.mjs
```

---

## 🛠️ Lệnh Khởi Chạy

### 1. Chạy ở môi trường Development (Cổng 3000):
```powershell
cd web/driver-app
npm run dev
```
Truy cập: `http://localhost:3000`

### 2. Build và chạy Production:
```powershell
cd web/driver-app
npm run build
npm run start
```
Truy cập: `http://localhost:3000`
