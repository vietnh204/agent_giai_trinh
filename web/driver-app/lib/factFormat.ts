// Từ điển hiển thị dùng chung + template theo bảng cho fact có cấu trúc (backend: source_table / fields).
// Nhãn tiếng Việt cho tên cột và giá trị enum; định dạng giờ, tiền, quãng đường; bỏ trường rỗng hoặc 0 vô nghĩa.
import { EVENT_TYPE } from "@/components/CaseDetailModal";

export interface ScanFact {
  text: string;
  source_refs?: string[];
  source_table?: string | null;
  source_id?: string | null;
  data_status?: string | null;
  fields?: Record<string, unknown> | null;
}

export type Tone = "verified" | "asserted" | "neutral";
export interface FactRow { label: string; value: string }
export interface FactCard { table: string; title: string; headline?: string; badge?: { label: string; tone: Tone }; rows: FactRow[] }

export const TABLE_LABEL: Record<string, string> = {
  account_link: "Liên kết tài khoản",
  account_security_log: "Bảo mật tài khoản",
  app_event_log: "Nhật ký ứng dụng",
  communication_log: "Liên lạc",
  delivery_order: "Đơn giao hàng",
  depot_repair_order: "Phiếu sửa chữa",
  device_info: "Thiết bị",
  driver_gps_ping: "Điểm GPS",
  driver_status_log: "Trạng thái tài xế",
  map_context: "Bối cảnh bản đồ",
  payment_transaction: "Giao dịch thanh toán",
  support_case: "Hồ sơ hỗ trợ",
  trip_event: "Sự kiện chuyến",
  trip_media: "Ảnh/video chuyến",
  trip_offer: "Lời mời chuyến",
  trip_route: "Lộ trình thực tế",
  vehicle_registry: "Đăng ký xe",
};

export const FIELD_LABEL: Record<string, string> = {
  related_account_id: "Tài khoản liên quan",
  link_type: "Loại liên kết",
  link_strength: "Độ liên kết",
  first_seen: "Thấy lần đầu",
  last_seen: "Thấy gần nhất",
  txn_type: "Loại giao dịch",
  amount: "Số tiền",
  status: "Trạng thái",
  method: "Phương thức",
  instrument_hash: "Mã phương tiện thanh toán",
  counterpart_ref: "Bên kia",
  ref_trip_id: "Chuyến liên quan",
  created_at: "Tạo lúc",
  created_by: "Tạo bởi",
  case_type: "Loại hồ sơ",
  summary: "Nội dung",
  outcome: "Kết quả",
  event_type: "Sự kiện",
  actor: "Người thực hiện",
  verification: "Mức xác minh",
  event_created_at: "Thời điểm",
  event_received_at: "Hệ thống nhận lúc",
  cancel_by: "Hủy bởi",
  cancel_reason_code: "Lý do hủy",
  customer_ref: "Khách",
  context_type: "Loại bối cảnh",
  area_name: "Khu vực",
  severity: "Mức độ",
  valid_from: "Hiệu lực từ",
  valid_to: "Hiệu lực đến",
  accessibility_note: "Ghi chú",
  restriction_type: "Loại hạn chế",
  speed_limit_kmh: "Giới hạn tốc độ",
  gps_quality_zone: "Vùng GPS kém",
  actual_distance_m: "Quãng đường",
  actual_duration_sec: "Thời lượng",
  channel: "Kênh",
  direction: "Chiều",
  started_at: "Bắt đầu",
  duration_sec: "Thời lượng",
  answered: "Nghe máy",
  message_text: "Nội dung tin nhắn",
  sender_role: "Người gửi",
  battery_level: "Pin (%)",
  power_saving_mode: "Tiết kiệm pin",
  location_permission: "Quyền vị trí",
  last_boot_at: "Khởi động lại lúc",
  mock_location: "Giả lập vị trí",
  rooted: "Máy đã root",
  model: "Mẫu máy",
  accuracy_m: "Sai số GPS",
  provider: "Nguồn vị trí",
  speed: "Tốc độ",
  is_mock_flag: "Cờ giả lập",
  gap_seconds: "Khoảng trống",
  response: "Phản hồi",
  response_time_ms: "Thời gian phản hồi",
  sent_at: "Gửi lúc",
  displayed_at: "Hiển thị lúc",
  responded_at: "Phản hồi lúc",
  price: "Giá cước",
  client_time: "Giờ máy",
  server_time: "Giờ máy chủ",
  error_code: "Mã lỗi",
  from_time: "Từ",
  to_time: "Đến",
  check_in: "Vào xưởng",
  check_out: "Ra xưởng",
  ticket_created_at: "Lập phiếu lúc",
  uploaded_at: "Tải lên lúc",
  media_type: "Loại tệp",
  validity_status: "Hiệu lực so với chuyến",
};

