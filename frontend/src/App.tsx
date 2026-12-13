import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AppProvider } from "./context/AppContext";
import { ChatPage } from "./pages/ChatPage";
import { DashaPage } from "./pages/DashaPage";
import { HomePage } from "./pages/HomePage";
import { HoroscopePage } from "./pages/HoroscopePage";
import { KundliPage } from "./pages/KundliPage";
import { MatchingPage } from "./pages/MatchingPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { PanchangPage } from "./pages/PanchangPage";
import { PrivacyPage } from "./pages/PrivacyPage";
import { ProfilePage } from "./pages/ProfilePage";
import { TermsPage } from "./pages/TermsPage";

export function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<HomePage />} />
            <Route path="/chat" element={<ChatPage />} />
            <Route path="/horoscope" element={<HoroscopePage />} />
            <Route path="/panchang" element={<PanchangPage />} />
            <Route path="/kundli" element={<KundliPage />} />
            <Route path="/matching" element={<MatchingPage />} />
            <Route path="/dasha" element={<DashaPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/privacy" element={<PrivacyPage />} />
            <Route path="/terms" element={<TermsPage />} />
            <Route path="/shop" element={<Navigate to="/" replace />} />
            <Route path="/order/:id" element={<Navigate to="/" replace />} />
            <Route path="/admin" element={<Navigate to="/" replace />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppProvider>
  );
}

export default App;
