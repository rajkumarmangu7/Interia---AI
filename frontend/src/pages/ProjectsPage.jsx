import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, FolderKanban, Plus, Search, Trash2 } from 'lucide-react';
import { designsApi } from '../api/endpoints';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { formatApiError, formatDate, formatINR, resolveMediaUrl } from '../utils/formatters';
import StatusAlert from '../components/StatusAlert';

export default function ProjectsPage() {
  const { setSavedCount } = useAuth();
  const { t, translateRoom, translateStyle } = useLanguage();
  const [designs, setDesigns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const [deletingId, setDeletingId] = useState(null);
  const [alert, setAlert] = useState({ type: '', message: '' });

  const loadDesigns = async () => {
    setLoading(true);
    try {
      const res = await designsApi.list();
      setDesigns(res.items || []);
      setSavedCount(res.total ?? (res.items?.length || 0));
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDesigns();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleDelete = async (id, name) => {
    if (!window.confirm(t('projects.deleteConfirm', { name }))) return;
    setDeletingId(id);
    try {
      await designsApi.remove(id);
      const next = designs.filter((d) => d.id !== id);
      setDesigns(next);
      setSavedCount(next.length);
      setAlert({ type: 'success', message: t('projects.deletedMsg', { name }) });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setDeletingId(null);
    }
  };

  const filtered = designs.filter((d) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    const style = d.design_preferences?.design_style || '';
    const room = d.room_details?.room_type || '';
    return (
      d.project_name.toLowerCase().includes(q) ||
      style.toLowerCase().includes(q) ||
      room.toLowerCase().includes(q)
    );
  });

  return (
    <div className="flex-1 px-6 md:px-12 lg:px-16 py-10 max-w-7xl w-full mx-auto">
      <div className="mb-8 pb-6 border-b border-[#C7C5C0] flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C] mb-1.5">
            {t('projects.eyebrow', { count: designs.length })}
          </p>
          <h1 className="font-display text-4xl sm:text-5xl font-extrabold tracking-[-0.03em] text-[#343434]">
            {t('projects.title')}
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-[#706F6C] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t('projects.filterPlaceholder')}
              className="bg-[#F5F4F2] border border-[#C7C5C0] pl-9 pr-3 py-2 text-sm focus:outline-none focus:border-[#343434]"
            />
          </div>
          <Link
            to="/studio"
            className="bg-[#343434] hover:bg-[#222221] text-white text-xs uppercase tracking-[0.1em] px-5 py-2.5 inline-flex items-center gap-2"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>{t('projects.newProject')}</span>
          </Link>
        </div>
      </div>

      <StatusAlert
        type={alert.type}
        message={alert.message}
        onDismiss={() => setAlert({ type: '', message: '' })}
        className="mb-6"
      />

      {loading ? (
        <div className="py-16 text-center text-xs uppercase tracking-widest text-[#706F6C]">
          {t('projects.loading')}
        </div>
      ) : filtered.length === 0 ? (
        <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-12 text-center space-y-4">
          <FolderKanban className="w-8 h-8 mx-auto text-[#706F6C]" strokeWidth={1.4} />
          <h2 className="font-display text-xl font-bold text-[#242423]">
            {designs.length === 0 ? t('projects.emptyTitle') : t('projects.noFilterMatch')}
          </h2>
          <p className="text-sm text-[#5B5A57] max-w-md mx-auto">{t('projects.emptyDesc')}</p>
          <Link
            to="/studio"
            className="inline-flex items-center gap-2 bg-[#343434] text-white text-xs uppercase tracking-[0.12em] px-6 py-3"
          >
            <span>{t('projects.launchStudio')}</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filtered.map((item) => {
            const previewUrl = resolveMediaUrl(
              item.generated_image_url ||
                item.generated_image_path ||
                item.uploaded_image_url ||
                item.uploaded_image_path
            );
            return (
              <div
                key={item.id}
                className="bg-[#EAE9E6] border border-[#C7C5C0] flex flex-col justify-between overflow-hidden hover:border-[#343434] transition-colors"
              >
                <div>
                  <Link to={`/projects/${item.id}`} className="block h-52 bg-[#D8D6D1] relative">
                    {previewUrl ? (
                      <img
                        src={previewUrl}
                        alt={item.project_name}
                        className="w-full h-full object-cover"
                      />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center text-xs uppercase tracking-widest text-[#706F6C]">
                        {t('projects.noPreview')}
                      </div>
                    )}
                    {item.generated_image_url && (
                      <span className="absolute top-3 right-3 bg-[#343434] text-white text-[10px] uppercase tracking-wider px-2 py-0.5">
                        {t('projects.aiRendered')}
                      </span>
                    )}
                  </Link>

                  <div className="p-5">
                    <p className="text-[11px] uppercase tracking-wider text-[#706F6C] mb-1">
                      {item.room_details?.room_type
                        ? translateRoom(item.room_details.room_type)
                        : t('projects.roomFallback')}
                      {item.design_preferences?.design_style
                        ? ` · ${translateStyle(item.design_preferences.design_style)}`
                        : ''}
                    </p>
                    <Link
                      to={`/projects/${item.id}`}
                      className="font-display text-lg font-bold text-[#242423] hover:underline block truncate"
                    >
                      {item.project_name}
                    </Link>
                    <p className="text-xs text-[#6E6D6A] mt-1">
                      {t('projects.updated', { date: formatDate(item.updated_at) })}
                      {(item.design_preferences?.budget_inr || item.room_details?.budget_inr) && (
                        <>
                          {' · '}
                          <span className="font-mono text-[#242423]">
                            {formatINR(
                              item.design_preferences?.budget_inr || item.room_details?.budget_inr
                            )}
                          </span>
                        </>
                      )}
                    </p>
                  </div>
                </div>

                <div className="px-5 py-3 border-t border-[#C7C5C0] flex items-center justify-between text-xs">
                  <div className="flex items-center gap-4">
                    <Link
                      to={`/projects/${item.id}`}
                      className="font-semibold text-[#242423] hover:underline"
                    >
                      {t('projects.inspect')}
                    </Link>
                    <Link
                      to={`/studio?designId=${item.id}`}
                      className="text-[#5B5A57] hover:text-[#242423]"
                    >
                      {t('projects.openInStudio')}
                    </Link>
                  </div>
                  <button
                    type="button"
                    disabled={deletingId === item.id}
                    onClick={() => handleDelete(item.id, item.project_name)}
                    className="text-[#706F6C] hover:text-[#B91C1C] p-1 cursor-pointer"
                    title={t('projects.deleteTooltip')}
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