export const ENUM_LABEL: Record<string, string> = {
  ...EVENT_TYPE,
  ACQUAINTANCE: "Người quen",
  SHARED_DEVICE: "Dùng chung thiết bị",
  PAYMENT: "Khách thanh toán chuyến",
  TRANSFER_IN: "Khách chuyển cho tài xế",
  REFUND: "Hoàn tiền",
  FEE_CLAIM: "Yêu cầu phụ phí",
  SETTLED: "Đã quyết toán",
  PENDING: "Đang chờ",
  FAILED: "Thất bại",
  WALLET: "Ví điện tử",
  CASH: "Tiền mặt",
  CARD: "Thẻ",
  COMPLAINT: "Khiếu nại",
  FEE_DISPUTE: "Tranh chấp phí",
  LOST_ITEM: "Thất lạc đồ",
  VEHICLE_BREAKDOWN: "Xe hỏng",
  ESCALATED: "Đã chuyển cấp trên",
  SYSTEM: "Hệ thống",
  DRIVER: "Tài xế",
  CUSTOMER: "Khách",
  SYSTEM_VERIFIED: "Hệ thống xác minh",
  DRIVER_ASSERTED: "Tài xế tự khai",
  AREA_PROFILE: "Đặc điểm khu vực",
  ACCESS_NOTE: "Ghi chú lối vào",
  CHARGING_STATION: "Trạm sạc",
  GPS_QUALITY_ZONE: "Vùng GPS kém",
  RESTRICTION: "Hạn chế lưu thông",
  ROAD_CLOSURE: "Đóng đường",
  SPEED_ZONE: "Vùng giới hạn tốc độ",
  TUNNEL: "Hầm",
  NO_STOPPING: "Cấm dừng",
  NO_ACCESS: "Cấm vào",
  ACTIVE_IN_WINDOW: "Đang hiệu lực trong thời gian hồ sơ",
  EXPIRED_BEFORE_TRIP: "Đã hết hạn trước chuyến",
  NOT_YET_VALID: "Chưa có hiệu lực",
  LOW: "Thấp",
  MEDIUM: "Trung bình",
  HIGH: "Cao",
  CALL: "Cuộc gọi",
  CHAT: "Tin nhắn",
  IN: "Đến",
  OUT: "Đi",
  ACCEPT: "Nhận",
  REJECT: "Từ chối",
  TIMEOUT: "Hết giờ",
  ALWAYS: "Luôn cho phép",
};

// Khóa trùng với hồ sơ hoặc đã nằm ở ref chân thẻ: không lặp lại trong thân thẻ (vẫn xem được ở bản ghi gốc).
const HIDDEN = new Set([
  "id", "driver_ref", "trip_id", "case_id", "account_id", "device_id", "source_ref", "source", "map_version", "currency",
  "event_id", "txn_id", "support_case_id", "offer_id", "media_id", "ticket_id", "polygon_geojson", "actual_polyline",
]);
const BOOL_KEYS = new Set(["answered", "power_saving_mode", "mock_location", "rooted", "is_mock_flag", "is_background",
  "screen_on", "via_masked", "edit_flag", "gps_quality_zone", "can_drive_after", "is_partner"]);

// shortcut: lấy đúng giờ như chuỗi đã lưu (giờ địa phương của dữ liệu), không quy đổi múi giờ; đổi khi DB lưu UTC có offset.
export const fmtTime = (v: unknown) => {
  const m = String(v).match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/);
  return m ? `${m[3]}/${m[2]} ${m[4]}:${m[5]}` : String(v);
};
export const fmtMoney = (n: unknown, currency = "VND") =>
  currency === "VND" ? `${new Intl.NumberFormat("vi-VN").format(Number(n))} ₫` : `${n} ${currency}`;
