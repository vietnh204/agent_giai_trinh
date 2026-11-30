import React, { useEffect, useState } from "react";
import {
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";

type ServerConfigModalProps = {
  visible: boolean;
  currentUrl: string;
  currentCaseId: string;
  detectedLanUrl: string | null;
  onClose: () => void;
  onSave: (url: string, caseId: string) => void;
};

export function normalizeServerUrl(raw: string): string | null {
  const trimmed = raw.trim().replace(/\/+$/, "");
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
    return parsed.origin + (parsed.pathname === "/" ? "" : parsed.pathname);
  } catch {
    return null;
  }
}

export default function ServerConfigModal({
  visible,
  currentUrl,
  currentCaseId,
  detectedLanUrl,
  onClose,
  onSave,
}: ServerConfigModalProps) {
  const [urlInput, setUrlInput] = useState(currentUrl);
  const [caseInput, setCaseInput] = useState(currentCaseId);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (visible) {
      setUrlInput(currentUrl);
      setCaseInput(currentCaseId);
      setError(null);
    }
  }, [visible, currentUrl, currentCaseId]);

  const presets = [
    ...(detectedLanUrl
      ? [{ label: "Wi-Fi LAN (tự nhận diện)", url: detectedLanUrl }]
      : []),
    { label: "Android Emulator", url: "http://10.0.2.2:3000" },
    { label: "iOS Simulator / Local", url: "http://localhost:3000" },
  ];

  const handleApply = () => {
    const normalized = normalizeServerUrl(urlInput);
    if (!normalized) {
      setError("URL không hợp lệ. Ví dụ: http://192.168.1.15:3000");
      return;
    }
    onSave(normalized, caseInput.trim());
  };

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={styles.sheet}>
          <Text style={styles.title}>Cấu hình WebView Host</Text>
          <Text style={styles.subtitle}>
            Nhập địa chỉ Next.js driver-app (cổng 3000) cùng mạng Wi-Fi với điện thoại.
          </Text>

          <ScrollView style={styles.body} keyboardShouldPersistTaps="handled">
            <Text style={styles.label}>URL máy chủ Web App</Text>
            <TextInput
              value={urlInput}
              onChangeText={(text) => {
                setUrlInput(text);
                setError(null);
              }}
              placeholder="http://192.168.1.15:3000"
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
              style={styles.input}
            />

            <Text style={styles.label}>Chọn nhanh</Text>
            <View style={styles.presetRow}>
              {presets.map((p) => (
                <Pressable
                  key={p.url}
                  onPress={() => {
                    setUrlInput(p.url);
                    setError(null);
                  }}
                  style={[
                    styles.presetChip,
                    urlInput.trim() === p.url && styles.presetChipActive,
                  ]}
                >
                  <Text
                    style={[
                      styles.presetText,
                      urlInput.trim() === p.url && styles.presetTextActive,
                    ]}
                  >
                    {p.label}
                  </Text>
                </Pressable>
              ))}
            </View>

            <Text style={styles.label}>Mã hồ sơ khởi tạo (tuỳ chọn, GET_CONTEXT)</Text>
            <TextInput
              value={caseInput}
              onChangeText={setCaseInput}
              placeholder="VD: DEMO_C001 (để trống nếu mở tổng quan)"
              autoCapitalize="characters"
              autoCorrect={false}
              style={styles.input}
            />

            {error ? <Text style={styles.error}>{error}</Text> : null}
          </ScrollView>

          <View style={styles.actions}>
            <Pressable onPress={onClose} style={[styles.btn, styles.btnGhost]}>
              <Text style={styles.btnGhostText}>Đóng</Text>
            </Pressable>
            <Pressable onPress={handleApply} style={[styles.btn, styles.btnPrimary]}>
              <Text style={styles.btnPrimaryText}>Lưu &amp; Tải lại</Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(15, 23, 42, 0.55)",
    justifyContent: "flex-end",
  },
  sheet: {
    backgroundColor: "#ffffff",
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    padding: 20,
    maxHeight: "85%",
  },
  title: {
    fontSize: 18,
    fontWeight: "800",
    color: "#0f172a",
  },
  subtitle: {
    fontSize: 13,
    color: "#475569",
    marginTop: 4,
    marginBottom: 14,
    lineHeight: 18,
  },
  body: {
    marginBottom: 14,
  },
  label: {
    fontSize: 12,
    fontWeight: "700",
    color: "#334155",
    marginTop: 10,
    marginBottom: 6,
  },
  input: {
    borderWidth: 1,
    borderColor: "#cbd5e1",
    borderRadius: 12,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
    color: "#0f172a",
    backgroundColor: "#f8fafc",
  },
  presetRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  presetChip: {
    paddingHorizontal: 10,
    paddingVertical: 7,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#cbd5e1",
    backgroundColor: "#f8fafc",
  },
  presetChipActive: {
    borderColor: "#00696e",
    backgroundColor: "#dff5f6",
  },
  presetText: {
    fontSize: 12,
    fontWeight: "600",
    color: "#334155",
  },
  presetTextActive: {
    color: "#004d50",
  },
  error: {
    marginTop: 10,
    fontSize: 12,
    fontWeight: "600",
    color: "#b91c1c",
    backgroundColor: "#fef2f2",
    padding: 10,
    borderRadius: 10,
  },
  actions: {
    flexDirection: "row",
    gap: 10,
    paddingTop: 8,
    borderTopWidth: 1,
    borderTopColor: "#f1f5f9",
  },
  btn: {
    flex: 1,
    paddingVertical: 12,
    borderRadius: 12,
    alignItems: "center",
  },
  btnGhost: {
    backgroundColor: "#f1f5f9",
  },
  btnGhostText: {
    fontSize: 14,
    fontWeight: "700",
    color: "#475569",
  },
  btnPrimary: {
    backgroundColor: "#00696e",
  },
  btnPrimaryText: {
    fontSize: 14,
    fontWeight: "700",
    color: "#ffffff",
  },
});
