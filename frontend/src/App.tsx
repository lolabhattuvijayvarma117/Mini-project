import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AppProvider } from "./context/AppContext";
import { AdminPage } from "./pages/AdminPage";
import { ChatPage } from "./pages/ChatPage";
import { DashaPage } from "./pages/DashaPage";
import { HomePage } from "./pages/HomePage";
import { HoroscopePage } from "./pages/HoroscopePage";
import { KundliPage } from "./pages/KundliPage";
import { MatchingPage } from "./pages/MatchingPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { OrderConfirmationPage } from "./pages/OrderConfirmationPage";
import { PanchangPage } from "./pages/PanchangPage";
import { PrivacyPage } from "./pages/PrivacyPage";
import { ProfilePage } from "./pages/ProfilePage";
import { ShopPage } from "./pages/ShopPage";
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
            <Route path="/shop" element={<ShopPage />} />
            <Route path="/order/:id" element={<OrderConfirmationPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/privacy" element={<PrivacyPage />} />
            <Route path="/terms" element={<TermsPage />} />
            <Route path="/admin" element={<AdminPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppProvider>
  );
}

export default App;
