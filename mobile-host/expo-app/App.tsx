import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  BackHandler,
  Linking,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import Constants from "expo-constants";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { Ionicons } from "@expo/vector-icons";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { WebView, type WebViewMessageEvent, type WebViewNavigation } from "react-native-webview";
import type { WebViewErrorEvent, WebViewHttpErrorEvent } from "react-native-webview/lib/WebViewTypes";
import { handleWebViewBridgeMessage } from "./src/bridge";
import ServerConfigModal, { normalizeServerUrl } from "./src/ServerConfigModal";

const STORAGE_URL_KEY = "gsm_webview_server_url";
const STORAGE_CASE_KEY = "gsm_webview_initial_case_id";

function detectLanWebUrl(): string | null {
  const hostUri =
    Constants.expoConfig?.hostUri ||
    (Constants as unknown as { expoGoConfig?: { debuggerHost?: string } }).expoGoConfig
      ?.debuggerHost;
  if (!hostUri) return null;
  const host = hostUri.split(":")[0]?.trim();
  if (!host || host === "127.0.0.1" || host === "localhost") return null;
  return `http://${host}:3000`;
}

function getDefaultServerUrl(detectedLanUrl: string | null): string {
  const envUrl = process.env.EXPO_PUBLIC_WEB_URL
    ? normalizeServerUrl(process.env.EXPO_PUBLIC_WEB_URL)
    : null;
  if (envUrl) return envUrl;
  if (detectedLanUrl) return detectedLanUrl;
  return Platform.OS === "android" ? "http://10.0.2.2:3000" : "http://localhost:3000";
}

