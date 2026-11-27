import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "./lib/auth";
import { AppShell } from "./components/layout/AppShell";
import { LoadingState } from "./components/ui/DesignSystem";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { InventoryPage } from "./pages/InventoryPage";
import { MaterialDetailsPage } from "./pages/MaterialDetailsPage";
import { OrdersPage } from "./pages/OrdersPage";
import { OrderDetailsPage } from "./pages/OrderDetailsPage";
import { AllocationPlannerPage } from "./pages/AllocationPlannerPage";
import { DeliveryRiskPage } from "./pages/DeliveryRiskPage";
import { AICopilotPage } from "./pages/AICopilotPage";
import { AmbiguityResolutionPage } from "./pages/AmbiguityResolutionPage";
import { RecommendationsPage } from "./pages/RecommendationsPage";
import { PurchaseOrdersPage } from "./pages/PurchaseOrdersPage";
import { PurchaseOrderDetailsPage } from "./pages/PurchaseOrderDetailsPage";
import { SuppliersPage } from "./pages/SuppliersPage";
import { AlertsPage } from "./pages/AlertsPage";
import { EventMonitorPage } from "./pages/EventMonitorPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { UserManagementPage } from "./pages/UserManagementPage";
import { SettingsPage } from "./pages/SettingsPage";
import { ProfilePage } from "./pages/ProfilePage";
import { PredictiveIntelligencePage } from "./pages/PredictiveIntelligencePage";
import { AgentWorkspacePage } from "./pages/AgentWorkspacePage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: 1,
    },
  },
});

function ProtectedRoutes() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState label="Restoring session..." />;
  if (!user) return <Navigate to="/login" replace />;

  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/inventory" element={<InventoryPage />} />
        <Route path="/inventory/:materialCode" element={<MaterialDetailsPage />} />
        <Route path="/orders" element={<OrdersPage />} />
        <Route path="/orders/:orderCode" element={<OrderDetailsPage />} />
        <Route path="/allocation-planner" element={<AllocationPlannerPage />} />
        <Route path="/delivery-risk" element={<DeliveryRiskPage />} />
        <Route path="/predictive" element={<PredictiveIntelligencePage />} />
        <Route path="/agent-workspace" element={<AgentWorkspacePage />} />
        <Route path="/ai-copilot" element={<AICopilotPage />} />
        <Route path="/ambiguity" element={<AmbiguityResolutionPage />} />
        <Route path="/recommendations" element={<RecommendationsPage />} />
        <Route path="/purchase-orders" element={<PurchaseOrdersPage />} />
        <Route path="/purchase-orders/:poNumber" element={<PurchaseOrderDetailsPage />} />
        <Route path="/suppliers" element={<SuppliersPage />} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/events" element={<EventMonitorPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/users" element={<UserManagementPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/*" element={<ProtectedRoutes />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
