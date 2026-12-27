import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowRight,
  Calculator,
  Check,
  Columns2,
  Download,
  Eye,
  FolderPlus,
  Image as ImageIcon,
  Layers,
  Loader2,
  Palette,
  RefreshCw,
  Save,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  UploadCloud,
  Wand2,
} from 'lucide-react';
import {
  analysisApi,
  budgetApi,
  designsApi,
  imageGenApi,
  pricingApi,
  recommendationsApi,
  similarityApi,
  uploadsApi,
} from '../api/endpoints';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import {
  formatApiError,
  formatBytes,
  formatINR,
  resolveMediaUrl,
  validateRoomImageFile,
} from '../utils/formatters';
import BeforeAfterSlider from '../components/BeforeAfterSlider';
import BudgetBreakdownPanel from '../components/BudgetBreakdownPanel';
import StatusAlert from '../components/StatusAlert';

const STEPS = [
  { id: 'upload', num: '01', titleKey: 'studio.steps.upload', Icon: UploadCloud },
  { id: 'analysis', num: '02', titleKey: 'studio.steps.analysis', Icon: Eye },
  { id: 'recommendations', num: '03', titleKey: 'studio.steps.recommendations', Icon: Palette },
  { id: 'budget', num: '04', titleKey: 'studio.steps.budget', Icon: Calculator },
  { id: 'similar', num: '05', titleKey: 'studio.steps.similar', Icon: Layers },
  { id: 'redesign', num: '06', titleKey: 'studio.steps.redesign', Icon: Wand2 },
];

const REDESIGN_INTENSITY_PRESETS = [
  { value: 0.35, labelKey: 'studio.redesign.presets.light', hintKey: 'studio.redesign.presets.lightHint' },
  { value: 0.75, labelKey: 'studio.redesign.presets.full', hintKey: 'studio.redesign.presets.fullHint' },
  { value: 0.90, labelKey: 'studio.redesign.presets.makeover', hintKey: 'studio.redesign.presets.makeoverHint' },
];

const QUICK_STYLES = [
  'Modern',
  'Contemporary',
  'Minimalist',
  'Scandinavian',
  'Industrial',
  'Traditional Indian',
  'Modern Indian',
  'Japandi',
  'Bohemian',
  'Rustic',
  'Mid-Century Modern',
  'Art Deco',
  'Coastal',
];

const QUICK_BUDGETS_INR = [20000, 60000, 100000, 150000, 300000];

const QUICK_ROOMS = ['bedroom', 'living room', 'kitchen', 'study room', 'dining room'];

const QUICK_COLOURS = ['warm white', 'oak', 'charcoal', 'sage green', 'terracotta', 'linen beige'];

function parseCommaList(text) {
  return text
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
}

function isValidHex(value) {
  return typeof value === 'string' && /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(value.trim());
}

