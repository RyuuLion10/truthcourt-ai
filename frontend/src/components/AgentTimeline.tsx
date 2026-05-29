export type AgentCard = {
  key: string;
  title: string;
  description: string;
  status: "waiting" | "running" | "done" | "flagged";
  summary?: string | null;
};

type AgentTimelineProps = {
  agents: AgentCard[];
};

const statusLabel: Record<AgentCard["status"], string> = {
  waiting: "等待中",
  running: "分析中",
  done: "完成",
  flagged: "需注意",
};

export function AgentTimeline({ agents }: AgentTimelineProps) {
  return (
    <section className="panel">
      <div className="panel-header">
        <h2>Agent 法庭流程</h2>
        <p>每個角色的工作狀態與審議結果會依序更新。</p>
      </div>
      <div className="timeline">
        {agents.map((agent, index) => (
          <article className={`agent-card agent-${agent.status}`} key={agent.key}>
            <div className="agent-index">{String(index + 1).padStart(2, "0")}</div>
            <div className="agent-body">
              <div className="agent-topline">
                <h3>{agent.title}</h3>
                <span className={`pill pill-${agent.status}`}>{statusLabel[agent.status]}</span>
              </div>
              <p>{agent.description}</p>
              {agent.summary ? <small>{agent.summary}</small> : null}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
