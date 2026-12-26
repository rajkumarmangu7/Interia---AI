import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';

export default function ProtectedRoute({ children }) {
  const { isAuthenticated, authLoading } = useAuth();
  const { t } = useLanguage();
  const location = useLocation();

  if (authLoading) {
    return (
      <div className="flex-1 flex items-center justify-center py-24">
        <div className="text-center">
          <div className="w-6 h-6 border-2 border-[#343434] border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-xs tracking-wider uppercase text-[#706F6C]">{t('common.verifyingSession')}</p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/auth" state={{ from: location }} replace />;
  }

  return children;
}
