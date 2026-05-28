import { useState } from "react";
import { Link } from "react-router-dom";
import { MainLayout } from "../layouts/MainLayout";
import { SectionList } from "../components/SectionList";
import { SearchBar } from "../components/SearchBar";
import { MemoryListItem } from "../components/MemoryListItem";
import { useRecent, useSearch } from "../api/hooks";

interface SearchState {
  query: string;
  tags: string[];
}

export function LibraryPage() {
  const [section, setSection] = useState<string | null>(null);
  const [search, setSearch] = useState<SearchState | null>(null);

  const recent = useRecent(section, 30);
  const searchReq = search
    ? {
        query: search.query,
        section,
        tags: search.tags.length ? search.tags : undefined,
        top_k: 20,
      }
    : null;
  const searchResult = useSearch(searchReq);

  const isSearching = search !== null;
  const items = isSearching ? searchResult.data : recent.data;
  const loading = isSearching ? searchResult.isLoading : recent.isLoading;
  const error = isSearching ? searchResult.error : recent.error;

  return (
    <MainLayout
      sidebar={<SectionList selected={section} onSelect={setSection} />}
    >
      <div style={{ display: "flex", gap: "0.5rem", alignItems: "flex-start" }}>
        <div style={{ flex: 1 }}>
          <SearchBar
            onSearch={(query, tags) => setSearch({ query, tags })}
            onClear={() => setSearch(null)}
          />
        </div>
        <Link
          to="/new"
          style={{
            background: "#38507a",
            color: "#fff",
            padding: "0.5rem 1rem",
            borderRadius: 6,
            textDecoration: "none",
            whiteSpace: "nowrap",
          }}
        >
          + New
        </Link>
      </div>
      {loading && <div className="empty-state">loading…</div>}
      {error && (
        <div className="empty-state" style={{ color: "#ff8080" }}>
          error: {String(error)}
        </div>
      )}
      {!loading && items && items.length === 0 && (
        <div className="empty-state">no memories</div>
      )}
      <div className="memory-list">
        {items?.map((m) => (
          <MemoryListItem
            key={m.id}
            id={m.id}
            title={m.title}
            section={m.section}
            snippet={"summary_snippet" in m ? m.summary_snippet : undefined}
            tags={"tags" in m ? m.tags : undefined}
            attachmentCount={m.attachment_count}
            createdAt={"created_at" in m ? m.created_at : undefined}
            score={"score" in m ? m.score : undefined}
          />
        ))}
      </div>
    </MainLayout>
  );
}
