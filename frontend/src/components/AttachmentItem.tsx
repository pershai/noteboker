import type { Attachment } from "../api/types";

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

interface Props {
  attachment: Attachment;
  onRemove?: (filename: string) => void;
  removing?: boolean;
}

export function AttachmentItem({ attachment, onRemove, removing }: Props) {
  return (
    <li>
      <a
        href={`/attachments/${attachment.relative_path}`}
        target="_blank"
        rel="noreferrer"
      >
        📎 {attachment.filename}
      </a>
      <span
        style={{
          display: "flex",
          gap: "0.6rem",
          alignItems: "center",
        }}
      >
        <span style={{ opacity: 0.6, fontSize: "0.8rem" }}>
          {formatSize(attachment.size_bytes)}
        </span>
        {onRemove && (
          <button
            onClick={() => onRemove(attachment.filename)}
            disabled={removing}
            title="Remove attachment"
            style={{
              background: "transparent",
              border: 0,
              color: "#c66",
              cursor: "pointer",
              fontSize: "0.9rem",
              padding: "0 0.2rem",
            }}
          >
            {removing ? "…" : "✕"}
          </button>
        )}
      </span>
    </li>
  );
}
