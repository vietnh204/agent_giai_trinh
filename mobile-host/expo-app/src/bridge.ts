import { Alert, Platform } from "react-native";
import * as ImagePicker from "expo-image-picker";
import * as DocumentPicker from "expo-document-picker";
import { File } from "expo-file-system";
import type { WebView, WebViewMessageEvent } from "react-native-webview";

export type BridgeRequestType =
  | "GET_CONTEXT"
  | "PICK_EVIDENCE"
  | "SUBMISSION_COMPLETED"
  | "CLOSE_SCREEN";

export type BridgeEnvelopeRequest = {
  version: "1.0";
  request_id: string;
  type: BridgeRequestType;
  payload: Record<string, unknown>;
};

export type BridgeEnvelopeResponse = {
  version: "1.0";
  request_id: string;
  ok: boolean;
  payload?: Record<string, unknown>;
  error?:
    | "USER_CANCELLED"
    | "PERMISSION_DENIED"
    | "TIMEOUT"
    | "UNSUPPORTED_CAPABILITY"
    | "INVALID_MESSAGE"
    | "UPLOAD_FAILED";
};

export type BridgeCallbacks = {
  allowedOrigin: string;
  initialCaseId?: string;
  onSubmissionCompleted?: (info: {
    case_id: string;
    explanation_id: string;
    case_version: number;
  }) => void;
  onCloseScreen?: (hasUnsentChanges: boolean) => void;
};

const MAX_MESSAGE_BYTES = 64 * 1024;
const MAX_EVIDENCE_BYTES = 10 * 1024 * 1024;
const SUPPORTED_TYPES = new Set([
  "GET_CONTEXT",
  "PICK_EVIDENCE",
  "SUBMISSION_COMPLETED",
  "CLOSE_SCREEN",
]);
const ALLOWED_MIME_TYPES = new Set([
  "image/jpeg",
  "image/png",
  "image/webp",
  "application/pdf",
]);

const handledRequestIds = new Set<string>();

function markHandled(requestId: string): boolean {
  if (handledRequestIds.has(requestId)) return false;
  if (handledRequestIds.size > 500) {
    const first = handledRequestIds.values().next().value;
    if (first) handledRequestIds.delete(first);
  }
  handledRequestIds.add(requestId);
  return true;
}

function isOriginAllowed(rawUrl: string | undefined, allowedOrigin: string): boolean {
  if (!rawUrl) return false;
  try {
    return new URL(rawUrl).origin === allowedOrigin;
  } catch {
    return false;
  }
}

function sendToWeb(
  webView: WebView<Record<string, unknown>> | null,
  response: BridgeEnvelopeResponse,
  legacyMode = false
) {
  if (!webView) return;
  const serialized = JSON.stringify(response);
  const legacyPayload = response.payload ?? {};
  const legacyJson = JSON.stringify({
    id: response.request_id,
    ok: response.ok,
    code: response.error,
    name: legacyPayload.name,
    mime: legacyPayload.mime,
    base64: legacyPayload.base64,
    evidence_id: legacyPayload.evidence_id,
  });

  const script = legacyMode
    ? `window.onNativeResult && window.onNativeResult(${legacyJson}); true;`
    : `window.onNativeResponse && window.onNativeResponse(${serialized}); window.onNativeResult && window.onNativeResult(${legacyJson}); true;`;

  webView.injectJavaScript(script);
}

function normalizeMime(rawMime: string | undefined, filename: string): string {
  const lowerMime = (rawMime || "").toLowerCase();
  if (lowerMime === "image/jpg") return "image/jpeg";
  if (ALLOWED_MIME_TYPES.has(lowerMime)) return lowerMime;
  const lowerName = filename.toLowerCase();
  if (lowerName.endsWith(".png")) return "image/png";
  if (lowerName.endsWith(".webp")) return "image/webp";
  if (lowerName.endsWith(".pdf")) return "application/pdf";
  return "image/jpeg";
}

async function pickFromCamera(): Promise<
  | { ok: true; name: string; mime: string; base64: string }
  | { ok: false; error: BridgeEnvelopeResponse["error"] }
