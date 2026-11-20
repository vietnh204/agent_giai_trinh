"use client";

import React, { useState } from "react";
import type { SessionUser } from "@/lib/types";

interface LoginViewProps {
  onLoggedIn: (user: SessionUser) => void;
}

export default function LoginView({ onLoggedIn }: LoginViewProps) {
  const [userRef, setUserRef] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_ref: userRef.trim(), password }),
      });
      const data = await res.json().catch(() => null);
      if (res.ok && data) {
        onLoggedIn(data);
        return;
      }
      setError(typeof data?.detail === "string" ? data.detail : "Đăng nhập thất bại");
    } catch {
      setError("Không kết nối được máy chủ");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-gsm-light via-surface to-white p-4">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-sm bg-white border border-slate-200 rounded-3xl p-7 shadow-gsm-elevated space-y-5"
      >
        <div className="flex flex-col items-center text-center gap-3 pb-1">
          <img src="/logo_app.png" alt="" className="w-16 h-16 object-contain" />
          <div className="space-y-1">
            <h1 className="text-xl font-extrabold text-slate-900 tracking-tight">GSM Driver App</h1>
            <p className="text-sm text-slate-500">Cổng hỗ trợ và giải trình dành cho tài xế</p>
          </div>
        </div>

        <label className="block space-y-1 text-sm">
          <span className="font-semibold text-slate-700">Mã người dùng</span>
          <input
            type="text"
            autoComplete="username"
            required
            value={userRef}
            onChange={(e) => setUserRef(e.target.value)}
            placeholder="VD: DEMO_D001"
            className="w-full rounded-xl border border-slate-300 px-3 py-2 focus:border-[#00696e] focus:ring-[#00696e]"
          />
        </label>

        <label className="block space-y-1 text-sm">
          <span className="font-semibold text-slate-700">Mật khẩu</span>
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-xl border border-slate-300 px-3 py-2 focus:border-[#00696e] focus:ring-[#00696e]"
          />
        </label>

        {error && (
          <p role="alert" className="text-xs font-semibold text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={isSubmitting}
          className="w-full py-2.5 rounded-xl bg-[#00696e] hover:bg-[#004f53] text-white text-sm font-bold disabled:opacity-60"
        >
          {isSubmitting ? "Đang đăng nhập..." : "Đăng nhập"}
        </button>
      </form>
    </div>
  );
}
