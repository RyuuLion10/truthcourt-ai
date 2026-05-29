type Claim = {
  id: string;
  text: string;
  claim_type: string;
  rationale: string;
};

type RhetoricFinding = {
  label: string;
  excerpt: string;
  impact: string;
  severity: "low" | "medium" | "high";
};

type EvidenceItem = {
  claim_id: string;
  title: string;
  source_name: string;
  url: string;
  snippet: string;
};

type VerificationResult = {
  claim_id: string;
  verdict: "supports" | "contradicts" | "insufficient";
  confidence: number;
  reasoning: string;
};

type RedTeamFeedback = {
  claim_id?: string | null;
  concern: string;
  adjustment: string;
  severity: "low" | "medium" | "high";
};

export type FinalReport = {
  input_text: string;
  claims: Claim[];
  rhetoric_findings: RhetoricFinding[];
  evidence: EvidenceItem[];
  verifications: VerificationResult[];
  red_team_feedback: RedTeamFeedback[];
  risk_score: number;
  risk_level: "low" | "medium" | "high";
  credibility_summary: string;
  suspicious_points: string[];
  user_guidance: string[];
  neutral_rewrite: string;
  generated_at: string;
};

type ReportPanelProps = {
  report: FinalReport | null;
  loading: boolean;
};

const verdictLabel: Record<VerificationResult["verdict"], string> = {
  supports: "有支持證據",
  contradicts: "與可信來源不一致",
  insufficient: "證據不足",
};

export function ReportPanel({ report, loading }: ReportPanelProps) {
  if (!report) {
    return (
      <section className="panel report-empty">
        <h2>Judge 最終報告</h2>
        <p>{loading ? "多代理正在審議中，右側將逐步彙整查核報告。" : "送出一段訊息後，這裡會顯示風險分數、疑點與中立改寫。"}</p>
      </section>
    );
  }

  return (
    <section className="panel">
      <div className="panel-header">
        <h2>Judge 最終報告</h2>
        <div className={`risk-badge risk-${report.risk_level}`}>
          {report.risk_level.toUpperCase()} / {report.risk_score}
        </div>
      </div>

      <p className="summary">{report.credibility_summary}</p>

      <div className="report-section">
        <h3>Claims 與判定</h3>
        {report.claims.map((claim) => {
          const verdict = report.verifications.find((item) => item.claim_id === claim.id);
          return (
            <div className="report-card" key={claim.id}>
              <strong>{claim.text}</strong>
              <p>{claim.claim_type}</p>
              {verdict ? <span className="mini-pill">{verdictLabel[verdict.verdict]}</span> : null}
              {verdict ? <p>{verdict.reasoning}</p> : null}
            </div>
          );
        })}
      </div>

      <div className="report-section">
        <h3>語氣風險</h3>
        {report.rhetoric_findings.length ? (
          report.rhetoric_findings.map((item, index) => (
            <div className="report-card" key={`${item.label}-${index}`}>
              <strong>{item.label}</strong>
              <p>片段：{item.excerpt}</p>
              <p>{item.impact}</p>
            </div>
          ))
        ) : (
          <p className="muted">未偵測到明顯操弄語氣。</p>
        )}
      </div>

      <div className="report-section">
        <h3>可信來源證據</h3>
        {report.evidence.length ? (
          report.evidence.map((item, index) => (
            <a className="report-card link-card" href={item.url} target="_blank" rel="noreferrer" key={`${item.url}-${index}`}>
              <strong>{item.title}</strong>
              <p>{item.source_name}</p>
              <p>{item.snippet}</p>
            </a>
          ))
        ) : (
          <p className="muted">這次沒有找到符合白名單的證據來源。</p>
        )}
      </div>

      <div className="report-section">
        <h3>Red Team 提醒</h3>
        {report.red_team_feedback.map((item, index) => (
          <div className="report-card" key={`${item.concern}-${index}`}>
            <strong>{item.concern}</strong>
            <p>{item.adjustment}</p>
          </div>
        ))}
      </div>

      <div className="report-section">
        <h3>主要可疑點</h3>
        <ul className="clean-list">
          {report.suspicious_points.map((point) => (
            <li key={point}>{point}</li>
          ))}
        </ul>
      </div>

      <div className="report-section">
        <h3>中立改寫版本</h3>
        <blockquote>{report.neutral_rewrite}</blockquote>
      </div>
    </section>
  );
}
