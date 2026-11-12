import { NextRequest } from "next/server";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function POST(req: NextRequest) {
  try {
    const body = await req.json();

    const backendRes = await fetch("http://127.0.0.1:8001/api/chat/stream", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        // Forward the session cookie so the backend can attach the logged-in driver.
        cookie: req.headers.get("cookie") ?? "",
      },
      body: JSON.stringify(body),
    });

    if (!backendRes.ok || !backendRes.body) {
      return new Response(backendRes.body, {
        status: backendRes.status,
      });
    }

    return new Response(backendRes.body, {
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
      },
    });
  } catch (err) {
    console.error("Chat stream proxy failed:", err);
    return new Response(JSON.stringify({ error: "Không kết nối được máy chủ chatbot" }), {
      status: 500,
      headers: { "Content-Type": "application/json" },
    });
  }
}