export const fmtDistance = (m: unknown) => {
  const v = Number(m);
  return v < 1000 ? `${Math.round(v)} m` : `${(v / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} km`;
};
export const fmtSeconds = (s: unknown) => {
  const min = Math.round(Number(s) / 60);
  if (min < 1) return `${Math.round(Number(s))} giây`;
  return min < 60 ? `${min} phút` : `${Math.floor(min / 60)} giờ${min % 60 ? ` ${min % 60} phút` : ""}`;
};
const enumLabel = (v: unknown) => ENUM_LABEL[String(v)] ?? String(v);
const isTimeKey = (k: string) => /(_at|_time|^first_seen|^last_seen|^valid_from|^valid_to|^check_in|^check_out|^from_time|^to_time)$/.test(k);
const isCountKey = (k: string) => /(_count|_30d)$/.test(k);
const parseJson = (v: unknown): unknown => {
  try { return typeof v === "string" ? JSON.parse(v) : v; } catch { return v; }
};
const isEmpty = (v: unknown) => {
  if (v === null || v === undefined || v === "") return true;
  const p = parseJson(v);
  return (Array.isArray(p) && !p.length) || (typeof p === "object" && p !== null && !Object.keys(p).length);
};

/** Một giá trị → chữ dễ đọc theo tên cột. */
export function fmtValue(key: string, v: unknown, fields: Record<string, unknown> = {}): string {
  if (BOOL_KEYS.has(key) || key.startsWith("is_")) return Number(v) ? "Có" : "Không";
  if (isTimeKey(key)) return fmtTime(v);
  if (["amount", "price", "cost", "quoted_fare", "final_fare"].includes(key)) return fmtMoney(v, String(fields.currency ?? "VND"));
  if (/(_m|_distance_m)$/.test(key) && typeof v === "number") return fmtDistance(v);
  if (/(_sec|_seconds)$/.test(key) && typeof v === "number") return fmtSeconds(v);
  if (key.endsWith("_ms")) return `${v} ms`;
  if (key === "speed_limit_kmh") return `${v} km/h`;
  if (key === "link_strength") return `${Math.round(Number(v) * 100)}%`;
  if (key.endsWith("_json")) {
    const p = parseJson(v);
    return Array.isArray(p) ? `${p.length} mục` : typeof p === "object" ? JSON.stringify(p) : String(v);
  }
  return enumLabel(v);
}

/** Các trường còn lại (chưa template nào dùng) → hàng nhãn/giá trị; bỏ trường rỗng và đếm bằng 0. */
function restRows(fields: Record<string, unknown>, used: string[]): FactRow[] {
  return Object.entries(fields)
    .filter(([k, v]) => !HIDDEN.has(k) && !used.includes(k) && !isEmpty(v) && !(isCountKey(k) && Number(v) === 0))
    .map(([k, v]) => ({ label: FIELD_LABEL[k] ?? k, value: fmtValue(k, v, fields) }));
}

type Template = (f: Record<string, unknown>) => { title?: string; headline?: string; badge?: FactCard["badge"]; rows?: FactRow[]; used: string[] };

