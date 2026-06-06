import { useEffect, useRef, useState } from "react";

import { AgentTimeline, type AgentCard } from "./components/AgentTimeline";
import { ReportPanel, type FinalReport } from "./components/ReportPanel";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
const SAMPLE_TEXT =
  "震驚！某知名醫師證實每天喝檸檬水可以完全預防癌症，醫院都不敢告訴你，快轉給家人！";

const initialAgents: AgentCard[] = [
  { key: "claim_extractor", title: "Claim Extractor", description: "抽取可查證主張", status: "waiting" },
  { key: "rhetoric_analyzer", title: "Rhetoric Analyzer", description: "辨識操弄語氣與媒體素養風險", status: "waiting" },
  { key: "evidence_searcher", title: "Evidence Searcher", description: "搜尋白名單可信來源", status: "waiting" },
  { key: "evidence_verifier", title: "Evidence Verifier", description: "比對主張與證據", status: "waiting" },
  { key: "red_team", title: "Red Team", description: "挑戰過度推論與偏誤", status: "waiting" },
  { key: "judge", title: "Judge Agent", description: "統整最終審議報告", status: "waiting" },
];

type SsePayload = {
  event: string;
  data: {
    agents?: AgentCard[];
    payload?: {
      report?: FinalReport;
    };
    report?: FinalReport;
    message?: string;
  };
};

export default function App() {
  const [text, setText] = useState(SAMPLE_TEXT);
  const [loading, setLoading] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [agents, setAgents] = useState(initialAgents);
  const [report, setReport] = useState<FinalReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const eventSourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    return () => {
      eventSourceRef.current?.close();
    };
  }, []);

  async function submitAnalysis() {
    setLoading(true);
    setError(null);
    setReport(null);
    setAgents(initialAgents);

    let response: Response;
    try {
      response = await fetch(`${API_BASE}/api/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
    } catch {
      setLoading(false);
      setError("無法連到後端 API，請確認 FastAPI 服務是否在 http://127.0.0.1:8000 執行。");
      return;
    }

    if (!response.ok) {
      setLoading(false);
      setError("無法啟動分析工作，請確認後端服務是否已啟動。");
      return;
    }

    const payload = (await response.json()) as { job_id: string };
    setJobId(payload.job_id);

    const source = new EventSource(`${API_BASE}/api/analyze/${payload.job_id}/stream`);
    eventSourceRef.current?.close();
    eventSourceRef.current = source;

    source.addEventListener("agent_started", (event) => {
      const parsed = JSON.parse((event as MessageEvent).data) as SsePayload;
      if (parsed.data.agents) {
        setAgents(parsed.data.agents);
      }
    });

    source.addEventListener("agent_result", (event) => {
      const parsed = JSON.parse((event as MessageEvent).data) as SsePayload;
      if (parsed.data.agents) {
        setAgents(parsed.data.agents);
      }
      if (parsed.data.payload?.report) {
        setReport(parsed.data.payload.report);
      }
    });

    source.addEventListener("final_report", (event) => {
      const parsed = JSON.parse((event as MessageEvent).data) as SsePayload;
      setLoading(false);
      if (parsed.data.report) {
        setReport(parsed.data.report);
      }
      source.close();
    });

    source.addEventListener("error", (event) => {
      if (!("data" in event) || typeof event.data !== "string" || !event.data) {
        setLoading(false);
        setError("分析串流連線中斷，請確認後端服務仍在執行。");
        source.close();
        return;
      }
      const parsed = JSON.parse(event.data) as SsePayload;
      setLoading(false);
      setError(parsed.data.message ?? "分析失敗。");
      source.close();
    });
  }

  return (
    <main className="app-shell">
      <section className="hero">
        <div>
          <span className="eyebrow">TruthCourt AI</span>
          <h1>多代理假訊息查核法庭</h1>
          <p>
            使用 Claim Extractor、Evidence Searcher、Red Team 與 Judge Agent，
            將一段可疑訊息拆解成可展示的審議流程，而不是只回一句真假判定。
          </p>
        </div>
        <div className="hero-metric">
          <strong>{jobId ? `案件編號 ${jobId.slice(0, 8)}` : "尚未送件"}</strong>
          <span>{loading ? "法庭審議中" : "等待新的查核案件"}</span>
        </div>
      </section>

      <section className="workspace">
        <section className="panel input-panel">
          <div className="panel-header">
            <h2>輸入可疑訊息</h2>
            <button className="ghost-button" onClick={() => setText(SAMPLE_TEXT)} type="button">
              載入範例
            </button>
          </div>
          <textarea value={text} onChange={(event) => setText(event.target.value)} />
          <div className="input-actions">
            <button className="primary-button" onClick={submitAnalysis} type="button" disabled={loading || text.trim().length < 10}>
              {loading ? "審議中..." : "送交多代理法庭"}
            </button>
            <p>建議貼上 LINE 訊息、新聞段落或社群貼文。</p>
          </div>
          {error ? <p className="error-text">{error}</p> : null}
        </section>

        <AgentTimeline agents={agents} />
        <ReportPanel report={report} loading={loading} />
      </section>
    </main>
  );
}
