import { Link } from "react-router-dom";

interface Props {
  id: string;
  title: string;
  section: string;
  snippet?: string;
  tags?: string[];
  attachmentCount?: number;
  createdAt?: string;
  score?: number;
}

function formatDate(iso?: string): string {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    return d.toLocaleString();
  } catch {
    return iso;
  }
}

export function MemoryListItem({
  id,
  title,
  section,
  snippet,
  tags,
  attachmentCount,
  createdAt,
  score,
}: Props) {
  return (
    <Link to={`/m/${id}`} style={{ textDecoration: "none", color: "inherit" }}>
      <div className="memory-item">
        <h3>{title}</h3>
        {snippet && <p className="snippet">{snippet}</p>}
        <div className="meta">
          <span className="tag-chip" style={{ background: "#38507a" }}>
            {section}
          </span>
          {tags?.map((t) => (
            <span key={t} className="tag-chip">
              {t}
            </span>
          ))}
          {attachmentCount !== undefined && attachmentCount > 0 && (
            <span>📎 {attachmentCount}</span>
          )}
          {createdAt && <span>{formatDate(createdAt)}</span>}
          {score !== undefined && (
            <span style={{ opacity: 0.5 }}>score {score.toFixed(2)}</span>
          )}
        </div>
      </div>
    </Link>
  );
}