const TEMPLATES: Record<string, Template> = {
  account_link: (f) => {
    const devices = parseJson(f.shared_device_ids_json);
    const together = f.trips_together_30d != null ? `${f.trips_together_count ?? "—"} (30 ngày: ${f.trips_together_30d})` : `${f.trips_together_count ?? "—"}`;
    return {
      title: `Liên kết với ${f.related_account_id ?? "—"}`,
      headline: [f.link_type && enumLabel(f.link_type), f.link_strength != null && `độ liên kết ${fmtValue("link_strength", f.link_strength)}`].filter(Boolean).join(" · "),
      rows: [
        { label: "Chung IP / thiết bị / thẻ", value: `${f.shared_ip_count ?? 0} / ${Array.isArray(devices) ? devices.length : 0} / ${f.shared_instrument_count ?? 0}` },
        { label: "Chuyến chung", value: together },
        { label: "Thấy lần đầu – gần nhất", value: `${f.first_seen ? fmtTime(f.first_seen) : "—"} – ${f.last_seen ? fmtTime(f.last_seen) : "—"}` },
      ],
      used: ["related_account_id", "link_type", "link_strength", "shared_ip_count", "shared_device_ids_json", "shared_instrument_count",
        "trips_together_count", "trips_together_30d", "first_seen", "last_seen"],
    };
  },
  payment_transaction: (f) => ({
    title: enumLabel(f.txn_type ?? "Giao dịch"),
    headline: [f.amount != null && fmtMoney(f.amount, String(f.currency ?? "VND")), f.created_at && fmtTime(f.created_at)].filter(Boolean).join(" · "),
    used: ["txn_type", "amount", "created_at"],
  }),
  trip_route: (f) => {
    const alts = parseJson(f.alternative_routes_json);
    const dev = parseJson(f.deviation_metrics_json) as Record<string, number> | null;
    const rows: FactRow[] = [];
    if (Array.isArray(alts) && alts.length) {
      rows.push({
        label: "Tuyến thay thế",
        value: alts.map((a: Record<string, unknown>) => [a.name, a.distance_m != null && fmtDistance(a.distance_m), a.duration_sec != null && fmtSeconds(a.duration_sec)].filter(Boolean).join(" · ")).join("; "),
      });
    }
    if (dev && typeof dev === "object") {
      const parts = [
        dev.distance_diff_pct != null && `quãng đường ${dev.distance_diff_pct}%`,
        dev.duration_diff_pct != null && `thời gian ${dev.duration_diff_pct}%`,
        dev.detour_segments ? `${dev.detour_segments} đoạn đi vòng` : null,
      ].filter(Boolean);
      if (parts.length) rows.push({ label: "Lệch so với tuyến chuẩn", value: parts.join(" · ") });
    }
    return {
      title: "Lộ trình thực tế",
      headline: [f.actual_distance_m != null && fmtDistance(f.actual_distance_m), f.actual_duration_sec != null && fmtSeconds(f.actual_duration_sec)].filter(Boolean).join(" · "),
      rows,
      used: ["actual_distance_m", "actual_duration_sec", "alternative_routes_json", "deviation_metrics_json", "eta_series_json"],
    };
  },
  trip_event: (f) => ({
    title: enumLabel(f.event_type ?? "Sự kiện"),
    headline: f.event_created_at ? fmtTime(f.event_created_at) : undefined,
    badge: f.verification === "SYSTEM_VERIFIED" ? { label: "Hệ thống xác minh", tone: "verified" }
      : f.verification === "DRIVER_ASSERTED" ? { label: "Tài xế tự khai", tone: "asserted" } : undefined,
    // Giờ nhận trùng giờ phát sinh thì không nhắc lại.
    used: ["event_type", "verification", "event_created_at", ...(f.event_received_at === f.event_created_at ? ["event_received_at"] : [])],
  }),
  support_case: (f) => ({
    title: enumLabel(f.case_type ?? "Hồ sơ hỗ trợ"),
    headline: [f.created_at && fmtTime(f.created_at), f.status && enumLabel(f.status)].filter(Boolean).join(" · "),
    used: ["case_type", "created_at", "status"],
  }),
  map_context: (f) => ({
    title: String(f.area_name ?? "Bối cảnh bản đồ"),
    headline: [f.context_type && enumLabel(f.context_type), f.severity && `mức ${enumLabel(f.severity).toLowerCase()}`].filter(Boolean).join(" · "),
    rows: f.valid_from || f.valid_to ? [{ label: "Hiệu lực", value: `${f.valid_from ? fmtTime(f.valid_from) : "—"} – ${f.valid_to ? fmtTime(f.valid_to) : "—"}` }] : [],
    used: ["area_name", "context_type", "severity", "valid_from", "valid_to"],
  }),
};

export interface GpsLogRow { sortKey: string; time: string; pos: string; speed: number | null; implied: number | null; accuracy: number | null; flags: string[] }
export interface GpsLog { rows: GpsLogRow[]; summary: string; refs: string[] }