> {
  const perm = await ImagePicker.requestCameraPermissionsAsync();
  if (!perm.granted) {
    return { ok: false, error: "PERMISSION_DENIED" };
  }
  const result = await ImagePicker.launchCameraAsync({
    mediaTypes: ["images"],
    quality: 0.78,
    base64: true,
  });
  if (result.canceled || !result.assets?.length) {
    return { ok: false, error: "USER_CANCELLED" };
  }
  const asset = result.assets[0];
  if (asset.fileSize && asset.fileSize > MAX_EVIDENCE_BYTES) {
    return { ok: false, error: "UPLOAD_FAILED" };
  }
  const base64 = asset.base64 || (await new File(asset.uri).base64());
  const name = asset.fileName || `camera-${Date.now()}.jpg`;
  const mime = normalizeMime(asset.mimeType, name);
  return { ok: true, name, mime, base64 };
}

async function pickFromPhotoLibrary(): Promise<
  | { ok: true; name: string; mime: string; base64: string }
  | { ok: false; error: BridgeEnvelopeResponse["error"] }
> {
  const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
  if (!perm.granted) {
    return { ok: false, error: "PERMISSION_DENIED" };
  }
  const result = await ImagePicker.launchImageLibraryAsync({
    mediaTypes: ["images"],
    quality: 0.8,
    base64: true,
  });
  if (result.canceled || !result.assets?.length) {
    return { ok: false, error: "USER_CANCELLED" };
  }
  const asset = result.assets[0];
  if (asset.fileSize && asset.fileSize > MAX_EVIDENCE_BYTES) {
    return { ok: false, error: "UPLOAD_FAILED" };
  }
  const base64 = asset.base64 || (await new File(asset.uri).base64());
  const name = asset.fileName || `library-${Date.now()}.jpg`;
  const mime = normalizeMime(asset.mimeType, name);
  return { ok: true, name, mime, base64 };
}

async function pickDocumentOrPdf(): Promise<
  | { ok: true; name: string; mime: string; base64: string }
  | { ok: false; error: BridgeEnvelopeResponse["error"] }
> {
  const result = await DocumentPicker.getDocumentAsync({
    type: ["image/jpeg", "image/png", "image/webp", "application/pdf"],
    copyToCacheDirectory: true,
    multiple: false,
  });
  if (result.canceled || !result.assets?.length) {
    return { ok: false, error: "USER_CANCELLED" };
  }
  const asset = result.assets[0];
  if (asset.size && asset.size > MAX_EVIDENCE_BYTES) {
    return { ok: false, error: "UPLOAD_FAILED" };
  }
  const mime = normalizeMime(asset.mimeType, asset.name);
  if (!ALLOWED_MIME_TYPES.has(mime)) {
    return { ok: false, error: "INVALID_MESSAGE" };
  }
  const base64 = await new File(asset.uri).base64();
  return { ok: true, name: asset.name, mime, base64 };
}

function chooseLibraryOrDocument(): Promise<"library" | "document" | "cancel"> {
  return new Promise((resolve) => {
    Alert.alert(
      "Đính kèm bằng chứng",
      "Chọn nguồn tệp bạn muốn tải lên (tối đa 10 MB)",
      [
        { text: "Thư viện ảnh", onPress: () => resolve("library") },
        { text: "Tệp PDF / Tài liệu", onPress: () => resolve("document") },
        { text: "Hủy", style: "cancel", onPress: () => resolve("cancel") },
      ],
      { cancelable: true, onDismiss: () => resolve("cancel") }
    );
  });
}

function parseIncomingMessage(
  raw: string
): { envelope: BridgeEnvelopeRequest; legacy: boolean } | null {
  if (!raw || raw.length > MAX_MESSAGE_BYTES) return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return null;
  const obj = parsed as Record<string, unknown>;

  // Chuẩn envelope v1.0
  if (obj.version === "1.0" && typeof obj.request_id === "string" && obj.request_id.length > 0) {
    if (
      typeof obj.type !== "string" ||
      !SUPPORTED_TYPES.has(obj.type) ||
      !obj.payload ||
      typeof obj.payload !== "object" ||
      Array.isArray(obj.payload)
    ) {
      return null;
    }
    return {
      envelope: {
        version: "1.0",
        request_id: obj.request_id,
        type: obj.type as BridgeRequestType,
        payload: obj.payload as Record<string, unknown>,
      },
      legacy: false,
    };
  }

  // Tương thích ngược format cũ { id, action }
  if (typeof obj.id === "string" && obj.id.length > 0 && typeof obj.action === "string") {
    if (obj.action === "takePhoto") {
      return {
        envelope: {
          version: "1.0",
          request_id: obj.id,
          type: "PICK_EVIDENCE",
          payload: { source: "camera" },
        },
        legacy: true,
      };
    }
    if (obj.action === "pickPhoto") {
      return {
        envelope: {
          version: "1.0",
          request_id: obj.id,
          type: "PICK_EVIDENCE",
          payload: { source: "library" },
        },
        legacy: true,
      };
    }
    if (obj.action === "closeScreen") {
      return {
        envelope: {
          version: "1.0",
          request_id: obj.id,
          type: "CLOSE_SCREEN",
          payload: { has_unsent_changes: false },
        },
        legacy: true,
      };
    }
  }

  return null;
}

