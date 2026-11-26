"use client";

import React, { useEffect, useState } from "react";

interface ClassStat { precision: number; recall: number; f1: number; support: number }
interface JudgeReport {
  engine: string;
  ocr_kind: string;
  metrics: {
    n: number; accuracy: number; macro_precision: number; macro_recall: number; macro_f1: number; macro_mcc: number;
    confusion_matrix: Record<string, Record<string, number>>;
    per_class: Record<string, ClassStat>;
  };
}
interface ChatbotReport { summary: Record<string, number> }

const LABELS = ["SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"];
const LABEL_VI: Record<string, string> = { SUPPORTED: "Ủng hộ", CONTRADICTED: "Mâu thuẫn", INSUFFICIENT_EVIDENCE: "Thiếu bằng chứng" };
const RAG_METRICS: [string, string][] = [
  ["faithfulness", "Faithfulness (câu trả lời bám ngữ cảnh)"],
  ["llm_context_precision_without_reference", "Context precision"],
  ["context_recall", "Context recall"],
  ["clause_hit_rate", "Clause hit-rate (trúng điều khoản kỳ vọng)"],
];

const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

function Bar({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <div className="flex justify-between gap-2 text-xs mb-1"><span className="font-medium text-slate-700">{label}</span><span className="font-bold">{pct(value)}</span></div>
      <div className="h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-[#00696e]" style={{ width: `${Math.min(value, 1) * 100}%` }} /></div>
    </div>
  );
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="bg-white border border-slate-200 rounded-2xl p-4 sm:p-5 space-y-4"><h2 className="font-bold text-slate-800">{title}</h2>{children}</section>;
}

export default function ReviewerBenchmark() {
  const [data, setData] = useState<{ judge: JudgeReport | null; chatbot: ChatbotReport | null } | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    fetch("/api/benchmarks")
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then(setData)
      .catch(() => setError(true));
  }, []);

  if (error) return <p role="alert" className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-800 text-sm font-semibold">Không tải được kết quả benchmark.</p>;
  if (!data) return <p className="text-sm text-slate-600">Đang tải…</p>;

  const m = data.judge?.metrics;
  const cm = m?.confusion_matrix;
  const maxCell = cm ? Math.max(1, ...LABELS.flatMap((t) => LABELS.map((p) => cm[t]?.[p] ?? 0))) : 1;
  const rag = data.chatbot?.summary;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-extrabold tracking-tight">Đánh giá mô hình</h1>
        <p className="text-xs text-slate-600">Kết quả benchmark mới nhất trên dữ liệu tổng hợp. Chỉ để theo dõi chất lượng, không ảnh hưởng quyết định hồ sơ.</p>
      </div>

      <Card title="Agent Judge — đánh giá giải trình">
        {!m ? (
          <p className="text-sm text-slate-600">Chưa có báo cáo. Chạy: <code>python scripts/evaluate_full_workflow.py data/test fallback</code></p>
        ) : (
          <>
            <p className="text-xs text-slate-600">Engine: {data.judge!.engine} · OCR: {data.judge!.ocr_kind} · {m.n} hồ sơ</p>
            <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
              {[["Accuracy", pct(m.accuracy)], ["Macro precision", pct(m.macro_precision)], ["Macro recall", pct(m.macro_recall)], ["Macro F1", pct(m.macro_f1)], ["Macro MCC", m.macro_mcc.toFixed(3)]].map(([k, v]) => (
                <div key={k} className="rounded-xl bg-slate-50 border border-slate-200 p-3"><p className="text-[11px] text-slate-600">{k}</p><p className="text-xl font-extrabold text-primary">{v}</p></div>
              ))}
            </div>
            <div className="grid lg:grid-cols-2 gap-5">
              <div>
                <p className="text-sm font-semibold mb-2">Ma trận nhầm lẫn (hàng: nhãn thật · cột: dự đoán)</p>
                <div className="overflow-x-auto"><table className="w-full text-xs text-center border-separate border-spacing-1">
                  <thead><tr><th></th>{LABELS.map((l) => <th key={l} className="font-semibold text-slate-600 pb-1">{LABEL_VI[l]}</th>)}</tr></thead>
                  <tbody>{LABELS.map((t) => (
                    <tr key={t}><th className="text-left font-semibold text-slate-600 pr-2">{LABEL_VI[t]}</th>
                      {LABELS.map((p) => { const v = cm?.[t]?.[p] ?? 0; return (
                        <td key={p} className="rounded-md py-3 font-bold" style={{ background: `rgba(0,105,110,${0.08 + 0.8 * (v / maxCell)})`, color: v / maxCell > 0.5 ? "#fff" : "#1e293b" }}>{v}</td>
                      ); })}
                    </tr>
                  ))}</tbody>
                </table></div>
              </div>
              <div className="space-y-3">
                <p className="text-sm font-semibold">F1 theo nhãn</p>
                {LABELS.map((l) => m.per_class[l] && <Bar key={l} label={`${LABEL_VI[l]} (P ${pct(m.per_class[l].precision)} · R ${pct(m.per_class[l].recall)} · n=${m.per_class[l].support})`} value={m.per_class[l].f1} />)}
              </div>
            </div>
          </>
        )}
      </Card>

      <Card title="Chatbot RAG — chất lượng truy hồi & trả lời">
        {!rag ? (
          <p className="text-sm text-slate-600">Chưa có báo cáo. Chạy: <code>python -m scripts.evaluate_ragas --limit 20</code></p>
        ) : (
          <>
            <p className="text-xs text-slate-600">Đã chấm {rag.scored}/{rag.total} câu hỏi (RAGAS, judge LLM).</p>
            <div className="grid sm:grid-cols-2 gap-4">
              {RAG_METRICS.filter(([k]) => typeof rag[k] === "number").map(([k, label]) => <Bar key={k} label={label} value={rag[k]} />)}
            </div>
          </>
        )}
      </Card>
    </div>
  );
}
