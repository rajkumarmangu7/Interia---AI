import { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight, Check, Lock } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { formatApiError } from '../utils/formatters';
import StatusAlert from '../components/StatusAlert';

export default function AuthPage() {
  const { login, register, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = location.state?.from?.pathname
    ? `${location.state.from.pathname}${location.state.from.search || ''}`
    : '/studio';

  const [mode, setMode] = useState('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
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
    <div className="flex-1 flex items-center justify-center px-6 py-12">
      <div className="w-full max-w-[460px] bg-[#EAE9E6] border border-[#C7C5C0] p-8 sm:p-10">
        <div className="mb-8">
          <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C] mb-2">
            interia workspace access
          </p>
          <h1 className="font-display text-4xl font-extrabold tracking-[-0.04em] text-[#343434]">
            {mode === 'login' ? 'sign in' : 'create account'}
          </h1>
        </div>

        {/* Mode Switch */}
        <div className="grid grid-cols-2 border-b border-[#C7C5C0] mb-7">
          <button
            type="button"
            onClick={() => {
              setMode('login');
              setError('');
            }}
            className={`pb-3 text-xs uppercase tracking-[0.12em] cursor-pointer transition-colors border-b-2 -mb-[1px] ${
              mode === 'login'
                ? 'border-[#343434] text-[#242423] font-semibold'
                : 'border-transparent text-[#706F6C] hover:text-[#242423]'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('register');
              setError('');
            }}
            className={`pb-3 text-xs uppercase tracking-[0.12em] cursor-pointer transition-colors border-b-2 -mb-[1px] ${
              mode === 'register'
                ? 'border-[#343434] text-[#242423] font-semibold'
                : 'border-transparent text-[#706F6C] hover:text-[#242423]'
            }`}
          >
            Register
          </button>
        </div>

        <StatusAlert type="error" message={error} onDismiss={() => setError('')} className="mb-6" />

        <form onSubmit={handleSubmit} className="space-y-5">
          {mode === 'register' && (
            <div>
              <label className="block text-[11px] uppercase tracking-[0.1em] text-[#5B5A57] mb-2">
                Full Name
              </label>
              <input
                type="text"
                required
                minLength={2}
                maxLength={100}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Aarav Sharma"
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] focus:border-[#343434] focus:outline-none px-3.5 py-2.5 text-sm text-[#242423]"
              />
            </div>
          )}

          <div>
            <label className="block text-[11px] uppercase tracking-[0.1em] text-[#5B5A57] mb-2">
              Email Address
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="designer@interia.studio"
              className="w-full bg-[#F5F4F2] border border-[#C7C5C0] focus:border-[#343434] focus:outline-none px-3.5 py-2.5 text-sm text-[#242423]"
            />
          </div>

          <div>
            <label className="block text-[11px] uppercase tracking-[0.1em] text-[#5B5A57] mb-2">
              Password
            </label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full bg-[#F5F4F2] border border-[#C7C5C0] focus:border-[#343434] focus:outline-none px-3.5 py-2.5 text-sm text-[#242423]"
            />
          </div>

          {mode === 'register' && (
            <div className="bg-[#E1E0DD] border border-[#C7C5C0] p-3.5 space-y-1.5">
              <p className="text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                Password requirements
              </p>
              {[
                { key: 'length', label: 'At least 8 characters (max 72 bytes)' },
                { key: 'upper', label: 'One uppercase letter (A–Z)' },
                { key: 'lower', label: 'One lowercase letter (a–z)' },
                { key: 'digit', label: 'One numeric digit (0–9)' },
              ].map((rule) => (
                <div key={rule.key} className="flex items-center gap-2 text-xs">
                  <Check
                    className={`w-3.5 h-3.5 ${
                      passwordChecks[rule.key] ? 'text-[#1E462B]' : 'text-[#9A9894]'
                    }`}
                  />
                  <span
                    className={
                      passwordChecks[rule.key] ? 'text-[#242423] font-medium' : 'text-[#706F6C]'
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
            className="w-full bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-[#F5F4F2] text-xs uppercase tracking-[0.12em] font-medium py-3.5 px-6 transition-colors flex items-center justify-center gap-2.5 cursor-pointer"
          >
            <Lock className="w-3.5 h-3.5" />
            <span>
              {submitting
                ? 'authenticating...'
                : mode === 'login'
                ? 'sign in to studio'
                : 'register & enter studio'}
            </span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </form>
      </div>
    </div>
  );
}