export async function handleWebViewBridgeMessage(
  event: WebViewMessageEvent,
  webView: WebView<Record<string, unknown>> | null,
  callbacks: BridgeCallbacks
): Promise<void> {
  if (!isOriginAllowed(event.nativeEvent.url, callbacks.allowedOrigin)) {
    return;
  }

  const parsed = parseIncomingMessage(event.nativeEvent.data);
  if (!parsed) {
    return;
  }

  const { envelope, legacy } = parsed;
  if (!markHandled(envelope.request_id)) {
    return;
  }

  switch (envelope.type) {
    case "GET_CONTEXT": {
      sendToWeb(
        webView,
        {
          version: "1.0",
          request_id: envelope.request_id,
          ok: true,
          payload: {
            case_id: callbacks.initialCaseId || undefined,
            bridge_version: "1.0",
            platform: Platform.OS,
            capabilities: [
              "GET_CONTEXT",
              "PICK_EVIDENCE",
              "SUBMISSION_COMPLETED",
              "CLOSE_SCREEN",
              "CAMERA",
              "PHOTO_LIBRARY",
              "PDF_PICKER",
            ],
          },
        },
        legacy
      );
      return;
    }

    case "PICK_EVIDENCE": {
      try {
        const source = envelope.payload.source === "camera" ? "camera" : "library";
        let picked:
          | { ok: true; name: string; mime: string; base64: string }
          | { ok: false; error: BridgeEnvelopeResponse["error"] };

        if (source === "camera") {
          picked = await pickFromCamera();
        } else {
          const choice = await chooseLibraryOrDocument();
          if (choice === "cancel") {
            picked = { ok: false, error: "USER_CANCELLED" };
          } else if (choice === "document") {
            picked = await pickDocumentOrPdf();
          } else {
            picked = await pickFromPhotoLibrary();
          }
        }

        if (!picked.ok) {
          sendToWeb(
            webView,
            {
              version: "1.0",
              request_id: envelope.request_id,
              ok: false,
              error: picked.error,
            },
            legacy
          );
          return;
        }

        sendToWeb(
          webView,
          {
            version: "1.0",
            request_id: envelope.request_id,
            ok: true,
            payload: {
              name: picked.name,
              mime: picked.mime,
              base64: picked.base64,
            },
          },
          legacy
        );
      } catch {
        sendToWeb(
          webView,
          {
            version: "1.0",
            request_id: envelope.request_id,
            ok: false,
            error: "UPLOAD_FAILED",
          },
          legacy
        );
      }
      return;
    }

    case "SUBMISSION_COMPLETED": {
      const caseId = String(envelope.payload.case_id || "");
      const explanationId = String(envelope.payload.explanation_id || "");
      const caseVersion = Number(envelope.payload.case_version || 1);
      callbacks.onSubmissionCompleted?.({
        case_id: caseId,
        explanation_id: explanationId,
        case_version: caseVersion,
      });
      sendToWeb(
        webView,
        {
          version: "1.0",
          request_id: envelope.request_id,
          ok: true,
          payload: { acknowledged: true },
        },
        legacy
      );
      return;
    }

    case "CLOSE_SCREEN": {
      const hasUnsentChanges = Boolean(envelope.payload.has_unsent_changes);
      callbacks.onCloseScreen?.(hasUnsentChanges);
      sendToWeb(
        webView,
        {
          version: "1.0",
          request_id: envelope.request_id,
          ok: true,
          payload: { acknowledged: true },
        },
        legacy
      );
      return;
    }
  }
}
