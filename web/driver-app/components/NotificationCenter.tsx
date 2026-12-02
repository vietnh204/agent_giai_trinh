"use client";

import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { formatDateTime } from "@/lib/types";

interface Notice {
  id: number;
  case_id: string;
  kind: "NEW_APPEAL" | "MORE_INFO" | "COMPLETED";
  title: string;
  body: string;
  at: string;
}

const KIND: Record<Notice["kind"], { icon: string; tone: string }> = {
  NEW_APPEAL: { icon: "mark_email_unread", tone: "bg-teal-50 text-[#00696e]" },
  MORE_INFO: { icon: "contact_support", tone: "bg-amber-50 text-amber-700" },
  COMPLETED: { icon: "task_alt", tone: "bg-emerald-50 text-emerald-700" },
};

const POLL_MS = 30_000;
const TOAST_MS = 7_000;
const MAX_TOASTS = 3;

interface Props {
  userRef: string;
  onOpenCase: (caseId: string) => void;
  onNew?: () => void; // có thông báo mới: để trang tải lại dữ liệu
  footer?: { label: string; onClick: () => void };
}

// Chuông + khung xổ danh sách + toast khi có thông báo mới. Trạng thái đã đọc chỉ nằm trong trình duyệt này (localStorage).
// shortcut: thăm dò 30 giây một lần, chưa có SSE/push; nâng lên khi cần tức thời.
export default function NotificationCenter({ userRef, onOpenCase, onNew, footer }: Props) {
  const storeKey = `notif_read:${userRef}`;
  const [items, setItems] = useState<Notice[]>([]);
  const [read, setRead] = useState<number[]>([]);
  const [open, setOpen] = useState(false);
  const [toasts, setToasts] = useState<Notice[]>([]);
  const seen = useRef<number | null>(null); // id lớn nhất đã thấy; null = chưa tải lần nào (lần đầu không bật toast)
  const box = useRef<HTMLDivElement>(null);
  const onNewRef = useRef(onNew);
  onNewRef.current = onNew;

  useEffect(() => {
    try {
      setRead(JSON.parse(localStorage.getItem(storeKey) ?? "[]"));
    } catch {}
  }, [storeKey]);

  useEffect(() => {
    let alive = true;
    const poll = async () => {
      if (document.hidden) return;
      try {
        const res = await fetch("/api/notifications");
        if (!res.ok || !alive) return;
        const list: Notice[] = (await res.json()).notifications ?? [];
        const prev = seen.current;
        if (prev !== null) {
          const fresh = list.filter((n) => n.id > prev);
          if (fresh.length) {
            setToasts((t) => [...fresh, ...t].slice(0, MAX_TOASTS));
            fresh.forEach((n) => setTimeout(() => setToasts((t) => t.filter((x) => x.id !== n.id)), TOAST_MS));
            onNewRef.current?.();
          }
        }
        seen.current = Math.max(prev ?? 0, ...list.map((n) => n.id));
        setItems(list);
      } catch {} // mất mạng: giữ danh sách cũ, lần thăm dò sau thử lại
    };
    poll();
    const timer = setInterval(poll, POLL_MS);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const outside = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  const isUnread = (n: Notice) => !read.includes(n.id);
  const unread = items.filter(isUnread).length;

  const markRead = (ids: number[]) => {
    const next = Array.from(new Set([...read, ...ids])).slice(-200);
    setRead(next);
    try {
      localStorage.setItem(storeKey, JSON.stringify(next));
    } catch {}
  };

  const go = (n: Notice) => {
    markRead([n.id]);
    setOpen(false);
    setToasts((t) => t.filter((x) => x.id !== n.id));
    onOpenCase(n.case_id);
  };

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        aria-label={`Thông báo: ${unread} chưa đọc`}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="relative p-2 rounded-xl text-slate-600 hover:bg-slate-100 hover:text-slate-900 transition-colors"
      >
        <span className="material-symbols-outlined text-[22px]">notifications</span>
        {unread > 0 && (
          <span className="absolute top-1 right-1 min-w-4 h-4 px-1 rounded-full bg-amber-500 text-white text-[10px] font-bold flex items-center justify-center">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Thông báo"
          className="fixed top-[4.25rem] right-3 sm:absolute sm:top-full sm:right-0 sm:mt-2 w-[min(24rem,calc(100vw-1.5rem))] bg-white rounded-2xl border border-slate-200 shadow-2xl z-[65] overflow-hidden text-left"
        >
          <div className="flex items-center justify-between px-4 py-3 border-b border-slate-100">
            <h3 className="font-extrabold text-sm text-slate-900">Thông báo</h3>
            <button
              type="button"
              disabled={unread === 0}
              onClick={() => markRead(items.map((n) => n.id))}
              className="text-xs font-bold text-[#00696e] disabled:text-slate-400"
            >
              Đánh dấu đã đọc
            </button>
          </div>
          <ul className="max-h-[60vh] overflow-y-auto divide-y divide-slate-100">
            {items.length === 0 && <li className="px-4 py-8 text-center text-xs text-slate-500">Chưa có thông báo nào.</li>}
            {items.map((n) => (
              <li key={n.id}>
                <button
                  type="button"
                  onClick={() => go(n)}
                  className={`w-full flex gap-3 px-4 py-3 text-left hover:bg-slate-50 ${isUnread(n) ? "bg-teal-50/40" : ""}`}
                >
                  <span className={`w-8 h-8 shrink-0 rounded-full flex items-center justify-center ${KIND[n.kind].tone}`}>
                    <span className="material-symbols-outlined text-[18px]">{KIND[n.kind].icon}</span>
                  </span>
                  <span className="min-w-0 flex-1 space-y-0.5">
                    <span className={`block text-xs text-slate-900 ${isUnread(n) ? "font-extrabold" : "font-semibold"}`}>{n.title}</span>
                    {n.body && <span className="block text-xs text-slate-600 line-clamp-2">{n.body}</span>}
                    <span className="block text-[11px] text-slate-400">{formatDateTime(n.at)}</span>
                  </span>
                  {isUnread(n) && <span aria-label="Chưa đọc" className="mt-1.5 w-2 h-2 shrink-0 rounded-full bg-amber-500"></span>}
                </button>
              </li>
            ))}
          </ul>
          {footer && (
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                footer.onClick();
              }}
              className="w-full px-4 py-2.5 border-t border-slate-100 text-xs font-bold text-[#00696e] hover:bg-slate-50 text-left"
            >
              {footer.label}
            </button>
          )}
        </div>
      )}

      {createPortal(
        <div role="status" aria-live="polite" className="fixed top-20 right-3 sm:right-5 z-[70] flex flex-col gap-2 w-[min(22rem,calc(100vw-1.5rem))] pointer-events-none">
          {toasts.map((n) => (
            <div key={n.id} className="pointer-events-auto flex items-start gap-2 bg-white rounded-xl border border-slate-200 shadow-xl p-3">
              <button type="button" onClick={() => go(n)} className="flex flex-1 min-w-0 gap-3 text-left">
                <span className={`w-8 h-8 shrink-0 rounded-full flex items-center justify-center ${KIND[n.kind].tone}`}>
                  <span className="material-symbols-outlined text-[18px]">{KIND[n.kind].icon}</span>
                </span>
                <span className="min-w-0 space-y-0.5">
                  <span className="block text-xs font-extrabold text-slate-900">{n.title}</span>
                  {n.body && <span className="block text-xs text-slate-600 line-clamp-2">{n.body}</span>}
                </span>
              </button>
              <button
                type="button"
                aria-label="Đóng thông báo"
                onClick={() => setToasts((t) => t.filter((x) => x.id !== n.id))}
                className="p-0.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <span className="material-symbols-outlined text-[18px]">close</span>
              </button>
            </div>
          ))}
        </div>,
        document.body
      )}
    </div>
  );
}
