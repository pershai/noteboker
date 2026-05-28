import { useState, type FormEvent, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { MainLayout } from "../layouts/MainLayout";
import { useCreateMemory } from "../api/hooks";
import { fileToBase64Input } from "../api/client";
import type { AttachmentInput } from "../api/client";
import { useSections } from "../api/hooks";

export function ComposePage() {
  const navigate = useNavigate();
  const { data: sections } = useSections();
  const create = useCreateMemory();

  const [section, setSection] = useState("");
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [raw, setRaw] = useState("");
  const [tags, setTags] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const attachments: AttachmentInput[] = [];
      for (const f of files) {
        attachments.push(await fileToBase64Input(f));
      }
      const result = await create.mutateAsync({
        section: section.trim(),
        title: title.trim(),
        summary,
        raw: raw.trim() || undefined,
        tags: tags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
        attachments: attachments.length ? attachments : undefined,
      });
      navigate(`/m/${result.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const onFiles = (e: ChangeEvent<HTMLInputElement>) => {
    setFiles(Array.from(e.target.files ?? []));
  };

  return (
    <MainLayout>
      <Link className="back-link" to="/">
        ← back
      </Link>
      <div style={{ maxWidth: 800 }}>
        <h1 style={{ marginTop: 0 }}>New memory</h1>
        <form
          onSubmit={submit}
          style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}
        >
          <label>
            Section *
            <input
              type="text"
              list="sections"
              required
              value={section}
              onChange={(e) => setSection(e.target.value)}
              placeholder="e.g. books, infra"
              style={inputStyle}
            />
            <datalist id="sections">
              {sections?.map((s) => (
                <option key={s.name} value={s.name} />
              ))}
            </datalist>
          </label>

          <label>
            Title *
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              style={inputStyle}
            />
          </label>

          <label>
            Summary * <small style={{ opacity: 0.6 }}>(embedded for search)</small>
            <textarea
              required
              rows={8}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              style={{ ...inputStyle, fontFamily: "inherit" }}
            />
          </label>

          <label>
            Raw <small style={{ opacity: 0.6 }}>(optional, stored only)</small>
            <textarea
              rows={4}
              value={raw}
              onChange={(e) => setRaw(e.target.value)}
              style={{ ...inputStyle, fontFamily: "inherit" }}
            />
          </label>

          <label>
            Tags <small style={{ opacity: 0.6 }}>(comma-separated)</small>
            <input
              type="text"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
              style={inputStyle}
            />
          </label>

          <label>
            Attachments <small style={{ opacity: 0.6 }}>(any binary)</small>
            <input type="file" multiple onChange={onFiles} style={{ marginTop: 4 }} />
            {files.length > 0 && (
              <ul style={{ fontSize: "0.85rem", opacity: 0.7 }}>
                {files.map((f) => (
                  <li key={f.name}>
                    {f.name} ({(f.size / 1024).toFixed(1)} KB)
                  </li>
                ))}
              </ul>
            )}
          </label>

          {error && (
            <div style={{ color: "#ff8080", fontSize: "0.9rem" }}>{error}</div>
          )}

          <div style={{ display: "flex", gap: "0.5rem" }}>
            <button
              type="submit"
              disabled={create.isPending}
              style={{
                background: "#38507a",
                border: 0,
                color: "#fff",
                padding: "0.6rem 1.2rem",
                borderRadius: 6,
                cursor: "pointer",
              }}
            >
              {create.isPending ? "Saving…" : "Save"}
            </button>
            <Link
              to="/"
              style={{
                background: "#444",
                color: "#fff",
                padding: "0.6rem 1.2rem",
                borderRadius: 6,
                textDecoration: "none",
              }}
            >
              Cancel
            </Link>
          </div>
        </form>
      </div>
    </MainLayout>
  );
}

const inputStyle = {
  display: "block",
  width: "100%",
  background: "#2a2a2a",
  border: "1px solid #444",
  color: "inherit",
  padding: "0.5rem 0.7rem",
  borderRadius: 6,
  fontSize: "0.9rem",
  marginTop: 4,
};
