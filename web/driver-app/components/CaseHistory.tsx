import React from "react";
import { formatDateTime } from "@/lib/types";
import { OUTCOME_LABEL } from "@/lib/reviewer";

export interface CaseHistoryData {
  analyses?: { analysis_id: string; assessment: string; mode: string; status: string; created_at: string | null }[];
  ticket?: { ticket_id: string; status: string; created_at: string | null } | null;
}

const TICKET_LABEL: Record<string, string> = {
  PENDING: "Chờ tiếp nhận",
  UNRESOLVED: "AI đang xử lý",
  HUMAN_REVIEW: "Chờ chuyên viên thẩm định",
  RESOLVED: "Đã giải quyết",
};

export default function CaseHistory({ analyses, ticket }: CaseHistoryData) {
  if (!ticket && !analyses?.length) return null;
  return (
    <section className="rounded-xl border border-slate-200 p-4 space-y-2 text-xs">
      <h4 className="font-extrabold text-slate-900 text-sm">Lịch sử xử lý</h4>
      {ticket && (
        <p className="text-slate-700">
          Phiếu giải trình <span className="font-mono">{ticket.ticket_id}</span>: <b>{TICKET_LABEL[ticket.status] ?? ticket.status}</b>
          {ticket.created_at && <> · {formatDateTime(ticket.created_at)}</>}
        </p>
      )}
      {!!analyses?.length && (
        <ul className="space-y-1">
          {analyses.map((a) => (
            <li key={a.analysis_id} className="flex flex-wrap items-center gap-2">
              <span className="text-slate-600">{formatDateTime(a.created_at ?? undefined)}</span>
              <span className={`px-2 py-0.5 rounded-full font-bold ${OUTCOME_LABEL[a.assessment]?.className ?? "bg-slate-100 text-slate-700"}`}>
                {OUTCOME_LABEL[a.assessment]?.label ?? a.assessment}
              </span>
              <span className="font-mono text-slate-500">{a.mode}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
