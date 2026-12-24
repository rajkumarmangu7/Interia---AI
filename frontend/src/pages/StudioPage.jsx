import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowRight,
  Check,
  Download,
  Eye,
  FolderPlus,
  Image as ImageIcon,
  Layers,
  Palette,
  RefreshCw,
  Save,
  Sparkles,
  UploadCloud,
  Wand2,
} from 'lucide-react';
import {
  analysisApi,
  designsApi,
  imageGenApi,
  recommendationsApi,
  similarityApi,
  uploadsApi,
} from '../api/endpoints';
import { useAuth } from '../context/AuthContext';
import { formatApiError, formatBytes, resolveMediaUrl } from '../utils/formatters';
import BeforeAfterSlider from '../components/BeforeAfterSlider';
import StatusAlert from '../components/StatusAlert';

const STEPS = [
  { id: 'upload', num: '01', label: 'upload', title: 'Room Photo', Icon: UploadCloud },
  { id: 'analysis', num: '02', label: 'vision', title: 'Vision Audit', Icon: Eye },
  { id: 'recommendations', num: '03', label: 'design', title: 'AI Plan', Icon: Palette },
  { id: 'similar', num: '04', label: 'match', title: 'Similarity', Icon: Layers },
  { id: 'redesign', num: '05', label: 'render', title: 'Img2Img', Icon: Wand2 },
];

