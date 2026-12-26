import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Edit3, RefreshCw, Save, Trash2 } from 'lucide-react';
import { budgetApi, designsApi } from '../api/endpoints';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { formatApiError, formatDateTime, formatINR, resolveMediaUrl } from '../utils/formatters';
import BeforeAfterSlider from '../components/BeforeAfterSlider';
import BudgetBreakdownPanel from '../components/BudgetBreakdownPanel';
import StatusAlert from '../components/StatusAlert';

export default function ProjectDetailPage() {
  const { designId } = useParams();
  const navigate = useNavigate();
  const { refreshSavedCount } = useAuth();
  const { t, translateRoom, translateStyle } = useLanguage();

  const [design, setDesign] = useState(null);
  const [loading, setLoading] = useState(true);
  const [projectName, setProjectName] = useState('');
  const [notes, setNotes] = useState('');
  const [saving, setSaving] = useState(false);
  const [refreshingPricing, setRefreshingPricing] = useState(false);
  const [alert, setAlert] = useState({ type: '', message: '' });

  useEffect(() => {
    let active = true;
    designsApi
      .get(designId)
      .then((res) => {
        if (!active) return;
        setDesign(res);
        setProjectName(res.project_name || '');
        setNotes(res.notes || '');
      })
      .catch((err) => {
        if (active) setAlert({ type: 'error', message: formatApiError(err) });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [designId]);

  const handleUpdate = async (e) => {
    e.preventDefault();
    setSaving(true);
    setAlert({ type: '', message: '' });
    try {
      const updated = await designsApi.update(designId, {
        project_name: projectName.trim(),
        notes: notes.trim() || null,
      });
      setDesign(updated);
      setAlert({ type: 'success', message: t('projectDetail.metadataUpdated') });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setSaving(false);
    }
  };

  const handleRefreshPricing = async () => {
    const dims = design?.room_details?.dimensions;
    const budgetInr =
      design?.design_preferences?.budget_inr ||
      design?.room_details?.budget_inr ||
      (design?.design_preferences?.budget_evaluation?.user_budget_inr ?? null);
    if (!dims || !budgetInr) {
      setAlert({
        type: 'warning',
        message: t('projectDetail.needDimsRefresh'),
      });
      return;
    }
    setRefreshingPricing(true);
    setAlert({ type: '', message: '' });
    try {
      const city =
        design?.room_details?.location_city ||
        design?.design_preferences?.budget_evaluation?.location_city ||
        'Bengaluru';
      const evalRes = await budgetApi.estimate({
        room_type: design?.room_details?.room_type || 'bedroom',
        dimensions: dims,
        budget_inr: Number(budgetInr),
        design_style: design?.design_preferences?.design_style || null,
        location_city: city,
        furniture_preferences: design?.design_preferences?.furniture_preferences || [],
        use_remaining_budget: Boolean(
          design?.design_preferences?.budget_evaluation?.use_remaining_budget
        ),
        use_researched_prices: true,
        auto_research_prices: true,
      });
      const updated = await designsApi.update(designId, {
        room_details: { ...(design.room_details || {}), location_city: city },
        design_preferences: {
          ...(design.design_preferences || {}),
          budget_evaluation: evalRes,
        },
      });
      setDesign(updated);
      setAlert({
        type: 'success',
        message: t('projectDetail.pricingRefreshed', {
          city,
          count: evalRes.researched_prices_applied,
        }),
      });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setRefreshingPricing(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm(t('projectDetail.deleteConfirm', { name: design?.project_name }))) return;
    try {
      await designsApi.remove(designId);
      await refreshSavedCount();
      navigate('/projects', { replace: true });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    }
  };

  if (loading) {
    return (
      <div className="flex-1 flex items-center justify-center py-24 text-xs uppercase tracking-widest text-[#706F6C]">
        {t('projectDetail.loading')}
      </div>
    );
  }

  if (!design) {
    return (
      <div className="flex-1 px-6 md:px-12 lg:px-16 py-12 max-w-4xl mx-auto">
        <StatusAlert type="error" message={alert.message || t('projectDetail.notFound')} />
        <Link to="/projects" className="inline-flex items-center gap-2 text-xs mt-4 underline">
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>{t('projectDetail.backToProjects')}</span>
        </Link>
      </div>
    );
  }

  const beforeUrl = resolveMediaUrl(design.uploaded_image_url || design.uploaded_image_path);
  const afterUrl = resolveMediaUrl(design.generated_image_url || design.generated_image_path);

  return (
    <div className="flex-1 px-6 md:px-12 lg:px-16 py-10 max-w-7xl w-full mx-auto space-y-8">
      <div className="pb-6 border-b border-[#C7C5C0] flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <Link
            to="/projects"
            className="inline-flex items-center gap-1.5 text-xs text-[#6E6D6A] hover:text-[#242423] mb-3"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>{t('projectDetail.allProjects')}</span>
          </Link>
          <h1 className="font-display text-3xl sm:text-5xl font-extrabold tracking-[-0.03em] text-[#343434]">
            {design.project_name}
          </h1>
          <p className="text-xs text-[#6E6D6A] mt-2">
            {t('projectDetail.createdUpdated', {
              created: formatDateTime(design.created_at),
              updated: formatDateTime(design.updated_at),
            })}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Link
            to={`/studio?designId=${design.id}`}
            className="bg-[#343434] hover:bg-[#222221] text-white text-xs uppercase tracking-[0.1em] px-5 py-2.5 inline-flex items-center gap-2"
          >
            <Edit3 className="w-3.5 h-3.5" />
            <span>{t('projectDetail.resumeInStudio')}</span>
          </Link>
          <button
            type="button"
            onClick={handleDelete}
            className="border border-[#B91C1C] text-[#B91C1C] hover:bg-[#B91C1C] hover:text-white text-xs uppercase tracking-[0.1em] px-4 py-2.5 inline-flex items-center gap-2 transition-colors cursor-pointer"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>{t('common.delete')}</span>
          </button>
        </div>
      </div>

      <StatusAlert
        type={alert.type}
        message={alert.message}
        onDismiss={() => setAlert({ type: '', message: '' })}
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        <div className="lg:col-span-8">
          {beforeUrl && afterUrl ? (
            <BeforeAfterSlider beforeUrl={beforeUrl} afterUrl={afterUrl} className="h-[440px] w-full" />
          ) : beforeUrl || afterUrl ? (
            <div className="bg-[#D8D6D1] border border-[#C7C5C0] overflow-hidden">
              <img
                src={afterUrl || beforeUrl}
                alt={design.project_name}
                className="w-full max-h-[440px] object-cover"
              />
            </div>
          ) : (
            <div className="bg-[#EAE9E6] border border-[#C7C5C0] h-[300px] flex items-center justify-center text-xs uppercase tracking-widest text-[#706F6C]">
              {t('projectDetail.textOnlyConcept')}
            </div>
          )}
        </div>

        <form
          onSubmit={handleUpdate}
          className="lg:col-span-4 bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-4 self-start"
        >
          <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
            {t('projectDetail.dossierEyebrow')}
          </p>
          <div>
            <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
              {t('projectDetail.projectName')}
            </label>
            <input
              type="text"
              required
              minLength={2}
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
              className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
              {t('projectDetail.notes')}
            </label>
            <textarea
              rows={4}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full bg-[#F5F4F2] border border-[#C7C5C0] p-2.5 text-sm"
            />
          </div>

          <div className="text-xs text-[#5B5A57] space-y-1 pt-2 border-t border-[#C7C5C0]">
            <p>
              {t('projectDetail.room')}:{' '}
              <strong className="text-[#242423]">
                {design.room_details?.room_type
                  ? translateRoom(design.room_details.room_type)
                  : '—'}
              </strong>
            </p>
            <p>
              {t('projectDetail.style')}:{' '}
              <strong className="text-[#242423]">
                {design.design_preferences?.design_style
                  ? translateStyle(design.design_preferences.design_style)
                  : '—'}
              </strong>
            </p>
            <p>
              {t('projectDetail.dimensions')}:{' '}
              <strong className="text-[#242423]">
                {design.room_details?.dimensions
                  ? `${design.room_details.dimensions.length} × ${design.room_details.dimensions.width}${design.room_details.dimensions.height ? ` × ${design.room_details.dimensions.height}` : ''} ${design.room_details.dimensions.unit || 'ft'}`
                  : '—'}
              </strong>
            </p>
            <p>
              {t('projectDetail.budget')}:{' '}
              <strong className="text-[#242423]">
                {design.design_preferences?.budget_inr
                  ? formatINR(design.design_preferences.budget_inr)
                  : design.room_details?.budget_inr
                  ? formatINR(design.room_details.budget_inr)
                  : design.design_preferences?.budget || '—'}
              </strong>
            </p>
          </div>

          <button
            type="submit"
            disabled={saving}
            className="w-full bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.12em] py-3 px-4 inline-flex items-center justify-center gap-2 cursor-pointer"
          >
            <Save className="w-3.5 h-3.5" />
            <span>{saving ? t('common.saving') : t('projectDetail.updateMetadata')}</span>
          </button>
        </form>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {design.room_analysis && (
          <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-3">
            <h2 className="font-display text-lg font-bold text-[#242423]">
              {t('projectDetail.savedVision')}
            </h2>
            <p className="text-sm text-[#4E4D4A] leading-relaxed">
              {design.room_analysis.overall_summary}
            </p>
            {design.room_analysis.color_palette_observed?.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-2">
                {design.room_analysis.color_palette_observed.map((c, idx) => (
                  <span
                    key={idx}
                    className="text-xs bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-0.5"
                  >
                    {c}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}

        {design.recommendations && (
          <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-3">
            <h2 className="font-display text-lg font-bold text-[#242423]">
              {t('projectDetail.savedPlan')}
            </h2>
            <p className="text-sm text-[#4E4D4A] leading-relaxed">
              {design.recommendations.design_concept_summary}
            </p>
            {design.recommendations.wall_colours?.length > 0 && (
              <div className="flex flex-wrap gap-2 pt-2">
                {design.recommendations.wall_colours.map((wc, idx) => (
                  <span
                    key={idx}
                    className="inline-flex items-center gap-2 text-xs bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-1"
                  >
                    <span
                      className="w-3.5 h-3.5 border border-[#C7C5C0]"
                      style={{ backgroundColor: wc.hex_code || '#D8D6D1' }}
                    />
                    <span>{wc.color_name}</span>
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {(design.design_preferences?.budget_evaluation || design.room_details?.budget_evaluation) && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-lg font-bold text-[#242423]">
              {t('projectDetail.savedBudget')}
            </h2>
            <button
              type="button"
              disabled={refreshingPricing}
              onClick={handleRefreshPricing}
              className="border border-[#343434] text-[#343434] hover:bg-[#343434] hover:text-white disabled:opacity-50 text-xs uppercase tracking-[0.08em] px-3.5 py-1.5 inline-flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshingPricing ? 'animate-spin' : ''}`} />
              <span>
                {refreshingPricing ? t('common.refreshing') : t('projectDetail.refreshPricing')}
              </span>
            </button>
          </div>
          <BudgetBreakdownPanel
            evaluation={
              design.design_preferences?.budget_evaluation || design.room_details?.budget_evaluation
            }
            updating={refreshingPricing}
            onRetryVerification={handleRefreshPricing}
          />
        </div>
      )}

      {design.similar_references?.length > 0 && (
        <div className="space-y-3">
          <h2 className="font-display text-lg font-bold text-[#242423]">
            {t('projectDetail.savedRefs', { count: design.similar_references.length })}
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
            {design.similar_references.map((refItem, idx) => (
              <div
                key={refItem.reference_id || idx}
                className="bg-[#EAE9E6] border border-[#C7C5C0] overflow-hidden"
              >
                <img
                  src={resolveMediaUrl(refItem.image_url || refItem.relative_path)}
                  alt={refItem.title || 'Reference'}
                  className="w-full h-40 object-cover"
                />
                <div className="p-3 text-xs">
                  <p className="font-semibold text-[#242423]">{refItem.title}</p>
                  {typeof refItem.similarity_score === 'number' && (
                    <p className="text-[#6E6D6A]">
                      {t('projectDetail.visualMatch', {
                        score: (refItem.similarity_score * 100).toFixed(1),
                      })}
                    </p>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
