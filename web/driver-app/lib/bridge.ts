// Hợp đồng bridge giữa web (trong WebView) và app native (React Native WebView / Android / iOS).
// Hỗ trợ chuẩn envelope v1.0 (mobile-host/bridge_contract.json & schemas/bridge_request.schema.json):
//   web → native: { version: "1.0", request_id, type, payload } qua một trong:
//     window.ReactNativeWebView.postMessage(json)         (React Native / Expo WebView)
//     window.AppBridge.postMessage(json)                  (Android JavascriptInterface / Flutter channel)
//     window.webkit.messageHandlers.app.postMessage(json) (iOS WKWebView)
//   native → web:
//     window.onNativeResponse({ version: "1.0", request_id, ok, payload?, error? })
//     (tương thích ngược: window.onNativeResult({ id, ok, code?, name?, mime?, base64? }))

export type BridgeRequestType =
  | "GET_CONTEXT"
  | "PICK_EVIDENCE"
  | "SUBMISSION_COMPLETED"
  | "CLOSE_SCREEN";

export type BridgeEnvelopeRequest<P = Record<string, unknown>> = {
  version: "1.0";
  request_id: string;
  type: BridgeRequestType;
  payload: P;
};

export type BridgeEnvelopeResponse<P = Record<string, unknown>> = {
  version: "1.0";
  request_id: string;
  ok: boolean;
  payload?: P;
  error?: string;
};

export type HostContext = {
  case_id?: string;
  bridge_version: string;
  capabilities: string[];
  platform?: string;
};

export type PickedEvidenceResult = {
  file: File | null;
  uploadedEvidence?: {
    evidence_id: string;
    storage_ref: string;
    mime_type: string;
    size_bytes: number;
  };
  error?: string;
};

type LegacyNativeResult = {
  id: string;
  ok: boolean;
  code?: string;
  name?: string;
  mime?: string;
  base64?: string;
  evidence_id?: string;
};

type Post = (msg: string) => void;

declare global {
  interface Window {
    AppBridge?: { postMessage: Post };
    webkit?: { messageHandlers?: { app?: { postMessage: (m: string) => void } } };
    ReactNativeWebView?: { postMessage: Post };
    onNativeResponse?: (r: BridgeEnvelopeResponse) => void;
    onNativeResult?: (r: LegacyNativeResult) => void;
  }
}

const pending = new Map<string, (r: BridgeEnvelopeResponse) => void>();

