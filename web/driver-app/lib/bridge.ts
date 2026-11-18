// Hợp đồng bridge giữa web (trong WebView) và app native. Native tự cài handler, web chỉ gọi.
//  web → native: JSON {id, action: "takePhoto" | "pickPhoto" | "closeScreen"} qua một trong:
//    window.AppBridge.postMessage(json)                  (Android JavascriptInterface / Flutter channel)
//    window.webkit.messageHandlers.app.postMessage(json) (iOS WKWebView)
//    window.ReactNativeWebView.postMessage(json)         (React Native)
//  native → web: window.onNativeResult({id, ok, code?, name?, mime?, base64?})
//    code: "CANCELLED" | "PERMISSION_DENIED" | "ERROR". Không có native thì mọi hàm trả null / dùng fallback trình duyệt.

type NativeResult = { id: string; ok: boolean; code?: string; name?: string; mime?: string; base64?: string };
type Post = (msg: string) => void;

declare global {
  interface Window {
    AppBridge?: { postMessage: Post };
    webkit?: { messageHandlers?: { app?: { postMessage: (m: string) => void } } };
    ReactNativeWebView?: { postMessage: Post };
    onNativeResult?: (r: NativeResult) => void;
  }
}

const pending = new Map<string, (r: NativeResult) => void>();

function poster(): Post | null {
  if (typeof window === "undefined") return null;
  if (window.AppBridge) return (m) => window.AppBridge!.postMessage(m);
  const ios = window.webkit?.messageHandlers?.app;
  if (ios) return (m) => ios.postMessage(m);
  if (window.ReactNativeWebView) return (m) => window.ReactNativeWebView!.postMessage(m);
  return null;
}

export const hasNativeBridge = () => poster() !== null;

function call(action: string, timeoutMs = 120_000): Promise<NativeResult> {
  const post = poster();
  if (!post) return Promise.resolve({ id: "", ok: false, code: "NO_BRIDGE" });
  window.onNativeResult = (r) => {
    pending.get(r.id)?.(r);
    pending.delete(r.id);
  };
  const id = crypto.randomUUID();
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      pending.delete(id);
      resolve({ id, ok: false, code: "TIMEOUT" });
    }, timeoutMs);
    pending.set(id, (r) => {
      clearTimeout(timer);
      resolve(r);
    });
    post(JSON.stringify({ id, action }));
  });
}

/** Chụp/chọn ảnh qua native. null = không có native hoặc người dùng hủy → caller dùng input file. */
export async function nativePhoto(action: "takePhoto" | "pickPhoto"): Promise<{ file: File | null; error?: string }> {
  const r = await call(action);
  if (!r.ok || !r.base64) {
    if (r.code === "PERMISSION_DENIED") return { file: null, error: "Chưa cấp quyền camera/ảnh cho ứng dụng." };
    if (r.code === "ERROR" || r.code === "TIMEOUT") return { file: null, error: "Không lấy được ảnh từ thiết bị." };
    return { file: null };
  }
  const bytes = Uint8Array.from(atob(r.base64), (c) => c.charCodeAt(0));
  const mime = r.mime || "image/jpeg";
  return { file: new File([bytes], r.name || `photo-${Date.now()}.jpg`, { type: mime }) };
}

export function closeScreen() {
  const post = poster();
  if (post) post(JSON.stringify({ id: crypto.randomUUID(), action: "closeScreen" }));
  else if (typeof window !== "undefined") window.history.length > 1 ? window.history.back() : window.close();
}
