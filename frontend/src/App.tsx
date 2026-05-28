import { Routes, Route } from "react-router-dom";
import { LibraryPage } from "./pages/LibraryPage";
import { MemoryPage } from "./pages/MemoryPage";
import { ComposePage } from "./pages/ComposePage";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<LibraryPage />} />
      <Route path="/new" element={<ComposePage />} />
      <Route path="/m/:id" element={<MemoryPage />} />
    </Routes>
  );
}
