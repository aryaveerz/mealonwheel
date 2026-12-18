import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { getSession } from '@/lib/auth';

/**
 * Keeps donor, recipient, admin and onboarding pages behind the local sign-in.
 * Collector handover links (/collect/:token) stay public by design.
 */
export function RequireAuth() {
  const location = useLocation();
  const session = getSession();

  if (!session) {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: `${location.pathname}${location.search}` }}
      />
    );
  }

  return <Outlet />;
}
