import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { getSession } from '@/lib/auth';

/**
 * Keeps admin pages behind the Operations Admin login.
 * Other signed-in users are sent to the admin login page.
 */
export function RequireAdmin() {
  const location = useLocation();
  const session = getSession();

  if (!session || session.role !== 'ADMIN') {
    return (
      <Navigate
        to="/admin/login"
        replace
        state={{ from: `${location.pathname}${location.search}` }}
      />
    );
  }

  return <Outlet />;
}
