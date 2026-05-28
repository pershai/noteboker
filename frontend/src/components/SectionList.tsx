import { useSections } from "../api/hooks";

interface Props {
  selected: string | null;
  onSelect: (section: string | null) => void;
}

export function SectionList({ selected, onSelect }: Props) {
  const { data, isLoading, error } = useSections();

  return (
    <aside className="sidebar">
      <h2 style={{ fontSize: "0.85rem", opacity: 0.6, marginTop: 0 }}>
        SECTIONS
      </h2>
      <ul className="section-list">
        <li
          className={selected === null ? "active" : ""}
          onClick={() => onSelect(null)}
        >
          <span>All</span>
        </li>
        {isLoading && <li style={{ opacity: 0.5 }}>loading…</li>}
        {error && (
          <li style={{ color: "#ff8080" }}>error: {String(error)}</li>
        )}
        {data?.map((s) => (
          <li
            key={s.name}
            className={selected === s.name ? "active" : ""}
            onClick={() => onSelect(s.name)}
          >
            <span>{s.name}</span>
            <span className="count">{s.count}</span>
          </li>
        ))}
      </ul>
    </aside>
  );
}