function newRequestId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `br-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function poster(): Post | null {
  if (typeof window === "undefined") return null;
  if (window.ReactNativeWebView) return (m) => window.ReactNativeWebView!.postMessage(m);
  if (window.AppBridge) return (m) => window.AppBridge!.postMessage(m);
  const ios = window.webkit?.messageHandlers?.app;
  if (ios) return (m) => ios.postMessage(m);
  return null;
}

function ensureHandlersAttached() {
  if (typeof window === "undefined") return;
  if (!window.onNativeResponse) {
    window.onNativeResponse = (r: BridgeEnvelopeResponse) => {
      const resolve = pending.get(r.request_id);
      if (!resolve) return;
      pending.delete(r.request_id);
      resolve(r);
    };
  }
  if (!window.onNativeResult) {
    window.onNativeResult = (r: LegacyNativeResult) => {
      const resolve = pending.get(r.id);
      if (!resolve) return;
      pending.delete(r.id);
      resolve({
        version: "1.0",
        request_id: r.id,
        ok: r.ok,
        error: r.code,
        payload: {
          name: r.name,
          mime: r.mime,
          base64: r.base64,
          evidence_id: r.evidence_id,
        },
      });
    };
  }
}

export const hasNativeBridge = () => poster() !== null;

export function callBridge<P = Record<string, unknown>, R = Record<string, unknown>>(
  type: BridgeRequestType,
  payload: P,
  timeoutMs = 120_000
): Promise<BridgeEnvelopeResponse<R>> {
  const post = poster();
  if (!post) {
    return Promise.resolve({
      version: "1.0",
      request_id: "",
      ok: false,
      error: "UNSUPPORTED_CAPABILITY",
    });
  }
  ensureHandlersAttached();
  const request_id = newRequestId();
  const envelope: BridgeEnvelopeRequest<P> = {
    version: "1.0",
    request_id,
    type,
    payload,
  };
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      pending.delete(request_id);
      resolve({ version: "1.0", request_id, ok: false, error: "TIMEOUT" });
    }, timeoutMs);
    pending.set(request_id, (r) => {
      clearTimeout(timer);
      resolve(r as BridgeEnvelopeResponse<R>);
    });
    post(JSON.stringify(envelope));
  });
}

export async function getHostContext(): Promise<HostContext | null> {
  if (!hasNativeBridge()) return null;
  const res = await callBridge<Record<string, never>, HostContext>("GET_CONTEXT", {}, 5_000);
  if (!res.ok || !res.payload) return null;
  return res.payload;
}

/** Chụp/chọn ảnh hoặc PDF qua native. Trả null nếu không có native hoặc người dùng hủy. */
export async function nativePhoto(
  action: "takePhoto" | "pickPhoto",
  caseId = ""
): Promise<PickedEvidenceResult> {
  const source = action === "takePhoto" ? "camera" : "library";
  const allowed_types =
    action === "takePhoto"
      ? ["image/jpeg", "image/png"]
      : ["image/jpeg", "image/png", "image/webp", "application/pdf"];

  const r = await callBridge<
    { case_id: string; source: "camera" | "library"; allowed_types: string[] },
    {
      evidence_id?: string;
      storage_ref?: string;
      mime_type?: string;
      size_bytes?: number;
      name?: string;
      mime?: string;
      base64?: string;
    }
  >("PICK_EVIDENCE", { case_id: caseId, source, allowed_types });

  if (!r.ok || !r.payload) {
    if (r.error === "PERMISSION_DENIED") {
      return { file: null, error: "Chưa cấp quyền camera/ảnh cho ứng dụng." };
    }
    if (r.error === "USER_CANCELLED" || r.error === "CANCELLED") {
      return { file: null };
    }
    if (r.error === "UPLOAD_FAILED" || r.error === "TIMEOUT" || r.error === "ERROR" || r.error === "INVALID_MESSAGE") {
      return { file: null, error: "Không lấy được tệp bằng chứng từ thiết bị." };
    }
    return { file: null };
  }

  if (r.payload.evidence_id) {
    return {
      file: null,
      uploadedEvidence: {
        evidence_id: r.payload.evidence_id,
        storage_ref: r.payload.storage_ref || `${r.payload.evidence_id}.jpg`,
        mime_type: r.payload.mime_type || r.payload.mime || "image/jpeg",
        size_bytes: r.payload.size_bytes || 0,
      },
    };
  }

  if (!r.payload.base64) {
    return { file: null, error: "Dữ liệu tệp từ thiết bị không hợp lệ." };
  }

  const rawBase64 = r.payload.base64.includes(",")
    ? r.payload.base64.split(",", 2)[1]
    : r.payload.base64;
  const binary = atob(rawBase64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  const mime = r.payload.mime || "image/jpeg";
  const ext = mime === "application/pdf" ? "pdf" : mime === "image/png" ? "png" : mime === "image/webp" ? "webp" : "jpg";
  return {
    file: new File([bytes], r.payload.name || `evidence-${Date.now()}.${ext}`, { type: mime }),
  };
}

export async function notifySubmissionCompleted(
  caseId: string,
  explanationId: string,
  caseVersion = 1
): Promise<boolean> {
  if (!hasNativeBridge()) return false;
  const res = await callBridge<
    { case_id: string; explanation_id: string; case_version: number },
    { acknowledged?: boolean }
  >(
    "SUBMISSION_COMPLETED",
    { case_id: caseId, explanation_id: explanationId, case_version: caseVersion },
    5_000
  );
  return Boolean(res.ok && res.payload?.acknowledged);
}

export function closeScreen(hasUnsentChanges = false) {
  if (hasNativeBridge()) {
    void callBridge("CLOSE_SCREEN", { has_unsent_changes: hasUnsentChanges }, 3_000);
  } else if (typeof window !== "undefined") {
    if (window.history.length > 1) window.history.back();
    else window.close();
  }
}
