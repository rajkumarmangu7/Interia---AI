import { useState } from 'react';
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { FolderKanban, Menu, Search, User, X } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import LanguageSwitcher from './LanguageSwitcher';
import LiveUsersBadge from './LiveUsersBadge';
import RateLimitNoticeModal from './RateLimitNoticeModal';

const NAV_LINKS = [
  { to: '/', labelKey: 'nav.home', end: true },
  { to: '/studio', labelKey: 'nav.studio' },
  { to: '/gallery', labelKey: 'nav.similarity' },
  { to: '/projects', labelKey: 'nav.projects' },
  { to: '/process', labelKey: 'nav.process' },
];

export default function Layout({ children }) {
  const { isAuthenticated, user, savedCount } = useAuth();
  const { t } = useLanguage();
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-[#E1E0DD] text-[#2F2F2E] flex flex-col relative">
      {/* Top Navigation Header (Roomie Editorial Style) */}
      <header className="w-full px-6 md:px-12 lg:px-16 pt-7 pb-4 flex items-center justify-between relative z-30">
        {/* Brand Wordmark */}
        <Link
          to="/"
          className="font-display text-2xl font-extrabold tracking-[-0.04em] text-[#464543] hover:text-[#242423] transition-colors inline-flex items-start"
        >
          <span>interia</span>
          <span className="text-[10px] font-semibold tracking-normal ml-0.5 mt-1 text-[#6E6D6A]">TM</span>
        </Link>

        {/* Center Minimalist Nav */}
        <nav className="hidden md:flex items-center gap-9">
          {NAV_LINKS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `text-[13px] tracking-[0.01em] pb-1.5 transition-all border-b-[1.5px] ${
                  isActive
                    ? 'text-[#242423] font-medium border-[#242423]'
                    : 'text-[#666563] hover:text-[#242423] border-transparent'
                }`
              }
            >
              {t(item.labelKey)}
            </NavLink>
          ))}
        </nav>

        {/* Right Utility Icons */}
        <div className="flex items-center gap-3 sm:gap-4">
          <LiveUsersBadge />
          <LanguageSwitcher variant="header" />

          <button
            type="button"
            onClick={() => navigate('/gallery')}
            title={t('nav.searchTooltip')}
            className="p-1.5 text-[#343434] hover:text-[#000000] transition-colors cursor-pointer"
            aria-label={t('nav.searchTooltip')}
          >
            <Search className="w-[18px] h-[18px]" strokeWidth={1.6} />
          </button>

          <Link
            to="/projects"
            title={t('nav.projectsTooltip')}
            className="relative p-1.5 text-[#343434] hover:text-[#000000] transition-colors"
            aria-label={t('nav.projectsTooltip')}
          >
            <FolderKanban className="w-[18px] h-[18px]" strokeWidth={1.6} />
            {savedCount > 0 && (
              <span className="absolute -top-0.5 -right-1 min-w-[16px] h-[16px] px-1 bg-[#343434] text-[#F5F4F2] text-[10px] font-medium flex items-center justify-center rounded-full">
                {savedCount > 99 ? '99+' : savedCount}
              </span>
            )}
          </Link>

          <Link
            to={isAuthenticated ? '/profile' : '/auth'}
            state={!isAuthenticated ? { from: location } : undefined}
            title={isAuthenticated ? user?.full_name || t('nav.profileTooltip') : t('nav.signInTooltip')}
            className="flex items-center gap-2 p-1.5 text-[#343434] hover:text-[#000000] transition-colors"
            aria-label={t('nav.accountLabel')}
          >
            <User className="w-[18px] h-[18px]" strokeWidth={1.6} />
            {isAuthenticated && (
              <span className="hidden sm:inline text-xs font-medium text-[#464543] max-w-[110px] truncate">
                {user?.full_name?.split(' ')[0]}
              </span>
            )}
          </Link>

          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            className="md:hidden p-1.5 text-[#343434]"
            aria-label={t('nav.toggleMenu')}
          >
            {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>
      </header>

      {/* Mobile Nav Drawer */}
      {mobileOpen && (
        <div className="md:hidden px-6 pb-5 pt-2 border-b border-[#C7C5C0] bg-[#EAE9E6] flex flex-col gap-3 z-20">
          {NAV_LINKS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `text-sm py-1 ${isActive ? 'font-semibold text-[#242423]' : 'text-[#666563]'}`
              }
            >
              {t(item.labelKey)}
            </NavLink>
          ))}
        </div>
      )}

      {/* Main Content Area */}
      <main className="flex-1 flex flex-col">{children}</main>

      {/* One-time-per-session rate-limit notice modal */}
      <RateLimitNoticeModal />
    </div>
  );
}
