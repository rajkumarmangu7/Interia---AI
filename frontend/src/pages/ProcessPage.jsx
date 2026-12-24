import { useEffect, useState } from 'react';
import { RefreshCw, Server } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { imageGenApi, systemApi } from '../api/endpoints';

export default function ProcessPage() {
  const { isAuthenticated, health, refreshHealth } = useAuth();
  const [rootInfo, setRootInfo] = useState(null);
  const [imgGenStatus, setImgGenStatus] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const loadDiagnostics = async () => {
    setRefreshing(true);
    try {
      const [root] = await Promise.all([systemApi.getRoot().catch(() => null), refreshHealth()]);
      setRootInfo(root);
      if (isAuthenticated) {
        const gen = await imageGenApi.getStatus().catch(() => null);
        setImgGenStatus(gen);
      }
    } finally {
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadDiagnostics();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAuthenticated]);

  return (
    <div className="flex-1 px-6 md:px-12 lg:px-16 py-10 max-w-6xl w-full mx-auto">
      <div className="mb-10 pb-6 border-b border-[#C7C5C0] flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C] mb-1.5">
            system &amp; methodology
          </p>
          <h1 className="font-display text-4xl sm:text-5xl font-extrabold tracking-[-0.04em] text-[#343434]">
            process
          </h1>
        </div>
        <button
          type="button"
          onClick={loadDiagnostics}
          disabled={refreshing}
          className="inline-flex items-center gap-2 border border-[#343434] px-4 py-2.5 text-xs uppercase tracking-[0.1em] hover:bg-[#343434] hover:text-white transition-colors cursor-pointer self-start"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
          <span>refresh diagnostics</span>
        </button>
      </div>

      {/* Live Backend Diagnostics */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5 mb-12">
        <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6">
          <p className="text-[11px] uppercase tracking-wider text-[#706F6C] mb-2">FastAPI &amp; MongoDB</p>
          <p className="font-display text-xl font-bold text-[#242423] mb-1">
            {health?.status ? health.status.toUpperCase() : 'CHECKING...'}
          </p>
          <p className="text-xs text-[#5B5A57]">
            Database: <span className="font-medium text-[#242423]">{health?.database || 'unknown'}</span>
            {rootInfo?.version ? ` · API v${rootInfo.version}` : ''}
          </p>
        </div>

        <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6">
          <p className="text-[11px] uppercase tracking-wider text-[#706F6C] mb-2">Groq Vision &amp; LLM</p>
          <p className="font-display text-xl font-bold text-[#242423] mb-1">
            {health?.groq_configured ? 'CONFIGURED' : 'KEY MISSING'}
          </p>
          <p className="text-xs text-[#5B5A57]">
            Powers room element extraction (<code className="font-mono">POST /api/analysis/room</code>) and structured design plans (<code className="font-mono">POST /api/design/recommendations</code>).
          </p>
        </div>

        <div className="bg-[#EAE9E6] border border-[#C7C5C0] p-6">
          <p className="text-[11px] uppercase tracking-wider text-[#706F6C] mb-2">
            Image Redesign ({health?.image_gen_provider || 'cloudflare'})
          </p>
          <p className="font-display text-xl font-bold text-[#242423] mb-1">
            {health?.image_gen_configured ? 'READY' : 'UNCONFIGURED'}
          </p>
          <p className="text-xs text-[#5B5A57]">
            {imgGenStatus?.message ||
              'Uses Cloudflare Workers AI free-tier FLUX.2 image-to-image redesign.'}
          </p>
        </div>
      </div>

      {/* Required Env Vars if unconfigured */}
      {imgGenStatus && !imgGenStatus.configured && (
        <div className="mb-12 bg-[#F6F1E4] border border-[#C9B37D] p-6">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#5E4713] mb-2">
            <Server className="w-4 h-4" />
            <span>Image Generation Setup Required</span>
          </div>
          <p className="text-sm text-[#5E4713] mb-3">{imgGenStatus.message}</p>
          <div className="flex flex-wrap gap-2">
            {imgGenStatus.required_env_vars?.map((envName) => (
              <code
                key={envName}
                className="text-xs bg-white/80 border border-[#C9B37D] px-2.5 py-1 text-[#242423]"
              >
                {envName}
              </code>
            ))}
          </div>
        </div>
      )}

      {/* Architectural Pipeline Breakdown */}
      <div className="space-y-4">
        <p className="text-[11px] uppercase tracking-[0.14em] text-[#706F6C]">
          end-to-end technical pipeline
        </p>
        {[
          {
            num: '01',
            endpoint: 'POST /api/uploads/room-image',
            title: 'Image Validation & Storage',
            detail:
              'Verifies extension, MIME header, file size limit, and Pillow image integrity before storing under /media/uploads and indexing metadata in MongoDB.',
          },
          {
            num: '02',
            endpoint: 'POST /api/analysis/room',
            title: 'Groq Vision Structural Audit',
            detail:
              'Encodes the uploaded room photo and extracts structured lists of furniture, flooring, walls, doors, windows, lighting, decorations, palette, and improvement notes.',
          },
          {
            num: '03',
            endpoint: 'POST /api/design/recommendations',
            title: 'Groq LLM Design Plan',
            detail:
              'Synthesizes room dimensions, style aesthetic, preferred colors, furniture preferences, and budget into wall paint hex swatches, item recommendations, placement, and budget guidance.',
          },
          {
            num: '04',
            endpoint: 'POST /api/similarity/search · /reindex',
            title: 'CLIP + FAISS Visual Similarity',
            detail:
              'Embeds your room using openai/clip-vit-base-patch32 and searches an IndexFlatIP cosine-similarity index over curated interior references.',
          },
          {
            num: '05',
            endpoint: 'POST /api/design/generate-image · /api/designs',
            title: 'FLUX.2 Img2Img Redesign & Project Persistence',
            detail:
              'Generates a transformed room photo at configurable strength (0.10–0.95) and saves the complete design dossier to your MongoDB account.',
          },
        ].map((item) => (
          <div
            key={item.num}
            className="bg-[#EAE9E6] border border-[#C7C5C0] p-6 grid grid-cols-1 md:grid-cols-12 gap-4 items-start"
          >
            <div className="md:col-span-4">
              <span className="text-[11px] font-semibold text-[#706F6C] block mb-1">{item.num}</span>
              <h3 className="font-display text-lg font-bold text-[#242423]">{item.title}</h3>
              <code className="text-[11px] text-[#5B5A57] mt-1 block">{item.endpoint}</code>
            </div>
            <p className="md:col-span-8 text-sm leading-relaxed text-[#4E4D4A]">{item.detail}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
