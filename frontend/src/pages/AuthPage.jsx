import { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Check,
  Eye,
  EyeOff,
  Home,
  Image as ImageIcon,
  Lock,
  Mail,
  Palette,
  Sparkles,
  User as UserIcon,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { formatApiError } from '../utils/formatters';
import LanguageSwitcher from '../components/LanguageSwitcher';
import StatusAlert from '../components/StatusAlert';

export default function AuthPage() {
  const { login, register, isAuthenticated } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = location.state?.from?.pathname
    ? `${location.state.from.pathname}${location.state.from.search || ''}`
    : '/studio';

  const [mode, setMode] = useState('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (isAuthenticated) {
    return <Navigate to={redirectTo} replace />;
  }

  const passwordChecks = {
    length: password.length >= 8,
    upper: /[A-Z]/.test(password),
    lower: /[a-z]/.test(password),
    digit: /\d/.test(password),
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(email.trim(), password);
      } else {
        await register(fullName.trim(), email.trim(), password);
      }
      navigate(redirectTo, { replace: true });
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex-1 relative overflow-hidden flex items-center">
      {/* Subtle Blended Room Backdrop in Existing Warm Stone Palette */}
      <div className="pointer-events-none absolute inset-0 lg:w-[58%]">
        <img
          src="/hero-room.jpg"
          alt=""
          aria-hidden="true"
          className="w-full h-full object-cover object-bottom mix-blend-multiply opacity-25 lg:opacity-35"
        />
        <div
          className="absolute inset-0"
          style={{
            background:
              'linear-gradient(90deg, rgba(225,224,221,0.92) 0%, rgba(225,224,221,0.72) 55%, #E1E0DD 100%), linear-gradient(180deg, #E1E0DD 0%, rgba(225,224,221,0.2) 35%, rgba(225,224,221,0.18) 80%, #E1E0DD 100%)',
          }}
        />
      </div>

      <div className="relative z-10 w-full max-w-[1440px] mx-auto px-6 md:px-12 lg:px-16 py-12 grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
        {/* Left Brand & Value Column */}
        <div className="lg:col-span-7 space-y-7">
          <div className="flex items-center gap-3.5">
            <div className="w-12 h-12 rounded-2xl bg-[#343434] text-[#F5F4F2] flex items-center justify-center shadow-sm">
              <Home className="w-6 h-6" strokeWidth={2} />
            </div>
            <div>
              <p className="font-display text-3xl font-extrabold tracking-[-0.03em] text-[#242423] leading-none">
                {t('common.brandName')}
              </p>
              <p className="text-sm font-semibold text-[#5B5A57] mt-1">
                {t('common.brandTagline')}
              </p>
            </div>
          </div>

          <div className="w-14 h-[3px] bg-[#343434]" />

          <h1 className="font-display text-5xl sm:text-6xl xl:text-[70px] font-extrabold leading-[1.06] tracking-[-0.03em] text-[#242423] max-w-2xl">
            {t('auth.heroTitlePrefix')}{' '}
            <span className="text-[#4E4D4A]">{t('auth.heroTitleHighlight')}</span>
          </h1>

          <p className="text-lg font-medium leading-[1.6] text-[#464543] max-w-xl">
            {t('auth.heroSubtitle')}
          </p>

          <div className="space-y-4 pt-1">
            {[
              { Icon: Sparkles, label: t('auth.feature1') },
              { Icon: Palette, label: t('auth.feature2') },
              { Icon: ImageIcon, label: t('auth.feature3') },
            ].map(({ Icon, label }) => (
              <div key={label} className="flex items-center gap-4">
                <span className="w-11 h-11 rounded-full bg-[#D5D3CD] border border-[#C7C5C0] flex items-center justify-center text-[#242423] shrink-0">
                  <Icon className="w-5 h-5" strokeWidth={2} />
                </span>
                <span className="text-lg font-bold text-[#242423]">{label}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Right Sign-In / Register Card */}
        <div className="lg:col-span-5 flex justify-center lg:justify-end">
          <div className="w-full max-w-[440px] rounded-3xl bg-[#F5F4F2] border border-[#C7C5C0] shadow-[0_20px_50px_rgba(36,36,35,0.08)] p-8 sm:p-10 relative">
            {/* Language Switcher Button inside Login Card */}
            <div className="flex justify-end mb-4">
              <LanguageSwitcher variant="card" />
            </div>

            <div className="text-center mb-7">
              <div className="w-12 h-12 rounded-2xl bg-[#343434] text-[#F5F4F2] flex items-center justify-center mx-auto mb-4">
                <Home className="w-6 h-6" strokeWidth={1.8} />
              </div>
              <h2 className="font-display text-3xl font-extrabold tracking-[-0.02em] text-[#242423]">
                {mode === 'login' ? t('auth.welcomeBack') : t('auth.createAccount')}
              </h2>
              <p className="text-sm font-medium text-[#5B5A57] mt-1">
                {mode === 'login' ? t('auth.signInSubtitle') : t('auth.signUpSubtitle')}
              </p>
            </div>

            <StatusAlert type="error" message={error} onDismiss={() => setError('')} className="mb-5" />

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === 'register' && (
                <div className="relative">
                  <UserIcon className="w-4 h-4 text-[#706F6C] absolute left-4 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    type="text"
                    required
                    minLength={2}
                    maxLength={100}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder={t('auth.fullName')}
                    className="w-full rounded-xl bg-white border border-[#C7C5C0] focus:border-[#343434] focus:outline-none pl-11 pr-4 py-3.5 text-sm font-medium text-[#242423]"
                  />
                </div>
              )}

              <div className="relative">
                <Mail className="w-4 h-4 text-[#706F6C] absolute left-4 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder={t('auth.emailAddress')}
                  className="w-full rounded-xl bg-white border border-[#C7C5C0] focus:border-[#343434] focus:outline-none pl-11 pr-4 py-3.5 text-sm font-medium text-[#242423]"
                />
              </div>

              <div className="relative">
                <Lock className="w-4 h-4 text-[#706F6C] absolute left-4 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={t('auth.password')}
                  className="w-full rounded-xl bg-white border border-[#C7C5C0] focus:border-[#343434] focus:outline-none pl-11 pr-11 py-3.5 text-sm font-medium text-[#242423]"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? t('auth.hidePassword') : t('auth.showPassword')}
                  className="absolute right-3.5 top-1/2 -translate-y-1/2 text-[#706F6C] hover:text-[#242423] cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>

              {mode === 'register' && (
                <div className="rounded-xl bg-[#EAE9E6] border border-[#C7C5C0] p-3 grid grid-cols-2 gap-1.5">
                  {[
                    { key: 'length', label: t('auth.pwLength') },
                    { key: 'upper', label: t('auth.pwUpper') },
                    { key: 'lower', label: t('auth.pwLower') },
                    { key: 'digit', label: t('auth.pwDigit') },
                  ].map((rule) => (
                    <div key={rule.key} className="flex items-center gap-1.5 text-[11px]">
                      <Check
                        className={`w-3.5 h-3.5 shrink-0 ${
                          passwordChecks[rule.key] ? 'text-[#1E462B]' : 'text-[#9A9894]'
                        }`}
                      />
                      <span
                        className={
                          passwordChecks[rule.key]
                            ? 'text-[#242423] font-semibold'
                            : 'text-[#706F6C]'
                        }
                      >
                        {rule.label}
                      </span>
                    </div>
                  ))}
                </div>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-xl bg-[#343434] hover:bg-[#1F1F1E] disabled:opacity-50 text-[#F5F4F2] text-sm font-bold py-4 px-6 transition-colors inline-flex items-center justify-center gap-2.5 cursor-pointer"
              >
                <span>
                  {submitting
                    ? t('auth.authenticating')
                    : mode === 'login'
                    ? t('auth.signIn')
                    : t('auth.signUpEnter')}
                </span>
                <ArrowRight className="w-4 h-4" strokeWidth={2.2} />
              </button>
            </form>

            <p className="text-center text-sm text-[#5B5A57] mt-6">
              {mode === 'login' ? (
                <>
                  {t('auth.noAccount')}{' '}
                  <button
                    type="button"
                    onClick={() => {
                      setMode('register');
                      setError('');
                    }}
                    className="font-bold text-[#242423] underline underline-offset-4 hover:opacity-75 cursor-pointer"
                  >
                    {t('auth.signUp')}
                  </button>
                </>
              ) : (
                <>
                  {t('auth.haveAccount')}{' '}
                  <button
                    type="button"
                    onClick={() => {
                      setMode('login');
                      setError('');
                    }}
                    className="font-bold text-[#242423] underline underline-offset-4 hover:opacity-75 cursor-pointer"
                  >
                    {t('auth.signIn')}
                  </button>
                </>
              )}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
