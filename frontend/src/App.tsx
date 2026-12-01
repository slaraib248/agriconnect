import React, { useEffect } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';

import { AppShell } from './components/layout/AppShell';
import { AuthProvider, useAuth } from './context/AuthContext';
import { NotificationProvider } from './context/NotificationContext';
import { ThemeProvider } from './context/ThemeContext';
import { AddCropPage } from './pages/AddCropPage';
import { AdminPage } from './pages/AdminPage';
import { AIAssistantPage } from './pages/AIAssistantPage';
import { BidsAndMarketplacePage } from './pages/BidsAndMarketplacePage';
import { DatasetTestLabPage } from './pages/DatasetTestLabPage';
import { EarlyOrdersPage } from './pages/EarlyOrdersPage';
import { FarmerEarningsPage } from './pages/FarmerEarningsPage';
import { FreightIntelligencePage } from './pages/FreightIntelligencePage';
import { InvoiceDetailPage } from './pages/InvoiceDetailPage';
import { InvoicesPage } from './pages/InvoicesPage';
import { LanguageMatrixPage } from './pages/LanguageMatrixPage';
import { LoginPage } from './pages/LoginPage';
import { LogisticsPage } from './pages/LogisticsPage';
import { MarketIntelligencePage } from './pages/MarketIntelligencePage';
import { ReportsPage } from './pages/ReportsPage';
import { ReviewsPage } from './pages/ReviewsPage';
import { RolePortalPage } from './pages/RolePortalPage';
import { StoreAndRewardsPage } from './pages/StoreAndRewardsPage';
import { TradingCentrePage } from './pages/TradingCentrePage';
import { VerifyDocumentPage } from './pages/VerifyDocumentPage';
import { WalletPage } from './pages/WalletPage';

const ProtectedLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-agri-bg font-display text-lg text-agri-ink">
        Loading AgriConnect AI...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <AppShell>{children}</AppShell>;
};

const ScrollToTop: React.FC = () => {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: 'auto' });
  }, [pathname]);
  return null;
};

const AppRoutes: React.FC = () => {
  const { user } = useAuth();

  return (
    <>
      <ScrollToTop />
      <Routes>
      <Route path="/login" element={user ? <Navigate to="/app" replace /> : <LoginPage />} />
      <Route path="/verify/*" element={<VerifyDocumentPage />} />
      <Route path="/app" element={<ProtectedLayout><RolePortalPage /></ProtectedLayout>} />
      <Route path="/app/add-crop" element={<ProtectedLayout><AddCropPage /></ProtectedLayout>} />
      <Route path="/app/bids" element={<ProtectedLayout><BidsAndMarketplacePage /></ProtectedLayout>} />
      <Route path="/app/marketplace" element={<ProtectedLayout><BidsAndMarketplacePage /></ProtectedLayout>} />
      <Route path="/app/early-orders" element={<ProtectedLayout><EarlyOrdersPage /></ProtectedLayout>} />
      <Route
        path="/app/wallet"
        element={
          <ProtectedLayout>
            {user?.role === 'farmer' ? (
              <Navigate to="/app/earnings" replace />
            ) : user?.role === 'buyer' || user?.role === 'trading_centre' ? (
              <WalletPage />
            ) : (
              <Navigate to="/app" replace />
            )}
          </ProtectedLayout>
        }
      />
      <Route
        path="/app/earnings"
        element={
          <ProtectedLayout>
            {user?.role === 'farmer' ? <FarmerEarningsPage /> : <Navigate to="/app" replace />}
          </ProtectedLayout>
        }
      />
      <Route path="/app/logistics" element={<ProtectedLayout><LogisticsPage /></ProtectedLayout>} />
      <Route path="/app/freight-intel" element={<ProtectedLayout><FreightIntelligencePage /></ProtectedLayout>} />
      <Route path="/app/trading-centre" element={<ProtectedLayout><TradingCentrePage /></ProtectedLayout>} />
      <Route path="/app/market-intel" element={<ProtectedLayout><MarketIntelligencePage /></ProtectedLayout>} />
      <Route path="/app/ai-voice" element={<ProtectedLayout><AIAssistantPage /></ProtectedLayout>} />
      <Route path="/app/store" element={<ProtectedLayout><StoreAndRewardsPage initialTab="store" /></ProtectedLayout>} />
      <Route path="/app/rewards" element={<ProtectedLayout><StoreAndRewardsPage initialTab="rewards" /></ProtectedLayout>} />
      <Route path="/app/invoices" element={<ProtectedLayout><InvoicesPage /></ProtectedLayout>} />
      <Route path="/app/invoices/:id" element={<ProtectedLayout><InvoiceDetailPage /></ProtectedLayout>} />
      <Route path="/app/reports" element={<ProtectedLayout><ReportsPage /></ProtectedLayout>} />
      <Route path="/app/reviews" element={<ProtectedLayout><ReviewsPage /></ProtectedLayout>} />
      <Route path="/app/admin" element={<ProtectedLayout><AdminPage /></ProtectedLayout>} />
      <Route path="/app/admin/datasets-testlab" element={<ProtectedLayout><DatasetTestLabPage /></ProtectedLayout>} />
      <Route path="/app/admin/language-matrix" element={<ProtectedLayout><LanguageMatrixPage /></ProtectedLayout>} />
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
    </>
  );
};

export function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <NotificationProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </NotificationProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