export default function StudioPage({ onStepChange }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const { refreshSavedCount } = useAuth();
  const {
    t,
    translateRoom,
    translateStyle,
    translateColour,
    translateBudgetTier,
    translateBudgetStatus,
  } = useLanguage();
  const fileInputRef = useRef(null);

  const initialStep = searchParams.get('step') || 'upload';
  const [activeStep, setActiveStep] = useState(
    STEPS.some((s) => s.id === initialStep) ? initialStep : 'upload'
  );

  // Loaded saved project tracking
  const [loadedDesignId, setLoadedDesignId] = useState(searchParams.get('designId') || null);
  const [projectName, setProjectName] = useState('Untitled Interior Concept');
  const [projectNotes, setProjectNotes] = useState('');

  // Step 1: Uploads
  const [uploads, setUploads] = useState([]);
  const [selectedImage, setSelectedImage] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [deletingImageId, setDeletingImageId] = useState(null);

  // Step 2: Vision Analysis
  const [visionContext, setVisionContext] = useState('');
  const [analyzing, setAnalyzing] = useState(false);
  const [visionResult, setVisionResult] = useState(null);

  // Step 3 & 4: Manual Room Dimensions, INR Budget & Recommendations
  const [roomType, setRoomType] = useState(searchParams.get('roomType') || 'bedroom');
  const [designStyle, setDesignStyle] = useState(searchParams.get('style') || 'Modern Indian');
  const [budgetInr, setBudgetInr] = useState('60000');
  const [dimLength, setDimLength] = useState('12');
  const [dimWidth, setDimWidth] = useState('10');
  const [dimHeight, setDimHeight] = useState('9');
  const [dimUnit, setDimUnit] = useState('ft');
  const [includeFlooringReplacement, setIncludeFlooringReplacement] = useState(false);
  const [includeWardrobeOrStorage, setIncludeWardrobeOrStorage] = useState(true);
  const [useRemainingBudget, setUseRemainingBudget] = useState(false);
  const [locationCity, setLocationCity] = useState('Bengaluru');
  const [useResearchedPrices, setUseResearchedPrices] = useState(true);
  const [pricingStatus, setPricingStatus] = useState(null);
  const [researchingPrices, setResearchingPrices] = useState(false);
  const [preferredColoursText, setPreferredColoursText] = useState('warm white, natural oak, sage green');
  const [furniturePrefsText, setFurniturePrefsText] = useState('');
  const [additionalInstructions, setAdditionalInstructions] = useState('');
  const [recommending, setRecommending] = useState(false);
  const [estimatingBudget, setEstimatingBudget] = useState(false);
  const [budgetEvaluation, setBudgetEvaluation] = useState(null);
  const [budgetEvalSignature, setBudgetEvalSignature] = useState(null);
  const [recommendationsResult, setRecommendationsResult] = useState(null);

  // Step 5: Similarity
  const [simTopK, setSimTopK] = useState(6);
  const [simStyleFilter, setSimStyleFilter] = useState('');
  const [simRoomFilter, setSimRoomFilter] = useState('');
  const [searchingSim, setSearchingSim] = useState(false);
  const [reindexingSim, setReindexingSim] = useState(false);
  const [similarityResults, setSimilarityResults] = useState([]);
  const [similarityMeta, setSimilarityMeta] = useState(null);

  // Step 6: Exact-Room Image-to-Image Redesign
  const [genStatus, setGenStatus] = useState(null);
  const [strength, setStrength] = useState(0.55);
  const [customPrompt, setCustomPrompt] = useState('');
  const [negativePrompt, setNegativePrompt] = useState(
    'blurry, distorted, warped walls, low quality, cartoon, watermark, text'
  );
  const [includeRecsInPrompt, setIncludeRecsInPrompt] = useState(true);
  const [generatingImg, setGeneratingImg] = useState(false);
  const [generatedResult, setGeneratedResult] = useState(null);
  const [generatedVariations, setGeneratedVariations] = useState([]);
  const [compareMode, setCompareMode] = useState('side-by-side');

  // Global status / saving
  const [savingProject, setSavingProject] = useState(false);
  const [savedDesignRecord, setSavedDesignRecord] = useState(null);
  const [alert, setAlert] = useState({ type: '', message: '' });

  // Sync URL ?step= changes into activeStep
  useEffect(() => {
    const paramStep = searchParams.get('step');
    if (paramStep && STEPS.some((s) => s.id === paramStep) && paramStep !== activeStep) {
      setActiveStep(paramStep);
    }
  }, [searchParams, activeStep]);

  useEffect(() => {
    onStepChange?.(activeStep);
  }, [activeStep, onStepChange]);

  const switchStep = (stepId) => {
    setActiveStep(stepId);
    const next = new URLSearchParams(searchParams);
    next.set('step', stepId);
    setSearchParams(next, { replace: true });
  };

  // Load user's uploaded images and image-gen status on mount
  useEffect(() => {
    let active = true;
    uploadsApi
      .listUploads()
      .then((list) => {
        if (!active) return;
        setUploads(list || []);
        if (!searchParams.get('designId') && list?.length > 0) {
          setSelectedImage((prev) => prev || list[0]);
        }
      })
      .catch(() => {});

    imageGenApi
      .getStatus()
      .then((st) => {
        if (active) setGenStatus(st);
      })
      .catch(() => {});

    pricingApi
      .getStatus()
      .then((st) => {
        if (active) setPricingStatus(st);
      })
      .catch(() => {});

    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Load existing saved project if ?designId=... is present
  useEffect(() => {
    const designId = searchParams.get('designId');
    if (!designId) return;

    let active = true;
    designsApi
      .get(designId)
      .then(async (design) => {
        if (!active) return;
        setLoadedDesignId(design.id);
        setSavedDesignRecord(design);
        setProjectName(design.project_name || 'Untitled Interior Concept');
        setProjectNotes(design.notes || '');

        if (design.room_details) {
          if (design.room_details.room_type) setRoomType(design.room_details.room_type);
          if (design.room_details.location_city) setLocationCity(design.room_details.location_city);
          const dims = design.room_details.dimensions;
          if (dims) {
            if (dims.length) setDimLength(String(dims.length));
            if (dims.width) setDimWidth(String(dims.width));
            if (dims.height) setDimHeight(String(dims.height));
            if (dims.unit) setDimUnit(dims.unit);
          }
        }
        if (design.design_preferences) {
          const prefs = design.design_preferences;
          if (prefs.design_style) setDesignStyle(prefs.design_style);
          if (prefs.budget_inr) {
            setBudgetInr(String(prefs.budget_inr));
          } else if (typeof prefs.budget === 'string') {
            const digits = prefs.budget.replace(/[^\d.]/g, '');
            if (digits) setBudgetInr(digits);
          }
          if (Array.isArray(prefs.preferred_colours)) {
            setPreferredColoursText(prefs.preferred_colours.join(', '));
          }
          if (Array.isArray(prefs.furniture_preferences)) {
            setFurniturePrefsText(prefs.furniture_preferences.join(', '));
          }
          if (prefs.budget_evaluation) {
            setBudgetEvaluation(prefs.budget_evaluation);
            setUseRemainingBudget(Boolean(prefs.budget_evaluation.use_remaining_budget));
          }
        }
        if (design.room_details?.budget_evaluation && !design.design_preferences?.budget_evaluation) {
          setBudgetEvaluation(design.room_details.budget_evaluation);
        }
        if (design.room_analysis) {
          setVisionResult({
            image_id: design.uploaded_image_id,
            image_url: design.uploaded_image_url,
            model: 'saved-project',
            analysis: design.room_analysis,
          });
        }
        if (design.recommendations) {
          setRecommendationsResult({
            model: 'saved-project',
            room_type: design.room_details?.room_type || roomType,
            design_style: design.design_preferences?.design_style || designStyle,
            recommendations: design.recommendations,
          });
        }
        if (Array.isArray(design.similar_references)) {
          setSimilarityResults(design.similar_references);
        }
        if (design.generated_image_path) {
          setGeneratedResult({
            source_image_id: design.uploaded_image_id,
            provider: 'saved-project',
            prompt_used: '',
            generated_filename: design.generated_image_path.split('/').pop(),
            relative_path: design.generated_image_path,
            generated_image_url: design.generated_image_url || resolveMediaUrl(design.generated_image_path),
          });
        }
        if (design.uploaded_image_id) {
          try {
            const imgMeta = await uploadsApi.getUpload(design.uploaded_image_id);
            if (active) setSelectedImage(imgMeta);
          } catch {
            if (active && design.uploaded_image_url) {
              setSelectedImage({
                image_id: design.uploaded_image_id,
                relative_path: design.uploaded_image_path,
                image_url: design.uploaded_image_url,
                original_filename: 'Saved room image',
              });
            }
          }
        }
      })
      .catch((err) => {
        if (active) setAlert({ type: 'error', message: formatApiError(err) });
      });

    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams.get('designId')]);

  const handleFileUpload = useCallback(async (file) => {
    if (!file) return;
    const validationError = validateRoomImageFile(file);
    if (validationError) {
      setAlert({ type: 'error', message: validationError });
      return;
    }
    setUploading(true);
    setAlert({ type: '', message: '' });
    try {
      const uploaded = await uploadsApi.uploadRoomImage(file);
      setUploads((prev) => [uploaded, ...prev]);
      setSelectedImage(uploaded);
      setVisionResult(null);
      setGeneratedResult(null);
      setGeneratedVariations([]);
      setAlert({
        type: 'success',
        message: `${t('studio.messages.uploaded', {
          name: uploaded.original_filename,
          w: uploaded.width,
          h: uploaded.height,
        })} Detecting room type & layout automatically...`,
      });
      // Automatically identify room type, architecture & furniture right after upload
      setAnalyzing(true);
      try {
        const autoRes = await analysisApi.analyzeRoom({
          image_id: uploaded.image_id,
          additional_context: null,
        });
        setVisionResult(autoRes);
        const canon = autoRes?.analysis?.room_type_canonical;
        const est = autoRes?.analysis?.room_type_estimate;
        const conf = autoRes?.analysis?.room_type_confidence;
        const needsConfirm = Boolean(autoRes?.analysis?.needs_room_confirmation);
        const label =
          canon && canon !== 'unknown' && canon !== 'other'
            ? canon.replace(/\b\w/g, (ch) => ch.toUpperCase())
            : est && est !== 'uncertain'
            ? est
            : 'Unknown';
        if (canon && canon !== 'unknown' && canon !== 'other' && !needsConfirm) {
          setRoomType(label);
          setAlert({
            type: 'success',
            message: `Auto-detected room: ${label}${
              conf != null ? ` (${Math.round(conf * 100)}% confidence)` : ''
            }. Layout, walls, openings, and furniture captured automatically.`,
          });
        } else {
          setAlert({
            type: 'warning',
            message: `Room type uncertain (${label}${
              conf != null ? `, ${Math.round(conf * 100)}% confidence` : ''
            }). Please confirm the room type before redesigning.`,
          });
        }
      } catch {
        setAlert({
          type: 'warning',
          message:
            'Image uploaded. Automatic room detection is temporarily unavailable — you can run Vision Analysis manually in Step 02.',
        });
      } finally {
        setAnalyzing(false);
      }
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setUploading(false);
    }
  }, [t]);

  const handleDeleteImage = useCallback(
    async (img) => {
      if (!img?.image_id) return;
      const label = img.original_filename || img.image_id;
      if (!window.confirm(t('studio.upload.deleteConfirm', { name: label }))) return;
      setDeletingImageId(img.image_id);
      setAlert({ type: '', message: '' });
      try {
        await uploadsApi.deleteUpload(img.image_id);
        setUploads((prev) => {
          const next = prev.filter((item) => item.image_id !== img.image_id);
          setSelectedImage((current) =>
            current?.image_id === img.image_id ? next[0] || null : current
          );
          return next;
        });
        if (selectedImage?.image_id === img.image_id) {
          setVisionResult(null);
          setGeneratedResult(null);
          setGeneratedVariations([]);
        }
        setAlert({
          type: 'success',
          message: t('studio.messages.imageDeleted', { name: label }),
        });
      } catch (err) {
        setAlert({ type: 'error', message: formatApiError(err) });
      } finally {
        setDeletingImageId(null);
      }
    },
    [selectedImage, t]
  );

  const handleRunVision = async () => {
    if (!selectedImage?.image_id) {
      setAlert({ type: 'warning', message: t('studio.messages.selectImageFirst') });
      return;
    }
    setAnalyzing(true);
    setAlert({ type: '', message: '' });
    try {
      const res = await analysisApi.analyzeRoom({
        image_id: selectedImage.image_id,
        additional_context: visionContext.trim() || null,
      });
      setVisionResult(res);
      const est = res?.analysis?.room_type_estimate;
      if (est && est !== 'uncertain') {
        setRoomType(est);
      }
      setAlert({ type: 'success', message: t('studio.messages.visionDone', { model: res.model }) });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setAnalyzing(false);
    }
  };

  const buildDimensionsPayload = () => {
    const l = Number(dimLength);
    const w = Number(dimWidth);
    const h = dimHeight ? Number(dimHeight) : null;
    if (!Number.isFinite(l) || l <= 0 || !Number.isFinite(w) || w <= 0) {
      return null;
    }
    return {
      length: l,
      width: w,
      height: h && Number.isFinite(h) && h > 0 ? h : null,
      unit: dimUnit,
    };
  };

  const currentBudgetSignature = useMemo(
    () =>
      JSON.stringify({
        roomType: roomType.trim().toLowerCase(),
        dimLength: String(dimLength),
        dimWidth: String(dimWidth),
        dimHeight: String(dimHeight),
        dimUnit,
        budgetInr: String(budgetInr),
        locationCity: locationCity.trim().toLowerCase(),
        useResearchedPrices,
        includeFlooringReplacement,
        includeWardrobeOrStorage,
        useRemainingBudget,
        furniturePrefsText: furniturePrefsText.trim().toLowerCase(),
        additionalInstructions: additionalInstructions.trim().toLowerCase(),
      }),
    [
      roomType,
      dimLength,
      dimWidth,
      dimHeight,
      dimUnit,
      budgetInr,
      locationCity,
      useResearchedPrices,
      includeFlooringReplacement,
      includeWardrobeOrStorage,
      useRemainingBudget,
      furniturePrefsText,
      additionalInstructions,
    ]
  );

  const isBudgetEvalStale = Boolean(
    budgetEvaluation && budgetEvalSignature && budgetEvalSignature !== currentBudgetSignature
  );

  const isBudgetBlocked = Boolean(
    budgetEvaluation && !isBudgetEvalStale && budgetEvaluation.is_budget_compliant === false
  );

  const handleEstimateBudget = async (e, overrideUseRemaining, forceRetryResearch = false) => {
    e?.preventDefault?.();
    const dimensions = buildDimensionsPayload();
    const budgetNum = Number(budgetInr);
    if (!dimensions) {
      setAlert({ type: 'warning', message: t('studio.messages.needDimsEstimate') });
      return;
    }
    if (!Number.isFinite(budgetNum) || budgetNum <= 0) {
      setAlert({ type: 'warning', message: t('studio.messages.needBudgetEstimate') });
      return;
    }
    const effectiveUseRemaining =
      typeof overrideUseRemaining === 'boolean' ? overrideUseRemaining : useRemainingBudget;
    if (typeof overrideUseRemaining === 'boolean') {
      setUseRemainingBudget(overrideUseRemaining);
    }

    setEstimatingBudget(true);
    setAlert({ type: '', message: '' });
    try {
      const res = await budgetApi.estimate({
        room_type: roomType.trim(),
        dimensions,
        budget_inr: budgetNum,
        design_style: designStyle.trim() || null,
        location_city: locationCity.trim() || null,
        include_flooring_replacement: includeFlooringReplacement,
        include_wardrobe_or_storage: includeWardrobeOrStorage,
        furniture_preferences: parseCommaList(furniturePrefsText),
        additional_instructions: additionalInstructions.trim() || null,
        use_remaining_budget: effectiveUseRemaining,
        use_researched_prices: true,
        auto_research_prices: true,
        force_retry_research: Boolean(forceRetryResearch),
      });
      setBudgetEvaluation(res);
      setBudgetEvalSignature(
        JSON.stringify({
          roomType: roomType.trim().toLowerCase(),
          dimLength: String(dimLength),
          dimWidth: String(dimWidth),
          dimHeight: String(dimHeight),
          dimUnit,
          budgetInr: String(budgetInr),
          locationCity: locationCity.trim().toLowerCase(),
          useResearchedPrices,
          includeFlooringReplacement,
          includeWardrobeOrStorage,
          useRemainingBudget: effectiveUseRemaining,
          furniturePrefsText: furniturePrefsText.trim().toLowerCase(),
          additionalInstructions: additionalInstructions.trim().toLowerCase(),
        })
      );
      setAlert({
        type:
          res.budget_validation_status === 'insufficient_budget' ||
          res.live_verification_status === 'grounding_quota_exceeded'
            ? 'warning'
            : 'success',
        message:
          effectiveUseRemaining && res.remaining_budget_used_inr > 0
            ? t('studio.messages.estUpgraded', {
                total: formatINR(res.total_estimated_cost_inr),
                used: formatINR(res.remaining_budget_used_inr),
              })
            : res.live_verification_status === 'grounding_quota_exceeded'
            ? t('studio.messages.estQuota', { total: formatINR(res.total_estimated_cost_inr) })
            : t('studio.messages.estDone', {
                total: formatINR(res.total_estimated_cost_inr),
                status: translateBudgetStatus(res.budget_validation_status),
              }),
      });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setEstimatingBudget(false);
    }
  };

  // Keep reference to pricingStatus & researchingPrices to avoid unused warnings if referenced later
  void pricingStatus;
  void researchingPrices;
  void setResearchingPrices;
  void setUseResearchedPrices;
  void pricingApi;

  const handleGenerateRecommendations = async (e) => {
    e?.preventDefault();
    const dimensions = buildDimensionsPayload();
    const budgetNum = Number(budgetInr);
    if (!dimensions) {
      setAlert({ type: 'warning', message: t('studio.messages.needDimsPlan') });
      return;
    }
    if (!Number.isFinite(budgetNum) || budgetNum <= 0) {
      setAlert({ type: 'warning', message: t('studio.messages.needBudgetPlan') });
      return;
    }
    setRecommending(true);
    setAlert({ type: '', message: '' });

    try {
      const res = await recommendationsApi.generate({
        image_id: selectedImage?.image_id || null,
        room_analysis: visionResult?.analysis || null,
        room_type: roomType.trim(),
        dimensions,
        design_style: designStyle.trim(),
        location_city: locationCity.trim() || null,
        preferred_colours: parseCommaList(preferredColoursText),
        furniture_preferences: parseCommaList(furniturePrefsText),
        budget_inr: budgetNum,
        include_flooring_replacement: includeFlooringReplacement,
        include_wardrobe_or_storage: includeWardrobeOrStorage,
        use_remaining_budget: useRemainingBudget,
        additional_instructions: additionalInstructions.trim() || null,
      });
      setRecommendationsResult(res);
      if (res.budget_evaluation) {
        setBudgetEvaluation(res.budget_evaluation);
        setBudgetEvalSignature(currentBudgetSignature);
      }
      setAlert({ type: 'success', message: t('studio.messages.recsDone', { model: res.model }) });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setRecommending(false);
    }
  };

  const handleSearchSimilar = async (e) => {
    e?.preventDefault();
    if (!selectedImage?.image_id) {
      setAlert({ type: 'warning', message: t('studio.messages.selectImageFirst') });
      return;
    }
    setSearchingSim(true);
    setAlert({ type: '', message: '' });
    try {
      const res = await similarityApi.search({
        image_id: selectedImage.image_id,
        top_k: Number(simTopK),
        style_filter: simStyleFilter.trim() || null,
        room_type_filter: simRoomFilter.trim() || null,
      });
      setSimilarityResults(res.results || []);
      setSimilarityMeta(res);
      if (res.message) {
        setAlert({ type: 'info', message: res.message });
      }
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setSearchingSim(false);
    }
  };

  const handleReindexSim = async () => {
    setReindexingSim(true);
    setAlert({ type: '', message: '' });
    try {
      const res = await similarityApi.reindex();
      setAlert({
        type: 'success',
        message: t('studio.messages.indexedRefs', {
          count: res.total_indexed,
          model: res.clip_model,
        }),
      });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setReindexingSim(false);
    }
  };

  const handleGenerateImage = async (e) => {
    e?.preventDefault();
    if (!selectedImage?.image_id) {
      setAlert({ type: 'warning', message: t('studio.messages.selectImageFirst') });
      return;
    }
    const dimensions = buildDimensionsPayload();
    const budgetNum = Number(budgetInr);
    if (!dimensions) {
      setAlert({ type: 'warning', message: t('studio.messages.needDimsRedesign') });
      return;
    }
    if (!Number.isFinite(budgetNum) || budgetNum <= 0) {
      setAlert({ type: 'warning', message: t('studio.messages.needBudgetRedesign') });
      return;
    }
    setGeneratingImg(true);
    setAlert({ type: '', message: '' });
    try {
      const canonRoom = visionResult?.analysis?.room_type_canonical;
      const detectedRoom =
        canonRoom && canonRoom !== 'unknown' && canonRoom !== 'other'
          ? canonRoom
          : visionResult?.analysis?.room_type_estimate;
      const needsConfirm = Boolean(visionResult?.analysis?.needs_room_confirmation);
      const effectiveRoomType =
        !needsConfirm && canonRoom && canonRoom !== 'unknown' && canonRoom !== 'other'
          ? canonRoom
          : roomType.trim() || (detectedRoom && detectedRoom !== 'uncertain' ? detectedRoom : 'unknown');
      const recsMatchRoom =
        recommendationsResult &&
        (!recommendationsResult.room_type ||
          recommendationsResult.room_type.trim().toLowerCase() === effectiveRoomType.toLowerCase());

      const res = await imageGenApi.generateRedesign({
        image_id: selectedImage.image_id,
        design_style: designStyle.trim(),
        room_type: effectiveRoomType,
        dimensions,
        budget_inr: budgetNum,
        budget_evaluation: isBudgetEvalStale ? null : budgetEvaluation || null,
        room_analysis: visionResult?.analysis || null,
        preferred_colours: parseCommaList(preferredColoursText),
        recommendations:
          includeRecsInPrompt && recsMatchRoom ? recommendationsResult?.recommendations || null : null,
        custom_prompt: customPrompt.trim() || null,
        strength: Number(strength),
        negative_prompt: negativePrompt.trim() || null,
      });
      const enrichedResult = {
        ...res,
        _style: designStyle.trim(),
        _strength: Number(strength),
        _createdAt: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      };
      setGeneratedResult(enrichedResult);
      setGeneratedVariations((prev) => [enrichedResult, ...prev]);
      const tierPart = res.budget_tier
        ? ` (${t('studio.redesign.tierSuffix', { tier: translateBudgetTier(res.budget_tier) })})`
        : '';
      setAlert({
        type: 'success',
        message: t('studio.messages.redesignDone', {
          style: translateStyle(designStyle.trim()),
          provider: res.provider,
          tierPart,
        }),
      });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setGeneratingImg(false);
    }
  };

  const handleSaveProject = async () => {
    if (!projectName.trim() || projectName.trim().length < 2) {
      setAlert({ type: 'warning', message: t('studio.messages.needProjectName') });
      return;
    }
    setSavingProject(true);
    setAlert({ type: '', message: '' });

    const dimensions = buildDimensionsPayload();
    const budgetNum = Number(budgetInr);
    const payload = {
      project_name: projectName.trim(),
      room_details: {
        room_type: roomType.trim(),
        location_city: locationCity.trim() || null,
        dimensions,
        budget_inr: Number.isFinite(budgetNum) && budgetNum > 0 ? budgetNum : null,
      },
      design_preferences: {
        design_style: designStyle.trim(),
        preferred_colours: parseCommaList(preferredColoursText),
        furniture_preferences: parseCommaList(furniturePrefsText),
        budget_inr: Number.isFinite(budgetNum) && budgetNum > 0 ? budgetNum : null,
        budget: Number.isFinite(budgetNum) && budgetNum > 0 ? formatINR(budgetNum) : null,
        budget_evaluation: budgetEvaluation || null,
      },
      uploaded_image_id: selectedImage?.image_id || null,
      uploaded_image_path: selectedImage?.relative_path || null,
      room_analysis: visionResult?.analysis || null,
      recommendations: recommendationsResult?.recommendations || null,
      similar_references: similarityResults || [],
      generated_image_path: generatedResult?.relative_path || null,
      notes: projectNotes.trim() || null,
    };

    try {
      const saved = loadedDesignId
        ? await designsApi.update(loadedDesignId, payload)
        : await designsApi.create(payload);
      setLoadedDesignId(saved.id);
      setSavedDesignRecord(saved);
      await refreshSavedCount();
      setAlert({
        type: 'success',
        message: loadedDesignId
          ? t('studio.messages.projectUpdated', { name: saved.project_name })
          : t('studio.messages.projectSaved', { name: saved.project_name }),
      });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setSavingProject(false);
    }
  };

  const selectedImageUrl = useMemo(
    () => (selectedImage ? resolveMediaUrl(selectedImage.image_url || selectedImage.relative_path) : ''),
    [selectedImage]
  );

  const toggleQuickColour = (colour) => {
    const current = parseCommaList(preferredColoursText);
    const exists = current.some((c) => c.toLowerCase() === colour.toLowerCase());
    const next = exists
      ? current.filter((c) => c.toLowerCase() !== colour.toLowerCase())
      : [...current, colour];
    setPreferredColoursText(next.join(', '));
  };

  return (
    <div className="flex-1 px-6 md:px-12 lg:px-16 py-8 max-w-7xl w-full mx-auto space-y-6">
      {/* Studio Header & Project Save Bar */}
      <div className="pb-6 border-b border-[#C7C5C0] flex flex-col xl:flex-row xl:items-end justify-between gap-6">
        <div>
          <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C] mb-1.5">
            {loadedDesignId ? t('studio.editingSaved') : t('studio.interactiveWorkspace')}
          </p>
          <h1 className="font-display text-4xl sm:text-5xl font-extrabold tracking-[-0.03em] text-[#343434]">
            {t('studio.pageTitle')}
          </h1>
        </div>

        {/* Save Project Controls */}
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 bg-[#EAE9E6] border border-[#C7C5C0] p-3">
          <input
            type="text"
            value={projectName}
            onChange={(e) => setProjectName(e.target.value)}
            placeholder={t('studio.projectTitlePlaceholder')}
            className="bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm text-[#242423] focus:outline-none focus:border-[#343434] min-w-[210px]"
          />
          <button
            type="button"
            onClick={handleSaveProject}
            disabled={savingProject}
            className="bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.1em] px-5 py-2.5 inline-flex items-center justify-center gap-2 cursor-pointer"
          >
            {loadedDesignId ? <Save className="w-3.5 h-3.5" /> : <FolderPlus className="w-3.5 h-3.5" />}
            <span>
              {savingProject
                ? t('common.saving')
                : loadedDesignId
                ? t('studio.updateProject')
                : t('studio.saveProject')}
            </span>
          </button>
          {savedDesignRecord && (
            <Link
              to={`/projects/${savedDesignRecord.id}`}
              className="text-xs font-medium text-[#343434] border-b border-[#343434] px-1 py-1 text-center whitespace-nowrap"
            >
              {t('studio.viewSaved')}
            </Link>
          )}
        </div>
      </div>

      {/* Horizontal Stepper Navigation */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 border border-[#C7C5C0] bg-[#EAE9E6]">
        {STEPS.map(({ id, num, titleKey, Icon }) => {
          const isActive = activeStep === id;
          const isDone =
            (id === 'upload' && Boolean(selectedImage)) ||
            (id === 'analysis' && Boolean(visionResult)) ||
            (id === 'recommendations' && Boolean(recommendationsResult)) ||
            (id === 'budget' && Boolean(budgetEvaluation)) ||
            (id === 'similar' && similarityResults.length > 0) ||
            (id === 'redesign' && Boolean(generatedResult));
          return (
            <button
              key={id}
              type="button"
              onClick={() => switchStep(id)}
              className={`px-4 py-3.5 text-left border-b sm:border-b-0 sm:border-r last:border-r-0 border-[#C7C5C0] transition-colors cursor-pointer flex items-center justify-between gap-2 ${
                isActive ? 'bg-[#343434] text-white' : 'hover:bg-[#E1E0DD] text-[#343434]'
              }`}
            >
              <div>
                <span
                  className={`block text-[10px] tracking-widest uppercase ${
                    isActive ? 'text-[#C7C5C0]' : 'text-[#706F6C]'
                  }`}
                >
                  {num}
                </span>
                <span className="text-xs font-semibold tracking-wide">{t(titleKey)}</span>
              </div>
              {isDone && !isActive ? (
                <Check className="w-4 h-4 text-[#1E462B]" />
              ) : (
                <Icon className="w-4 h-4 opacity-75" strokeWidth={1.6} />
              )}
            </button>
          );
        })}
      </div>

      <StatusAlert
        type={alert.type}
        message={alert.message}
        onDismiss={() => setAlert({ type: '', message: '' })}
      />

      {/* STEP 1: ROOM PHOTO UPLOAD */}
      {activeStep === 'upload' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          <div className="lg:col-span-6 space-y-6">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                const file = e.dataTransfer.files?.[0];
                handleFileUpload(file);
              }}
              onClick={() => fileInputRef.current?.click()}
              className={`border border-dashed p-10 text-center cursor-pointer transition-colors ${
                dragOver
                  ? 'border-[#242423] bg-[#D8D6D1]'
                  : 'border-[#8D8B86] bg-[#EAE9E6] hover:bg-[#E5E4E0]'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e) => handleFileUpload(e.target.files?.[0])}
              />
              <UploadCloud className="w-8 h-8 mx-auto text-[#343434] mb-3" strokeWidth={1.5} />
              <p className="font-display text-lg font-bold text-[#242423] mb-1">
                {uploading ? t('studio.upload.uploading') : t('studio.upload.dropHere')}
              </p>
              <p className="text-xs text-[#6E6D6A]">{t('studio.upload.hint')}</p>
            </div>

            <div>
              <div className="flex items-center justify-between mb-3">
                <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
                  {t('studio.upload.yourRooms', { count: uploads.length })}
                </p>
              </div>
              {uploads.length === 0 ? (
                <p className="text-sm text-[#6E6D6A] bg-[#EAE9E6] border border-[#C7C5C0] p-5">
                  {t('studio.upload.noRooms')}
                </p>
              ) : (
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 max-h-[340px] overflow-y-auto pr-1">
                  {uploads.map((img) => {
                    const active = selectedImage?.image_id === img.image_id;
                    const isDeleting = deletingImageId === img.image_id;
                    return (
                      <div
                        key={img.image_id}
                        className={`relative border transition-all overflow-hidden group ${
                          active
                            ? 'border-[#242423] ring-1 ring-[#242423] bg-white'
                            : 'border-[#C7C5C0] bg-[#EAE9E6] hover:border-[#706F6C]'
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => setSelectedImage(img)}
                          className="w-full text-left cursor-pointer block"
                        >
                          <img
                            src={resolveMediaUrl(img.image_url || img.relative_path)}
                            alt={img.original_filename}
                            className="w-full h-24 object-cover bg-[#D8D6D1]"
                          />
                          <div className="p-2">
                            <p className="text-[11px] font-medium text-[#242423] truncate">
                              {img.original_filename}
                            </p>
                            <p className="text-[10px] text-[#706F6C]">
                              {img.width}×{img.height} · {formatBytes(img.size_bytes)}
                            </p>
                          </div>
                        </button>
                        <button
                          type="button"
                          disabled={isDeleting}
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDeleteImage(img);
                          }}
                          title={t('studio.upload.deleteTooltip')}
                          aria-label={t('studio.upload.deleteTooltip')}
                          className="absolute top-1.5 right-1.5 p-1.5 bg-[#F5F4F2]/95 hover:bg-[#B91C1C] hover:text-white text-[#464543] border border-[#C7C5C0] hover:border-[#B91C1C] disabled:opacity-50 transition-colors cursor-pointer shadow-xs"
                        >
                          {isDeleting ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <Trash2 className="w-3.5 h-3.5" />
                          )}
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          <div className="lg:col-span-6 bg-[#EAE9E6] border border-[#C7C5C0] p-6 flex flex-col justify-between">
            {selectedImage ? (
              <>
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[11px] uppercase tracking-widest text-[#706F6C]">
                      {t('studio.upload.activeCanvas')}
                    </span>
                    <span className="text-xs font-mono text-[#464543]">
                      {selectedImage.width ? `${selectedImage.width}×${selectedImage.height}px` : ''}
                    </span>
                  </div>
                  <div className="bg-[#D8D6D1] border border-[#C7C5C0] overflow-hidden mb-4">
                    <img
                      src={selectedImageUrl}
                      alt={selectedImage.original_filename}
                      className="w-full max-h-[380px] object-contain mx-auto"
                    />
                  </div>
                  <p className="text-sm font-medium text-[#242423]">{selectedImage.original_filename}</p>
                  <p className="text-xs text-[#6E6D6A] font-mono mt-0.5">
                    {t('studio.upload.idLabel')}: {selectedImage.image_id}
                  </p>
                </div>

                <div className="pt-5 mt-5 border-t border-[#C7C5C0] flex flex-wrap gap-3">
                  <button
                    type="button"
                    onClick={() => switchStep('analysis')}
                    className="bg-[#343434] hover:bg-[#222221] text-white text-xs uppercase tracking-[0.1em] px-6 py-3 inline-flex items-center gap-2 cursor-pointer"
                  >
                    <span>{t('studio.upload.proceedVision')}</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => switchStep('redesign')}
                    className="border border-[#343434] text-[#343434] hover:bg-[#343434] hover:text-white text-xs uppercase tracking-[0.1em] px-5 py-3 transition-colors cursor-pointer"
                  >
                    {t('studio.upload.skipRedesign')}
                  </button>
                  <button
                    type="button"
                    disabled={deletingImageId === selectedImage.image_id}
                    onClick={() => handleDeleteImage(selectedImage)}
                    className="border border-[#B91C1C] text-[#B91C1C] hover:bg-[#B91C1C] hover:text-white disabled:opacity-50 text-xs uppercase tracking-[0.1em] px-4 py-3 inline-flex items-center gap-2 transition-colors cursor-pointer ml-auto"
                  >
                    {deletingImageId === selectedImage.image_id ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Trash2 className="w-3.5 h-3.5" />
                    )}
                    <span>
                      {deletingImageId === selectedImage.image_id
                        ? t('studio.upload.deleting')
                        : t('studio.upload.deleteImage')}
                    </span>
                  </button>
                </div>
              </>
            ) : (
              <div className="flex-1 flex flex-col items-center justify-center py-20 text-center">
                <ImageIcon className="w-8 h-8 text-[#9A9894] mb-3" strokeWidth={1.4} />
                <p className="text-sm text-[#5B5A57]">{t('studio.upload.emptyPreview')}</p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* STEP 2: GROQ VISION ROOM ANALYSIS */}
      {activeStep === 'analysis' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          <div className="lg:col-span-4 space-y-5">
            <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-4">
              <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
                {t('studio.analysis.eyebrow')}
              </p>
              {selectedImage ? (
                <img
                  src={selectedImageUrl}
                  alt={t('studio.upload.activeCanvas')}
                  className="w-full h-44 object-cover border border-[#C7C5C0]"
                />
              ) : (
                <div className="p-4 border border-dashed border-[#8D8B86] text-xs text-[#6E6D6A]">
                  {t('studio.analysis.noImage')}
                </div>
              )}

              <div>
                <label className="block text-[11px] uppercase tracking-[0.1em] text-[#5B5A57] mb-2">
                  {t('studio.analysis.contextLabel')}
                </label>
                <textarea
                  rows={3}
                  maxLength={500}
                  value={visionContext}
                  onChange={(e) => setVisionContext(e.target.value)}
                  placeholder={t('studio.analysis.contextPlaceholder')}
                  className="w-full bg-[#F5F4F2] border border-[#C7C5C0] p-3 text-sm focus:outline-none focus:border-[#343434]"
                />
              </div>

              <button
                type="button"
                onClick={handleRunVision}
                disabled={analyzing || !selectedImage}
                className="w-full bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.12em] py-3.5 px-5 flex items-center justify-center gap-2 cursor-pointer"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span>{analyzing ? t('studio.analysis.analyzing') : t('studio.analysis.runBtn')}</span>
              </button>

              {visionResult && (
                <button
                  type="button"
                  onClick={() => switchStep('recommendations')}
                  className="w-full bg-[#F5F4F2] hover:bg-[#E1E0DD] border border-[#343434] text-[#242423] text-xs font-semibold uppercase tracking-[0.12em] py-3.5 px-5 flex items-center justify-center gap-2 cursor-pointer transition-colors"
                >
                  <span>{t('studio.analysis.useInPlan')}</span>
                </button>
              )}
            </div>
          </div>

          <div className="lg:col-span-8">
            {!visionResult ? (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-12 text-center space-y-3">
                <Eye className="w-7 h-7 mx-auto text-[#706F6C]" strokeWidth={1.5} />
                <h2 className="font-display text-xl font-bold text-[#242423]">
                  {t('studio.analysis.emptyTitle')}
                </h2>
                <p className="text-sm text-[#5B5A57] max-w-md mx-auto">
                  {t('studio.analysis.emptyDesc')}
                </p>
              </div>
            ) : (
              <div className="space-y-6">
                <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="bg-[#343434] text-white text-[11px] uppercase tracking-wider px-2.5 py-1">
                      {translateRoom(visionResult.analysis.room_type_estimate)}
                    </span>
                    <span className="text-[11px] font-mono text-[#6E6D6A]">
                      {t('studio.analysis.modelLabel')}: {visionResult.model}
                    </span>
                  </div>

                  <p className="text-sm leading-relaxed text-[#2F2F2E]">
                    {visionResult.analysis.overall_summary}
                  </p>

                  {(() => {
                    const arch = visionResult.architecture_check;
                    const missingLocal = [];
                    if (!visionResult.analysis.walls?.length) missingLocal.push('walls');
                    if (!visionResult.analysis.ceiling?.length) missingLocal.push('ceiling');
                    if (!visionResult.analysis.camera_viewpoint) missingLocal.push('camera viewpoint');
                    const missing = arch?.missing_fields?.length ? arch.missing_fields : missingLocal;
                    const isIncomplete = arch ? !arch.is_complete : missingLocal.length > 0;
                    if (!isIncomplete) {
                      return (
                        <div className="bg-[#EAF1EC] border border-[#8FB299] px-3 py-2 text-[11px] text-[#1E462B]">
                          <strong>Architectural structure captured:</strong>{' '}
                          {visionResult.analysis.walls?.length || 0} wall(s),{' '}
                          {visionResult.analysis.doors?.length || 0} door(s),{' '}
                          {visionResult.analysis.windows?.length || 0} window(s),{' '}
                          {visionResult.analysis.ceiling?.length || 0} ceiling feature(s)
                          {visionResult.analysis.camera_viewpoint
                            ? ` · viewpoint: ${visionResult.analysis.camera_viewpoint}`
                            : ''}
                        </div>
                      );
                    }
                    return (
                      <div className="bg-[#F6F1E4] border border-[#C9B37D] px-3 py-2 text-[11px] text-[#5E4713] space-y-1">
                        <p>
                          <strong>Architectural analysis incomplete:</strong> Missing{' '}
                          {missing.map((m) => m.replace('_', ' ')).join(', ')}. Unconfirmed
                          structures are not fabricated — verify the room photo before redesigning.
                        </p>
                      </div>
                    );
                  })()}

                  {visionResult.analysis.furniture?.length > 0 && (
                    <div className="bg-[#F5F4F2] border border-[#C7C5C0] p-3 space-y-2 text-[11px]">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-[#5B5A57]">
                          Detected Furniture Inventory ({visionResult.analysis.furniture.length} individual item(s))
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {Object.entries(visionResult.analysis.furniture_counts || {}).map(
                            ([ftype, count]) => (
                              <span
                                key={ftype}
                                className="px-2 py-0.5 bg-[#E1E0DD] border border-[#C7C5C0] font-mono text-[10px] text-[#242423]"
                              >
                                {count} {ftype}
                              </span>
                            )
                          )}
                        </div>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                        {visionResult.analysis.furniture.map((item, idx) => (
                          <div
                            key={item.element_id || `${item.name}-${idx}`}
                            className="bg-white border border-[#D4D2CD] px-2.5 py-1.5 flex items-center justify-between gap-2"
                          >
                            <span className="truncate text-[#242423]">
                              <strong className="font-mono text-[10px] mr-1">
                                {item.element_id || `#${idx + 1}`}
                              </strong>
                              {item.name}
                              {item.position ? ` · ${item.position}` : ''}
                            </span>
                            <span className="text-[9px] uppercase tracking-wider text-[#706F6C] shrink-0">
                              {item.confidence}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {visionResult.analysis.color_palette_observed?.length > 0 && (
                    <div>
                      <p className="text-[11px] uppercase tracking-wider text-[#706F6C] mb-2">
                        {t('studio.analysis.observedPalette')}
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {visionResult.analysis.color_palette_observed.map((c, idx) => (
                          <span
                            key={`${c}-${idx}`}
                            className="text-xs bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-1 text-[#343434]"
                          >
                            {c}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {[
                    { key: 'furniture', titleKey: 'studio.analysis.furniture' },
                    { key: 'flooring', titleKey: 'studio.analysis.flooring' },
                    { key: 'walls', titleKey: 'studio.analysis.walls' },
                    { key: 'lighting', titleKey: 'studio.analysis.lighting' },
                    { key: 'windows', titleKey: 'studio.analysis.windows' },
                    { key: 'doors', titleKey: 'studio.analysis.doors' },
                    { key: 'decorations', titleKey: 'studio.analysis.decorations' },
                  ].map(({ key, titleKey }) => {
                    const items = visionResult.analysis[key] || [];
                    if (items.length === 0) return null;
                    return (
                      <div key={key} className="bg-[#EAE9E6] border border-[#C7C5C0] p-5 space-y-3">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423]">
                          {t(titleKey)} ({items.length})
                        </h3>
                        <div className="space-y-2.5">
                          {items.map((el, i) => (
                            <div
                              key={`${el.name}-${i}`}
                              className="bg-[#F5F4F2] border border-[#D4D2CD] p-3 text-xs space-y-1"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-semibold text-[#242423]">{el.name}</span>
                                <span className="text-[10px] uppercase tracking-wider px-1.5 py-0.5 bg-[#E1E0DD] text-[#5B5A57]">
                                  {el.confidence}
                                </span>
                              </div>
                              {el.description && <p className="text-[#5B5A57]">{el.description}</p>}
                              <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-[#706F6C]">
                                {el.color && <span>{t('studio.analysis.color')}: {el.color}</span>}
                                {el.material && <span>{t('studio.analysis.material')}: {el.material}</span>}
                                {el.condition && <span>{t('studio.analysis.condition')}: {el.condition}</span>}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {visionResult.analysis.space_and_layout_notes && (
                    <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423] mb-2">
                        {t('studio.analysis.layoutNotes')}
                      </h3>
                      <p className="text-xs leading-relaxed text-[#4E4D4A]">
                        {visionResult.analysis.space_and_layout_notes}
                      </p>
                    </div>
                  )}
                  {visionResult.analysis.improvement_areas?.length > 0 && (
                    <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423] mb-2">
                        {t('studio.analysis.improvementAreas')}
                      </h3>
                      <ul className="list-disc pl-4 space-y-1 text-xs text-[#4E4D4A]">
                        {visionResult.analysis.improvement_areas.map((tip, idx) => (
                          <li key={idx}>{tip}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* STEP 3: GROQ LLM DESIGN RECOMMENDATIONS */}
      {activeStep === 'recommendations' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          <form
            onSubmit={handleGenerateRecommendations}
            className="lg:col-span-5 bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-4 self-start"
          >
            <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
              {t('studio.recommendations.eyebrow')}
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
                  {t('studio.recommendations.roomType')}
                </label>
                <input
                  type="text"
                  required
                  minLength={2}
                  value={roomType}
                  onChange={(e) => setRoomType(e.target.value)}
                  className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
                  {t('studio.recommendations.budgetInr')}
                </label>
                <input
                  type="number"
                  required
                  min={1000}
                  max={50000000}
                  step={500}
                  value={budgetInr}
                  onChange={(e) => setBudgetInr(e.target.value)}
                  placeholder="60000"
                  className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm font-mono"
                />
                {Number(budgetInr) > 0 && (
                  <p className="text-[11px] text-[#5B5A57] mt-1 font-medium">
                    {t('studio.recommendations.formatted')}:{' '}
                    <strong className="text-[#242423]">{formatINR(budgetInr)}</strong>
                  </p>
                )}
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {QUICK_BUDGETS_INR.map((amt) => (
                <button
                  key={amt}
                  type="button"
                  onClick={() => setBudgetInr(String(amt))}
                  className={`text-[11px] px-2.5 py-1 border cursor-pointer font-mono transition-colors ${
                    Number(budgetInr) === amt
                      ? 'bg-[#343434] text-white border-[#343434]'
                      : 'bg-[#F5F4F2] text-[#464543] border-[#C7C5C0] hover:border-[#343434]'
                  }`}
                >
                  {formatINR(amt)}
                </button>
              ))}
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
                {t('studio.recommendations.designStyle')}
              </label>
              <input
                type="text"
                required
                minLength={2}
                value={designStyle}
                onChange={(e) => setDesignStyle(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm mb-2"
              />
              <div className="flex flex-wrap gap-1.5">
                {QUICK_STYLES.map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setDesignStyle(st)}
                    className={`text-[11px] px-2.5 py-1 border cursor-pointer transition-colors ${
                      designStyle === st
                        ? 'bg-[#343434] text-white border-[#343434]'
                        : 'bg-[#F5F4F2] text-[#464543] border-[#C7C5C0] hover:border-[#343434]'
                    }`}
                  >
                    {translateStyle(st)}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-[11px] uppercase tracking-wider text-[#5B5A57]">
                  {t('studio.recommendations.manualDimensions')}
                </label>
                <select
                  value={dimUnit}
                  onChange={(e) => setDimUnit(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] text-xs px-2 py-0.5"
                >
                  <option value="ft">{t('studio.recommendations.feet')}</option>
                  <option value="m">{t('studio.recommendations.metres')}</option>
                </select>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <input
                  type="number"
                  required
                  step="0.1"
                  min="1"
                  max="500"
                  placeholder={t('studio.recommendations.length')}
                  value={dimLength}
                  onChange={(e) => setDimLength(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-2 text-xs"
                />
                <input
                  type="number"
                  required
                  step="0.1"
                  min="1"
                  max="500"
                  placeholder={t('studio.recommendations.width')}
                  value={dimWidth}
                  onChange={(e) => setDimWidth(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-2 text-xs"
                />
                <input
                  type="number"
                  step="0.1"
                  min="1"
                  max="100"
                  placeholder={t('studio.recommendations.height')}
                  value={dimHeight}
                  onChange={(e) => setDimHeight(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-2 text-xs"
                />
              </div>
              <p className="text-[10px] text-[#706F6C] mt-1">{t('studio.recommendations.manualHint')}</p>
            </div>

            <div className="space-y-2 pt-1">
              <label className="flex items-center gap-2 text-xs text-[#343434] cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeWardrobeOrStorage}
                  onChange={(e) => setIncludeWardrobeOrStorage(e.target.checked)}
                  className="accent-[#343434]"
                />
                <span>{t('studio.recommendations.includeWardrobe')}</span>
              </label>
              <label className="flex items-center gap-2 text-xs text-[#343434] cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeFlooringReplacement}
                  onChange={(e) => setIncludeFlooringReplacement(e.target.checked)}
                  className="accent-[#343434]"
                />
                <span>{t('studio.recommendations.includeFlooring')}</span>
              </label>
              <label className="flex items-start gap-2 text-xs text-[#343434] cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={useRemainingBudget}
                  onChange={(e) => setUseRemainingBudget(e.target.checked)}
                  className="accent-[#343434] mt-0.5"
                />
                <span>
                  {t('studio.recommendations.useRemaining')}{' '}
                  <span className="text-[#706F6C]">{t('studio.recommendations.useRemainingHint')}</span>
                </span>
              </label>
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
                {t('studio.recommendations.preferredColours')}
              </label>
              <input
                type="text"
                value={preferredColoursText}
                onChange={(e) => setPreferredColoursText(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm mb-2"
              />
              <div className="flex flex-wrap gap-1.5">
                {QUICK_COLOURS.map((c) => {
                  const active = parseCommaList(preferredColoursText).some(
                    (x) => x.toLowerCase() === c.toLowerCase()
                  );
                  return (
                    <button
                      key={c}
                      type="button"
                      onClick={() => toggleQuickColour(c)}
                      className={`text-[11px] px-2 py-0.5 border cursor-pointer ${
                        active
                          ? 'bg-[#343434] text-white border-[#343434]'
                          : 'bg-[#F5F4F2] text-[#5B5A57] border-[#C7C5C0]'
                      }`}
                    >
                      {translateColour(c)}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
                {t('studio.recommendations.furniturePrefs')}
              </label>
              <input
                type="text"
                value={furniturePrefsText}
                onChange={(e) => setFurniturePrefsText(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
                {t('studio.recommendations.additionalInstructions')}
              </label>
              <textarea
                rows={2}
                maxLength={1000}
                value={additionalInstructions}
                onChange={(e) => setAdditionalInstructions(e.target.value)}
                placeholder={t('studio.recommendations.additionalPlaceholder')}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] p-2.5 text-sm"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <button
                type="submit"
                disabled={recommending}
                className="w-full bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.1em] py-3.5 px-4 flex items-center justify-center gap-2 cursor-pointer"
              >
                <Palette className="w-3.5 h-3.5" />
                <span>
                  {recommending
                    ? t('studio.recommendations.craftingPlan')
                    : t('studio.recommendations.generatePlan')}
                </span>
              </button>
              <button
                type="button"
                disabled={estimatingBudget}
                onClick={async () => {
                  await handleEstimateBudget();
                  switchStep('budget');
                }}
                className="w-full border border-[#343434] text-[#343434] hover:bg-[#343434] hover:text-white text-xs uppercase tracking-[0.1em] py-3.5 px-4 flex items-center justify-center gap-2 transition-colors cursor-pointer"
              >
                <Calculator className="w-3.5 h-3.5" />
                <span>
                  {estimatingBudget
                    ? t('common.calculating')
                    : t('studio.recommendations.estimateBudget')}
                </span>
              </button>
            </div>
          </form>

          <div className="lg:col-span-7 space-y-5">
            {!recommendationsResult ? (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-12 text-center space-y-3">
                <Palette className="w-7 h-7 mx-auto text-[#706F6C]" strokeWidth={1.5} />
                <h2 className="font-display text-xl font-bold text-[#242423]">
                  {t('studio.recommendations.emptyTitle')}
                </h2>
                <p className="text-sm text-[#5B5A57] max-w-md mx-auto">
                  {t('studio.recommendations.emptyDesc')}
                </p>
              </div>
            ) : (
              <div className="space-y-5">
                <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6">
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                    <span className="text-[11px] uppercase tracking-widest text-[#706F6C]">
                      {translateStyle(recommendationsResult.design_style)} ·{' '}
                      {translateRoom(recommendationsResult.room_type)}
                    </span>
                    <button
                      type="button"
                      onClick={() => switchStep('redesign')}
                      className="text-xs font-semibold text-[#242423] border-b border-[#242423] cursor-pointer"
                    >
                      {t('studio.recommendations.renderWithPlan')}
                    </button>
                  </div>
                  <p className="text-sm leading-relaxed text-[#2F2F2E]">
                    {recommendationsResult.recommendations.design_concept_summary}
                  </p>
                </div>

                {recommendationsResult.recommendations.wall_colours?.length > 0 && (
                  <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423] mb-4">
                      {t('studio.recommendations.wallColours')}
                    </h3>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {recommendationsResult.recommendations.wall_colours.map((wc, idx) => (
                        <div
                          key={`${wc.color_name}-${idx}`}
                          className="bg-[#F5F4F2] border border-[#D4D2CD] p-3.5 flex items-start gap-3"
                        >
                          <div
                            className="w-10 h-10 shrink-0 border border-[#C7C5C0]"
                            style={{
                              backgroundColor: isValidHex(wc.hex_code) ? wc.hex_code : '#D8D6D1',
                            }}
                          />
                          <div className="min-w-0 text-xs">
                            <p className="font-semibold text-[#242423]">
                              {wc.color_name}{' '}
                              {wc.hex_code && (
                                <span className="font-mono text-[11px] text-[#706F6C]">
                                  {wc.hex_code}
                                </span>
                              )}
                            </p>
                            <p className="text-[11px] uppercase tracking-wider text-[#706F6C]">
                              {wc.role} {wc.finish ? `· ${wc.finish}` : ''}
                            </p>
                            {wc.rationale && <p className="text-[#5B5A57] mt-1">{wc.rationale}</p>}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {[
                  { key: 'furniture', titleKey: 'studio.recommendations.furniture' },
                  { key: 'lighting', titleKey: 'studio.recommendations.lighting' },
                  { key: 'curtains', titleKey: 'studio.recommendations.curtains' },
                  { key: 'flooring', titleKey: 'studio.recommendations.flooring' },
                  { key: 'decorations', titleKey: 'studio.recommendations.decorations' },
                ].map(({ key, titleKey }) => {
                  const list = recommendationsResult.recommendations[key] || [];
                  if (list.length === 0) return null;
                  return (
                    <div key={key} className="bg-[#EAE9E6] border border-[#C7C5C0] p-6">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423] mb-3">
                        {t(titleKey)}
                      </h3>
                      <div className="space-y-3">
                        {list.map((entry, idx) => (
                          <div
                            key={`${entry.item}-${idx}`}
                            className="bg-[#F5F4F2] border border-[#D4D2CD] p-3.5 text-xs space-y-1"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-[#242423]">{entry.item}</span>
                              {entry.estimated_budget_note && (
                                <span className="text-[11px] bg-[#E1E0DD] px-2 py-0.5 text-[#343434]">
                                  {entry.estimated_budget_note}
                                </span>
                              )}
                            </div>
                            <p className="text-[#4E4D4A]">{entry.suggestion}</p>
                            {entry.placement_or_details && (
                              <p className="text-[#706F6C] italic">{entry.placement_or_details}</p>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {recommendationsResult.recommendations.furniture_placement?.length > 0 && (
                    <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423] mb-2">
                        {t('studio.recommendations.furniturePlacement')}
                      </h3>
                      <ul className="list-disc pl-4 space-y-1 text-xs text-[#4E4D4A]">
                        {recommendationsResult.recommendations.furniture_placement.map((p, i) => (
                          <li key={i}>{p}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {recommendationsResult.recommendations.space_utilization?.length > 0 && (
                    <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423] mb-2">
                        {t('studio.recommendations.spaceUtilization')}
                      </h3>
                      <ul className="list-disc pl-4 space-y-1 text-xs text-[#4E4D4A]">
                        {recommendationsResult.recommendations.space_utilization.map((s, i) => (
                          <li key={i}>{s}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>

                {recommendationsResult.recommendations.budget_breakdown_notes && (
                  <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5 text-xs">
                    <h3 className="font-bold uppercase tracking-wider text-[#242423] mb-1.5">
                      {t('studio.recommendations.budgetNotes')}
                    </h3>
                    <p className="text-[#4E4D4A] leading-relaxed">
                      {recommendationsResult.recommendations.budget_breakdown_notes}
                    </p>
                  </div>
                )}

                {budgetEvaluation && (
                  <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
                    <span>
                      {t('studio.recommendations.estimatedCostSummary')}:{' '}
                      <strong className="font-mono">
                        {formatINR(budgetEvaluation.total_estimated_cost_inr)}
                      </strong>{' '}
                      {t('studio.recommendations.vsBudget')}{' '}
                      <strong className="font-mono">
                        {formatINR(budgetEvaluation.user_budget_inr)}
                      </strong>{' '}
                      ({translateBudgetStatus(budgetEvaluation.budget_validation_status)})
                    </span>
                    <button
                      type="button"
                      onClick={() => switchStep('budget')}
                      className="font-semibold text-[#242423] border-b border-[#242423] cursor-pointer"
                    >
                      {t('studio.recommendations.openBreakdown')}
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* STEP 4: ITEM-WISE INR BUDGET ESTIMATION */}
      {activeStep === 'budget' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          <form
            onSubmit={handleEstimateBudget}
            className="lg:col-span-4 bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-4 self-start"
          >
            <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
              {t('studio.budgetTab.eyebrow')}
            </p>
            <p className="text-xs text-[#5B5A57] leading-relaxed">{t('studio.budgetTab.desc')}</p>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                {t('studio.budgetTab.roomType')}
              </label>
              <input
                type="text"
                required
                value={roomType}
                onChange={(e) => setRoomType(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-[11px] uppercase tracking-wider text-[#5B5A57]">
                  {t('studio.budgetTab.manualDimensions')}
                </label>
                <select
                  value={dimUnit}
                  onChange={(e) => setDimUnit(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] text-xs px-2 py-0.5"
                >
                  <option value="ft">{t('studio.recommendations.feet')}</option>
                  <option value="m">{t('studio.recommendations.metres')}</option>
                </select>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <input
                  type="number"
                  required
                  step="0.1"
                  min="1"
                  placeholder="L"
                  value={dimLength}
                  onChange={(e) => setDimLength(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-2 text-xs"
                />
                <input
                  type="number"
                  required
                  step="0.1"
                  min="1"
                  placeholder="W"
                  value={dimWidth}
                  onChange={(e) => setDimWidth(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-2 text-xs"
                />
                <input
                  type="number"
                  step="0.1"
                  min="1"
                  placeholder="H"
                  value={dimHeight}
                  onChange={(e) => setDimHeight(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-2 text-xs"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                {t('studio.budgetTab.projectCity')}
              </label>
              <input
                type="text"
                maxLength={80}
                placeholder={t('studio.budgetTab.projectCityPlaceholder')}
                value={locationCity}
                onChange={(e) => setLocationCity(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                {t('studio.budgetTab.renovationBudget')}
              </label>
              <input
                type="number"
                required
                min={1000}
                max={50000000}
                step={500}
                value={budgetInr}
                onChange={(e) => setBudgetInr(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm font-mono"
              />
              {Number(budgetInr) > 0 && (
                <p className="text-[11px] text-[#5B5A57] mt-1 font-medium">{formatINR(budgetInr)}</p>
              )}
            </div>

            <div className="space-y-2">
              <label className="flex items-center gap-2 text-xs text-[#343434] cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeWardrobeOrStorage}
                  onChange={(e) => setIncludeWardrobeOrStorage(e.target.checked)}
                  className="accent-[#343434]"
                />
                <span>{t('studio.budgetTab.includeWardrobe')}</span>
              </label>
              <label className="flex items-center gap-2 text-xs text-[#343434] cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeFlooringReplacement}
                  onChange={(e) => setIncludeFlooringReplacement(e.target.checked)}
                  className="accent-[#343434]"
                />
                <span>{t('studio.budgetTab.includeFlooring')}</span>
              </label>
              <label className="flex items-start gap-2 text-xs text-[#343434] cursor-pointer">
                <input
                  type="checkbox"
                  checked={useRemainingBudget}
                  onChange={(e) => setUseRemainingBudget(e.target.checked)}
                  className="accent-[#343434] mt-0.5"
                />
                <span>
                  {t('studio.budgetTab.useRemaining', {
                    budget: Number(budgetInr) > 0 ? formatINR(budgetInr) : t('studio.budgetTab.budgetWord'),
                  })}
                </span>
              </label>
            </div>
            <p className="text-[11px] text-[#5B5A57] bg-[#E1E0DD]/70 border border-[#C7C5C0] px-3 py-2">
              {t('studio.budgetTab.autoResearchNote', {
                city: locationCity.trim() || t('studio.budgetTab.yourCity'),
              })}
            </p>

            <button
              type="submit"
              disabled={estimatingBudget}
              className="w-full bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.12em] py-3.5 px-5 flex items-center justify-center gap-2 cursor-pointer"
            >
              <Calculator className="w-3.5 h-3.5" />
              <span>
                {estimatingBudget
                  ? t('studio.budgetTab.calculatingBtn')
                  : t('studio.budgetTab.calculateBtn')}
              </span>
            </button>

            <button
              type="button"
              onClick={() => switchStep('redesign')}
              className="w-full bg-[#343434] hover:bg-[#222221] text-white text-xs uppercase tracking-[0.1em] py-2.5 px-4 transition-colors cursor-pointer"
            >
              {t('studio.budgetTab.nextRedesign')}
            </button>
            <button
              type="button"
              onClick={() => switchStep('similar')}
              className="w-full border border-[#343434] text-[#343434] hover:bg-[#343434] hover:text-white text-xs uppercase tracking-[0.1em] py-2.5 px-4 transition-colors cursor-pointer"
            >
              {t('studio.budgetTab.optionalRefs')}
            </button>
          </form>

          <div className="lg:col-span-8">
            {budgetEvaluation ? (
              <BudgetBreakdownPanel
                evaluation={budgetEvaluation}
                isStale={isBudgetEvalStale}
                updating={estimatingBudget}
                onToggleRemainingBudget={(enable) => handleEstimateBudget(null, enable)}
                onRetryVerification={() => handleEstimateBudget(null, undefined, true)}
              />
            ) : (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-12 text-center space-y-3">
                <Calculator className="w-7 h-7 mx-auto text-[#706F6C]" strokeWidth={1.5} />
                <h2 className="font-display text-xl font-bold text-[#242423]">
                  {t('studio.budgetTab.emptyTitle')}
                </h2>
                <p className="text-sm text-[#5B5A57] max-w-md mx-auto">
                  {t('studio.budgetTab.emptyDesc')}
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* STEP 5: CLIP + FAISS SIMILARITY */}
      {activeStep === 'similar' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          <form
            onSubmit={handleSearchSimilar}
            className="lg:col-span-4 bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-4 self-start"
          >
            <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
              {t('studio.similar.eyebrow')}
            </p>
            {selectedImage ? (
              <img
                src={selectedImageUrl}
                alt={t('studio.upload.activeCanvas')}
                className="w-full h-40 object-cover border border-[#C7C5C0]"
              />
            ) : (
              <p className="text-xs text-[#6E6D6A]">{t('studio.similar.noImage')}</p>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                  {t('studio.similar.topK')}
                </label>
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={simTopK}
                  onChange={(e) => setSimTopK(e.target.value)}
                  className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                  {t('studio.similar.roomFilter')}
                </label>
                <input
                  type="text"
                  placeholder="bedroom"
                  value={simRoomFilter}
                  onChange={(e) => setSimRoomFilter(e.target.value)}
                  className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                {t('studio.similar.quickRoomFilter')}
              </label>
              <div className="flex flex-wrap gap-1.5 mb-2">
                <button
                  type="button"
                  onClick={() => setSimRoomFilter('')}
                  className={`text-[10px] uppercase px-2 py-0.5 border cursor-pointer ${
                    !simRoomFilter ? 'bg-[#343434] text-white border-[#343434]' : 'bg-[#F5F4F2] border-[#C7C5C0]'
                  }`}
                >
                  {t('common.all')}
                </button>
                {QUICK_ROOMS.map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => setSimRoomFilter(r)}
                    className={`text-[10px] uppercase px-2 py-0.5 border cursor-pointer ${
                      simRoomFilter.toLowerCase() === r
                        ? 'bg-[#343434] text-white border-[#343434]'
                        : 'bg-[#F5F4F2] border-[#C7C5C0]'
                    }`}
                  >
                    {translateRoom(r)}
                  </button>
                ))}
              </div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                {t('studio.similar.styleFilter')}
              </label>
              <div className="flex flex-wrap gap-1.5 mb-2">
                <button
                  type="button"
                  onClick={() => setSimStyleFilter('')}
                  className={`text-[10px] uppercase px-2 py-0.5 border cursor-pointer ${
                    !simStyleFilter ? 'bg-[#343434] text-white border-[#343434]' : 'bg-[#F5F4F2] border-[#C7C5C0]'
                  }`}
                >
                  {t('common.all')}
                </button>
                {QUICK_STYLES.map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setSimStyleFilter(st)}
                    className={`text-[10px] uppercase px-2 py-0.5 border cursor-pointer ${
                      simStyleFilter.toLowerCase() === st.toLowerCase()
                        ? 'bg-[#343434] text-white border-[#343434]'
                        : 'bg-[#F5F4F2] border-[#C7C5C0] hover:border-[#343434]'
                    }`}
                  >
                    {translateStyle(st)}
                  </button>
                ))}
              </div>
              <input
                type="text"
                placeholder={t('studio.similar.customStylePlaceholder')}
                value={simStyleFilter}
                onChange={(e) => setSimStyleFilter(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
              />
              {simStyleFilter && (
                <p className="text-[10px] text-[#706F6C] mt-1">
                  {t('studio.similar.styleFilterNote', { style: simStyleFilter })}
                </p>
              )}
            </div>

            <button
              type="submit"
              disabled={searchingSim || !selectedImage}
              className="w-full bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.12em] py-3 px-4 cursor-pointer"
            >
              {searchingSim ? t('studio.similar.searching') : t('studio.similar.searchBtn')}
            </button>

            <button
              type="button"
              onClick={handleReindexSim}
              disabled={reindexingSim}
              className="w-full border border-[#343434] text-[#343434] hover:bg-[#343434] hover:text-white text-xs uppercase tracking-[0.1em] py-2.5 px-4 flex items-center justify-center gap-2 transition-colors cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${reindexingSim ? 'animate-spin' : ''}`} />
              <span>{reindexingSim ? t('studio.similar.rebuilding') : t('studio.similar.rebuildBtn')}</span>
            </button>
          </form>

          <div className="lg:col-span-8">
            {similarityResults.length === 0 ? (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-12 text-center space-y-2">
                <Layers className="w-7 h-7 mx-auto text-[#706F6C]" strokeWidth={1.5} />
                <p className="text-sm text-[#5B5A57]">
                  {similarityMeta ? t('studio.similar.emptyNoMatch') : t('studio.similar.emptyDefault')}
                </p>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {similarityResults.map((item) => (
                  <div
                    key={item.reference_id}
                    className="bg-[#EAE9E6] border border-[#C7C5C0] overflow-hidden"
                  >
                    <div className="relative h-48 bg-[#D8D6D1]">
                      <img
                        src={resolveMediaUrl(item.image_url || item.relative_path)}
                        alt={item.title}
                        className="w-full h-full object-cover"
                      />
                      <span className="absolute top-3 right-3 bg-[#242423]/85 text-white text-[11px] px-2.5 py-1">
                        {t('studio.similar.matchSuffix', {
                          score: (item.similarity_score * 100).toFixed(1),
                        })}
                      </span>
                    </div>
                    <div className="p-4">
                      <div className="flex items-center justify-between gap-2 text-[11px] uppercase tracking-wider text-[#706F6C]">
                        <span>
                          {item.room_category || item.room_type
                            ? translateRoom(item.room_category || item.room_type)
                            : t('studio.similar.reference')}
                          {item.style ? ` · ${translateStyle(item.style)}` : ''}
                        </span>
                        {item.faiss_index_id !== null && item.faiss_index_id !== undefined && (
                          <span className="font-mono text-[10px]">#{item.faiss_index_id}</span>
                        )}
                      </div>
                      <h3 className="font-display font-bold text-sm text-[#242423] mt-0.5">
                        {item.title}
                      </h3>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* STEP 6: IMAGE-TO-IMAGE REDESIGN */}
      {activeStep === 'redesign' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          <form
            onSubmit={handleGenerateImage}
            className="lg:col-span-5 bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-4 self-start"
          >
            <div className="flex items-center justify-between">
              <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
                {t('studio.redesign.eyebrow')}
              </p>
              {genStatus && (
                <span
                  className={`text-[10px] uppercase tracking-wider px-2 py-0.5 border ${
                    genStatus.configured
                      ? 'bg-[#EAF1EC] border-[#8FB299] text-[#1E462B]'
                      : 'bg-[#F6F1E4] border-[#C9B37D] text-[#5E4713]'
                  }`}
                >
                  {genStatus.configured
                    ? t('studio.redesign.providerReady')
                    : t('studio.redesign.envUnconfigured')}
                </span>
              )}
            </div>

            {genStatus && !genStatus.configured && (
              <div className="bg-[#F6F1E4] border border-[#C9B37D] p-3 text-xs text-[#5E4713]">
                {genStatus.message}
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                  {t('studio.redesign.roomType')}
                </label>
                <input
                  type="text"
                  required
                  value={roomType}
                  onChange={(e) => setRoomType(e.target.value)}
                  className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                  {t('studio.redesign.budgetInr')}
                </label>
                <input
                  type="number"
                  required
                  min={1000}
                  step={500}
                  value={budgetInr}
                  onChange={(e) => setBudgetInr(e.target.value)}
                  className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm font-mono"
                />
              </div>
            </div>

            <div className="bg-[#E1E0DD]/70 border border-[#C7C5C0] p-3 text-[11px] text-[#464543]">
              <strong>{t('studio.redesign.exactRoomTitle')}</strong>{' '}
              {t('studio.redesign.exactRoomDesc', {
                budget:
                  Number(budgetInr) > 0
                    ? formatINR(budgetInr)
                    : t('studio.redesign.yourBudgetWord'),
              })}
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                {t('studio.redesign.designStyleLabel')}
              </label>
              <div className="flex flex-wrap gap-1.5 mb-2">
                {QUICK_STYLES.map((st) => {
                  const isActive = designStyle.trim().toLowerCase() === st.toLowerCase();
                  return (
                    <button
                      key={st}
                      type="button"
                      onClick={() => setDesignStyle(st)}
                      className={`text-[10px] uppercase tracking-wider px-2 py-1 border transition-colors cursor-pointer ${
                        isActive
                          ? 'bg-[#343434] text-white border-[#343434]'
                          : 'bg-[#F5F4F2] text-[#464543] border-[#C7C5C0] hover:border-[#343434]'
                      }`}
                    >
                      {translateStyle(st)}
                    </button>
                  );
                })}
              </div>
              <input
                type="text"
                required
                value={designStyle}
                onChange={(e) => setDesignStyle(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm mb-2"
              />
              <p className="text-[10px] text-[#706F6C]">
                {t('studio.redesign.lockedRoomType')}:{' '}
                <strong className="uppercase">{translateRoom(roomType) || '—'}</strong> ·{' '}
                {t('studio.redesign.dimensions')}: {dimLength || '—'}×{dimWidth || '—'}
                {dimHeight ? `×${dimHeight}` : ''} {dimUnit} · {t('studio.redesign.budget')}:{' '}
                {Number(budgetInr) > 0 ? formatINR(budgetInr) : '—'}
              </p>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-[11px] uppercase tracking-wider text-[#5B5A57]">
                  {t('studio.redesign.intensity')}
                </label>
                <span className="text-xs font-mono font-semibold text-[#242423]">{strength.toFixed(2)}</span>
              </div>
              <div className="grid grid-cols-3 gap-1.5 mb-2">
                {REDESIGN_INTENSITY_PRESETS.map((preset) => {
                  const active = Math.abs(strength - preset.value) < 0.06;
                  return (
                    <button
                      key={preset.labelKey}
                      type="button"
                      onClick={() => setStrength(preset.value)}
                      title={t(preset.hintKey)}
                      className={`px-2 py-1.5 text-[10px] uppercase tracking-wider border transition-colors cursor-pointer ${
                        active
                          ? 'bg-[#343434] text-white border-[#343434]'
                          : 'bg-[#F5F4F2] text-[#464543] border-[#C7C5C0] hover:border-[#343434]'
                      }`}
                    >
                      {t(preset.labelKey)}
                    </button>
                  );
                })}
              </div>
              <input
                type="range"
                min={0.1}
                max={0.95}
                step={0.05}
                value={strength}
                onChange={(e) => setStrength(Number(e.target.value))}
                className="w-full accent-[#343434]"
              />
              <div className="flex justify-between text-[10px] text-[#706F6C]">
                <span>{t('studio.redesign.subtleHint')}</span>
                <span>{t('studio.redesign.fullHint')}</span>
              </div>
              <p className="text-[10px] text-[#6E6D6A] mt-1 leading-snug">
                Prompt-level restyling preference only — Cloudflare FLUX.2 [klein] 4B has no native denoising strength control.
              </p>
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                {t('studio.redesign.customPrompt')}
              </label>
              <textarea
                rows={2}
                maxLength={1000}
                value={customPrompt}
                onChange={(e) => setCustomPrompt(e.target.value)}
                placeholder={t('studio.redesign.customPromptPlaceholder')}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] p-2.5 text-sm"
              />
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                {t('studio.redesign.negativePrompt')}
              </label>
              <input
                type="text"
                maxLength={500}
                value={negativePrompt}
                onChange={(e) => setNegativePrompt(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-xs"
              />
            </div>

            {recommendationsResult && (
              <label className="flex items-center gap-2 text-xs text-[#343434] cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeRecsInPrompt}
                  onChange={(e) => setIncludeRecsInPrompt(e.target.checked)}
                  className="accent-[#343434]"
                />
                <span>{t('studio.redesign.includeRecs')}</span>
              </label>
            )}

            {isBudgetBlocked && (
              <div className="bg-[#FDF1F1] border border-[#D8A3A3] p-3 text-xs text-[#7F1D1D] space-y-2">
                <p className="font-bold uppercase tracking-wider text-[10px]">
                  Insufficient Budget — Redesign Blocked
                </p>
                <p>
                  Estimated minimum ({formatINR(budgetEvaluation.total_estimated_cost_inr)}) exceeds
                  your budget ({formatINR(budgetEvaluation.user_budget_inr)}) by{' '}
                  <strong>{formatINR(Math.abs(budgetEvaluation.remaining_budget_inr))}</strong>.
                  Adjust your budget or scope in Step 04 before generating.
                </p>
                <button
                  type="button"
                  onClick={() => switchStep('budget')}
                  className="underline underline-offset-2 font-semibold cursor-pointer"
                >
                  Open Step 04: INR Budget →
                </button>
              </div>
            )}

            {visionResult?.analysis &&
              ((visionResult.architecture_check && !visionResult.architecture_check.is_complete) ||
                (!visionResult.analysis.walls?.length ||
                  !visionResult.analysis.ceiling?.length ||
                  !visionResult.analysis.camera_viewpoint)) && (
                <div className="bg-[#F6F1E4] border border-[#C9B37D] p-3 text-[11px] text-[#5E4713]">
                  <strong>Architectural details incomplete:</strong> Missing key Vision fields (
                  {[
                    !visionResult.analysis.walls?.length && 'walls',
                    !visionResult.analysis.ceiling?.length && 'ceiling',
                    !visionResult.analysis.camera_viewpoint && 'camera viewpoint',
                  ]
                    .filter(Boolean)
                    .join(', ')}
                  ). Unconfirmed elements are not fabricated; inspect the generated room carefully.
                </div>
              )}

            <button
              type="submit"
              disabled={generatingImg || !selectedImage || isBudgetBlocked}
              className="w-full bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.12em] py-3.5 px-5 flex items-center justify-center gap-2 cursor-pointer"
            >
              {generatingImg ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Wand2 className="w-3.5 h-3.5" />
              )}
              <span>
                {generatingImg ? t('studio.redesign.generating') : t('studio.redesign.generateBtn')}
              </span>
            </button>
          </form>

          <div className="lg:col-span-7 space-y-4">
            {generatingImg ? (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-16 text-center space-y-3">
                <Loader2 className="w-8 h-8 mx-auto text-[#343434] animate-spin" />
                <h2 className="font-display text-xl font-bold text-[#242423]">
                  {t('studio.redesign.renderingTitle', { style: translateStyle(designStyle) })}
                </h2>
                <p className="text-xs text-[#5B5A57] max-w-md mx-auto">
                  {t('studio.redesign.renderingDesc', {
                    budget:
                      Number(budgetInr) > 0
                        ? formatINR(budgetInr)
                        : t('studio.redesign.yourBudgetWord'),
                  })}
                </p>
              </div>
            ) : generatedResult && selectedImage ? (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[11px] uppercase tracking-widest text-[#706F6C]">
                      {generatedResult.provider} · flux.2
                    </span>
                    {generatedResult.budget_tier && (
                      <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 bg-[#343434] text-white">
                        {t('studio.redesign.tierSuffix', {
                          tier: translateBudgetTier(generatedResult.budget_tier),
                        })}
                      </span>
                    )}
                    {generatedResult.budget_inr && (
                      <span className="text-[10px] font-mono px-2 py-0.5 bg-[#E1E0DD] border border-[#C7C5C0] text-[#242423]">
                        {formatINR(generatedResult.budget_inr)}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-3">
                    <div className="inline-flex border border-[#C7C5C0] bg-[#F5F4F2]">
                      <button
                        type="button"
                        onClick={() => setCompareMode('side-by-side')}
                        className={`px-2.5 py-1 text-[10px] uppercase tracking-wider inline-flex items-center gap-1 cursor-pointer ${
                          compareMode === 'side-by-side' ? 'bg-[#343434] text-white' : 'text-[#464543]'
                        }`}
                      >
                        <Columns2 className="w-3 h-3" />
                        <span>{t('studio.redesign.sideBySide')}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setCompareMode('slider')}
                        className={`px-2.5 py-1 text-[10px] uppercase tracking-wider inline-flex items-center gap-1 cursor-pointer ${
                          compareMode === 'slider' ? 'bg-[#343434] text-white' : 'text-[#464543]'
                        }`}
                      >
                        <SlidersHorizontal className="w-3 h-3" />
                        <span>{t('studio.redesign.slider')}</span>
                      </button>
                    </div>
                    <a
                      href={resolveMediaUrl(
                        generatedResult.generated_image_url || generatedResult.relative_path
                      )}
                      download={generatedResult.generated_filename}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-[#242423] border-b border-[#242423]"
                    >
                      <Download className="w-3.5 h-3.5" />
                      <span>{t('common.open')}</span>
                    </a>
                  </div>
                </div>

                {compareMode === 'side-by-side' ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div className="border border-[#C7C5C0] bg-[#D8D6D1]">
                      <p className="text-[10px] uppercase tracking-wider px-2.5 py-1.5 bg-[#E1E0DD] border-b border-[#C7C5C0] text-[#464543]">
                        {t('studio.redesign.originalRoom')}
                      </p>
                      <img
                        src={selectedImageUrl}
                        alt={t('studio.redesign.originalRoom')}
                        className="w-full h-[320px] object-cover"
                      />
                    </div>
                    <div className="border border-[#C7C5C0] bg-[#D8D6D1]">
                      <p className="text-[10px] uppercase tracking-wider px-2.5 py-1.5 bg-[#343434] border-b border-[#343434] text-white">
                        {t('studio.redesign.redesignedRoom')}
                      </p>
                      <img
                        src={resolveMediaUrl(
                          generatedResult.generated_image_url || generatedResult.relative_path
                        )}
                        alt={t('studio.redesign.redesignedRoom')}
                        className="w-full h-[320px] object-cover"
                      />
                    </div>
                  </div>
                ) : (
                  <BeforeAfterSlider
                    beforeUrl={selectedImageUrl}
                    afterUrl={resolveMediaUrl(
                      generatedResult.generated_image_url || generatedResult.relative_path
                    )}
                    className="h-[420px] w-full"
                  />
                )}

                {generatedResult.prompt_used && (
                  <div className="bg-[#F5F4F2] border border-[#D4D2CD] p-3 text-xs text-[#5B5A57]">
                    <span className="font-semibold uppercase tracking-wider text-[10px] text-[#706F6C] block mb-1">
                      {t('studio.redesign.promptSent')}
                    </span>
                    {generatedResult.prompt_used}
                  </div>
                )}

                {generatedVariations.length > 0 && (
                  <div className="pt-2 border-t border-[#C7C5C0] space-y-2">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <span className="text-[10px] uppercase tracking-widest text-[#706F6C]">
                        {t('studio.redesign.variationsTitle', { count: generatedVariations.length })}
                      </span>
                      <span className="text-[10px] text-[#706F6C]">
                        {t('studio.redesign.variationsHint')}
                      </span>
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                      {generatedVariations.map((variant, idx) => {
                        const isSelected =
                          generatedResult.generated_filename === variant.generated_filename;
                        return (
                          <button
                            key={`${variant.generated_filename}-${idx}`}
                            type="button"
                            onClick={() => setGeneratedResult(variant)}
                            className={`text-left border overflow-hidden transition-all cursor-pointer ${
                              isSelected
                                ? 'border-[#343434] ring-1 ring-[#343434] bg-white'
                                : 'border-[#C7C5C0] bg-[#F5F4F2] hover:border-[#343434]'
                            }`}
                          >
                            <img
                              src={resolveMediaUrl(variant.generated_image_url || variant.relative_path)}
                              alt={variant._style || t('studio.redesign.redesignedRoom')}
                              className="w-full h-20 object-cover"
                            />
                            <div className="px-2 py-1.5">
                              <p className="text-[10px] font-semibold text-[#242423] truncate">
                                {translateStyle(variant._style || designStyle)}
                              </p>
                              <p className="text-[9px] text-[#706F6C] truncate">
                                {variant.budget_inr ? `${formatINR(variant.budget_inr)} · ` : ''}
                                {variant.budget_tier
                                  ? translateBudgetTier(variant.budget_tier)
                                  : t('studio.redesign.savedLabel')}
                                {variant._createdAt ? ` · ${variant._createdAt}` : ''}
                              </p>
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-10 text-center space-y-3">
                <Wand2 className="w-7 h-7 mx-auto text-[#706F6C]" strokeWidth={1.5} />
                <h2 className="font-display text-xl font-bold text-[#242423]">
                  {t('studio.redesign.emptyTitle')}
                </h2>
                <p className="text-sm text-[#5B5A57] max-w-md mx-auto">
                  {t('studio.redesign.emptyDesc')}
                </p>
                {selectedImage && (
                  <img
                    src={selectedImageUrl}
                    alt={t('studio.redesign.originalRoom')}
                    className="max-h-64 mx-auto border border-[#C7C5C0] mt-4 object-cover"
                  />
                )}
              </div>
            )}

            <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5">
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-2">
                {t('studio.redesign.projectNotes')}
              </label>
              <textarea
                rows={2}
                maxLength={2000}
                value={projectNotes}
                onChange={(e) => setProjectNotes(e.target.value)}
                placeholder={t('studio.redesign.projectNotesPlaceholder')}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] p-2.5 text-sm"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