export const isGpsPingFact = (f: ScanFact) => f.source_table === "driver_gps_ping" && f.data_status === "FOUND" && !!f.fields;

// Giờ có giây khi giây ≠ 00 (ping dày vài giây như nhảy tọa độ), còn lại giống fmtTime.
const fmtPingTime = (v: unknown) => {
  const m = String(v).match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})/);
  return m ? `${m[3]}/${m[2]} ${m[4]}:${m[5]}${m[6] !== "00" ? `:${m[6]}` : ""}` : String(v);
};
const numOrNull = (v: unknown) => (v === null || v === undefined || v === "" || Number.isNaN(Number(v)) ? null : Number(v));
const range = (xs: number[]) => (Math.min(...xs) === Math.max(...xs) ? `${Math.min(...xs)}` : `${Math.min(...xs)}–${Math.max(...xs)}`);

/** Các fact driver_gps_ping (từng điểm + dòng tổng hợp tốc độ ước tính) → một bảng nhật ký GPS theo thời gian. */
export function toGpsLog(facts: ScanFact[]): GpsLog | null {
  const gps = facts.filter(isGpsPingFact);
  if (!gps.length) return null;
  const stat = gps.find((f) => f.fields!.segment_count !== undefined)?.fields;
  const rows: GpsLogRow[] = gps
    .filter((f) => f.fields!.segment_count === undefined)
    .map((f) => {
      const x = f.fields!;
      const flags: string[] = [];
      if (Number(x.is_mock_flag)) flags.push("Cờ giả lập vị trí");
      if (numOrNull(x.gap_seconds)) flags.push(`Mất tín hiệu ${fmtSeconds(x.gap_seconds)}`);
      if (x.provider && x.provider !== "GPS") flags.push(`Nguồn: ${x.provider}`);
      const lat = numOrNull(x.lat), lon = numOrNull(x.lon);
      return {
        sortKey: String(x.created_at ?? ""),
        time: fmtPingTime(x.created_at),
        pos: lat !== null && lon !== null ? `${Number(lat.toFixed(2))}, ${Number(lon.toFixed(2))}` : "—",
        speed: numOrNull(x.speed),
        implied: numOrNull(x.implied_segment_kmh),
        accuracy: numOrNull(x.accuracy_m),
        flags,
      };
    })
    .sort((a, b) => a.sortKey.localeCompare(b.sortKey));
  const speeds = rows.flatMap((r) => (r.speed === null ? [] : [r.speed]));
  const summary = [
    `${rows.length} điểm`,
    speeds.length ? `tốc độ ghi nhận ${range(speeds)} km/h` : "không có số liệu tốc độ",
    stat && stat.min_implied_kmh != null ? `ước tính giữa các điểm ${range([Number(stat.min_implied_kmh), Number(stat.max_implied_kmh)])} km/h` : "",
  ].filter(Boolean).join(" · ");
  return { rows, summary, refs: gps.flatMap((f) => f.source_refs ?? []) };
}

/** Fact có cấu trúc → thẻ hiển thị. Trả null nếu fact không đến từ quét bảng (UI dùng cách hiển thị cũ). */
export function toFactCard(fact: ScanFact): FactCard | null {
  const table = fact.source_table;
  if (!table) return null;
  const tableLabel = TABLE_LABEL[table] ?? table;
  if (fact.data_status !== "FOUND" || !fact.fields) {
    // Không có bản ghi ≠ lời giải trình sai: phân biệt rõ "không có sự kiện" với "nguồn lỗi".
    return {
      table: tableLabel,
      title: tableLabel,
      headline: fact.data_status === "SOURCE_ERROR" ? "Không quét được nguồn dữ liệu" : "Không có bản ghi trong khoảng thời gian của hồ sơ",
      rows: [],
    };
  }
  const f = fact.fields;
  const t = TEMPLATES[table]?.(f) ?? { used: [] };
  return {
    table: tableLabel,
    title: t.title ?? tableLabel,
    headline: t.headline || undefined,
    badge: t.badge,
    rows: [...(t.rows ?? []), ...restRows(f, t.used)],
  };
}