const QUICK_STYLES = [
  'Scandinavian',
  'Minimalist',
  'Modern Indian',
  'Japandi',
  'Mid-Century Modern',
  'Warm Contemporary',
];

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

  // Step 2: Vision Analysis
  const [visionContext, setVisionContext] = useState('');
  const [analyzing, setAnalyzing] = useState(false);
  const [visionResult, setVisionResult] = useState(null);

  // Step 3: Recommendations
  const [roomType, setRoomType] = useState(searchParams.get('roomType') || 'living room');
  const [designStyle, setDesignStyle] = useState(searchParams.get('style') || 'Scandinavian');
  const [budget, setBudget] = useState('$2,000 – $4,000');
  const [dimLength, setDimLength] = useState('');
  const [dimWidth, setDimWidth] = useState('');
  const [dimHeight, setDimHeight] = useState('');
  const [dimUnit, setDimUnit] = useState('ft');
  const [preferredColoursText, setPreferredColoursText] = useState('warm white, natural oak, sage');
  const [furniturePrefsText, setFurniturePrefsText] = useState('low-profile sofa, tripod lamp, indoor plants');
  const [additionalInstructions, setAdditionalInstructions] = useState('');
  const [recommending, setRecommending] = useState(false);
  const [recommendationsResult, setRecommendationsResult] = useState(null);

  // Step 4: Similarity
  const [simTopK, setSimTopK] = useState(6);
  const [simStyleFilter, setSimStyleFilter] = useState('');
  const [simRoomFilter, setSimRoomFilter] = useState('');
  const [searchingSim, setSearchingSim] = useState(false);
  const [reindexingSim, setReindexingSim] = useState(false);
  const [similarityResults, setSimilarityResults] = useState([]);
  const [similarityMeta, setSimilarityMeta] = useState(null);

  // Step 5: Image Generation
  const [genStatus, setGenStatus] = useState(null);
  const [strength, setStrength] = useState(0.65);
  const [customPrompt, setCustomPrompt] = useState('');
  const [negativePrompt, setNegativePrompt] = useState(
    'blurry, distorted, warped walls, low quality, cartoon, watermark, text'
  );
  const [includeRecsInPrompt, setIncludeRecsInPrompt] = useState(true);
  const [generatingImg, setGeneratingImg] = useState(false);
  const [generatedResult, setGeneratedResult] = useState(null);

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
          if (prefs.budget) setBudget(prefs.budget);
          if (Array.isArray(prefs.preferred_colours)) {
            setPreferredColoursText(prefs.preferred_colours.join(', '));
          }
          if (Array.isArray(prefs.furniture_preferences)) {
            setFurniturePrefsText(prefs.furniture_preferences.join(', '));
          }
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
    setUploading(true);
    setAlert({ type: '', message: '' });
    try {
      const uploaded = await uploadsApi.uploadRoomImage(file);
      setUploads((prev) => [uploaded, ...prev]);
      setSelectedImage(uploaded);
      setVisionResult(null);
      setGeneratedResult(null);
      setAlert({
        type: 'success',
        message: `Uploaded "${uploaded.original_filename}" (${uploaded.width}×${uploaded.height}).`,
      });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setUploading(false);
    }
  }, []);

  const handleRunVision = async () => {
    if (!selectedImage?.image_id) {
      setAlert({ type: 'warning', message: 'Select or upload a room image first.' });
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
      setAlert({ type: 'success', message: `Groq Vision audit completed via ${res.model}.` });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setAnalyzing(false);
    }
  };

  const handleGenerateRecommendations = async (e) => {
    e?.preventDefault();
    setRecommending(true);
    setAlert({ type: '', message: '' });

    const dimensions =
      dimLength || dimWidth || dimHeight
        ? {
            length: dimLength ? Number(dimLength) : null,
            width: dimWidth ? Number(dimWidth) : null,
            height: dimHeight ? Number(dimHeight) : null,
            unit: dimUnit,
          }
        : null;

    try {
      const res = await recommendationsApi.generate({
        image_id: selectedImage?.image_id || null,
        room_analysis: visionResult?.analysis || null,
        room_type: roomType.trim(),
        dimensions,
        design_style: designStyle.trim(),
        preferred_colours: parseCommaList(preferredColoursText),
        furniture_preferences: parseCommaList(furniturePrefsText),
        budget: budget.trim(),
        additional_instructions: additionalInstructions.trim() || null,
      });
      setRecommendationsResult(res);
      setAlert({ type: 'success', message: `Design recommendations generated via ${res.model}.` });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setRecommending(false);
    }
  };

  const handleSearchSimilar = async (e) => {
    e?.preventDefault();
    if (!selectedImage?.image_id) {
      setAlert({ type: 'warning', message: 'Upload or select a room image first.' });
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
        message: `Indexed ${res.total_indexed} reference images using ${res.clip_model}.`,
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
      setAlert({ type: 'warning', message: 'Upload or select a room image first.' });
      return;
    }
    setGeneratingImg(true);
    setAlert({ type: '', message: '' });
    try {
      const res = await imageGenApi.generateRedesign({
        image_id: selectedImage.image_id,
        design_style: designStyle.trim(),
        room_type: roomType.trim(),
        preferred_colours: parseCommaList(preferredColoursText),
        recommendations: includeRecsInPrompt ? recommendationsResult?.recommendations || null : null,
        custom_prompt: customPrompt.trim() || null,
        strength: Number(strength),
        negative_prompt: negativePrompt.trim() || null,
      });
      setGeneratedResult(res);
      setAlert({ type: 'success', message: `Redesigned image generated via ${res.provider}.` });
    } catch (err) {
      setAlert({ type: 'error', message: formatApiError(err) });
    } finally {
      setGeneratingImg(false);
    }
  };

  const handleSaveProject = async () => {
    if (!projectName.trim() || projectName.trim().length < 2) {
      setAlert({ type: 'warning', message: 'Please enter a project name (at least 2 characters).' });
      return;
    }
    setSavingProject(true);
    setAlert({ type: '', message: '' });

    const payload = {
      project_name: projectName.trim(),
      room_details: {
        room_type: roomType.trim(),
        dimensions:
          dimLength || dimWidth || dimHeight
            ? {
                length: dimLength ? Number(dimLength) : null,
                width: dimWidth ? Number(dimWidth) : null,
                height: dimHeight ? Number(dimHeight) : null,
                unit: dimUnit,
              }
            : null,
      },
      design_preferences: {
        design_style: designStyle.trim(),
        preferred_colours: parseCommaList(preferredColoursText),
        furniture_preferences: parseCommaList(furniturePrefsText),
        budget: budget.trim(),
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
          ? `Project "${saved.project_name}" updated in MongoDB.`
          : `Project "${saved.project_name}" saved to your portfolio.`,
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
            {loadedDesignId ? 'editing saved project' : 'interactive ai workspace'}
          </p>
          <h1 className="font-display text-4xl sm:text-5xl font-extrabold tracking-[-0.04em] text-[#343434]">
            design studio
          </h1>
        </div>

        {/* Save Project Controls */}
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 bg-[#EAE9E6] border border-[#C7C5C0] p-3">
          <input
            type="text"
            value={projectName}
            onChange={(e) => setProjectName(e.target.value)}
            placeholder="Project title..."
            className="bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm text-[#242423] focus:outline-none focus:border-[#343434] min-w-[210px]"
          />
          <button
            type="button"
            onClick={handleSaveProject}
            disabled={savingProject}
            className="bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.1em] px-5 py-2.5 inline-flex items-center justify-center gap-2 cursor-pointer"
          >
            {loadedDesignId ? <Save className="w-3.5 h-3.5" /> : <FolderPlus className="w-3.5 h-3.5" />}
            <span>{savingProject ? 'saving...' : loadedDesignId ? 'update project' : 'save project'}</span>
          </button>
          {savedDesignRecord && (
            <Link
              to={`/projects/${savedDesignRecord.id}`}
              className="text-xs font-medium text-[#343434] border-b border-[#343434] px-1 py-1 text-center whitespace-nowrap"
            >
              view saved →
            </Link>
          )}
        </div>
      </div>

      {/* Horizontal Stepper Navigation */}
      <div className="grid grid-cols-2 sm:grid-cols-5 border border-[#C7C5C0] bg-[#EAE9E6]">
        {STEPS.map(({ id, num, title, Icon }) => {
          const isActive = activeStep === id;
          const isDone =
            (id === 'upload' && Boolean(selectedImage)) ||
            (id === 'analysis' && Boolean(visionResult)) ||
            (id === 'recommendations' && Boolean(recommendationsResult)) ||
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
                <span className="text-xs font-semibold tracking-wide">{title}</span>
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
                {uploading ? 'Uploading & validating image...' : 'Drop a room photo here'}
              </p>
              <p className="text-xs text-[#6E6D6A]">
                JPG, JPEG, PNG or WEBP · Max 10 MB · Stored securely to your account
              </p>
            </div>

            {/* Uploaded Library */}
            <div>
              <div className="flex items-center justify-between mb-3">
                <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
                  your uploaded rooms ({uploads.length})
                </p>
              </div>
              {uploads.length === 0 ? (
                <p className="text-sm text-[#6E6D6A] bg-[#EAE9E6] border border-[#C7C5C0] p-5">
                  No rooms uploaded yet. Upload your first photograph above to begin.
                </p>
              ) : (
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 max-h-[340px] overflow-y-auto pr-1">
                  {uploads.map((img) => {
                    const active = selectedImage?.image_id === img.image_id;
                    return (
                      <button
                        key={img.image_id}
                        type="button"
                        onClick={() => setSelectedImage(img)}
                        className={`text-left border transition-all cursor-pointer overflow-hidden ${
                          active
                            ? 'border-[#242423] ring-1 ring-[#242423] bg-white'
                            : 'border-[#C7C5C0] bg-[#EAE9E6] hover:border-[#706F6C]'
                        }`}
                      >
                        <img
                          src={resolveMediaUrl(img.image_url || img.relative_path)}
                          alt={img.original_filename}
                          className="w-full h-24 object-cover"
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
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          {/* Active Image Preview */}
          <div className="lg:col-span-6 bg-[#EAE9E6] border border-[#C7C5C0] p-6 flex flex-col justify-between">
            {selectedImage ? (
              <>
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[11px] uppercase tracking-widest text-[#706F6C]">
                      active canvas image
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
                    ID: {selectedImage.image_id}
                  </p>
                </div>

                <div className="pt-5 mt-5 border-t border-[#C7C5C0] flex flex-wrap gap-3">
                  <button
                    type="button"
                    onClick={() => switchStep('analysis')}
                    className="bg-[#343434] hover:bg-[#222221] text-white text-xs uppercase tracking-[0.1em] px-6 py-3 inline-flex items-center gap-2 cursor-pointer"
                  >
                    <span>proceed to vision audit</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => switchStep('redesign')}
                    className="border border-[#343434] text-[#343434] hover:bg-[#343434] hover:text-white text-xs uppercase tracking-[0.1em] px-5 py-3 transition-colors cursor-pointer"
                  >
                    skip to img2img redesign
                  </button>
                </div>
              </>
            ) : (
              <div className="flex-1 flex flex-col items-center justify-center py-20 text-center">
                <ImageIcon className="w-8 h-8 text-[#9A9894] mb-3" strokeWidth={1.4} />
                <p className="text-sm text-[#5B5A57]">Select or upload a room image to preview it here.</p>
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
                groq vision inspection
              </p>
              {selectedImage ? (
                <img
                  src={selectedImageUrl}
                  alt="Selected room"
                  className="w-full h-44 object-cover border border-[#C7C5C0]"
                />
              ) : (
                <div className="p-4 border border-dashed border-[#8D8B86] text-xs text-[#6E6D6A]">
                  No room image selected. Return to Step 01 to upload one.
                </div>
              )}

              <div>
                <label className="block text-[11px] uppercase tracking-[0.1em] text-[#5B5A57] mb-2">
                  Additional Context (Optional)
                </label>
                <textarea
                  rows={3}
                  maxLength={500}
                  value={visionContext}
                  onChange={(e) => setVisionContext(e.target.value)}
                  placeholder="e.g. North-facing apartment living room, looking to keep the existing hardwood floor..."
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
                <span>{analyzing ? 'analyzing with groq vision...' : 'run vision analysis'}</span>
              </button>
            </div>
          </div>

          <div className="lg:col-span-8">
            {!visionResult ? (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-12 text-center space-y-3">
                <Eye className="w-7 h-7 mx-auto text-[#706F6C]" strokeWidth={1.5} />
                <h2 className="font-display text-xl font-bold text-[#242423]">
                  Ready for structural room inspection
                </h2>
                <p className="text-sm text-[#5B5A57] max-w-md mx-auto">
                  Groq Vision extracts furniture, flooring, walls, windows, lighting, observed colors,
                  and spatial improvement opportunities directly from your photograph.
                </p>
              </div>
            ) : (
              <div className="space-y-6">
                {/* Summary Header */}
                <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="bg-[#343434] text-white text-[11px] uppercase tracking-wider px-2.5 py-1">
                        {visionResult.analysis.room_type_estimate}
                      </span>
                      <span className="text-[11px] font-mono text-[#6E6D6A]">
                        model: {visionResult.model}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => switchStep('recommendations')}
                      className="text-xs font-semibold text-[#242423] border-b border-[#242423] pb-0.5 cursor-pointer"
                    >
                      use analysis in ai plan →
                    </button>
                  </div>

                  <p className="text-sm leading-relaxed text-[#2F2F2E]">
                    {visionResult.analysis.overall_summary}
                  </p>

                  {visionResult.analysis.color_palette_observed?.length > 0 && (
                    <div>
                      <p className="text-[11px] uppercase tracking-wider text-[#706F6C] mb-2">
                        Observed Palette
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

                {/* Categorized Detected Elements */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {[
                    { key: 'furniture', title: 'Furniture' },
                    { key: 'flooring', title: 'Flooring' },
                    { key: 'walls', title: 'Walls' },
                    { key: 'lighting', title: 'Lighting' },
                    { key: 'windows', title: 'Windows' },
                    { key: 'doors', title: 'Doors' },
                    { key: 'decorations', title: 'Decorations' },
                  ].map(({ key, title }) => {
                    const items = visionResult.analysis[key] || [];
                    if (items.length === 0) return null;
                    return (
                      <div key={key} className="bg-[#EAE9E6] border border-[#C7C5C0] p-5 space-y-3">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423]">
                          {title} ({items.length})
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
                                {el.color && <span>Color: {el.color}</span>}
                                {el.material && <span>Material: {el.material}</span>}
                                {el.condition && <span>Condition: {el.condition}</span>}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    );
                  })}
                </div>

                {/* Layout Notes & Improvements */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {visionResult.analysis.space_and_layout_notes && (
                    <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423] mb-2">
                        Space &amp; Layout Notes
                      </h3>
                      <p className="text-xs leading-relaxed text-[#4E4D4A]">
                        {visionResult.analysis.space_and_layout_notes}
                      </p>
                    </div>
                  )}
                  {visionResult.analysis.improvement_areas?.length > 0 && (
                    <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423] mb-2">
                        Improvement Areas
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
              design brief parameters
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
                  Room Type *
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
                  Budget *
                </label>
                <input
                  type="text"
                  required
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  placeholder="e.g. $2,500"
                  className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
                Design Style *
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
                    {st}
                  </button>
                ))}
              </div>
            </div>

            {/* Dimensions */}
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-[11px] uppercase tracking-wider text-[#5B5A57]">
                  Dimensions (Optional)
                </label>
                <select
                  value={dimUnit}
                  onChange={(e) => setDimUnit(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] text-xs px-2 py-0.5"
                >
                  <option value="ft">ft</option>
                  <option value="m">m</option>
                </select>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <input
                  type="number"
                  step="0.1"
                  min="0.1"
                  placeholder="Length"
                  value={dimLength}
                  onChange={(e) => setDimLength(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-2 text-xs"
                />
                <input
                  type="number"
                  step="0.1"
                  min="0.1"
                  placeholder="Width"
                  value={dimWidth}
                  onChange={(e) => setDimWidth(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-2 text-xs"
                />
                <input
                  type="number"
                  step="0.1"
                  min="0.1"
                  placeholder="Height"
                  value={dimHeight}
                  onChange={(e) => setDimHeight(e.target.value)}
                  className="bg-[#F5F4F2] border border-[#C7C5C0] px-2.5 py-2 text-xs"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
                Preferred Colours (comma-separated)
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
                      {c}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1.5">
                Furniture Preferences (comma-separated)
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
                Additional Instructions
              </label>
              <textarea
                rows={2}
                maxLength={1000}
                value={additionalInstructions}
                onChange={(e) => setAdditionalInstructions(e.target.value)}
                placeholder="Pet-friendly fabrics, maximize natural light, warm reading nook..."
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] p-2.5 text-sm"
              />
            </div>

            <button
              type="submit"
              disabled={recommending}
              className="w-full bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.12em] py-3.5 px-5 flex items-center justify-center gap-2 cursor-pointer"
            >
              <Palette className="w-3.5 h-3.5" />
              <span>
                {recommending ? 'crafting recommendations...' : 'generate ai recommendations'}
              </span>
            </button>
          </form>

          {/* Recommendations Output */}
          <div className="lg:col-span-7 space-y-5">
            {!recommendationsResult ? (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-12 text-center space-y-3">
                <Palette className="w-7 h-7 mx-auto text-[#706F6C]" strokeWidth={1.5} />
                <h2 className="font-display text-xl font-bold text-[#242423]">
                  Structured Groq LLM Design Plan
                </h2>
                <p className="text-sm text-[#5B5A57] max-w-md mx-auto">
                  Specify your room type, dimensions, style, colors, and budget to receive paint
                  hex codes, furniture picks, lighting, curtains, flooring, and layout guidance.
                </p>
              </div>
            ) : (
              <div className="space-y-5">
                {/* Concept Summary */}
                <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6">
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                    <span className="text-[11px] uppercase tracking-widest text-[#706F6C]">
                      {recommendationsResult.design_style} · {recommendationsResult.room_type}
                    </span>
                    <button
                      type="button"
                      onClick={() => switchStep('redesign')}
                      className="text-xs font-semibold text-[#242423] border-b border-[#242423] cursor-pointer"
                    >
                      render room with this plan →
                    </button>
                  </div>
                  <p className="text-sm leading-relaxed text-[#2F2F2E]">
                    {recommendationsResult.recommendations.design_concept_summary}
                  </p>
                </div>

                {/* Wall Colour Swatches */}
                {recommendationsResult.recommendations.wall_colours?.length > 0 && (
                  <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423] mb-4">
                      Wall Colours &amp; Finishes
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

                {/* Category Items */}
                {[
                  { key: 'furniture', title: 'Furniture' },
                  { key: 'lighting', title: 'Lighting' },
                  { key: 'curtains', title: 'Curtains & Textiles' },
                  { key: 'flooring', title: 'Flooring & Rugs' },
                  { key: 'decorations', title: 'Decorations' },
                ].map(({ key, title }) => {
                  const list = recommendationsResult.recommendations[key] || [];
                  if (list.length === 0) return null;
                  return (
                    <div key={key} className="bg-[#EAE9E6] border border-[#C7C5C0] p-6">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423] mb-3">
                        {title}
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

                {/* Placement, Space Utilization & Budget */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {recommendationsResult.recommendations.furniture_placement?.length > 0 && (
                    <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-[#242423] mb-2">
                        Furniture Placement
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
                        Space Utilization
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
                      Budget Breakdown Notes
                    </h3>
                    <p className="text-[#4E4D4A] leading-relaxed">
                      {recommendationsResult.recommendations.budget_breakdown_notes}
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* STEP 4: CLIP + FAISS SIMILARITY */}
      {activeStep === 'similar' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          <form
            onSubmit={handleSearchSimilar}
            className="lg:col-span-4 bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-4 self-start"
          >
            <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
              clip + faiss matching
            </p>
            {selectedImage ? (
              <img
                src={selectedImageUrl}
                alt="Query room"
                className="w-full h-40 object-cover border border-[#C7C5C0]"
              />
            ) : (
              <p className="text-xs text-[#6E6D6A]">Upload or select a room image in Step 01 first.</p>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                  Top K (1–20)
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
                  Room Filter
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
                Style Filter
              </label>
              <input
                type="text"
                placeholder="Scandinavian"
                value={simStyleFilter}
                onChange={(e) => setSimStyleFilter(e.target.value)}
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
              />
            </div>

            <button
              type="submit"
              disabled={searchingSim || !selectedImage}
              className="w-full bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.12em] py-3 px-4 cursor-pointer"
            >
              {searchingSim ? 'searching index...' : 'search similar references'}
            </button>

            <button
              type="button"
              onClick={handleReindexSim}
              disabled={reindexingSim}
              className="w-full border border-[#343434] text-[#343434] hover:bg-[#343434] hover:text-white text-xs uppercase tracking-[0.1em] py-2.5 px-4 flex items-center justify-center gap-2 transition-colors cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${reindexingSim ? 'animate-spin' : ''}`} />
              <span>{reindexingSim ? 'rebuilding...' : 'rebuild reference index'}</span>
            </button>
          </form>

          <div className="lg:col-span-8">
            {similarityResults.length === 0 ? (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-12 text-center space-y-2">
                <Layers className="w-7 h-7 mx-auto text-[#706F6C]" strokeWidth={1.5} />
                <p className="text-sm text-[#5B5A57]">
                  {similarityMeta
                    ? 'No matching references found. Try clearing filters or rebuilding the FAISS index.'
                    : 'Run similarity search to retrieve cosine-ranked reference rooms.'}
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
                        {(item.similarity_score * 100).toFixed(1)}% match
                      </span>
                    </div>
                    <div className="p-4">
                      <p className="text-[11px] uppercase tracking-wider text-[#706F6C]">
                        {item.room_category || item.room_type || 'Reference'}
                        {item.style ? ` · ${item.style}` : ''}
                      </p>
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

      {/* STEP 5: IMAGE-TO-IMAGE REDESIGN */}
      {activeStep === 'redesign' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          <form
            onSubmit={handleGenerateImage}
            className="lg:col-span-5 bg-[#EAE9E6] border border-[#C7C5C0] p-6 space-y-4 self-start"
          >
            <div className="flex items-center justify-between">
              <p className="text-[11px] uppercase tracking-[0.12em] text-[#706F6C]">
                cloudflare workers ai · flux.2
              </p>
              {genStatus && (
                <span
                  className={`text-[10px] uppercase tracking-wider px-2 py-0.5 border ${
                    genStatus.configured
                      ? 'bg-[#EAF1EC] border-[#8FB299] text-[#1E462B]'
                      : 'bg-[#F6F1E4] border-[#C9B37D] text-[#5E4713]'
                  }`}
                >
                  {genStatus.configured ? 'provider ready' : 'env unconfigured'}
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
                  Room Type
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
                  Design Style
                </label>
                <input
                  type="text"
                  required
                  value={designStyle}
                  onChange={(e) => setDesignStyle(e.target.value)}
                  className="w-full bg-[#F5F4F2] border border-[#C7C5C0] px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-[11px] uppercase tracking-wider text-[#5B5A57]">
                  Transformation Strength
                </label>
                <span className="text-xs font-mono font-semibold text-[#242423]">{strength}</span>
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
                <span>0.10 · Preserve structure</span>
                <span>0.95 · Heavy reimagining</span>
              </div>
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                Custom Prompt (Optional)
              </label>
              <textarea
                rows={2}
                maxLength={1000}
                value={customPrompt}
                onChange={(e) => setCustomPrompt(e.target.value)}
                placeholder="Leave blank to auto-build prompt from style, colors & recommendations..."
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] p-2.5 text-sm"
              />
            </div>

            <div>
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-1">
                Negative Prompt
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
                <span>Include Step 03 AI recommendations in image prompt</span>
              </label>
            )}

            <button
              type="submit"
              disabled={generatingImg || !selectedImage}
              className="w-full bg-[#343434] hover:bg-[#222221] disabled:opacity-50 text-white text-xs uppercase tracking-[0.12em] py-3.5 px-5 flex items-center justify-center gap-2 cursor-pointer"
            >
              <Wand2 className="w-3.5 h-3.5" />
              <span>{generatingImg ? 'generating redesign...' : 'generate redesigned room'}</span>
            </button>
          </form>

          {/* Before / After Preview */}
          <div className="lg:col-span-7 space-y-4">
            {generatedResult && selectedImage ? (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] uppercase tracking-widest text-[#706F6C]">
                    interactive before / after · {generatedResult.provider}
                  </span>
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
                    <span>open full render</span>
                  </a>
                </div>

                <BeforeAfterSlider
                  beforeUrl={selectedImageUrl}
                  afterUrl={resolveMediaUrl(
                    generatedResult.generated_image_url || generatedResult.relative_path
                  )}
                  className="h-[420px] w-full"
                />

                {generatedResult.prompt_used && (
                  <div className="bg-[#F5F4F2] border border-[#D4D2CD] p-3 text-xs text-[#5B5A57]">
                    <span className="font-semibold uppercase tracking-wider text-[10px] text-[#706F6C] block mb-1">
                      Prompt Sent
                    </span>
                    {generatedResult.prompt_used}
                  </div>
                )}
              </div>
            ) : (
              <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-10 text-center space-y-3">
                <Wand2 className="w-7 h-7 mx-auto text-[#706F6C]" strokeWidth={1.5} />
                <h2 className="font-display text-xl font-bold text-[#242423]">
                  Image-to-Image Room Redesign
                </h2>
                <p className="text-sm text-[#5B5A57] max-w-md mx-auto">
                  Generates a redesigned version of your uploaded room photograph and presents an
                  interactive before/after comparison slider.
                </p>
                {selectedImage && (
                  <img
                    src={selectedImageUrl}
                    alt="Current source room"
                    className="max-h-64 mx-auto border border-[#C7C5C0] mt-4 object-cover"
                  />
                )}
              </div>
            )}

            {/* Project Notes Box */}
            <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-5">
              <label className="block text-[11px] uppercase tracking-wider text-[#5B5A57] mb-2">
                Project Notes (Saved with Design)
              </label>
              <textarea
                rows={2}
                maxLength={2000}
                value={projectNotes}
                onChange={(e) => setProjectNotes(e.target.value)}
                placeholder="Client feedback, material samples to order, contractor reminders..."
                className="w-full bg-[#F5F4F2] border border-[#C7C5C0] p-2.5 text-sm"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