function MainApp() {
  const detectedLanUrl = useMemo(() => detectLanWebUrl(), []);
  const webViewRef = useRef<WebView<Record<string, unknown>> | null>(null);

  const [serverUrl, setServerUrl] = useState<string>(() =>
    getDefaultServerUrl(detectedLanUrl)
  );
  const [initialCaseId, setInitialCaseId] = useState<string>("");
  const [ready, setReady] = useState(false);
  const [canGoBack, setCanGoBack] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [configOpen, setConfigOpen] = useState(false);
  const [hostNotice, setHostNotice] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  useEffect(() => {
    Promise.all([
      AsyncStorage.getItem(STORAGE_URL_KEY),
      AsyncStorage.getItem(STORAGE_CASE_KEY),
    ])
      .then(([savedUrl, savedCase]) => {
        const normalized = savedUrl ? normalizeServerUrl(savedUrl) : null;
        if (normalized) setServerUrl(normalized);
        if (savedCase) setInitialCaseId(savedCase);
      })
      .finally(() => setReady(true));
  }, []);

  useEffect(() => {
    if (!hostNotice) return;
    const t = setTimeout(() => setHostNotice(null), 4000);
    return () => clearTimeout(t);
  }, [hostNotice]);

  useEffect(() => {
    if (Platform.OS !== "android") return;
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (canGoBack && webViewRef.current) {
        webViewRef.current.goBack();
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [canGoBack]);

  const allowedOrigin = useMemo(() => {
    try {
      return new URL(serverUrl).origin;
    } catch {
      return "";
    }
  }, [serverUrl]);

  const handleSaveConfig = async (nextUrl: string, nextCaseId: string) => {
    setServerUrl(nextUrl);
    setInitialCaseId(nextCaseId);
    setConfigOpen(false);
    setLoadError(null);
    setReloadNonce((n) => n + 1);
    await Promise.all([
      AsyncStorage.setItem(STORAGE_URL_KEY, nextUrl),
      AsyncStorage.setItem(STORAGE_CASE_KEY, nextCaseId),
    ]);
  };

  const handleReload = useCallback(() => {
    setLoadError(null);
    setReloadNonce((n) => n + 1);
    webViewRef.current?.reload();
  }, []);

  const handleShouldStartLoad = useCallback(
    (req: { url: string }) => {
      const { url } = req;
      if (url.startsWith("tel:") || url.startsWith("mailto:")) {
        void Linking.openURL(url);
        return false;
      }
      if (url.startsWith("http://") || url.startsWith("https://")) {
        try {
          if (new URL(url).origin === allowedOrigin) return true;
        } catch {
          return false;
        }
        void Linking.openURL(url);
        return false;
      }
      return false;
    },
    [allowedOrigin]
  );

  const handleNavigationChange = (navState: WebViewNavigation) => {
    setCanGoBack(navState.canGoBack);
  };

  if (!ready) {
    return (
      <SafeAreaView style={styles.centerScreen}>
        <ActivityIndicator size="large" color="#00696e" />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={["top", "bottom"]}>
      <StatusBar style="dark" />

      {/* Compact native WebView host bar */}
      <View style={styles.hostBar}>
        <View style={styles.hostLeft}>
          <Pressable
            onPress={() => canGoBack && webViewRef.current?.goBack()}
            disabled={!canGoBack}
            accessibilityLabel="Quay lại"
            style={[styles.iconBtn, !canGoBack && styles.iconBtnDisabled]}
          >
            <Ionicons
              name="chevron-back"
              size={20}
              color={canGoBack ? "#0f172a" : "#cbd5e1"}
            />
          </Pressable>
          <View style={styles.titleWrap}>
            <Text style={styles.brandText} numberOfLines={1}>
              GSM Driver WebView
            </Text>
            <Text style={styles.originText} numberOfLines={1}>
              {allowedOrigin}
              {initialCaseId ? ` • #${initialCaseId}` : ""}
            </Text>
          </View>
        </View>

        <View style={styles.hostActions}>
          <Pressable
            onPress={handleReload}
            accessibilityLabel="Tải lại"
            style={styles.iconBtn}
          >
            <Ionicons name="refresh" size={18} color="#00696e" />
          </Pressable>
          <Pressable
            onPress={() => setConfigOpen(true)}
            accessibilityLabel="Cấu hình máy chủ"
            style={styles.iconBtn}
          >
            <Ionicons name="settings-outline" size={18} color="#0f172a" />
          </Pressable>
        </View>
      </View>

      {hostNotice ? (
        <View style={styles.noticeBanner}>
          <Ionicons name="checkmark-circle" size={16} color="#065f46" />
          <Text style={styles.noticeText}>{hostNotice}</Text>
        </View>
      ) : null}

      <View style={styles.webviewWrap}>
        {loadError ? (
          <View style={styles.errorBox}>
            <Ionicons name="cloud-offline-outline" size={44} color="#00696e" />
            <Text style={styles.errorTitle}>Không kết nối được Web App</Text>
            <Text style={styles.errorDesc}>{loadError}</Text>
            <View style={styles.guideBox}>
              <Text style={styles.guideLine}>1. Chạy backend: python -m backend.api</Text>
              <Text style={styles.guideLine}>
                2. Chạy web trên LAN: npm run dev:lan (trong web/driver-app)
              </Text>
              <Text style={styles.guideLine}>
                3. Đảm bảo điện thoại và máy tính cùng Wi-Fi, đúng IP cổng 3000
              </Text>
            </View>
            <View style={styles.errorBtns}>
              <Pressable onPress={handleReload} style={styles.primaryBtn}>
                <Text style={styles.primaryBtnText}>Thử lại</Text>
              </Pressable>
              <Pressable
                onPress={() => setConfigOpen(true)}
                style={styles.secondaryBtn}
              >
                <Text style={styles.secondaryBtnText}>Đổi URL</Text>
              </Pressable>
            </View>
          </View>
        ) : (
          <WebView<Record<string, unknown>>
            key={`${serverUrl}-${reloadNonce}`}
            ref={webViewRef}
            source={{ uri: serverUrl }}
            style={styles.webview}
            javaScriptEnabled
            domStorageEnabled
            sharedCookiesEnabled
            thirdPartyCookiesEnabled
            allowsInlineMediaPlayback
            allowsBackForwardNavigationGestures
            pullToRefreshEnabled
            injectedJavaScriptBeforeContentLoaded={`window.__GSM_WEBVIEW_HOST__ = { version: "1.0", platform: "${Platform.OS}" }; true;`}
            onLoadStart={() => {
              setIsLoading(true);
              setLoadError(null);
            }}
            onLoadEnd={() => setIsLoading(false)}
            onError={(syntheticEvent: WebViewErrorEvent) => {
              setIsLoading(false);
              const desc =
                syntheticEvent.nativeEvent.description ||
                "Kiểm tra lại kết nối mạng hoặc địa chỉ máy chủ.";
              setLoadError(`${desc} (${serverUrl})`);
            }}
            onHttpError={(syntheticEvent: WebViewHttpErrorEvent) => {
              if (syntheticEvent.nativeEvent.statusCode >= 500) {
                setLoadError(
                  `Máy chủ phản hồi lỗi HTTP ${syntheticEvent.nativeEvent.statusCode}`
                );
              }
            }}
            onNavigationStateChange={handleNavigationChange}
            onShouldStartLoadWithRequest={handleShouldStartLoad}
            onMessage={(event: WebViewMessageEvent) => {
              void handleWebViewBridgeMessage(event, webViewRef.current, {
                allowedOrigin,
                initialCaseId,
                onSubmissionCompleted: ({ case_id, explanation_id }) => {
                  setHostNotice(
                    `Đã tiếp nhận giải trình ${case_id || ""} (${explanation_id})`
                  );
                },
                onCloseScreen: () => {
                  setHostNotice("Bridge CLOSE_SCREEN: đã quay về màn hình chính.");
                },
              });
            }}
          />
        )}

        {isLoading && !loadError ? (
          <View style={styles.loadingOverlay} pointerEvents="none">
            <ActivityIndicator size="small" color="#00696e" />
          </View>
        ) : null}
      </View>

      <ServerConfigModal
        visible={configOpen}
        currentUrl={serverUrl}
        currentCaseId={initialCaseId}
        detectedLanUrl={detectedLanUrl}
        onClose={() => setConfigOpen(false)}
        onSave={(url, cid) => {
          void handleSaveConfig(url, cid);
        }}
      />
    </SafeAreaView>
  );
}

export default function App() {
  return (
    <SafeAreaProvider>
      <MainApp />
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  centerScreen: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#faf8ff",
  },
  container: {
    flex: 1,
    backgroundColor: "#ffffff",
  },
  hostBar: {
    height: 46,
    paddingHorizontal: 10,
    borderBottomWidth: 1,
    borderBottomColor: "#e2e8f0",
    backgroundColor: "#ffffff",
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  hostLeft: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  titleWrap: {
    flex: 1,
  },
  brandText: {
    fontSize: 13,
    fontWeight: "800",
    color: "#00696e",
  },
  originText: {
    fontSize: 11,
    color: "#64748b",
  },
  hostActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
  },
  iconBtn: {
    width: 34,
    height: 34,
    borderRadius: 10,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#f8fafc",
  },
  iconBtnDisabled: {
    opacity: 0.5,
  },
  noticeBanner: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 8,
    backgroundColor: "#ecfdf5",
    borderBottomWidth: 1,
    borderBottomColor: "#a7f3d0",
  },
  noticeText: {
    flex: 1,
    fontSize: 12,
    fontWeight: "700",
    color: "#065f46",
  },
  webviewWrap: {
    flex: 1,
    backgroundColor: "#faf8ff",
  },
  webview: {
    flex: 1,
  },
  loadingOverlay: {
    position: "absolute",
    top: 10,
    right: 10,
    backgroundColor: "rgba(255,255,255,0.9)",
    borderRadius: 999,
    padding: 6,
    borderWidth: 1,
    borderColor: "#e2e8f0",
  },
  errorBox: {
    flex: 1,
    padding: 24,
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
  },
  errorTitle: {
    fontSize: 17,
    fontWeight: "800",
    color: "#0f172a",
    textAlign: "center",
  },
  errorDesc: {
    fontSize: 13,
    color: "#475569",
    textAlign: "center",
    lineHeight: 19,
  },
  guideBox: {
    width: "100%",
    backgroundColor: "#f8fafc",
    borderWidth: 1,
    borderColor: "#e2e8f0",
    borderRadius: 14,
    padding: 12,
    gap: 6,
    marginTop: 4,
  },
  guideLine: {
    fontSize: 12,
    color: "#334155",
  },
  errorBtns: {
    flexDirection: "row",
    gap: 10,
    marginTop: 8,
  },
  primaryBtn: {
    backgroundColor: "#00696e",
    paddingHorizontal: 18,
    paddingVertical: 11,
    borderRadius: 12,
  },
  primaryBtnText: {
    color: "#ffffff",
    fontWeight: "700",
    fontSize: 13,
  },
  secondaryBtn: {
    backgroundColor: "#e2e8f0",
    paddingHorizontal: 18,
    paddingVertical: 11,
    borderRadius: 12,
  },
  secondaryBtnText: {
    color: "#0f172a",
    fontWeight: "700",
    fontSize: 13,
  },
});
