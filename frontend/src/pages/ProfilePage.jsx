import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { LogOut, Save, UserCheck } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { usersApi } from '../api/endpoints';
import { formatApiError, formatDateTime } from '../utils/formatters';
import StatusAlert from '../components/StatusAlert';

export default function ProfilePage() {
  const { user, logout, updateProfile } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();

  const [profile, setProfile] = useState(user);
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [saving, setSaving] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [status, setStatus] = useState({ type: '', message: '' });

  useEffect(() => {
    let active = true;
    usersApi
      .getProfile()
      .then((data) => {
        if (!active) return;
        setProfile(data);
        setFullName(data.full_name || '');
      })
      .catch(() => {
        // Fallback to hydrated context user
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setStatus({ type: '', message: '' });
    try {
      const updated = await updateProfile(fullName.trim());
      setProfile(updated);
      setStatus({ type: 'success', message: t('profile.updatedSuccess') });
    } catch (err) {
      setStatus({ type: 'error', message: formatApiError(err) });
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = async () => {
    setLoggingOut(true);
    await logout();
    navigate('/auth', { replace: true });
  };

  return (
    <div className="flex-1 px-6 md:px-12 lg:px-16 py-10 max-w-4xl w-full mx-auto">
      <div className="mb-8 pb-6 border-b border-[#C7C5C0] flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C] mb-1.5">
            {t('profile.eyebrow')}
          </p>
          <h1 className="font-display text-4xl font-extrabold tracking-[-0.03em] text-[#343434]">
            {t('profile.title')}
          </h1>
        </div>

        <button
          type="button"
          onClick={handleLogout}
          disabled={loggingOut}
          className="inline-flex items-center gap-2 border border-[#343434] px-4 py-2.5 text-xs uppercase tracking-[0.1em] text-[#343434] hover:bg-[#343434] hover:text-white transition-colors cursor-pointer self-start"
        >
          <LogOut className="w-3.5 h-3.5" />
          <span>{loggingOut ? t('profile.revokingToken') : t('profile.signOut')}</span>
        </button>
      </div>

      <StatusAlert
        type={status.type}
        message={status.message}
        onDismiss={() => setStatus({ type: '', message: '' })}
        className="mb-6"
      />

      <div className="grid grid-cols-1 md:grid-cols-12 gap-8">
        <form
          onSubmit={handleSave}
          className="md:col-span-7 bg-[#EAE9E6] border border-[#C7C5C0] p-7 space-y-5"
        >
          <h2 className="font-display text-lg font-bold text-[#242423] flex items-center gap-2">
            <UserCheck className="w-4 h-4" />
            <span>{t('profile.personalDetails')}</span>
          </h2>

          <div>
            <label className="block text-[11px] uppercase tracking-[0.1em] text-[#5B5A57] mb-2">
              {t('profile.fullName')}
            </label>
            <input
              type="text"
              required
              minLength={2}
              maxLength={100}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full bg-[#F5F4F2] border border-[#C7C5C0] focus:border-[#343434] focus:outline-none px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label className="block text-[11px] uppercase tracking-[0.1em] text-[#5B5A57] mb-2">
              {t('profile.emailReadOnly')}
            </label>
            <input
              type="email"
              disabled
              value={profile?.email || ''}
              className="w-full bg-[#DEDCD8] border border-[#C7C5C0] px-3.5 py-2.5 text-sm text-[#6E6D6A]"
            />
          </div>

          <button
            type="submit"
            disabled={saving}
            className="bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-[#F5F4F2] text-xs uppercase tracking-[0.12em] px-6 py-3 inline-flex items-center gap-2 cursor-pointer"
          >
            <Save className="w-3.5 h-3.5" />
            <span>{saving ? t('common.saving') : t('profile.saveChanges')}</span>
          </button>
        </form>

        <div className="md:col-span-5 bg-[#EAE9E6] border border-[#C7C5C0] p-7 space-y-4">
          <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
            {t('profile.sessionMetadata')}
          </p>
          <div className="space-y-3 text-sm">
            <div className="pb-3 border-b border-[#C7C5C0]">
              <span className="block text-[11px] text-[#706F6C]">{t('profile.userId')}</span>
              <span className="font-mono text-xs text-[#242423] break-all">{profile?.id || '—'}</span>
            </div>
            <div className="pb-3 border-b border-[#C7C5C0]">
              <span className="block text-[11px] text-[#706F6C]">{t('profile.accountStatus')}</span>
              <span className="text-xs font-semibold uppercase tracking-wider text-[#1E462B]">
                {profile?.is_active ? t('profile.activeJwt') : t('profile.inactive')}
              </span>
            </div>
            <div className="pb-3 border-b border-[#C7C5C0]">
              <span className="block text-[11px] text-[#706F6C]">{t('profile.memberSince')}</span>
              <span className="text-xs text-[#242423]">{formatDateTime(profile?.created_at)}</span>
            </div>
            <div>
              <span className="block text-[11px] text-[#706F6C]">{t('profile.lastUpdated')}</span>
              <span className="text-xs text-[#242423]">{formatDateTime(profile?.updated_at)}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
