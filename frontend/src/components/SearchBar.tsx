import { useState, type FormEvent } from "react";

interface Props {
  initialQuery?: string;
  initialTags?: string;
  onSearch: (query: string, tags: string[]) => void;
  onClear: () => void;
}

export function SearchBar({
  initialQuery = "",
  initialTags = "",
  onSearch,
  onClear,
}: Props) {
  const [query, setQuery] = useState(initialQuery);
  const [tags, setTags] = useState(initialTags);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) {
      onClear();
      return;
    }
    const tagList = tags
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
    onSearch(trimmed, tagList);
  };

  return (
    <form className="search-bar" onSubmit={submit}>
      <input
        type="text"
        placeholder="Search…"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      <input
        type="text"
        placeholder="tags (comma-separated)"
        value={tags}
        onChange={(e) => setTags(e.target.value)}
        style={{ maxWidth: 220 }}
      />
      <button type="submit">Search</button>
      {query && (
        <button
          type="button"
          onClick={() => {
            setQuery("");
            setTags("");
            onClear();
          }}
          style={{ background: "#444" }}
        >
          Clear
        </button>
      )}
    </form>
  );
}
