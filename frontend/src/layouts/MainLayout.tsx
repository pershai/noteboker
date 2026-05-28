import { type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useHealth } from "../api/hooks";

interface Props {
  sidebar?: ReactNode;
  children: ReactNode;
}

export function MainLayout({ sidebar, children }: Props) {
  const { data: health } = useHealth();

  return (
    <div className="app-shell">
      {sidebar ?? <aside className="sidebar" />}
      <main className="main">
        <header
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: "1rem",
            paddingBottom: "0.5rem",
            borderBottom: "1px solid #2e2e2e",
          }}
        >
          <Link to="/" style={{ color: "inherit", textDecoration: "none" }}>
            <h1 style={{ margin: 0, fontSize: "1.2rem" }}>noteboker</h1>
          </Link>
          {health && (
            <span style={{ fontSize: "0.75rem", opacity: 0.6 }}>
              {health.memory_count} memories · {health.model} ·{" "}
              <span style={{ color: health.qdrant === "ok" ? "#7fc97f" : "#ff8080" }}>
                qdrant {health.qdrant}
              </span>
            </span>
          )}
        </header>
        {children}
      </main>
    </div>
  );
}
