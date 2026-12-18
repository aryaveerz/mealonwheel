import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MotionConfig } from 'framer-motion';
import { Toaster } from 'sonner';
import { ThemeProvider } from '@/components/layout/ThemeProvider';
import { AppLenisProvider } from '@/components/layout/AppLenisProvider';
import { RequireAuth } from '@/components/layout/RequireAuth';
import { RequireAdmin } from '@/components/layout/RequireAdmin';

import { LandingPage } from '@/pages/LandingPage';
import { AuthPage } from '@/pages/AuthPage';
import { OtpVerifyPage } from '@/pages/OtpVerifyPage';
import { AdminLoginPage } from '@/pages/AdminLoginPage';
import { OnboardingPage } from '@/pages/OnboardingPage';

import { DonorOverview } from '@/pages/donor/DonorOverview';
import { CreateDonationPage } from '@/pages/donor/CreateDonationPage';
import { MatchAndSplitPage } from '@/pages/donor/MatchAndSplitPage';
import { DonorDonationsPage } from '@/pages/donor/DonorDonationsPage';
import { DonorDonationDetailPage } from '@/pages/donor/DonorDonationDetailPage';
import { DonorHelpPage, DonorProfilePage } from '@/pages/donor/DonorProfileAndHelp';

import { RecipientOverview } from '@/pages/recipient/RecipientOverview';
import { IncomingOffersPage } from '@/pages/recipient/IncomingOffersPage';
import { ActiveAllocationsPage } from '@/pages/recipient/ActiveAllocationsPage';
import { LiveCapacityPage } from '@/pages/recipient/LiveCapacityPage';
import {
  DistributionReportsPage,
  RecipientVerificationPage,
} from '@/pages/recipient/DistributionAndVerificationPages';

import { ScopedCollectorPage } from '@/pages/collector/ScopedCollectorPage';

import { AdminOverview } from '@/pages/admin/AdminOverview';
import { AdminVerificationPage } from '@/pages/admin/AdminVerificationPage';
import { AdminExceptionsPage } from '@/pages/admin/AdminExceptionsPage';
import { AdminSafetyRecallPage } from '@/pages/admin/AdminSafetyRecallPage';
import {
  AdminAuditConfigPage,
  AdminDonationsPage,
  AdminReportsPage,
  AdminUsersPage,
} from '@/pages/admin/AdminSubPages';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5000,
      retry: 1,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <MotionConfig reducedMotion="user">
          <BrowserRouter>
            <AppLenisProvider>
              <Routes>
                <Route path="/" element={<LandingPage />} />
                <Route path="/login" element={<AuthPage mode="login" />} />
                <Route path="/signup" element={<AuthPage mode="signup" />} />
                <Route path="/verify-otp" element={<OtpVerifyPage />} />
                <Route path="/admin/login" element={<AdminLoginPage />} />
                <Route path="/auth" element={<Navigate to="/login" replace />} />

                {/* Scoped Collector Handover (public link, no account needed) */}
                <Route path="/collect/:token" element={<ScopedCollectorPage />} />

                {/* Everything below needs a signed-in account */}
                <Route element={<RequireAuth />}>
                  <Route path="/onboarding" element={<OnboardingPage />} />

                  {/* Panel A — Donor */}
                  <Route path="/donor" element={<DonorOverview />} />
                  <Route path="/donor/create" element={<CreateDonationPage />} />
                  <Route path="/donor/match/:donationId" element={<MatchAndSplitPage />} />
                  <Route path="/donor/donations" element={<DonorDonationsPage />} />
                  <Route path="/donor/donations/:donationId" element={<DonorDonationDetailPage />} />
                  <Route path="/donor/profile" element={<DonorProfilePage />} />
                  <Route path="/donor/help" element={<DonorHelpPage />} />

                  {/* Panel B — Unified Recipient (NGO_SHELTER & COMMUNITY_FRIDGE) */}
                  <Route path="/recipient" element={<RecipientOverview />} />
                  <Route path="/recipient/offers" element={<IncomingOffersPage />} />
                  <Route path="/recipient/active" element={<ActiveAllocationsPage />} />
                  <Route path="/recipient/capacity" element={<LiveCapacityPage />} />
                  <Route path="/recipient/reports" element={<DistributionReportsPage />} />
                  <Route path="/recipient/verification" element={<RecipientVerificationPage />} />

                </Route>

                {/* Panel C — Admin / Operations (admin login required) */}
                <Route element={<RequireAdmin />}>
                  <Route path="/admin" element={<AdminOverview />} />
                  <Route path="/admin/verification" element={<AdminVerificationPage />} />
                  <Route path="/admin/exceptions" element={<AdminExceptionsPage />} />
                  <Route path="/admin/safety" element={<AdminSafetyRecallPage />} />
                  <Route path="/admin/donations" element={<AdminDonationsPage />} />
                  <Route path="/admin/reports" element={<AdminReportsPage />} />
                  <Route path="/admin/users" element={<AdminUsersPage />} />
                  <Route path="/admin/audit" element={<AdminAuditConfigPage />} />
                </Route>

                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
              <Toaster position="bottom-right" richColors closeButton />
            </AppLenisProvider>
          </BrowserRouter>
        </MotionConfig>
      </ThemeProvider>
    </QueryClientProvider>
  );
}

export default App;
