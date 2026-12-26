import { useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Check,
  Compass,
  Eye,
  EyeOff,
  Home,
  Layers,
  Lock,
  Mail,
  Palette,
  SlidersHorizontal,
  Sparkles,
  UploadCloud,
  User as UserIcon,
  Wand2,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { formatApiError } from '../utils/formatters';
import LanguageSwitcher from '../components/LanguageSwitcher';
import StatusAlert from '../components/StatusAlert';

const CURATED_PRESETS = [
  {
    code: '01',
    room: 'living room',
    style: 'Scandinavian',
    titleKey: 'home.presets.nordicTitle',
    summaryKey: 'home.presets.nordicSummary',
    palette: ['#E9E6DF', '#C9A97E', '#3E3D3A', '#7A8B7B'],
  },
  {
    code: '02',
    room: 'bedroom',
    style: 'Japandi',
    titleKey: 'home.presets.japandiTitle',
    summaryKey: 'home.presets.japandiSummary',
    palette: ['#DFDCD5', '#8C7A6B', '#2F2F2E', '#B7B2A9'],
  },
  {
    code: '03',
    room: 'kitchen',
    style: 'Minimalist',
    titleKey: 'home.presets.minimalistTitle',
    summaryKey: 'home.presets.minimalistSummary',
    palette: ['#F2F0EB', '#D5D2CA', '#464543', '#A68E74'],
  },
  {
    code: '04',
    room: 'study room',
    style: 'Modern Indian',
    titleKey: 'home.presets.modernIndianTitle',
    summaryKey: 'home.presets.modernIndianSummary',
    palette: ['#EAE5DC', '#9D5C43', '#343434', '#C4A77D'],
  },
];

const PIPELINE_STEPS = [
  {
    step: '01',
    titleKey: 'home.pipelineSteps.s1Title',
    descKey: 'home.pipelineSteps.s1Desc',
    Icon: UploadCloud,
  },
  {
    step: '02',
    titleKey: 'home.pipelineSteps.s2Title',
    descKey: 'home.pipelineSteps.s2Desc',
    Icon: Sparkles,
  },
  {
    step: '03',
    titleKey: 'home.pipelineSteps.s3Title',
    descKey: 'home.pipelineSteps.s3Desc',
    Icon: Layers,
  },
  {
    step: '04',
    titleKey: 'home.pipelineSteps.s4Title',
    descKey: 'home.pipelineSteps.s4Desc',
    Icon: Wand2,
  },
];

export default function HomePage() {
  const navigate = useNavigate();
  const { isAuthenticated, health, login, register } = useAuth();
  const { t, translateRoom, translateStyle } = useLanguage();
  const rightPanelRef = useRef(null);

  const [showLogin, setShowLogin] = useState(false);
  const [authMode, setAuthMode] = useState('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [authError, setAuthError] = useState('');

  const launchStudio = (room, style) => {
    if (room && style) {
      navigate(`/studio?roomType=${encodeURIComponent(room)}&style=${encodeURIComponent(style)}`);
      return;
    }
    navigate('/studio');
  };

  const handleGetStarted = () => {
    if (isAuthenticated) {
      navigate('/studio');
      return;
    }
    setAuthError('');
    setShowLogin(true);
    // On mobile/stacked view, smoothly scroll the login widget into view
    if (typeof window !== 'undefined' && window.innerWidth < 1024) {
      setTimeout(() => {
        rightPanelRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }, 60);
    }
  };

  const passwordChecks = {
    length: password.length >= 8,
    upper: /[A-Z]/.test(password),
    lower: /[a-z]/.test(password),
    digit: /\d/.test(password),
  };

  const handleAuthSubmit = async (e) => {
    e.preventDefault();
    setAuthError('');
    setSubmitting(true);
    try {
      if (authMode === 'login') {
        await login(email.trim(), password);
      } else {
        await register(fullName.trim(), email.trim(), password);
      }
      navigate('/studio');
    } catch (err) {
      setAuthError(formatApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex-1 flex flex-col">
      {/* 1. Minimalist Editorial Hero (Roomie Template Structure — No Left Sidebar, No Radio Buttons) */}
      <section className="relative overflow-hidden bg-[#E1E0DD] border-b border-[#C7C5C0] min-h-[calc(100vh-80px)] flex items-stretch">
        <div className="relative z-10 w-full max-w-[1520px] mx-auto px-6 md:px-12 lg:px-16 grid grid-cols-1 lg:grid-cols-12 items-stretch">
          {/* Left Editorial Column */}
          <div className="lg:col-span-5 flex flex-col justify-center py-12 lg:py-16 pr-0 lg:pr-10 z-20">
            <p className="text-xs font-semibold tracking-[0.01em] text-[#242423] mb-3">
              {t('home.heroEyebrow')}
            </p>

            <h1 className="font-display text-[clamp(4.2rem,11vw,9.2rem)] font-extrabold leading-[0.86] tracking-[-0.055em] text-[#343434] mb-10 select-none">
              {t('home.heroWordmark')}
            </h1>

            <div className="max-w-[360px]">
              <p className="text-[13px] font-medium text-[#464543] mb-2.5">
                {t('home.heroSubLabel')}
              </p>

              <p className="text-[13.5px] leading-[1.65] text-[#4E4D4A]">
                {t('home.heroSubtitle')}
              </p>

              <div className="border-t border-[#C7C5C0] my-8" />

              <button
                type="button"
                onClick={handleGetStarted}
                className="w-full sm:w-auto min-w-[260px] bg-[#343434] hover:bg-[#1F1F1E] text-[#F5F4F2] text-sm font-semibold tracking-[0.01em] py-4.5 px-10 transition-colors inline-flex items-center justify-center gap-3 cursor-pointer"
              >
                <span>{t('home.getStarted')}</span>
                <ArrowRight className="w-4 h-4" strokeWidth={2} />
              </button>
            </div>
          </div>

          {/* Right Column: Room Photograph by default, replaced by Login Widget on Get Started */}
          <div
            ref={rightPanelRef}
            className="lg:col-span-7 relative flex items-end justify-center lg:justify-end min-h-[380px] sm:min-h-[460px] lg:min-h-[calc(100vh-80px)]"
          >
            {showLogin && !isAuthenticated ? (
              <div className="w-full h-full flex items-center justify-center lg:justify-end py-10 lg:py-12">
                <div className="w-full max-w-[440px] rounded-3xl bg-[#F5F4F2] border border-[#C7C5C0] shadow-[0_24px_60px_rgba(36,36,35,0.10)] p-8 sm:p-10 relative transition-all">
                  {/* Top Bar: Language Switcher + Close Button back to image */}
                  <div className="flex items-center justify-between gap-3 mb-5">
                    <button
                      type="button"
                      onClick={() => {
                        setShowLogin(false);
                        setAuthError('');
                      }}
                      title={t('home.backToPreview')}
                      aria-label={t('home.backToPreview')}
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-[#5B5A57] hover:text-[#242423] transition-colors cursor-pointer"
                    >
                      <X className="w-4 h-4" />
                      <span>{t('common.cancel')}</span>
                    </button>

                    <LanguageSwitcher variant="card" />
                  </div>

                  <div className="text-center mb-6">
                    <div className="w-12 h-12 rounded-2xl bg-[#343434] text-[#F5F4F2] flex items-center justify-center mx-auto mb-3.5">
                      <Home className="w-6 h-6" strokeWidth={1.8} />
                    </div>
                    <h2 className="font-display text-3xl font-extrabold tracking-[-0.02em] text-[#242423]">
                      {authMode === 'login' ? t('auth.welcomeBack') : t('auth.createAccount')}
                    </h2>
                    <p className="text-sm font-medium text-[#5B5A57] mt-1">
                      {authMode === 'login'
                        ? t('auth.signInSubtitle')
                        : t('auth.signUpHomeSubtitle')}
                    </p>
                  </div>

                  <StatusAlert
                    type="error"
                    message={authError}
                    onDismiss={() => setAuthError('')}
                    className="mb-4"
                  />

                  <form onSubmit={handleAuthSubmit} className="space-y-3.5">
                    {authMode === 'register' && (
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

                    {authMode === 'register' && (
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
                          : authMode === 'login'
                          ? t('auth.signIn')
                          : t('auth.signUpEnter')}
                      </span>
                      <ArrowRight className="w-4 h-4" strokeWidth={2.2} />
                    </button>
                  </form>

                  <p className="text-center text-sm text-[#5B5A57] mt-5">
                    {authMode === 'login' ? (
                      <>
                        {t('auth.noAccount')}{' '}
                        <button
                          type="button"
                          onClick={() => {
                            setAuthMode('register');
                            setAuthError('');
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
                            setAuthMode('login');
                            setAuthError('');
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
            ) : (
              <div className="relative w-full h-full flex items-end justify-center lg:justify-end">
                <div className="relative w-full h-[380px] sm:h-[460px] lg:h-[calc(100vh-80px)] lg:max-h-[780px] overflow-hidden">
                  <img
                    src="/hero-room.jpg"
                    alt="Minimalist tripod lamp, potted fern side table, and grey sofa"
                    className="w-full h-full object-cover object-[center_bottom] lg:object-[right_bottom] mix-blend-multiply opacity-95"
                  />
                  {/* Soft edge feathering so the photograph merges seamlessly into #E1E0DD */}
                  <div
                    className="pointer-events-none absolute inset-0"
                    style={{
                      background:
                        'linear-gradient(90deg, #E1E0DD 0%, rgba(225,224,221,0.55) 14%, rgba(225,224,221,0) 38%), linear-gradient(180deg, #E1E0DD 0%, rgba(225,224,221,0) 24%, rgba(225,224,221,0) 88%, rgba(225,224,221,0.5) 100%)',
                    }}
                  />
                </div>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* 2. Curated Architectural Aesthetics Lookbook */}
      <section className="border-t border-[#C7C5C0] bg-[#E1E0DD] px-6 md:px-12 lg:px-16 py-16">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-10">
          <div>
            <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C] mb-1.5">
              {t('home.curatedEyebrow')}
            </p>
            <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[#2F2F2E]">
              {t('home.curatedTitle')}
            </h2>
          </div>
          <p className="text-xs text-[#6E6D6A] max-w-sm">{t('home.curatedDesc')}</p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {CURATED_PRESETS.map((preset) => (
            <div
              key={preset.code}
              className="bg-[#EAE9E6] border border-[#C7C5C0] p-6 flex flex-col justify-between hover:border-[#343434] transition-colors"
            >
              <div>
                <div className="flex items-center justify-between text-[11px] uppercase tracking-widest text-[#706F6C] mb-4">
                  <span>{preset.code}</span>
                  <span>{translateStyle(preset.style)}</span>
                </div>
                <h3 className="font-display text-lg font-bold text-[#242423] mb-2">
                  {t(preset.titleKey)}
                </h3>
                <p className="text-xs leading-relaxed text-[#5B5A57] mb-5">
                  {t(preset.summaryKey)}
                </p>
              </div>

              <div className="space-y-4 pt-4 border-t border-[#C7C5C0]">
                <div className="flex items-center gap-2">
                  {preset.palette.map((hex) => (
                    <span
                      key={hex}
                      title={hex}
                      className="w-5 h-5 border border-[#C7C5C0]"
                      style={{ backgroundColor: hex }}
                    />
                  ))}
                  <span className="text-[10px] uppercase tracking-wider text-[#706F6C] ml-auto">
                    {translateRoom(preset.room)}
                  </span>
                </div>

                <button
                  type="button"
                  onClick={() => launchStudio(preset.room, preset.style)}
                  className="w-full py-2.5 px-3 bg-[#E1E0DD] hover:bg-[#343434] hover:text-white border border-[#C7C5C0] hover:border-[#343434] text-xs font-medium tracking-wide transition-colors flex items-center justify-between cursor-pointer"
                >
                  <span>{t('home.loadInStudio')}</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 3. Editorial 4-Step Pipeline Strip */}
      <section className="border-t border-[#C7C5C0] bg-[#EAE9E6] px-6 md:px-12 lg:px-16 py-16">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-10">
          <div>
            <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C] mb-1.5">
              {t('home.pipelineEyebrow')}
            </p>
            <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[#2F2F2E]">
              {t('home.pipelineTitle')}
            </h2>
          </div>
          <Link
            to="/process"
            className="text-xs font-medium text-[#343434] border-b border-[#343434] pb-0.5 self-start md:self-auto hover:opacity-75"
          >
            {t('home.viewDiagnostics')}
          </Link>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {PIPELINE_STEPS.map(({ step, titleKey, descKey, Icon }) => (
            <div
              key={step}
              className="bg-[#E1E0DD]/75 border border-[#C7C5C0] p-6 flex flex-col justify-between hover:bg-[#F3F2EF] transition-colors"
            >
              <div>
                <div className="flex items-center justify-between mb-5">
                  <span className="text-[11px] font-semibold tracking-widest text-[#706F6C]">
                    {step}
                  </span>
                  <Icon className="w-4 h-4 text-[#343434]" strokeWidth={1.6} />
                </div>
                <h3 className="font-display text-base font-bold text-[#242423] mb-2">
                  {t(titleKey)}
                </h3>
                <p className="text-[13px] leading-relaxed text-[#5B5A57]">{t(descKey)}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 4. Capabilities & Architectural Spec Block */}
      <section className="border-t border-[#C7C5C0] bg-[#E1E0DD] px-6 md:px-12 lg:px-16 py-16">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 space-y-5">
            <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C]">
              {t('home.capEyebrow')}
            </p>
            <h2 className="font-display text-3xl sm:text-4xl font-extrabold tracking-[-0.02em] text-[#343434]">
              {t('home.capTitle')}
            </h2>
            <p className="text-sm leading-relaxed text-[#5B5A57] max-w-xl">{t('home.capDesc')}</p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
              {[
                { Icon: Palette, text: t('home.cap1') },
                { Icon: SlidersHorizontal, text: t('home.cap2') },
                { Icon: Compass, text: t('home.cap3') },
                { Icon: Check, text: t('home.cap4') },
              ].map(({ Icon, text }) => (
                <div
                  key={text}
                  className="bg-[#EAE9E6] border border-[#C7C5C0] px-4 py-3 flex items-center gap-3 text-xs text-[#2F2F2E]"
                >
                  <Icon className="w-4 h-4 text-[#343434] shrink-0" strokeWidth={1.6} />
                  <span>{text}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="lg:col-span-6 bg-[#EAE9E6] border border-[#C7C5C0] p-8 sm:p-10 space-y-6">
            <div className="flex items-center justify-between border-b border-[#C7C5C0] pb-4">
              <span className="font-display text-xl font-bold text-[#242423]">
                {t('home.ctaCardTitle')}
              </span>
              <span className="text-[11px] uppercase tracking-widest text-[#706F6C]">
                {t('home.ctaCardBadge')}
              </span>
            </div>

            <p className="text-sm text-[#5B5A57] leading-relaxed">{t('home.ctaCardDesc')}</p>

            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={handleGetStarted}
                className="bg-[#343434] hover:bg-[#222221] text-white text-xs uppercase tracking-[0.12em] px-6 py-3.5 inline-flex items-center gap-2 cursor-pointer"
              >
                <span>{t('home.getStarted')}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
              <Link
                to="/auth"
                className="border border-[#343434] text-[#343434] hover:bg-[#343434] hover:text-white text-xs uppercase tracking-[0.12em] px-6 py-3.5 transition-colors"
              >
                {t('home.createAccountBtn')}
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* 5. Minimalist Architectural Footer */}
      <footer className="border-t border-[#C7C5C0] bg-[#EAE9E6] px-6 md:px-12 lg:px-16 py-8">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-6">
          <div className="flex items-center gap-4">
            <span className="font-display text-lg font-extrabold tracking-[-0.04em] text-[#343434]">
              interia<sup className="text-[9px] font-semibold ml-0.5">TM</sup>
            </span>
            <span className="text-xs text-[#706F6C]">{t('home.footerTagline')}</span>
          </div>

          <div className="flex flex-wrap items-center gap-6 text-xs text-[#5B5A57]">
            <Link to="/studio" className="hover:text-[#242423]">
              {t('nav.studio')}
            </Link>
            <Link to="/gallery" className="hover:text-[#242423]">
              {t('nav.similarity')}
            </Link>
            <Link to="/projects" className="hover:text-[#242423]">
              {t('nav.projects')}
            </Link>
            <Link to="/process" className="hover:text-[#242423]">
              {t('nav.process')}
            </Link>
            <span className="text-[11px] uppercase tracking-wider text-[#706F6C]">
              {t('home.footerApi')}: {health?.status || t('common.checking')}
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
