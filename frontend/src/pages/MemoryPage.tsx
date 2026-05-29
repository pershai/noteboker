import { useState, type ChangeEvent } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import { MainLayout } from "../layouts/MainLayout";
import {
  useAddAttachments,
  useDeleteMemory,
  useMemory,
  useRemoveAttachment,
  useReplaceSummary,
  useUpdateMemory,
} from "../api/hooks";
import { fileToBase64Input } from "../api/client";
import type { AttachmentInput } from "../api/client";
import { AttachmentItem } from "../components/AttachmentItem";

export function MemoryPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { data, isLoading, error } = useMemory(id);
  const update = useUpdateMemory(id ?? "");
  const replaceSum = useReplaceSummary(id ?? "");
  const addAtts = useAddAttachments(id ?? "");
  const removeAtt = useRemoveAttachment(id ?? "");
  const del = useDeleteMemory();

  const [editingTitle, setEditingTitle] = useState(false);
  const [editingTags, setEditingTags] = useState(false);
  const [editingSummary, setEditingSummary] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");
  const [tagsDraft, setTagsDraft] = useState("");
  const [summaryDraft, setSummaryDraft] = useState("");
  const [uploadError, setUploadError] = useState<string | null>(null);

  if (isLoading) {
    return (
      <MainLayout>
        <div className="empty-state">loading…</div>
      </MainLayout>
    );
  }
  if (error || !data) {
    return (
      <MainLayout>
        <Link className="back-link" to="/">
          ← back
        </Link>
        <div className="empty-state" style={{ color: "#ff8080" }}>
          {error ? String(error) : "not found"}
        </div>
      </MainLayout>
    );
  }

  const startEditTitle = () => {
    setTitleDraft(data.title);
    setEditingTitle(true);
  };
  const saveTitle = async () => {
    await update.mutateAsync({ title: titleDraft });
    setEditingTitle(false);
  };

  const startEditTags = () => {
    setTagsDraft(data.tags.join(", "));
    setEditingTags(true);
  };
  const saveTags = async () => {
    const newTags = tagsDraft
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
    await update.mutateAsync({ tags: newTags });
    setEditingTags(false);
  };

  const onAttachFiles = async (e: ChangeEvent<HTMLInputElement>) => {
    setUploadError(null);
    const files = Array.from(e.target.files ?? []);
    if (!files.length) return;
    try {
      const inputs: AttachmentInput[] = [];
      for (const f of files) {
        inputs.push(await fileToBase64Input(f));
      }
      await addAtts.mutateAsync(inputs);
      e.target.value = "";
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setUploadError(msg);
    }
  };

  const startEditSummary = () => {
    setSummaryDraft(data.summary);
    setEditingSummary(true);
  };
  const saveSummary = async () => {
    await replaceSum.mutateAsync(summaryDraft);
    setEditingSummary(false);
  };

  const onRemoveAttachment = async (filename: string) => {
    if (!confirm(`Remove "${filename}"?`)) return;
    await removeAtt.mutateAsync(filename);
  };

  const onDelete = async () => {
    if (!confirm(`Delete "${data.title}"? This cannot be undone.`)) return;
    await del.mutateAsync(data.id);
    navigate("/");
  };

  return (
    <MainLayout>
      <div style={{ display: "flex", justifyContent: "space-between" }}>
        <Link className="back-link" to="/">
          ← back
        </Link>
        <button
          onClick={onDelete}
          disabled={del.isPending}
          style={{
            background: "#7a3838",
            border: 0,
            color: "#fff",
            padding: "0.3rem 0.8rem",
            borderRadius: 6,
            cursor: "pointer",
            fontSize: "0.85rem",
          }}
        >
          {del.isPending ? "Deleting…" : "🗑 Delete"}
        </button>
      </div>

      <div className="memory-page">
        <header>
          {editingTitle ? (
            <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
              <input
                value={titleDraft}
                onChange={(e) => setTitleDraft(e.target.value)}
                style={{
                  flex: 1,
                  background: "#2a2a2a",
                  border: "1px solid #5a7ab5",
                  color: "inherit",
                  padding: "0.3rem 0.6rem",
                  borderRadius: 4,
                  fontSize: "1.5rem",
                }}
              />
              <button onClick={saveTitle} disabled={update.isPending} style={btnPrimary}>
                Save
              </button>
              <button onClick={() => setEditingTitle(false)} style={btnSecondary}>
                Cancel
              </button>
            </div>
          ) : (
            <h1
              onClick={startEditTitle}
              title="Click to edit"
              style={{ cursor: "pointer" }}
            >
              {data.title}
            </h1>
          )}
          <div className="meta">
            <span className="tag-chip" style={{ background: "#38507a" }}>
              {data.section}
            </span>
            {editingTags ? (
              <>
                <input
                  value={tagsDraft}
                  onChange={(e) => setTagsDraft(e.target.value)}
                  placeholder="comma-separated"
                  style={{
                    background: "#2a2a2a",
                    border: "1px solid #5a7ab5",
                    color: "inherit",
                    padding: "0.2rem 0.4rem",
                    borderRadius: 4,
                    fontSize: "0.75rem",
                    minWidth: 240,
                  }}
                />
                <button onClick={saveTags} disabled={update.isPending} style={btnSmall}>
                  Save
                </button>
                <button onClick={() => setEditingTags(false)} style={btnSmallGrey}>
                  Cancel
                </button>
              </>
            ) : (
              <>
                {data.tags.map((t) => (
                  <span key={t} className="tag-chip">
                    {t}
                  </span>
                ))}
                <button
                  onClick={startEditTags}
                  style={{
                    background: "transparent",
                    border: "1px dashed #555",
                    color: "#888",
                    fontSize: "0.7rem",
                    padding: "0.05rem 0.4rem",
                    borderRadius: 999,
                    cursor: "pointer",
                  }}
                >
                  edit tags
                </button>
              </>
            )}
            <span style={{ marginLeft: "0.5rem", opacity: 0.6 }}>
              Created {new Date(data.created_at).toLocaleString()}
              {data.updated_at && (
                <>
                  {" · "}
                  <span style={{ color: "#80a8ff" }}>
                    Last edited {new Date(data.updated_at).toLocaleString()}
                  </span>
                </>
              )}
            </span>
          </div>
        </header>

        <section className="panel">
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
            }}
          >
            <h2 style={{ margin: 0 }}>Summary</h2>
            {!editingSummary && (
              <button onClick={startEditSummary} style={btnSmallGrey}>
                edit
              </button>
            )}
          </div>
          {editingSummary ? (
            <div style={{ marginTop: "0.5rem" }}>
              <textarea
                value={summaryDraft}
                onChange={(e) => setSummaryDraft(e.target.value)}
                rows={10}
                style={{
                  width: "100%",
                  background: "#2a2a2a",
                  border: "1px solid #5a7ab5",
                  color: "inherit",
                  padding: "0.5rem 0.7rem",
                  borderRadius: 4,
                  fontSize: "0.9rem",
                  fontFamily: "inherit",
                }}
              />
              <div style={{ display: "flex", gap: "0.4rem", marginTop: "0.4rem" }}>
                <button
                  onClick={saveSummary}
                  disabled={replaceSum.isPending}
                  style={btnPrimary}
                >
                  {replaceSum.isPending ? "Saving…" : "Save (re-embed)"}
                </button>
                <button
                  onClick={() => setEditingSummary(false)}
                  style={btnSecondary}
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : (
            <div style={{ marginTop: "0.5rem" }}>
              <ReactMarkdown>{data.summary}</ReactMarkdown>
            </div>
          )}
        </section>

        <section className="panel">
          <h2>Attachments</h2>
          {data.attachments.length === 0 ? (
            <div style={{ opacity: 0.5, fontSize: "0.85rem" }}>none yet</div>
          ) : (
            <ul className="attachment-list">
              {data.attachments.map((a) => (
                <AttachmentItem
                  key={a.relative_path}
                  attachment={a}
                  onRemove={onRemoveAttachment}
                  removing={removeAtt.isPending}
                />
              ))}
            </ul>
          )}
          <div style={{ marginTop: "0.6rem" }}>
            <input
              type="file"
              multiple
              onChange={onAttachFiles}
              disabled={addAtts.isPending}
            />
            {addAtts.isPending && (
              <span style={{ marginLeft: "0.5rem", opacity: 0.6 }}>uploading…</span>
            )}
            {uploadError && (
              <div style={{ color: "#ff8080", fontSize: "0.85rem", marginTop: 4 }}>
                {uploadError}
              </div>
            )}
          </div>
        </section>

        <section className="panel">
          <h2>Raw content</h2>
          <details>
            <summary style={{ cursor: "pointer", opacity: 0.7 }}>expand</summary>
            <pre
              style={{
                whiteSpace: "pre-wrap",
                wordBreak: "break-word",
                marginTop: "0.5rem",
              }}
            >
              {data.raw_content}
            </pre>
          </details>
        </section>

        <div style={{ fontSize: "0.7rem", opacity: 0.4, marginTop: "1rem" }}>
          id: <code>{data.id}</code>
        </div>
      </div>
    </MainLayout>
  );
}

const btnPrimary = {
  background: "#38507a",
  border: 0,
  color: "#fff",
  padding: "0.3rem 0.8rem",
  borderRadius: 4,
  cursor: "pointer",
};

const btnSecondary = {
  background: "#444",
  border: 0,
  color: "#fff",
  padding: "0.3rem 0.8rem",
  borderRadius: 4,
  cursor: "pointer",
};

const btnSmall = {
  ...btnPrimary,
  padding: "0.1rem 0.5rem",
  fontSize: "0.75rem",
};

const btnSmallGrey = {
  ...btnSecondary,
  padding: "0.1rem 0.5rem",
  fontSize: "0.75rem",
};
