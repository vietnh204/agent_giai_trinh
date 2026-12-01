export type DecisionCode = "APPROVE" | "REQUEST_MORE_INFO" | "CONFIRM_VIOLATION";

export interface ReviewerDecision {
  decision: DecisionCode;
  comment: string;
  reviewer_ref: string;
  decided_at: string | null;
}

export interface ReviewerCase {
  case_id: string;
  trip_id: string;
  driver_ref: string;
  flag_reason: string;
  flag_source: string;
  gps_availability: string;
  occurred_at: string;
  flagged_at: string;
  submitted_at?: string; // lần tài xế gửi giải trình gần nhất; rỗng nếu chưa gửi
  status: string;
  reviewer_decision?: ReviewerDecision | null;
  ai_scanned?: boolean; // agent đã quét và có kết quả đã lưu
  ai_pre_check?: { verdict: string; summary: string };
}

// Thời điểm phiếu được gửi; chưa gửi thì xếp sau cùng (0).
export const submittedMs = (c: ReviewerCase) => (c.submitted_at ? new Date(c.submitted_at).getTime() : 0);

export const cleanReason = (s: string) => s.replace(/\s*\(giả lập\)/gi, "").trim();

// "Chờ thẩm định" = driver already submitted; PENDING_REVIEW is still waiting on the driver, so it only shows under "Tất cả".
export const QUEUE_TABS = [
  { id: "pending", label: "Chờ thẩm định", icon: "pending_actions", statuses: ["SUBMITTED"] },
  { id: "reviewing", label: "Đang thẩm định", icon: "timelapse", statuses: ["ANALYZING"] },
  { id: "more-info", label: "Chờ bổ sung", icon: "contact_support", statuses: ["NEEDS_MORE_INFORMATION"] },
  { id: "done", label: "Đã kết luận", icon: "task_alt", statuses: ["REVIEW_COMPLETED"] },
] as const;

export const STATUS_PILL: Record<string, { label: string; dot: string; className: string }> = {
  SUBMITTED: { label: "Chờ thẩm định", dot: "bg-amber-500", className: "bg-amber-50 text-amber-800" },
  ANALYZING: { label: "Đang thẩm định", dot: "bg-primary", className: "bg-secondary-container text-on-secondary-container" },
  NEEDS_MORE_INFORMATION: { label: "Chờ bổ sung", dot: "bg-orange-500", className: "bg-orange-100 text-orange-800" },
  REVIEW_COMPLETED: { label: "Đã kết luận", dot: "bg-emerald-500", className: "bg-emerald-50 text-emerald-800" },
  PENDING_REVIEW: { label: "Chờ tài xế giải trình", dot: "bg-slate-400", className: "bg-slate-100 text-slate-700" },
};

export const DECISION_LABEL: Record<DecisionCode, string> = {
  APPROVE: "Chấp nhận giải trình",
  REQUEST_MORE_INFO: "Yêu cầu bổ sung bằng chứng",
  CONFIRM_VIOLATION: "Xác nhận vi phạm",
};

export const OUTCOME_LABEL: Record<string, { label: string; className: string }> = {
  SUPPORTED: { label: "Không vi phạm", className: "bg-emerald-100 text-emerald-800" },
  CONTRADICTED: { label: "Vi phạm", className: "bg-rose-100 text-rose-800" },
  INSUFFICIENT_EVIDENCE: { label: "Chưa đủ bằng chứng", className: "bg-amber-100 text-amber-900" },
};

export const initials = (name: string) =>
  name.replace(/[^\p{L}\p{N} ]/gu, "").trim().split(/\s+/).slice(-2).map((w) => w[0]).join("").toUpperCase() || "?";
