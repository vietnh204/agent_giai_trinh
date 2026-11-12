export interface SessionUser {
  user_ref: string;
  role: "DRIVER" | "REVIEWER";
  display_name: string;
}

export interface DailyActivity {
  date: string;
  trips: number;
  hours: number;
  cases: number;
}

export interface Overview {
  driver: { user_ref: string; display_name: string };
  kpi: {
    total_trips: number;
    total_hours: number;
    total_cases: number;
    action_count: number;
    completed_count: number;
    approved_count: number;
    approved_rate: string | null;
  };
  daily: DailyActivity[];
  top_pending_case: {
    case_id: string;
    trip_id: string;
    flag_reason: string;
    flagged_at: string;
    status: string;
  } | null;
}

export const formatDate = (iso?: string) => (iso ? new Date(iso).toLocaleDateString("vi-VN") : "—");
export const formatDateTime = (iso?: string) => {
  if (!iso) return "—";
  const d = new Date(iso);
  const time = d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", hour12: false });
  return `${time}, ${d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" })}`;
};

export const formatDuration = (startIso?: string, endIso?: string) => {
  if (!startIso || !endIso) return "";
  const mins = Math.round((new Date(endIso).getTime() - new Date(startIso).getTime()) / 60000);
  if (!(mins > 0)) return "";
  return mins < 60 ? `${mins} phút` : `${Math.floor(mins / 60)} giờ${mins % 60 ? ` ${mins % 60} phút` : ""}`;
};
