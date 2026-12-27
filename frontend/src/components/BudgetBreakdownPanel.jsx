import { Fragment, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ExternalLink,
  Info,
  Sparkles,
} from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { formatBudgetStatus, formatINR } from '../utils/formatters';

const VERIFICATION_STATUS_CLASSES = {
  verified_supplier_quotation: 'bg-[#EAF1EC] border-[#8FB299] text-[#1E462B]',
  verified_published_price: 'bg-[#EAF1EC] border-[#8FB299] text-[#1E462B]',
  government_reference_rate: 'bg-[#E9EFF6] border-[#96B0CE] text-[#1D3E63]',
  published_online_price: 'bg-[#EEF3F7] border-[#9AB3C4] text-[#234357]',
  researched_published_price: 'bg-[#EEF3F7] border-[#9AB3C4] text-[#234357]',
  indicative_estimate: 'bg-[#F6F1E4] border-[#C9B37D] text-[#5E4713]',
};

function getSafeSourceUrl(url) {
  if (!url || typeof url !== 'string') return null;
  const trimmed = url.trim();
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  return null;
}

function formatQty(value) {
  const n = Number(value);
  if (!Number.isFinite(n) || n <= 0) return '1';
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}

export default function BudgetBreakdownPanel({
  evaluation,
  isStale = false,
  updating = false,
  onToggleRemainingBudget,
  onRetryVerification,
}) {
  const {
    t,
    translateBudgetTier,
    translateCategory,
    translateBudgetStatus,
    translateVerificationStatus,
  } = useLanguage();
  const [expandedRows, setExpandedRows] = useState({});

  if (!evaluation) return null;

  const statusStyle = formatBudgetStatus(evaluation.budget_validation_status);
  const statusLabel = translateBudgetStatus(evaluation.budget_validation_status);
  const isOver = evaluation.remaining_budget_inr < 0;
  const StatusIcon =
    evaluation.budget_validation_status === 'within_budget'
      ? CheckCircle2
      : evaluation.budget_validation_status === 'revised_to_fit'
      ? Info
      : AlertTriangle;

  const resolveVerificationMeta = (priceSource) => {
    const raw = priceSource?.verification_status;
    const hasEvidence = Boolean(
      priceSource?.supplier_name || priceSource?.source_url || priceSource?.last_verified_date
    );
    if (raw && raw !== 'indicative_estimate' && hasEvidence && VERIFICATION_STATUS_CLASSES[raw]) {
      return {
        isIndicative: false,
        label: translateVerificationStatus(raw),
        cls: VERIFICATION_STATUS_CLASSES[raw],
      };
    }
    return {
      isIndicative: true,
      label: translateVerificationStatus('indicative_estimate'),
      cls: VERIFICATION_STATUS_CLASSES.indicative_estimate,
    };
  };

  const toggleRow = (rowKey) => {
    setExpandedRows((prev) => ({
      ...prev,
      [rowKey]: !prev[rowKey],
    }));
  };

  return (
    <div className="space-y-5">
      {/* Stale Estimate Warning */}
      {isStale && (
        <div className="bg-[#FDF1F1] border border-[#D8A3A3] px-4 py-3 text-xs text-[#7F1D1D] flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>
            <strong>{t('budget.staleTitle')}</strong> {t('budget.staleDesc')}
          </span>
        </div>
      )}

      {/* Status & Summary KPIs */}
      <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
              {t('budget.eyebrow')}
            </p>
            <h3 className="font-display text-xl font-bold text-[#242423] mt-0.5">
              {t('budget.tierLabel', { tier: translateBudgetTier(evaluation.budget_tier) })} ·{' '}
              {evaluation.floor_area_sqft} {t('budget.sqft')}
              {evaluation.location_city ? ` · ${evaluation.location_city}` : ''}
            </h3>
            {evaluation.researched_prices_applied > 0 && (
              <p className="text-[11px] text-[#234357] mt-0.5">
                {t('budget.matchedBanner', { count: evaluation.researched_prices_applied })}
              </p>
            )}
          </div>
          <span
            className={`inline-flex items-center gap-1.5 text-[11px] uppercase tracking-wider font-semibold px-3 py-1.5 border ${statusStyle.cls}`}
          >
            <StatusIcon className="w-3.5 h-3.5" />
            <span>{statusLabel}</span>
          </span>
        </div>

        {/* Source & Cost Validation Audit Strip */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2 text-[11px]">
          <div className="bg-[#EEF3F7] border border-[#9AB3C4] px-3 py-2 text-[#234357]">
            <span className="block text-[9px] uppercase tracking-wider font-bold">
              {t('budget.publishedSources')}
            </span>
            <span className="font-mono font-bold">
              {t('budget.matchedCount', {
                count:
                  evaluation.researched_prices_applied ??
                  (evaluation.item_breakdown || []).filter(
                    (i) => i.price_source?.verification_status === 'published_online_price'
                  ).length,
              })}
              {evaluation.verified_total_inr > 0 && (
                <span className="block text-[10px] font-normal">
                  {formatINR(evaluation.verified_total_inr)}
                </span>
              )}
            </span>
          </div>
          <div className="bg-[#F6F1E4] border border-[#C9B37D] px-3 py-2 text-[#5E4713]">
            <span className="block text-[9px] uppercase tracking-wider font-bold">
              {t('budget.indicativeItems')}
            </span>
            <span className="font-mono font-bold">
              {t('budget.itemsCount', {
                count:
                  evaluation.indicative_items_count ??
                  (evaluation.item_breakdown || []).filter(
                    (i) =>
                      !i.price_source?.verification_status ||
                      i.price_source.verification_status === 'indicative_estimate'
                  ).length,
              })}
              {evaluation.estimated_total_inr > 0 && (
                <span className="block text-[10px] font-normal">
                  {formatINR(evaluation.estimated_total_inr)}
                </span>
              )}
            </span>
          </div>
          <div
            className={`border px-3 py-2 ${
              evaluation.line_items_sum_matches_total === false
                ? 'bg-[#FDF1F1] border-[#D8A3A3] text-[#7F1D1D]'
                : 'bg-[#EAF1EC] border-[#8FB299] text-[#1E462B]'
            }`}
          >
            <span className="block text-[9px] uppercase tracking-wider font-bold">
              {t('budget.lineItemMath')}
            </span>
            <span className="font-bold">
              {evaluation.line_items_sum_matches_total === false
                ? t('budget.mismatch')
                : t('budget.verifiedSum')}
            </span>
          </div>
          <div className="bg-[#F5F4F2] border border-[#D4D2CD] px-3 py-2 text-[#242423]">
            <span className="block text-[9px] uppercase tracking-wider font-bold">
              {t('budget.validationCheck')}
            </span>
            <span className="font-bold truncate block">
              {isOver ? t('budget.overBudget') : t('budget.subtypeBandOk')}
            </span>
          </div>
        </div>
        {evaluation.source_validation_summary && (
          <p className="text-[11px] text-[#5B5A57]">{evaluation.source_validation_summary}</p>
        )}
        {evaluation.budget_tier_basis && (
          <p className="text-[11px] text-[#5B5A57]">{evaluation.budget_tier_basis}</p>
        )}

        {/* Phase 1.1 Explicit 5-Bucket Cost Transparency Grid */}
        <div className="bg-[#F5F4F2] border border-[#C7C5C0] p-3.5 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#242423]">
              Cost Transparency Breakdown (5 Separate Buckets)
            </p>
            <span className="text-[9px] font-bold uppercase tracking-wider px-2 py-0.5 bg-[#E1E0DD] border border-[#C7C5C0] text-[#464543]">
              Planning Estimate — Not a Quotation
            </span>
          </div>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-2 text-[11px]">
            <div className="bg-[#EEF3F7] border border-[#9AB3C4] px-2.5 py-2 text-[#234357]">
              <span className="block text-[9px] uppercase tracking-wider font-bold">
                1. Verified Product MRPs
              </span>
              <span className="font-mono font-bold text-xs">
                {formatINR(evaluation.verified_products_total_inr ?? evaluation.verified_total_inr ?? 0)}
              </span>
              <span className="block text-[9px] opacity-80">Published online</span>
            </div>
            <div className="bg-[#F6F1E4] border border-[#C9B37D] px-2.5 py-2 text-[#5E4713]">
              <span className="block text-[9px] uppercase tracking-wider font-bold">
                2. Indicative Labour
              </span>
              <span className="font-mono font-bold text-xs">
                {formatINR(evaluation.indicative_labour_total_inr ?? 0)}
              </span>
              <span className="block text-[9px] opacity-80">Pre-quote estimate</span>
            </div>
            <div className="bg-[#F6F1E4] border border-[#C9B37D] px-2.5 py-2 text-[#5E4713]">
              <span className="block text-[9px] uppercase tracking-wider font-bold">
                3. Delivery &amp; Install
              </span>
              <span className="font-mono font-bold text-xs">
                {formatINR(evaluation.indicative_delivery_install_total_inr ?? 0)}
              </span>
              <span className="block text-[9px] opacity-80">Sundries &amp; handling</span>
            </div>
            <div className="bg-[#EAE9E6] border border-[#C7C5C0] px-2.5 py-2 text-[#343434]">
              <span className="block text-[9px] uppercase tracking-wider font-bold">
                4. Unverified Expenses
              </span>
              <span className="font-mono font-bold text-xs">
                {formatINR(evaluation.unverified_expenses_total_inr ?? 0)}
              </span>
              <span className="block text-[9px] opacity-80">Unverified/reserve</span>
            </div>
            <div className="bg-[#EAF1EC] border border-[#8FB299] px-2.5 py-2 text-[#1E462B] col-span-2 lg:col-span-1">
              <span className="block text-[9px] uppercase tracking-wider font-bold">
                5. Taxes in MRP
              </span>
              <span className="font-bold text-[10px] leading-tight block mt-0.5">
                {(evaluation.verified_products_total_inr ?? evaluation.verified_total_inr ?? 0) > 0
                  ? 'Included (no double-count)'
                  : 'Confirm on quote'}
              </span>
            </div>
          </div>
          {(evaluation.taxes_included_note || evaluation.tax_and_delivery_note) && (
            <p className="text-[11px] text-[#464543]">
              {evaluation.taxes_included_note || evaluation.tax_and_delivery_note}
            </p>
          )}
          {evaluation.planning_vs_quote_notice && (
            <p className="text-[10px] text-[#5B5A57] border-t border-[#DFDDD8] pt-2">
              {evaluation.planning_vs_quote_notice}
            </p>
          )}
        </div>

        {evaluation.is_budget_compliant === false && (
          <div className="bg-[#FDF1F1] border border-[#D8A3A3] p-3.5 text-xs text-[#7F1D1D] flex items-start gap-2.5">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold uppercase tracking-wider text-[10px]">
                Insufficient Budget — Image Generation Blocked
              </p>
              <p className="mt-0.5">
                Minimum essential cost ({formatINR(evaluation.total_estimated_cost_inr)}) exceeds
                your budget ({formatINR(evaluation.user_budget_inr)}) by{' '}
                <strong>{formatINR(Math.abs(evaluation.remaining_budget_inr))}</strong>. Increase
                your budget or remove optional scope (e.g., wardrobe/flooring) before generating a
                redesign.
              </p>
            </div>
          </div>
        )}

        {/* Phase 1.1 Honest Phased / Basic Makeover Option when full renovation exceeds budget */}
        {evaluation.phased_makeover_option && (
          <div
            className={`border p-4 space-y-3 text-xs ${
              evaluation.phased_makeover_option.fits_budget
                ? 'bg-[#EAF1EC] border-[#8FB299] text-[#1E462B]'
                : 'bg-[#F6F1E4] border-[#C9B37D] text-[#5E4713]'
            }`}
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="font-bold uppercase tracking-wider text-[10px]">
                  {evaluation.phased_makeover_option.fits_budget
                    ? 'Available Phased Option — Fits Budget'
                    : 'Phased Option Preview (Still Over Budget)'}
                </p>
                <h4 className="font-display text-sm font-bold text-[#242423] mt-0.5">
                  {evaluation.phased_makeover_option.title}
                </h4>
              </div>
              <div className="text-right font-mono">
                <p className="font-bold text-sm text-[#242423]">
                  {formatINR(evaluation.phased_makeover_option.estimated_cost_inr)}
                </p>
                <p className="text-[10px]">
                  {evaluation.phased_makeover_option.fits_budget
                    ? `${formatINR(evaluation.phased_makeover_option.remaining_budget_inr)} remaining`
                    : `${formatINR(Math.abs(evaluation.phased_makeover_option.remaining_budget_inr))} over`}
                </p>
              </div>
            </div>
            <p className="text-[#343434]">{evaluation.phased_makeover_option.rationale}</p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
              <div className="bg-[#F5F4F2] border border-[#CFCDC7] p-3 text-[#242423]">
                <p className="text-[10px] font-bold uppercase tracking-wider text-[#5B5A57] mb-1.5">
                  Included in Phase 1 ({evaluation.phased_makeover_option.items?.length || 0} items)
                </p>
                <ul className="space-y-1 text-[11px]">
                  {(evaluation.phased_makeover_option.items || []).map((pi, i) => (
                    <li key={i} className="flex items-start justify-between gap-2">
                      <span className="truncate">
                        {pi.item}
                        {pi.is_price_verified ? ' (MRP)' : ''}
                      </span>
                      <span className="font-mono shrink-0">{formatINR(pi.estimated_cost_inr)}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="bg-[#F5F4F2] border border-[#CFCDC7] p-3 text-[#242423]">
                <p className="text-[10px] font-bold uppercase tracking-wider text-[#7F1D1D] mb-1.5">
                  Excluded from Phase 1 (Deferred)
                </p>
                <ul className="list-disc pl-4 space-y-1 text-[11px] text-[#464543]">
                  {(evaluation.phased_makeover_option.excluded_items || []).map((ex, i) => (
                    <li key={i}>{ex}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        )}

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="bg-[#F5F4F2] border border-[#D4D2CD] p-3.5">
            <span className="block text-[10px] uppercase tracking-wider text-[#706F6C]">
              {t('budget.yourBudget')}
            </span>
            <span className="font-display text-lg font-bold text-[#242423]">
              {formatINR(evaluation.user_budget_inr)}
            </span>
          </div>
          <div className="bg-[#F5F4F2] border border-[#D4D2CD] p-3.5">
            <span className="block text-[10px] uppercase tracking-wider text-[#706F6C]">
              {t('budget.initialEstimate')}
            </span>
            <span className="font-display text-lg font-bold text-[#5B5A57]">
              {formatINR(evaluation.initial_estimated_cost_inr)}
            </span>
          </div>
          <div className="bg-[#F5F4F2] border border-[#D4D2CD] p-3.5">
            <span className="block text-[10px] uppercase tracking-wider text-[#706F6C]">
              {t('budget.estimatedTotal')}
            </span>
            <span className="font-display text-lg font-bold text-[#242423]">
              {formatINR(evaluation.total_estimated_cost_inr)}
            </span>
          </div>
          <div className="bg-[#F5F4F2] border border-[#D4D2CD] p-3.5">
            <span className="block text-[10px] uppercase tracking-wider text-[#706F6C]">
              {isOver ? t('budget.overBudgetBy') : t('budget.remainingBuffer')}
            </span>
            <span
              className={`font-display text-lg font-bold ${
                isOver ? 'text-[#7F1D1D]' : 'text-[#1E462B]'
              }`}
            >
              {formatINR(Math.abs(evaluation.remaining_budget_inr))}
            </span>
          </div>
        </div>

        {/* Use Remaining Budget Callout / Applied Banner */}
        {!isOver && evaluation.can_use_remaining_budget && !evaluation.use_remaining_budget && (
          <div className="bg-[#E1E0DD] border border-[#343434] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="space-y-0.5 text-xs text-[#242423]">
              <p className="font-bold uppercase tracking-wider text-[10px] flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5" />
                <span>
                  {t('budget.remainingAvailable', {
                    amount: formatINR(evaluation.remaining_budget_inr),
                  })}
                </span>
              </p>
              <p className="text-[#464543]">
                {t('budget.remainingDesc', { budget: formatINR(evaluation.user_budget_inr) })}
              </p>
            </div>
            {onToggleRemainingBudget && (
              <button
                type="button"
                disabled={updating}
                onClick={() => onToggleRemainingBudget(true)}
                className="shrink-0 bg-[#343434] hover:bg-[#1F1F1E] disabled:opacity-50 text-white text-[11px] font-bold uppercase tracking-[0.08em] px-4 py-2.5 cursor-pointer"
              >
                {updating ? t('common.applying') : t('budget.useRemainingBtn')}
              </button>
            )}
          </div>
        )}

        {evaluation.use_remaining_budget && evaluation.upgrade_notes?.length > 0 && (
          <div className="bg-[#EAF1EC] border border-[#8FB299] p-4 space-y-2 text-xs text-[#1E462B]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-bold uppercase tracking-wider text-[10px] flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5" />
                <span>
                  {t('budget.remainingApplied')}{' '}
                  {evaluation.pre_upgrade_estimated_cost_inr != null
                    ? `${formatINR(evaluation.pre_upgrade_estimated_cost_inr)} → ${formatINR(evaluation.total_estimated_cost_inr)}`
                    : formatINR(evaluation.total_estimated_cost_inr)}{' '}
                  (+{formatINR(evaluation.remaining_budget_used_inr)})
                </span>
              </p>
              {onToggleRemainingBudget && (
                <button
                  type="button"
                  disabled={updating}
                  onClick={() => onToggleRemainingBudget(false)}
                  className="text-[10px] font-bold uppercase tracking-wider underline underline-offset-2 cursor-pointer"
                >
                  {t('budget.keepEssentials')}
                </button>
              )}
            </div>
            <ul className="list-disc pl-4 space-y-1">
              {evaluation.upgrade_notes.map((note, idx) => (
                <li key={idx}>{note}</li>
              ))}
            </ul>
          </div>
        )}

        {evaluation.live_verification_message && (
          <div
            className={`p-3 border text-[11px] flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 ${
              evaluation.live_verification_status === 'grounded' ||
              evaluation.live_verification_status === 'crawl4ai_published' ||
              evaluation.live_verification_status === 'cached_grounded'
                ? 'bg-[#EEF3F7] border-[#9AB3C4] text-[#234357]'
                : 'bg-[#F6F1E4] border-[#C9B37D] text-[#5E4713]'
            }`}
          >
            <span>
              <strong className="uppercase tracking-wider text-[10px] mr-1.5">
                {evaluation.live_verification_status === 'grounded' ||
                evaluation.live_verification_status === 'crawl4ai_published' ||
                evaluation.live_verification_status === 'cached_grounded'
                  ? t('budget.autoResearchLabel')
                  : t('budget.liveUnavailableLabel')}
              </strong>
              {evaluation.live_verification_message}
            </span>
            {onRetryVerification && evaluation.can_retry_verification && (
              <button
                type="button"
                disabled={updating}
                onClick={onRetryVerification}
                className="shrink-0 border border-current px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider hover:opacity-75 disabled:opacity-50 cursor-pointer"
              >
                {updating
                  ? t('common.checking')
                  : evaluation.live_verification_status === 'grounded' ||
                    evaluation.live_verification_status === 'crawl4ai_published' ||
                    evaluation.live_verification_status === 'cached_grounded'
                  ? t('budget.refreshPrices')
                  : t('budget.retryVerification')}
              </button>
            )}
          </div>
        )}

        {/* Revision Notes */}
        {evaluation.revision_notes?.length > 0 && (
          <div className="bg-[#F6F1E4] border border-[#C9B37D] p-4 space-y-1.5 text-xs text-[#5E4713]">
            <p className="font-semibold uppercase tracking-wider text-[10px]">
              {t('budget.revisionNotes')}
            </p>
            <ul className="list-disc pl-4 space-y-1">
              {evaluation.revision_notes.map((note, idx) => (
                <li key={idx}>{note}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* Item-Wise Breakdown Table with Inline Expandable Details */}
      {evaluation.item_breakdown?.length > 0 && (
        <div className="bg-[#EAE9E6] border border-[#C7C5C0] overflow-hidden">
          <div className="px-6 py-4 border-b border-[#C7C5C0] flex flex-wrap items-center justify-between gap-2">
            <div>
              <h4 className="text-xs font-bold uppercase tracking-wider text-[#242423]">
                {t('budget.tableTitle', { count: evaluation.item_breakdown.length })}
              </h4>
              <p className="text-[11px] text-[#706F6C] mt-0.5">{t('budget.tableHint')}</p>
            </div>
            <span className="text-[11px] text-[#706F6C]">
              {t('budget.wallArea', { area: evaluation.wall_area_sqft })}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="bg-[#E1E0DD] border-b border-[#C7C5C0] text-[10px] uppercase tracking-wider text-[#5B5A57]">
                  <th className="py-3 px-4">{t('budget.colCategory')}</th>
                  <th className="py-3 px-4">{t('budget.colItem')}</th>
                  <th className="py-3 px-4">{t('budget.colTier')}</th>
                  <th className="py-3 px-4 text-right">{t('budget.colCost')}</th>
                </tr>
              </thead>
              <tbody>
                {evaluation.item_breakdown.map((item, idx) => {
                  const rowKey = `${item.category}-${idx}-${item.item}`;
                  const isExpanded = Boolean(expandedRows[rowKey]);
                  const qty = Number(item.quantity) > 0 ? Number(item.quantity) : 1;
                  const unit = item.unit || 'piece';
                  const unitPrice =
                    item.unit_price_inr !== null && item.unit_price_inr !== undefined
                      ? Number(item.unit_price_inr)
                      : Number(item.estimated_cost_inr || 0) / qty;
                  const qtySubtotal = Math.round(qty * unitPrice * 100) / 100;
                  const addlCost = Number(item.additional_cost_inr || 0);
                  const taxDelivery = Number(item.tax_or_delivery_inr || 0);
                  const roundingAdj =
                    item.rounding_adjustment_inr !== null && item.rounding_adjustment_inr !== undefined
                      ? Number(item.rounding_adjustment_inr)
                      : Math.round(
                          (Number(item.estimated_cost_inr || 0) -
                            (qtySubtotal + addlCost + taxDelivery)) *
                            100
                        ) / 100;
                  const src = item.price_source || {};
                  const verifyMeta = resolveVerificationMeta(src);
                  const safeUrl = getSafeSourceUrl(src.source_url);
                  const detailId = `budget-item-detail-${idx}`;

                  return (
                    <Fragment key={rowKey}>
                      <tr
                        role="button"
                        tabIndex={0}
                        aria-expanded={isExpanded}
                        aria-controls={detailId}
                        onClick={() => toggleRow(rowKey)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            toggleRow(rowKey);
                          }
                        }}
                        className={`border-b border-[#D4D2CD] cursor-pointer transition-colors select-none focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#343434] ${
                          isExpanded ? 'bg-[#ECEBE7]' : 'bg-[#F5F4F2] hover:bg-[#ECEBE7]'
                        }`}
                      >
                        <td className="py-3 px-4 text-[#5B5A57] whitespace-nowrap align-top">
                          <span className="inline-flex items-center gap-2">
                            <ChevronDown
                              className={`w-3.5 h-3.5 text-[#5B5A57] shrink-0 transition-transform duration-200 ${
                                isExpanded ? 'rotate-180 text-[#242423]' : ''
                              }`}
                            />
                            <span>{translateCategory(item.category)}</span>
                          </span>
                        </td>
                        <td className="py-3 px-4 align-top">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <p className="font-medium text-[#242423]">{item.item}</p>
                            {item.is_upgrade && (
                              <span className="text-[9px] font-bold uppercase tracking-wider px-1.5 py-0.5 bg-[#EAF1EC] border border-[#8FB299] text-[#1E462B]">
                                {t('budget.upgradeBadge')}
                              </span>
                            )}
                            {!verifyMeta.isIndicative && (
                              <span
                                className={`text-[9px] font-bold uppercase tracking-wider px-1.5 py-0.5 border ${verifyMeta.cls}`}
                              >
                                {src.supplier_name
                                  ? t('budget.sourcePrefix', { name: src.supplier_name })
                                  : verifyMeta.label}
                              </span>
                            )}
                          </div>
                          {item.basis_note && (
                            <p className="text-[11px] text-[#706F6C] mt-0.5">{item.basis_note}</p>
                          )}
                        </td>
                        <td className="py-3 px-4 whitespace-nowrap align-top">
                          <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 bg-[#E1E0DD] border border-[#C7C5C0] text-[#464543]">
                            {item.tier}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-right font-semibold font-mono text-[#242423] whitespace-nowrap align-top">
                          {formatINR(item.estimated_cost_inr)}
                        </td>
                      </tr>

                      {/* Smooth Inline Expandable Detail Row */}
                      <tr id={detailId} className="border-b border-[#D4D2CD] last:border-b-0 bg-[#E7E5E0]">
                        <td colSpan={4} className="p-0">
                          <div
                            className={`grid transition-[grid-template-rows,opacity] duration-250 ease-out ${
                              isExpanded ? 'grid-rows-[1fr] opacity-100' : 'grid-rows-[0fr] opacity-0'
                            }`}
                          >
                            <div className="overflow-hidden">
                              <div className="p-4 sm:p-5 grid grid-cols-1 md:grid-cols-3 gap-4 border-t border-[#D4D2CD]">
                                {/* 1. ITEM DETAILS */}
                                <div className="bg-[#F5F4F2] border border-[#CFCDC7] p-3.5 space-y-2">
                                  <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#5B5A57] border-b border-[#DFDDD8] pb-1.5">
                                    {t('budget.itemDetails')}
                                  </p>
                                  <dl className="space-y-1.5 text-[11px]">
                                    <div>
                                      <dt className="text-[#706F6C]">{t('budget.itemName')}</dt>
                                      <dd className="font-semibold text-[#242423]">{item.item}</dd>
                                    </div>
                                    <div>
                                      <dt className="text-[#706F6C]">{t('budget.specLabel')}</dt>
                                      <dd className="text-[#343434]">
                                        {item.specification ||
                                          item.basis_note ||
                                          t('common.notSpecified')}
                                      </dd>
                                    </div>
                                    <div className="grid grid-cols-2 gap-2 pt-0.5">
                                      <div>
                                        <dt className="text-[#706F6C]">{t('budget.colCategory')}</dt>
                                        <dd className="font-medium text-[#242423]">
                                          {translateCategory(item.category)}
                                        </dd>
                                      </div>
                                      <div>
                                        <dt className="text-[#706F6C]">{t('budget.quantityUnit')}</dt>
                                        <dd className="font-medium text-[#242423] font-mono">
                                          {formatQty(qty)} {unit}
                                        </dd>
                                      </div>
                                      <div>
                                        <dt className="text-[#706F6C]">{t('budget.unitPrice')}</dt>
                                        <dd className="font-medium text-[#242423] font-mono">
                                          {formatINR(unitPrice)}
                                        </dd>
                                      </div>
                                      <div>
                                        <dt className="text-[#706F6C]">{t('budget.totalItemCost')}</dt>
                                        <dd className="font-bold text-[#242423] font-mono">
                                          {formatINR(item.estimated_cost_inr)}
                                        </dd>
                                      </div>
                                      {(item.brand || item.dimensions || item.material_and_finish) && (
                                        <div className="col-span-2 pt-1.5 border-t border-[#E5E3DE] space-y-1">
                                          {item.brand && (
                                            <p className="text-[#343434]">
                                              <span className="text-[#706F6C]">Brand:</span> {item.brand}
                                            </p>
                                          )}
                                          {item.material_and_finish && (
                                            <p className="text-[#343434]">
                                              <span className="text-[#706F6C]">Material / finish:</span>{' '}
                                              {item.material_and_finish}
                                            </p>
                                          )}
                                          {item.dimensions && (
                                            <p className="text-[#343434] font-mono">
                                              <span className="text-[#706F6C] font-sans">Size:</span>{' '}
                                              {item.dimensions}
                                            </p>
                                          )}
                                        </div>
                                      )}
                                    </div>
                                  </dl>
                                </div>

                                {/* 2. PRICE CALCULATION */}
                                <div className="bg-[#F5F4F2] border border-[#CFCDC7] p-3.5 space-y-2">
                                  <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#5B5A57] border-b border-[#DFDDD8] pb-1.5">
                                    {t('budget.priceCalculation')}
                                  </p>
                                  <dl className="space-y-1.5 text-[11px]">
                                    <div className="flex items-start justify-between gap-2">
                                      <dt className="text-[#706F6C]">
                                        {formatQty(qty)} {unit} × {formatINR(unitPrice)}
                                      </dt>
                                      <dd className="font-mono text-[#242423] whitespace-nowrap">
                                        {formatINR(qtySubtotal)}
                                      </dd>
                                    </div>
                                    <div className="flex items-start justify-between gap-2">
                                      <dt className="text-[#706F6C]">
                                        {t('budget.addlMaterialInstall')}
                                      </dt>
                                      <dd className="font-mono text-[#242423] whitespace-nowrap">
                                        {addlCost > 0
                                          ? formatINR(addlCost)
                                          : t('budget.separateRow')}
                                      </dd>
                                    </div>
                                    <div className="flex items-start justify-between gap-2">
                                      <dt className="text-[#706F6C]">{t('budget.taxDelivery')}</dt>
                                      <dd className="font-mono text-[#242423] whitespace-nowrap">
                                        {taxDelivery > 0
                                          ? formatINR(taxDelivery)
                                          : item.gst_included_in_mrp
                                          ? 'MRP incl. GST'
                                          : t('budget.notSeparatelyItemized')}
                                      </dd>
                                    </div>
                                    {Math.abs(roundingAdj) >= 0.01 && (
                                      <div className="flex items-start justify-between gap-2">
                                        <dt className="text-[#706F6C]">{t('budget.roundingAdj')}</dt>
                                        <dd className="font-mono text-[#242423] whitespace-nowrap">
                                          {roundingAdj > 0 ? '+' : '−'}
                                          {formatINR(Math.abs(roundingAdj))}
                                        </dd>
                                      </div>
                                    )}
                                    <div className="flex items-start justify-between gap-2 pt-2 border-t border-[#DFDDD8] font-bold text-[#242423]">
                                      <dt>{t('budget.finalItemTotal')}</dt>
                                      <dd className="font-mono whitespace-nowrap">
                                        {formatINR(item.estimated_cost_inr)}
                                      </dd>
                                    </div>
                                  </dl>
                                  {item.calculation_formula && (
                                    <p className="text-[10px] font-mono text-[#5B5A57] bg-[#EAE9E6] border border-[#D4D2CD] px-2 py-1 mt-1">
                                      {item.calculation_formula}
                                    </p>
                                  )}
                                </div>

                                {/* 3. PRICE SOURCE */}
                                <div className="bg-[#F5F4F2] border border-[#CFCDC7] p-3.5 space-y-2">
                                  <div className="flex flex-wrap items-center justify-between gap-1.5 border-b border-[#DFDDD8] pb-1.5">
                                    <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#5B5A57]">
                                      {t('budget.priceSource')}
                                    </p>
                                    <span
                                      className={`text-[9px] font-bold uppercase tracking-wider px-2 py-0.5 border ${verifyMeta.cls}`}
                                    >
                                      {verifyMeta.label}
                                    </span>
                                  </div>
                                  <dl className="space-y-1.5 text-[11px]">
                                    <div>
                                      <dt className="text-[#706F6C]">
                                        {t('budget.supplierRetailer')}
                                      </dt>
                                      <dd className="font-medium text-[#242423]">
                                        {src.supplier_name || t('common.sourceNotVerified')}
                                      </dd>
                                    </div>
                                    <div>
                                      <dt className="text-[#706F6C]">
                                        {t('budget.productQuoteRef')}
                                      </dt>
                                      <dd className="text-[#343434]">
                                        {src.product_reference || t('common.notAvailable')}
                                      </dd>
                                    </div>
                                    <div>
                                      <dt className="text-[#706F6C]">{t('budget.sourceUrl')}</dt>
                                      <dd>
                                        {safeUrl ? (
                                          <a
                                            href={safeUrl}
                                            target="_blank"
                                            rel="noreferrer noopener"
                                            onClick={(e) => e.stopPropagation()}
                                            className="inline-flex items-center gap-1 text-[#242423] underline underline-offset-2 hover:opacity-75 break-all"
                                          >
                                            <span>{t('budget.viewSource')}</span>
                                            <ExternalLink className="w-3 h-3 shrink-0" />
                                          </a>
                                        ) : (
                                          <span className="text-[#706F6C]">
                                            {t('common.notAvailable')}
                                          </span>
                                        )}
                                      </dd>
                                    </div>
                                    <div className="grid grid-cols-2 gap-2 pt-0.5">
                                      <div>
                                        <dt className="text-[#706F6C]">
                                          {t('budget.lastResearchedDate')}
                                        </dt>
                                        <dd className="text-[#343434]">
                                          {src.last_verified_date || t('common.sourceNotVerified')}
                                        </dd>
                                      </div>
                                      <div>
                                        <dt className="text-[#706F6C]">
                                          {t('budget.applicableLocation')}
                                        </dt>
                                        <dd className="text-[#343434]">
                                          {src.applicable_location || t('common.notSpecified')}
                                        </dd>
                                      </div>
                                    </div>
                                  </dl>
                                </div>
                              </div>
                            </div>
                          </div>
                        </td>
                      </tr>
                    </Fragment>
                  );
                })}
              </tbody>
              <tfoot>
                <tr className="bg-[#E1E0DD] border-t border-[#C7C5C0] font-bold text-[#242423]">
                  <td colSpan={3} className="py-3 px-4 uppercase tracking-wider text-[11px]">
                    {t('budget.totalRowLabel')}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-sm">
                    {formatINR(evaluation.total_estimated_cost_inr)}
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        </div>
      )}

      {/* Category Allocation Summary */}
      {evaluation.category_allocation?.length > 0 && (
        <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-3">
          <h4 className="text-xs font-bold uppercase tracking-wider text-[#242423]">
            {t('budget.allocationTitle')}
          </h4>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {evaluation.category_allocation.map((cat) => {
              const pctUsed =
                cat.allocated_amount_inr > 0
                  ? Math.min(100, Math.round((cat.estimated_amount_inr / cat.allocated_amount_inr) * 100))
                  : 0;
              const overCat = cat.variance_inr < 0;
              return (
                <div
                  key={cat.category}
                  className="bg-[#F5F4F2] border border-[#D4D2CD] p-3 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#242423]">
                      {translateCategory(cat.category)} ({cat.allocated_percentage}%)
                    </span>
                    <span
                      className={`font-mono text-[11px] ${
                        overCat ? 'text-[#7F1D1D]' : 'text-[#464543]'
                      }`}
                    >
                      {formatINR(cat.estimated_amount_inr)} / {formatINR(cat.allocated_amount_inr)}
                    </span>
                  </div>
                  <div className="w-full h-1.5 bg-[#DFDDD8] overflow-hidden">
                    <div
                      className={`h-full ${overCat ? 'bg-[#B91C1C]' : 'bg-[#343434]'}`}
                      style={{ width: `${pctUsed}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Assumptions Disclaimer */}
      {evaluation.assumptions_disclaimer && (
        <p className="text-[11px] leading-relaxed text-[#6E6D6A] bg-[#EAE9E6] border border-[#C7C5C0] px-4 py-3">
          <strong>{t('budget.costNote')}</strong> {evaluation.assumptions_disclaimer}
        </p>
      )}
    </div>
  );
}
